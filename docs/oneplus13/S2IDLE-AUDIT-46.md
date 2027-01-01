# #46：WFI 对照与分层边界

2026-12-31，Asia/Shanghai。复用 native45，零重编。证据：`out/port74/native46/acceptance-summary.json` 与 `live46/`。

## 本轮实际分出了什么

| 对照 | 结果 | 可作出的判断 |
| --- | --- | --- |
| 8 核只留 state0=WFI，6 秒 RTC，pm_test=none | RTC IRQ21 唤醒；s2idle 等待 6.755970 秒；Wi-Fi 恢复 | 冻结进程、设备挂起和保持 WFI 时的 RTC 唤醒往返可用 |
| 只重新放开 state1，6 秒 RTC，pm_test=none | 58.829 秒内无 RESULT，随后用户及 ADB 确认复位至安卓 | 失败仍在启用 state1 后的组合路径中；没有取得最后入口，不能声称已定位到某次调用 |

WFI 用例整体耗时 8.272912 秒，success+1/fail+0；真正等待区间为 dmesg 的 `suspend-to-idle` 135.022079 至 RTC IRQ21 141.778049。恢复过程中的 IRQ225 在 141.951254 才出现，没有提前叫醒。8 核 state1 的 usage/time/s2idle usage/time 增量均 0，两个 cluster 与 system 的域使用计数也未增加。

WFI 的 CLOCK_BOOTTIME−CLOCK_MONOTONIC 增量约 −2 微秒，符合这条路径不冻结 timekeeping 的实现，不能把它当作没有实际等待。临时校验器改用真实等待时间、RTC IRQ 和唤醒来源验收；提前返回、无 RTC IRQ、错误来源三个负控均拒绝。仓库通用睡眠脚本没有因此放宽。

## 为什么不能按两个 state 精确拆 CPU 与域

实机每核只有 state0、state1。CPU0–5 的 state1 名为 cpu-sleep-0，CPU6–7 为 cpu-sleep-1，desc 均 ret，DT 参数均 `0x4`。cluster 的 domain-idle-state 为 `0x01000054`，system 为 `0x0200c354`；它们由 PSCI genpd 层级管理，并非 state2/state3。域 debugfs 的 current_state、idle_states、idle_states_desc 均 0444，没有独立 disable。完整原始清单保存在 `live46/idle-inventory.log`。

对照 native45 实际构建树 `out/oneplus13-7.4/build.nUdqZHjj/linux-7.4`：

- `drivers/cpuidle/cpuidle.c`：find_deepest_state 从 index1 搜索，尊重 disable；cpuidle_enter_s2idle 仅在 index>0 时进入 enter_s2idle_proper 和 tick_freeze。
- `kernel/sched/idle.c`：没有可用的 enter_s2idle 深态时，退回 tick_nohz_idle_stop_tick 和普通 state0/WFI。故本轮 WFI 成功没有覆盖 tick_freeze/timekeeping_suspend。
- `drivers/cpuidle/cpuidle-psci.c`：最深的 CPU state1 被安装为 psci_enter_s2idle_domain_idle_state；执行顺序为 tick_freeze → cpu_pm_enter → dev_pm_genpd_suspend → 选择域覆盖值 → PSCI。放开 state1 会同时重新纳入这些步骤。
- `drivers/pmdomain/core.c`、`governor.c`：genpd_suspend 沿父域传播，CPU 域 governor 在系统挂起中有单独的延迟约束逻辑。不能把普通运行时的 pm_qos 限制直接冒充域禁用。
- `drivers/soc/qcom/rpmh-rsc.c` 与 DT：APSS RSC 连接 system_pd；非硬件 solver 路径据此注册 genpd notifier，GENPD_NOTIFY_PRE_OFF 中执行 rpmh_flush。应先区分这条路径与不带 pm_domain 时的 CPU_PM notifier，不能统称一定在单核 `0x4` 前刷票。

因此，WFI 成功不等于 tick_freeze 正确；放开 state1 后失败也不等于单核 `0x4` 有错。本轮未单独排除冻结计时、CPU PM 通知、PSCI、域协同、睡眠 PDC 路由和 RPMh。清醒及 WFI 时 RTC 可用，不能证明深态唤醒穿透。

## 定向审计与干净的下一步

已核查上述顺序以及 `kernel/time/tick-common.c`、`timekeeping.c`、PSCI domain driver、PDC 和 RPMh 的相关入口。没有发现足以定罪并直接修复的代码缺陷。源文件哈希保存在 `source-audit-sha256.json`；审计采用实际构建树，未把另一份未完全同步的 pmdomain/core.c 当作镜像源码。

当前镜像明确为 `# CONFIG_PM_QOS_CPU_SYSTEM_WAKEUP is not set`，因此标准 `/dev/cpu_wakeup_latency` 不可用。这正是无需修改驱动即可进一步拆分的原生接口，但本轮禁止重编，未改配置，也未假造其存在。

后续可评审的最小原生诊断方案是只启用该内核配置，仍保留原有 DT 和驱动逻辑。在一次受保护用例中，临时持有该设备的 QoS 文件描述符，选择介于 CPU 最大退出延迟 302us 与 cluster 总延迟 4133us 之间的上限，例如 1000us；system 总延迟为 7200us。这样保留 state1 和冻结计时，同时通过现有 governor 阻止 cluster/system 的关断。用 PSCI trace 的实际 `0x4`、域 s2idle 计数和 RPMh trace 验证隔离确实成立；关闭描述符自动撤销约束，无发行版依赖、无常驻组件。

这是下一步的隔离方案，还不是根因修复。如果隔离后仍失败，CPU `0x4` 与冻结计时仍需入口证据才能区分；如果通过，才集中审查域、RPMh 和睡眠唤醒路由。本轮不再追加任何测试。

既有 `04-platform.patch` 的机型特判仍将 MXC 清醒票固定为最高档，并跳过 GFX sync_state；这些是已有的固定策略，本轮未改，也未据此认定根因。该补丁没有 L11B 专项改动；本树 L11B 的电压/模式约束在 DT，6.18 脚本里的 LDOB11 策略属于另一份实现，不能混为同一条证据。正式修复应在定位后修正对应驱动或 DT 的实际约束，不用永久禁深态、固定电压或用户态守护进程充当修复。

WFI 样本 AOSD/CXSD/APSS/DDR 主睡眠计数及时间增量为 0；DDR LPM 0xd0 的 ticks 增加 188769221，不能写成所有 DDR 统计都为 0。第二次样本、实际睡眠时长、最后入口和复位原因均未知。
