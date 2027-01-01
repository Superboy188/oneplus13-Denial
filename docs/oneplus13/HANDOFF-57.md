# OnePlus 13 主线 7.4 交接 #57

2027-01-01，Asia/Shanghai。单线程，无子代理；复用 native56 r2，未编译内核、未重启手机。boot_id=db7179f5-7d38-4fb9-828a-a5f68fe57fd1。已完成 Iris 两种真实编码、拔线实体电源键 s2idle 及用户追加的无触屏复测。AOSD 两次都没有增长，不能写成全芯片深睡验收通过。证据独立保存于 out/port74/native57/，复测在其 repeat/ 子目录；#56 证据未覆盖。

Iris 使用现有 /usr/bin/ffmpeg 的 h264_v4l2m2m / hevc_v4l2m2m，日志明确选择 /dev/video1、iris_driver、Iris Encoder、mplane。输入为 testsrc2 512×512、30fps、NV12，各送30帧，2Mbps、GOP30、B帧0。H.264 243091字节，NAL类型7/8/5及29个类型1；H.265 245155字节，NAL类型32/33/34/20及29个类型1。ffprobe 均确认512×512、30帧；显式软件解码器配合 -xerror 完整解码无报错，编码/校验退出码全0。日志里的31个mux包包括独立码流头，不是31帧。encode.json保留完整命令和日志，encode-summary.json为摘要；码流已复制主机并复核SHA256。H.264 SHA256=144ea170c9d62dafbc30d9d859fbd4c3f52f1627a6e7ca99a7b6ea736f2b87b3；H.265 SHA256=1478110e188b8adec554de9e28c1e8681699d6b18cc0a97b58e338ab86a72195。仅短合成画面通过；相机录像、非对齐尺寸、长时间稳定性、吞吐和功耗未验。未换包，Iris始终加载绑定，最终runtime suspended。

用户确认拔线后，经原生 Linux Wi-Fi SSH <手机 Wi-Fi 地址> 重查同一boot_id、145/145只读零写；USB online=0、UDC=not attached、控制器runtime suspended。先采九路传感器，再由已有panel38.py向桌面发送关屏事件；这是睡前关屏动作，不能替代硬件唤醒证据。未合成唤醒事件或软件开屏。睡前主机收到现场证据后才放行freeze；每次都设30秒RTC闹钟，以32秒watchdog打开状态进入原生停/启路径，keep=N。仅用s2idle，未碰deep。主机在放行约12秒后明确提示用户短按实体电源键。

第一轮用户短按后确认亮屏，随后说明可能误触屏幕并明确要求重测。第二轮据此单独授权执行，非自动重试；用户确认全程没碰屏幕、只按电源键并亮屏。两轮均为pm_wakeup_irq=23、actions=pmic_pwrkey，实体键IRQ各+1，读取到一次KEY_POWER按下/释放，屏幕DPMS=On。RTC IRQ均+0，30秒兜底未触发；suspend_stats各success+1、fail+0、各failed_*增量0。

按19.2MHz换算的两轮结果如下，分母为CLOCK_BOOTTIME减MONOTONIC测得的实际挂起时长：

| 本轮测试 | 实际挂起 | AOSD增量 | CXSD增量 | DDR增量 |
| --- | --- | --- | --- | --- |
| 首次拔线，用户事后报告可能误触屏幕 | 19.185982秒 | +0 / 0秒 | +1 / 19.180116秒（99.969%） | +1 / 19.180919秒（99.974%） |
| 用户要求的无触屏复测 | 21.055309秒 | +0 / 0秒 | +1 / 21.046282秒（99.957%） | +1 / 21.047138秒（99.961%） |

原始累计：AOSD始终count=0、ticks=0；CXSD 12/129217688→13/497475910→14/901564516；DDR 12/129376818→13/497650463→14/901755505。不能据此断定AOSD驱动故障或唯一阻塞源；已证明单纯拔线和排除本次触屏误操作仍未让其增长，没有擅自撤票或改实现。

电池均100%、Discharging。首轮睡前/醒后CURRENT_NOW=-99000/-105000µA、温度24.8/24.9°C；复测为-78000/-92000µA、24.8/24.7°C。读数来自睡前及醒后sysfs快照，不是睡眠期间测量，不能作为待机电流或续航结论。

九类采样按accelerometer、gyroscope、magnetometer、compass、proximity、gravity、rotv、wise_rgb、rgb_rear排序：首轮前[53,47,10,13,1,7,7,1,5]、后[45,47,10,13,1,7,7,1,5]；该后测作为复测前基线，复测后[52,47,10,13,1,7,7,1,5]。SSC/IIO始终active，PID497/563保持、NRestarts=0，无服务重启。第二次醒后最初两次Wi-Fi SSH报No route to host，随后恢复同一boot_id，未换Wi-Fi配置、未重启服务；不宣称网络瞬时无缝恢复。

另有诊断读值待核对：两轮watchdog启用及刚恢复时hypervisor_status显示enabled=1 expired=1，而最终停用后enabled=0 expired=0，timeleft均32。该字段来自现有只读诊断对返回位的解释，当前无法把expired标签直接等同于这轮超时；会话未复位。已向用户报告，未改驱动、未额外运行看门狗实验。

最终native56通过Wi-Fi在线、USB仍拔开、屏幕On。两轮后及最终guard均确认145/145 UFS只读、写入/discard全零、无UFS/persist挂载、马达disabled、Iris加载绑定。pm_test=none、mem_sleep=s2idle、watchdog inactive、keep=N、RTC alarm空，QoS默认2147483647、8个state1开启、flush_only/active均N。两轮手机测试文件仅在/tmp/native57与/tmp/native57r2，证据复制主机后两目录均已删除，清理清单/哈希在repeat/final-state.json；无测试进程遗留。

progress.html据实更新，check-page.js通过，仍99项；真实编码由0记为60，页面加权39.9%。未把短测扩展为日常待机、录像或长期功耗验收。机器可读汇总在out/port74/native57/acceptance-summary.json。#57睡眠实验已封口，禁止自动追加；后续若需真实睡眠须用户再次明确授权。

禁区均保持：无手机分区刷写/写入，无NFC NVM写，无马达，无Iris卸载/解绑，无PM_TRACE_RTC或deep，无发行版包替换或git push。未改内核或用户态配置，保留原有工作区改动。
