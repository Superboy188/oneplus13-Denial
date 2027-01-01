# OnePlus 13 主线 7.4 交接 #46

2026-12-31，Asia/Shanghai。单线程，无子代理。**零重编复用 native45；纯 WFI 的 6 秒 RTC 真正 s2idle 成功，放开 state1 后的组合用例未返回并复位安卓。已停测，不能声称精确定位或修复。**

## 本轮结论

- 8 核 state1 全部通过标准 cpuidle sysfs 临时 disable=1，仅保留 WFI。pm_test=none，RTC 闹钟差值 6 秒，实际 s2idle 等待 **6.755970 秒**，完整往返 8.272912 秒；IRQ21/pm8xxx_rtc_alarm 唤醒，success+1/fail+0，Wi-Fi 自动恢复且绑定接口 HTTP/HTTPS 通过。
- 前后所有 state1 的 usage/time/s2idle usage/time 增量均 0；两个 cluster 和 system 的域使用增量均 0。恢复期 IRQ225 在 RTC 唤醒后约 173ms 才出现。
- 实机只有 state0 与 state1，没有 state2 及以上。state1 的 CPU PSCI 参数均为 0x4，且会联动 cluster/system。域接口仅有只读统计，没有独立 disable；镜像未启用 CONFIG_PM_QOS_CPU_SYSTEM_WAKEUP。因此按用户允许的“不能拆则记录层级”分支，第二次只放开 state1，实际测试的是组合路径，没有伪称 cluster/system 仍禁用。
- 第二用例 58.829 秒观察窗内没有 RESULT；用户报告“又重启安卓了”，ADB 随后确认 PJZ110、同序列号、新 boot_id。未取得最后入口、睡眠时长、RTC 唤醒、尾日志或最终 native guard，复位原因未知。**两次实际用例已消费，不重试。**

## 必须纠正的推论

WFI fallback 不调用 enter_s2idle_proper，因而跳过 tick_freeze/timekeeping_suspend。WFI 成功没有替冻结计时洗清嫌疑；state1 失败也不能单独定罪 CPU 0x4。当前只分出了“WFI 往返可用”与“启用 state1 后的组合路径未返回”。详见 [S2IDLE-AUDIT-46.md](S2IDLE-AUDIT-46.md)。

已按实际构建源码审计 cpuidle、tick/timekeeping、PSCI genpd、RPMh notifier 和相关 DT/04-platform.patch，没有发现足以直接认定根因的缺陷。既有 MXC 最高清醒票和 GFX 同步跳过策略保持原样；04-platform.patch 没有 L11B 专项改动，不与 6.18 的 LDOB11 策略混淆。

干净的下一步诊断方案：后续经用户选择后，仅启用标准 CONFIG_PM_QOS_CPU_SYSTEM_WAKEUP，用一次临时 QoS 描述符把延迟限制在 CPU 302us 与 cluster 4133us 之间，使 state1 保留而 cluster/system 不关断，再用 trace/域统计验证。当前零重编镜像做不到；本轮未修改该配置或实现替代层。这是隔离方案，尚无已验证的驱动修复。

## 镜像、基线与保护

- 唯一镜像：`out/port74/native45/boot/boot-denial-74-560186d7.img`，SHA256 `560186d795f5eca42870ba7e3022c8e15c102a027f8668baa07430f81e0630df`。引导前重新核对完整镜像哈希，沿用 #45 已通过的反解与构建证据，本轮没有重新编译。
- 独立证据目录：`out/port74/native46/live46`，独立 known_hosts、boot/reboot/WFI/state1 消费标记。8017 的 HEAD、首尾 Range、完整 GET/hash 均通过，根镜像 1402662912 字节。
- 安卓至 fastboot 12.704890 秒；fastboot boot 至新 SSH guard 24.438140 秒。native boot_id：`0ccba792-a856-4c55-ba45-22dc1f6ded91`。
- 145/145 UFS 只读零写/丢弃、六盘零写、无 UFS/persist 挂载、RAM overlay、iris 加载绑定、马达 disabled：初始、WFI 返回后及第二用例前 guard 均通过。第二用例复位后无法再补采 native guard。
- 1188 模块逐 SHA256 匹配；loop0 根镜像 SHA256 为 `9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5`。九类传感器样本数 `[52,47,10,13,2,7,7,1,5]`。
- Wi-Fi 配置只写 /run；清醒 6 秒 RTC 诊断 IRQ+1，耗时 6.157831 秒。没有重复 #45 的固定 4 秒窗口。
- 两次睡眠脚本均采用已验证的 32 秒 watchdog 设置与 keep_s2idle_once；WFI 返回后确认 watchdog inactive。第二次进入后的实际 watchdog 状态和复位来源未取回，不能宣称已证实看门狗触发。
- WFI 不冻结 timekeeping，临时 pm46.py 用 RTC 来源和实际时间验收；原通用脚本未改。离线检查覆盖成功、提前返回、无 RTC IRQ、错误唤醒源四种分类。没有重跑无关的全量内核测试。
- WFI 样本 AOSD/CXSD/APSS/DDR 主睡眠计数与时间增量为 0；DDR LPM 0xd0 ticks 增加 188769221，不能统称所有 DDR 统计为 0，也不能把 WFI 成功计作芯片深睡成功。

## 已收尾

手机留在安卓，boot_id=`00bc627c-8f74-410a-9c7c-c59bfadce429`，bootreason=bootloader，pstore 目录为空；没有由此推定复位原因。RAM 中的 cpuidle 设置、Wi-Fi 配置、RTC、测试进程随复位消失，未向安卓安装工具。HTTP 已发停止标记并核验监听关闭。`session-tests-closed.json`、`session-ended.json` 已封闭，无待执行睡眠或重启。

证据入口：`out/port74/native46/{acceptance-summary.json,source-audit-sha256.json,EVIDENCE-SHA256SUMS}`，WFI 重点看 `live46/{wfi-review.json,wfi-dwell.json,dmesg46-wfi.log,guard-after-wfi.log}`。私有 Wi-Fi 资料留在 out，未加入 Git。

页面已更新至 #46。保留原有未提交修改；无子代理、不刷写/写手机分区、不写 NFC NVM、不启马达、不卸载/解绑 iris、不 PM_TRACE_RTC、不 deep、不 git push。
