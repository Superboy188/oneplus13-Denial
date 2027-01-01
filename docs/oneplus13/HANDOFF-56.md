# OnePlus 13 主线 7.4 交接 #56

2027-01-01，Asia/Shanghai。单线程，无子代理。修正版native56 r2已完成唯一一次6秒RTC真实s2idle，保持手机在线，等用户测实体电源键与拔线AOSD。五项目标并非全部完成，最终机器可读结果：out/port74/native56/acceptance-summary.json。

镜像boot-denial-74-8f5247a5.img，SHA256 8f5247a5e6cea111a9189f072945b00863eac67da28d827c86419440c8f54768；boot_id=db7179f5-7d38-4fb9-828a-a5f68fe57fd1。首版产物在native56/r1/，首版实机证据live56/，最终实机证据live56r2/。不要覆盖或混用两次会话。

配置先一次批量改齐，再执行--components、--full、显式verify。r1实机发现RTC权限问题后，经用户批准仅回退DT开关并构建r2，未再次改.config，1194模块与r1逐hash相同。最终1261项unittest、33跳过、零失败零错误、140.562秒；check-page.js通过。18/18 Overlay检查RTC/DP与安全节点；比#55新增6模块，原模块只有msm.ko与ntfs3.ko变化，全部Iris/PAS摘要保持。根镜像复用#55：1402900480字节，SHA256 9b09c5e72fca4b2e37b65535da91f4ef48a86f29e784d4b96c5fecc237d672af。实机1194模块与loop0哈希全部通过。

RTC：参考驱动与当前版本相同。尔海使用标准nvmem offset，位于PMK8550 SDAM2（基址0x7100）的0xbc/4，本机stock RTC无该引用。r1的allow-set-time让RTC_SET_TIME返回EPERM：root有CAP_SYS_TIME，但SPMI硬件归属write_ee != ee拒绝sid0:0x6146，未成功写时。该开关还引起自动校时重试及大量拒绝日志，已按用户批准回退；未改权限或猜测SDAM。r2两秒计数增2，清醒6秒闹钟IRQ+1，真实挂起闹钟通过，无持续拒绝日志。RTC墙上日期仍为1970年，写时与重启保持未完成。

补充只读SDAM核对：stock-merged.dtb的SDAM2已有restart@48、wr_thermal-flag@58、alarm-log@76、FMD@9a/9c/9f/a2等7个子槽位，显式范围不与0xbc..0xbf重叠。当前目标四字节为00 00 00 00。nvmem sysfs文件size=128，偏移0xbc读取为空；确认regmap连续范围及固定行宽后，以O_RDONLY和定点pread仅读sid0的0x71bc..0x71bf四寄存器，未扫描整块硬件寄存器、未写SDAM或改权限。sysfs范围限制不等于内部DT cell API不可用。全零和无DT引用均不能排除PBS/固件/bootloader隐含占用，尚不能认定为安全空位。下一轮先补齐归属证据，再决定是否启用软偏移。证据validation/rtc-sdam-audit.json、live56r2/rtc-sdam-readonly.json。

DP：79补丁修复pin assignment位掩码、路由失败误发HPD high及退出DP遗漏HPD low；80适配a968f7ab18的OOB HPD runtime PM引用平衡。保留已有OTG、37/38/39/40/52/69、PHY错误处理与通知归属。新增实际C/UBSan与负对照，覆盖各退出状态、重复断开、路由/PHY/AUX/PM失败和100次探测/HPD引用释放。加入标准DISPLAY_PORT_RX_0→mdss_dp0音频后端DAI。实机DP-1 disconnected/disabled，Type-C device/sink，音频卡正常、deferred probe为空。无外屏，实际图像/热插拔/声音未验。c58736b7cc/7651007e22依赖整套新QMP/DWC3换道协议，未单摘；未搬15×150ms固定AUX重试。

Iris：iris_venc.c、iris_platform_vpu3x.c、iris_platform_sm8750.h与参考逐字节一致，已有编码支持，不需新增私有驱动或配置。保留21-04-iris-irq-power-off.patch及全部既有修复，始终绑定。/dev/video1为Iris Encoder，V4L2能力查询成功：capture H264/HEVC，output NV12/Q08C，M2M multiplanar/streaming。未做实际编码码流验收。

Gunyah：7.4缺整套drivers/virt/gunyah，参考含约7843行树外驱动及额外UAPI/架构/厂商hook。用户选择本轮坚持原生要求、记录缺口，未移植，无/dev/gunyah。现有Gunyah watchdog不等于VM驱动。

存储：一次批量配置UAS、exFAT、NTFS3（LZX/XPRESS及ACL）、ISO9660/Joliet/zisofs、UDF、UTF8/CP936/437/ASCII/ISO8859-1。实机模块加载、文件系统注册及挂起后复查通过。没有实体介质挂载或读写，不宣称支持所有磁盘格式。未替换发行版包或新增常驻依赖。

上机：r1正常reboot回安卓，r2从同serial安卓只读预检开始（100%、26.1°C）。独立live56r2/HTTP8017的HEAD、首尾Range、完整GET/hash通过；仅reboot bootloader与fastboot boot。145/145 UFS只读零写零discard；马达禁用，Iris绑定；SoCCP D3、16段ICC avg/peak为零，Wi-Fi/USB与九类传感器通过。

devices 5.334494秒，platform 6.598781秒，success各+1、fail+0。唯一真实none全程8.240092秒，CLOCK_BOOTTIME减MONOTONIC为6.771240秒；success+1/fail+0，RTC IRQ+1，wake_irq=22/pm8xxx_rtc_alarm。按19.2MHz：CXSD +12/6.730088秒（99.4%），DDR +12/6.738376秒（99.5%），AOSD+0。本次短测深睡驻留未见退化，不代表长期功耗结论。

同一accelerometer进程PID 2894跨挂起存活，采样309→592；仅结束测试进程，未重启SSC服务。九类样本前[66, 46, 10, 13, 2, 7, 7, 1, 5]、后[69, 47, 10, 13, 1, 7, 7, 1, 5]，SSC/IIO active、NRestarts=0。最终Wi-Fi联网与USB SSH恢复；145/145仍只读零写零discard，alarm清空，pm_test=none、mem_sleep=s2idle、watchdog inactive、keep=N，默认QoS、8个state1开启，无veto/flush-only。session-tests-closed.json已封口，禁止自动增加真实睡眠次数。

主机问题：首次devices在Wi-Fi SSH guard中止，未创建attempt、未进入挂起；Windows代理路径曾不稳定，改用Linux原生Wi-Fi SSH并通过同boot_id完整guard后继续，两级回环各仅执行一次。r2打包脚本的字符串语法错误仅影响主机，已修正，未因此再次编译内核；最终严格校验1194模块、6新增/2变化与18个Overlay。

禁区均保持：无刷写/手机分区写，无NFC NVM写，无马达，无Iris卸载/解绑，无PM_TRACE_RTC、deep、换发行版包或git push。保留原有未提交改动。进度39.2%、99项不加分。后续待实体电源键、拔线AOSD、真实DP/声音、Iris码流、RTC软偏移归属；不自动重启当前native56。
