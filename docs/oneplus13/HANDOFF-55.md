# OnePlus 13 主线 7.4 交接 #55

2027-01-01，Asia/Shanghai。单线程，无子代理。唯一6秒RTC真实s2idle成功，保持native55在线，等待用户实体电源键及拔线待机测试。

按用户批准合入五组：完整LLCC表fe4e21aecb0b、PJZ110本机SoCCP PAS/D3、GLINK冻结保序及UCSI唤醒、regulator初始mode、USB两个GDSC retention。PCIe ACTIVE_WAKEUP与DWC3/DP lane协议未合入。既有04-platform特例未改变。

--components、--full、显式verify、1256项unittest（33跳过，零失败零错误，126.248秒）、check-page全部通过。实际C/UBSan验证SoCCP读取/撤票失败保票、GLINK冻结/同步回复/重复与状态保序/唤醒/容量/分配失败/回收、regulator约束模式及错误路径。LLCC完整表与固定参考逐字节相同。

根镜像原168215条目及124059文件逐一核对，全部原有元数据和内容一致，只增加565924字节本机soccp.mbn。固件SHA256 fd6fd25a76cc8569e8de3e712847143bb8249329f8201c7e48dbbc1e9cf9ecb6；仅ignored out本地镜像，未入Git。根镜像SHA256 9b09c5e72fca4b2e37b65535da91f4ef48a86f29e784d4b96c5fecc237d672af。18/18 Overlay反解，1188模块逐hash匹配；相较#54只有PAS模块变化。镜像boot-denial-74-29616521.img，SHA256 29616521116c3ab6c1512ca466fa17afffe3653da2f861bf7879debc80c55bae。

独立live55/HTTP8017的HEAD、首尾Range、完整GET及哈希通过；一次reboot bootloader、一次fastboot boot。native boot_id=27cf039c-a091-4519-9924-82fef9933f5a。基线145/145 UFS只读、零写零discard；iris绑定、马达禁用、Wi-Fi联网及清醒RTC通过。SoCCP在14.783164秒明确报告D3并撤票，remoteproc运行，16段ICC tag7请求avg/peak均0。

devices: 5.350870秒，success+1 / fail+0，RTC irq+0。
platform: 6.618308秒，success+1 / fail+0，RTC irq+0。
none: 全程8.295361秒，其中CLOCK_BOOTTIME减MONOTONIC测得真实挂起6.741903秒；success+1 / fail+0，RTC irq+1，wake_irq=22 / pm8xxx_rtc_alarm。深睡ticks按本机dmesg确认的19.20MHz换算。

Wi-Fi联网和USB均恢复；最终145/145 UFS只读零写零discard。CXSD count+4 / 6.629857秒；DDR count+4 / 6.632741秒；AOSD count+0 / 0.000000秒。

证据out/port74/native55/acceptance-summary.json及live55/。原生看门狗停狗/恢复、keep=N、默认QoS、8个state1开启、无veto和flush-only。真实试验仅一次，封口标记禁止再试。

保留实现代价：GLINK沿用参考64条通知上限，满后丢最旧通知并报警；重复通知不去重。SoCCP进入D3前临时1200KB/s DDR票，失败保票；本轮已撤。完整LLCC和USB retention的吞吐/功耗变化未量化。未改用户态程序或新增依赖。

主机问题均未增加真实睡眠次数：GLINK harness宏多解引用已修复；测试运行器导入路径修复后全量通过；Squashfs append同名目录方案弃用，改pseudo重建并保留root时间/属主；打包校验要求真实固件文件，包装目录中相关链接已换成本地副本。基线SSH曾255断连，同boot_id恢复后重新只读核验通过。初版DDR零票检查把tag计入带宽，已按内核debugfs列定义更正，仅检查avg/peak。

无刷写/写手机分区、NFC NVM写、启用马达、卸载/解绑qcom-iris、PM_TRACE_RTC、deep或git push。保留既有用户修改与AGENTS.md原格式。进度37.9%不加分。
