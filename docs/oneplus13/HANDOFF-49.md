# OnePlus 13 主线 7.4 交接 #49

2026-12-31，Asia/Shanghai。单线程，无子代理。**已定位CX/MX清醒持票者；唯一一次用户授权的“原生停狗、6秒RTC真s2idle”对照仍自行重启到安卓。最后日志未取回，AOSD/CXSD/DDR增量未知。没有根因实锤或native49内核镜像，已停测。**

## 当前手机与禁止事项

- 手机留原厂安卓 `PJZ110_17.0.2.300(CN01)`，boot_id：`3c6c601b-f52f-41f2-b23d-b8767a80c81e`。用户明确确认“手机自行重启”，没有长按电源。
- 原native48会话boot_id：`41b4eaf5-aaf1-4717-bc5a-64722b4de62a`，已结束。#48旧入口没有重跑，本轮主机/RAM单次标记已消费。
- 不再自动boot/reboot或重做睡眠。不要调用live49中的试验脚本。
- 硬纪律不变：禁止子代理、刷写/写手机分区、NFC NVM、启用马达、卸载/解绑iris、PM_TRACE_RTC、deep、git push。保留工作区大量既有未提交修改。

## 本轮结论

1. CX level256/corner5主要由PCIe `1c00000.pcie` 和USB `a600000.usb` 经各自GDSC请求；显示MMCX192和GPUCC64是其他分支。MX level64/corner2由GPUCC `genpd:0:3d90000.clock-controller`持有。CX/MX/MXC递归消费者分别25/6/5条，AO两域0条，完整表见审计文档。
2. 普通rpmhpd在genpd noirq关断时聚合corner0，可以解释冻结后0/0；不代表撤票一定安全。AO是active-only，改AO不能保睡眠票。
3. stock没有发现这些消费者引用AO。额外MX supply、PHY GDSC父域与主线存在语义差异，尚未坐实固件约束。不能直接给GCC加MX：其子GDSC会继承全部CC父域。
4. 主线Gunyah suspend停狗、resume启狗；53的keep分支偏离原生，但无“真CXSD必须停狗”的固件实锤。参考工程锁定的厂商generic watchdog也不是同一个Gunyah驱动。
5. PDC pin1→SPI746/INTID778、SPMI/RTC/pwrkey路由、RSC DRV2/TCS offset0xd00/间距672/ACTIVE3-SLEEP2-WAKE2-CONTROL0与stock相符。原厂 `<4 1>`是FAST_PATH，不是CONTROL，勿误判成漏CONTROL。

## 唯一一次睡眠及证据缺口

用户授权后，在原native48上只发起一次6秒RTC对照：keep=N，flush-only armed/active均N，无system veto；QoS默认，八核state1允许。脚本按原生stop/restart路径工作，睡眠期不保留看门狗保护。睡前guard全通过，清醒RTC预检IRQ+1。

主机未观察到完整返回，USB/Wi-Fi未恢复到可取日志状态。用户随后确认手机自行重启到安卓。**最终RAM日志、trace和power-before/after均未取回；不能证明freeze、stop SMC或system PSCI实际到达，更不能声称这次确认进入CXSD。AOSD/CXSD/DDR count和ticks全部未知，不填0。** 未彻底排除看门狗关系。

安卓只读采集：bootreason两项均bootloader；bootloader为PSHOLD、Hard Reset、cold boot、PonReason0x5。pstore空，last_kmsg不存在。不能据此单独断定watchdog或AOP根因。

最后native guard仅在发起前有效：145/145只读、六盘与全部节点零写/丢弃、无UFS/persist挂载、RAM overlay、iris加载绑定、马达disabled。没有本次复位后的native最终guard，不把安卓自身活动算为native零写验收。本轮没有发送分区写入/刷写命令。

## 修改和验证

- 主机 `check-s2idle-routing.py` 修正disabled祖先下的影子RTC误报；live DT中 `/oneplus13-abl` 整个分支disabled。新增两项回归测试，仍拒绝启用的重复RTC和禁用的真实RTC。它不是内核修复。
- 相关12项unittest全部通过、零跳过。实际C回调的Gunyah PM、PDC、RPMh flush、RSC故障注入通过；live DT路由通过。页面检查通过，99项功能及总进度37.9%不变；本轮文件空白检查通过，全工作区检查仅报原有AGENTS.md格式问题，未改。详见acceptance-summary.json及validation。
- 初版live DT误报日志保留。没有native49内核镜像，没有本轮components/full/18overlay反解；不复用 #48的构建结果冒充本轮验收。progress.html维持系统挂起35%、芯片深睡10%。

## 证据与后续

详情：[S2IDLE-AUDIT-49.md](S2IDLE-AUDIT-49.md)。根目录 `out/port74/native49/`：

- `audit/consumers.{json,md}`、`dt-comparison.json`、`dt49.py`、`upstream/`、`vendor/`及manifest。stock重合并是 #48历史证据，本轮仅复用并核对hash；参考工程本地没有完整common/soc源检出，外部取得文件的固定版本和获取失败均有记录。
- `live49/snapshot.json`、`pm_genpd_summary.txt`、`live.dtb`、`guard-initial.json`、`guard-before-control.json`、`prepare-rtc.log`。
- `live49/authorization.json`、`trial49.py`、`control49.py`、`pm49.py`、`diagnostics49.py`、`control-attempt`、`trial-host.log`、`observations.json`、`user-reset-confirmed.json`、`session-tests-closed.json`；partial日志为空，不虚构RESULT。
- `live49/android/commands.json`及只读原始日志；`validation/`、`acceptance-summary.json`、`EVIDENCE-SHA256SUMS`、`SOURCE-SHA256SUMS`。Wi-Fi/会话私有内容只留out，不入Git。

下轮优先离线追GCC/显示/相机额外MX依赖、PHY保持模式及对应挂起路径，并解决最后执行边界如何可靠取回。只有证明具体缺陷才写原生genpd/OPP/驱动补丁，不抬固定电压、不固定留票、不永久QoS。本次额度已消费；不得原样重复“全冻结→system关闭”来碰碰运气。
