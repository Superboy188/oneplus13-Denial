# OnePlus 13 主线 7.4 交接 #44

2026-12-31，Asia/Shanghai。**GPIO104极性修正后，完整platform等待首次通过；唯一10秒RTC阶段未返回，用户确认复位至安卓。本轮RTC真实睡眠/唤醒与AOSD/CXSD/DDR未验收，已停止，不重试。**

native44 曾 fastboot boot 临时引导，原boot_id=fa8e07cf-187f-43d6-8d70-f75ac4abc15d。145/145 UFS 只读零写/丢弃、6盘零写、无UFS/persist挂载、RAM overlay、马达disabled、iris保持加载绑定。1188模块逐个hash、loop0根镜像hash与九类传感器[47,47,10,13,2,7,7,1,5]通过。Wi-Fi资料从前一RAM会话移至本轮/run，基线HTTP/HTTPS200；未改根镜像。

本轮仅将板级GPIO104 wake-gpios从ACTIVE_HIGH改为ACTIVE_LOW，保留上拉与PCI核心系统/runtime wake语义。原厂Overlay5合并证据、ACK引用上游来源与厂商IRQF_TRIGGER_FALLING、上游PCI OF LEVEL_LOW映射见 out/port74/native44/audit/gpio104.md。实际GPIO104清醒高电平，上拉2mA；未按机型写寄存器、未屏蔽WAKE IRQ。10ms L2超时沿用DWC既有非致命策略，LTSSM0x12=L0s；增加等待参数及Detect/L2/超时回归，不缩短/跳过等待。

--components、--full、显式verify-linux-7.4.sh全部通过。1231项单测，1198通过、33跳过、零失败；新增PCI OF实际C五种极性/错误场景，DWC/QCOM/genpd共24种场景。check-page.js通过。新增严格pm_test停留和RTC来源/时长检查，避免#43假通过。

镜像 out/port74/native44/boot/boot-denial-74-65d268bb.img，SHA256=65d268bba071140ca81b85bf932ead8c0c40e659234cc7620d7a72a98db38ae4。反解18/18 overlays与1188模块通过；相对native43仅DTB wake-gpios flags不同，内核/ramdisk/模块/rootfs不变。rootfs SHA256=9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5。

live44独立脚本/known_hosts/消费标记，HTTP8017 HEAD、首尾Range、完整GET/hash通过；服务已发停止标记。native43至同机fastboot6.653秒，临时boot至新SSH guard23.978秒。首次systemctl旧参数被拒绝且未重启，按本机--reboot-argument改正；基线一次USB连接复位但boot_id不变，只重做基线读取，日志保留。临时Wi-Fi准备脚本占位符替换错误在执行前报SyntaxError，已修正并保留私有错误日志，无凭据输出。

## 唯一 devices、platform 和 RTC

- devices总5.338375秒，原始等待段5.103686秒；success+1、fail+0，各阶段错误零。Wi-Fi自动返回实网。
- platform总6.587480秒，185.766624打印等5秒，190.874983开始恢复，实际等待5.108359秒。PCIE noirq恢复367.075ms，整个noirq恢复372.662ms，Gen3 x2重建成功。success+1、fail+0，各阶段错误零。
- IRQ225在191.049818才触发，即恢复已开始174.835ms之后，不是提前唤醒。采集器初版把整个挂起/恢复段的IRQ都拦下，已按原始日志分阶段纠正；保留initial-irq-phase-failure日志，只重读/复核，没有重跑platform。恢复期WAKE#触发仍是待研究行为，未扩改驱动。
- platform前后AOSD、CXSD、DDR计数及睡眠ticks增量均0；这是pm_test等待，不作为深睡。
- 唯一none/10秒RTC阶段已消费attempt，32秒看门狗由工具负责设置；USB观察65秒未取回RESULT，用户明确确认复位回安卓。没有取回pm38-none-44.log或前后power快照，不能确认到底停在关机、CPU进入、RTC唤醒还是恢复，更不能从超时直接认定看门狗根因。
- Android同机PJZ110、root可读，当前boot_id=2a824b67-5ac8-49ae-8ab6-96b6fc4ddb1c。两次/sys/fs/pstore为空，/proc/last_kmsg无文件；bootreason显示bootloader，不能指认真实复位原因。没有重新引导native44或返回其他系统操作，当前停在安卓。
- 因RTC阶段重启，真实睡眠时长、RTC来源、Wi-Fi恢复、AOSD/CXSD/DDR增量均未知，不能写成0或通过。UFS零写安全基线最后一次在RTC阶段发起前通过；复位后无法补native44最终guard。

## 收尾和下一步

live44/session-ended.json及session-tests-closed.json封闭本轮。accept.py会拒绝该会话继续stage；devices/platform/none各一次已消费。HTTP8017服务停止，读到8017连接失败；没有残留测试服务可继续运行。

保留手机在线安卓，先定位真实s2idle相对完整platform新增的路径与复位日志缺口，再设计下一轮单次保护测试；不盲刷、不屏蔽唤醒、不缩短L2等待、不为凑通过关域或卸载iris。实体电源键唤醒和拔线功耗均未测。

证据入口：out/port74/native44/{acceptance-summary.json,EVIDENCE-SHA256SUMS,IMAGE-SHA256SUMS}；live44下devices/platform原始pm38/dmesg/power快照及diff、platform-dwell/wake-review、各guard和Wi-Fi、Android复位后只读采集；audit下stock Overlay5合并DT、厂商/上游源码证据与GPIO104说明。

单线程无子代理；无刷写/写手机分区、NFC NVM、马达启用、iris卸载/解绑、PM_TRACE_RTC、deep、git push。原有工作区未提交修改保留。证据均在out/port74/native44，凭据文件.private*不可入Git。
