# #47：CPU、cluster 两阶通过，剩余 system 组合路径

2026-12-31，Asia/Shanghai。只增加 CONFIG_PM_QOS_CPU_SYSTEM_WAKEUP=y，保留 DT、驱动和根镜像。实机证据在 out/port74/native47/live47，源码采用实际构建树 out/oneplus13-7.4/build.nUdqZHjj/linux-7.4。

## 实测边界

| 临时 QoS | 冻结计时增量 | s2idle PSCI 入口/出口 | cluster s2idle 增量 | system 增量 | RPMh flush |
| --- | --- | --- | --- | --- | --- |
| 1000us | 6.742096s | 8 次 0x4，全部成对返回 | 两个域均 0 | usage / s2idle 均 0 | 无事件 |
| 5000us | 6.733932s | 6 次 0x4、2 次 0x01000054，全部成对返回 | 两个域各 +1 | usage / s2idle 均 0 | 无事件 |

两次均全核 state1 开启、pm_test=none、RTC 当前秒数加 6 的真实 freeze/s2idle；看门狗 ioctl 设置及读回均为 32 秒，keep_s2idle_once 被消费。IRQ21/pm8xxx_rtc_alarm 各 +1，success 各 +1、fail 不增加，Wi-Fi 自动恢复。QoS 在进入前读回实际限值，测试后关闭唯一持有 fd，恢复 2147483647，扫描 /proc/*/fd 无残留。没有追加第三次睡眠。

两个 trace 都有 timekeeping_freeze begin/end，证明覆盖了 tick_freeze 最后一个 CPU 的全局冻结。5000us 时 CPU3 和 CPU6 分别使用 cluster 参数；PDC 首次全冻结样本 pin1 仍使能。trace 时钟随 timekeeping 冻结，不能用其中 begin/end 的微秒差推算真实睡眠时长；时长取 CLOCK_BOOTTIME−CLOCK_MONOTONIC，并结合 RTC IRQ 与唤醒来源验收。

5000us 的 cluster 总 usage 分别 +9、+36，包含采样前后普通运行时空闲；其 s2idle 列各 +1 才是本次系统挂起的统计。1000us 两个 cluster 的全部统计列均无增量。域 time(ms) 同样受冻结计时影响，不把它冒充 6 秒驻留时长。

这次直接证明 CPU 0x4、冻结/恢复计时、两个 cluster 的 s2idle 路径及 RTC 往返可用。结合 #45/#46 原驱动和 DT 的无限制用例失败，剩余故障增量集中到 system 关断前的刷票、0x0200c354、固件关断以及对应唤醒/恢复链。**本轮没有运行无限制 native47，也没有取得此前失败的最后入口；不能把范围收窄写成已证明 rpmh_flush 某一行就是根因。**

AOSD/CXSD/APSS/DDR 主睡眠计数及 ticks 在两阶均无增量，不能计作芯片深睡通过。ADSP、DDR LPM 等其他计数另见 power-diff-1000.json、power-diff-5000.json，不统称全部统计为零。

## system 层定向源码与 DT 审计

实际顺序为：

1. cpuidle.c 的 enter_s2idle_proper 调 tick_freeze，最后一个 CPU 将 system_state 置 SYSTEM_SUSPEND 并冻结 timekeeping。
2. cpuidle-psci.c 执行 cpu_pm_enter、dev_pm_genpd_suspend，沿 CPU→cluster→system 传播。
3. governor.c 的 cpu_system_power_down_ok 用 entry+exit 总延迟过滤域；1000us 小于 4133us，5000us 小于 7200us。core.c 的 genpd_sync_power_off 在 notifier 和 power_off 之前执行这个检查，所以这两阶确实挡住了 system 的刷票前置路径。
4. system 的 _genpd_power_off 先发 GENPD_NOTIFY_PRE_OFF。无硬件 solver 时，绑定 system_pd 的 APSS RSC 在这里检查 busy 并调用 rpmh_flush；显式错误经 NOTIFY_BAD 拒绝关断。
5. notifier 成功后，cpuidle-psci-domain.c 的 psci_pd_power_off 才选择 system 参数；随后才出现 psci_domain_idle_enter 并进入 PSCI。刷票在该 tracepoint 之前，缺少 system PSCI trace 本身不能排除刷票卡住。

打包后的 native47 与已保存原厂合并 DT 做语义核对：PSCI 三个参数一致，APSS drv-id=2、tcs-offset=0xd00 一致；共同 TCS 类型为 ACTIVE=3、SLEEP=2、WAKE=2、CONTROL=0。原厂使用 drv@2/channel@0 层级，另有类型4的一组资源；本树 binding/驱动不是相同结构，不能机械复制原厂整张属性，也不能据此宣布原厂与主线 RSC 完全相同。比较结果见 audit/dt-system-compare.json。

CONTROL_TCS=0 使 rpmh_rsc_write_next_wakeup 在写定时器前返回，因此当前 DT 不走其 ktime_get/下次 hrtimer 编程分支。write_tcs_reg_sync 的轮询也已使用计数器和 udelay，不是依赖冻结 ktime 的无限超时。暂未找到需要修改这些计时分支的证据。

04-platform.patch 的 MXC 清醒最高票及 GFX sync_state 跳过仍是已知固定策略，本轮未改；它们影响刷出的票值，仍需对照实际资源依赖审核。这不等于已证明它们导致复位，也不把 6.18 的 LDOB11 策略混到本树补丁中。

## 已复现的独立错误传播缺口

rpmh-rsc.c:231 的 write_tcs_reg_sync 返回 void。读回不一致达到 USEC_PER_SEC 次后只 pr_err；tcs_invalidate 随后仍清空 slots，rpmh_rsc_invalidate 也没有返回值。rpmh.c:510 的 rpmh_flush 不检查清除结果，能够继续写缓存并将 dirty 清零，最终返回 0。

主机离线测试直接提取上述实际构建函数及 rpmh_flush，模拟 MMIO 读回和延迟；没有在手机上注入故障：

| 场景 | 超时日志 | 轮询/延迟循环 | flush 返回 | dirty | 后续缓存处理 |
| --- | --- | --- | --- | --- | --- |
| 正常读回 | 0 | 4 / 0 | 0 | false | 继续 |
| 4 组 TCS 清除全部失败 | 4 | 4000000 / 4000000 | 0 | false | 仍继续 |

这证明错误可能被当成成功，并不能证明本机遇到了这个错误。两次受限用例没有 flush 事件，也没有对应错误日志；此前失败的 system 尾迹仍然缺失。四个名义一秒的有限轮询本身也不足以解释此前的复位来源。

测试入口 audit/check-rsc-timeout.py，结果 audit/rsc-timeout-check.log；初版测试桩缺少 bitmap_empty 等导致的编译失败单独保留，补齐桩后 -Wall -Wextra -Werror 通过。内核源码没有因此改动。

## 原生修复方案与边界

可以明确设计的修复是：让同步写返回 -ETIMEDOUT，经 tcs_invalidate→rpmh_rsc_invalidate→rpmh_flush 逐层传播；失败时保留 dirty、停止后续写入，避免把未确认清除的 slots 当作空闲；使用现有 genpd notifier 拒绝这一次不可靠关断。重试须从完整失效操作开始，不能沿用半完成状态。正常路径保持原有寄存器顺序和总线屏障，无新轮询、常驻进程或发行版依赖。

write_tcs_reg_sync 还被 active 触发和借用 wake TCS 的路径调用，需要分别设计其错误回滚与请求完成通知。本轮先报告并保存方案，没有把未完整验证的返回值改动放入驱动，没有生成声称已修好手机睡眠的补丁。

system 根因后续应先分清：PRE_OFF/flush 未返回、flush 已返回但 PSCI 未返回、还是唤醒后恢复停住。再据最后边界修正具体 RSC 错误传播、资源 sleep/wake 票或 DT 依赖；若确认 04-platform.patch 的固定票有误，用原生消费者约束/性能状态表达真实需求。永久持有 5000us、删除 system idle-state 或固定电压都不作为修复。下一次失败取证须先解决尾迹能否保留的问题，不能再仅靠复位后空 pstore 下结论。

## 证据与收尾

live47/{1000,5000}-review.json 同时核对 PSCI、域计数、RTC、fd 释放、只读保护和 Wi-Fi。验收器用两份真实样本回放通过，并拒绝 system 参数混入、flush 混入、trace 丢事件、缺全局冻结、QoS 未释放、RTC 用例失败六种负控，共14项。

最终145/145 UFS只读、零写/丢弃、iris 加载绑定、马达 disabled 均通过。两个 trace instance 已关闭事件并移除，RTC/看门狗/one-shot/PDC snapshot/pstore callback 诊断均已清理；QoS 无持有者。HTTP8017 关闭，本轮睡眠入口封闭。手机留在 native47 清醒、USB 已重连。
