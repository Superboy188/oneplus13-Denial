# PJZ110 · native30 真机验收 · 2026-12-30

**一次临时引导成功，保留同一 #30 RAM 会话在线。** 正常快速引导未复现强制同步。CPU 三档配置、双功放静音通路、120 Hz 多平面、早期 SSC 采样通过。健康度、标准光感、代理距离识别、自动旋转和 FFmpeg 裸流默认输出仍有缺口。

[进度页](progress.html) · [传感器包与历史对照](BATCH-5.md) · [Iris 历史回归](IRIS-FFMPEG-74.md)

## 启动与只读边界

主机证据目录为 `out/port74/native30/live/`。原始记录含本机标识，仅在本地留存。所有秒数按手机启动时间，跨主机估算另标。手机 RTC 仍为 1970-12-14，系统回退到构建时间，不能用设备日历计算耗时。

| 对象 | 核验 |
| --- | --- |
| rootfs | `out/oneplus13-denial/native-72feb6e5/rootfs.squashfs`，1402654720 字节，SHA256 `72feb6e5d99f30c93a035f86282295a0f878909b486c775c9233deba6db8cfda` |
| boot | `out/port74/native30/boot/boot-denial-74-25b212f7.img`，SHA256 `25b212f730446a62b35e720b86e42b62e3cc703c8bd74391b27d4bdb8ae4cbba` |
| SSC | `out/port74/native30/oneplus13-ssc-readonly-aarch64.tar.gz`，SHA256 `a401f95e4b773341c64ecf52018e874eb5ca9812677213d4a7db41d9f0cf8242` |

- fastboot 期间 USB 网卡尚未出现，原 Windows 8017 进程虽监听但请求超时。核对进程和路径后替换为一次性内存服务。该进程只接受本机回环和指定 USB 地址对，只提供指定镜像及其分片。引导前经同一监听器两次完整 GET 校验通过，目录和越界分片均 404。网卡恢复后手机一次 GET 成功。已关闭临时服务，后续引导需重新准备 8017。
- 唯一设备、产品 sun 和镜像校验通过后，仅执行一次按序列号指定的 `fastboot boot`，工具耗时 0.503 秒。没有刷写、切槽、擦除、给马达通电、解绑或卸载 Iris。没有替换用户态、安装单包或修改服务配置。
- **GET 至 loop0 约 3.8 秒**，含收包和挂载前检查。用服务器请求时刻、同一启动的 SSH 往返时间和 uptime 估算为 3.71–3.89 秒。服务端 sendall 返回只用了 0.173 秒，包含主机缓冲影响，不能当作 USB 实传耗时。loop0 于 9.358 秒就绪。systemd 计时 9.754 + 3.948 = **13.702 秒**，从主机调用 fastboot 到图形目标约 20.5 秒。
- 全新 SSH known_hosts。首次 13.08 秒即查到 RAM 标记、overlay、/run tmpfs、145/145 只读、六盘零写入和零丢弃、马达 disabled。额外查询原 upperdir 时停止。核对 `devices/oneplus13/standard/init` 发现 switch_root 后新 /run 覆盖初始视图，改查挂载表、RAM 标记和只读 loop0，37.23 秒同一 boot ID 复核通过。1188 个模块文件 SHA256 全部匹配。未重复引导。
- SSC 清理后 75.12 秒及末次复查均通过。六盘写入和丢弃的次数、扇区数均为零，未遗留分区挂载。ADSP running，FastRPC 为 root:root 0600，无额外 ACL。临时目录和测试进程已清除。保留原代理及桌面。

证据见 `pre-http.log`、`http-final.log`、`server.log`、`timeline.log`、`fastboot.log`、`clock.log`、`first.log`、`first2.log`、`verify-modules.log`、`post-sensor-guard.log`、`final.log` 和 `analysis.log`。早期 `check.log` 的附加查询沿用了 ERR 提示，判断安全状态以每段 RAM-RO-PASS、马达状态、SESSION 及独立复查为准。

## 实机结果

| 项目 | 结论与边界 | 主要日志 |
| --- | --- | --- |
| 启动 | 完整 dmesg 从 0 秒开始，跨过 48 秒后未见强制 sync_state()。#28 慢传曾有 12 次。本次 deferred、失败单元、内核 taint 均为 0，未见 MXM1120、qcom-apm 0x13、ALSA 截名、PCIe 32 位窗口告警。单次快启不证明慢路径已修复。 | dmesg-final、collect、late |
| 仍有告警 | PMIC GLINK 建链失败 4 次，涉及 3-000e、88e8000.phy 和 a600000.usb。PCIe/GPU 使用 dummy regulator。电池热区早期 -61，后读 26.3°C。ASoC 11.756 秒短暂延迟。UFS MCQ 缺资源 -19。set-wireless-regdom 退出 1，UPower 未识别 Wireless。 | dmesg-final、collect、more |
| CPU | 20/20 热区的 trip 2、0、1 分别为 95000 passive、105000 passive、115000 critical。被动档回差均 5000，分别有 14 区绑定 cpufreq-cpu0、6 区绑定 cpufreq-cpu6，两个被动档均有绑定，当前状态 0、上限 15。未触发高温和关机。CPU0–4 各 2400 MHz，CPU5 为 2227.2 MHz，CPU6–7 各 4089.6 MHz。八核 cpu-sleep 使用次数均大于零。 | more、analysis |
| 双芯 | sysfs 读数为设计 6000000、满充 4382000、剩余 4082000 µAh，94%、553 次、SOH 97%，当时电压 4319000、上限 8900000 µV。UPower 更新后 charging、94%、553 次、4.355 V、19.0836 / 26.13 Wh。**健康度仍为 73.0333%**，符合 4382 / 6000，和固件 SOH 不同。双芯设计值已生效，FCC 和电压口径仍须核实，不据此判定真实损耗。 | collect 的 power 段、more、check |
| 音频 | 旧 rootfs 未改。Amp0/1 Output Switch 均 on，Amp0 Profile 为 Music。Amp1 未暴露 Profile 控件，按 aw88461.c 的通道限制及初始化只用 Music。wpctl 默认扬声器 0.40，内麦存在。48 kHz 双声道全零 PCM 正常推进，两路 DAPM Amplifier 均 Off → On → Off。6ad0000 和 7630000 在播放中和结束后均 suspended。未做实听。 | desktop、collect、audio-iris、dapm |
| USB / OTG | native=Y，旧服务 inactive、ConditionResult=no，无 auto-otg.py。178.33–214.34 秒设备模式空闲，oneplus13-otg-lease 活动、事件、唤醒均为 0，UCSI 和 USB 计数无增长。源码按通知投递工作，内核未开 ftrace，不能证明每次调度均无周期唤醒。SuperSpeed，wcd939x-usbss、DP0、eUSB2 PHY 及中继已绑。DP-1 disconnected，未切主机或供电。 | idle、tracecheck、collect、late |
| 无线及外设 | wlp1s0 一次扫描 24 条，2.4 / 5 GHz 为 16 / 8。hci0 Powered，nfc0、lirc0、两路 white:flash 均存在，亮度均 0。S3910 报 KEY_WAKEUP 143，wakeup disabled。AK09970 绑定 1-0010 的 dodge-slider，ABS_MISC 当前 2，范围 0–2，未手拨。UFS 控制器和六盘均 suspended。 | more、collect、late、tracecheck |
| 显示 | 57.03 秒 DPMS On，背光 1433，1440×3168 @ 120 Hz。平面 46 XR30、64 AR24，分别用 SSPP 8、9，各拆两段 720×3168 并行，双 mixer。核心时钟 355764706 Hz，MNOC HF 平均及峰值请求 7115295 kB/s，编码器 underrun 0。120 Hz 为模式值，未证明持续 120 fps 或局部重绘。 | display、desktop、late、final |
| Iris | video0/1 分别为解码和编码器，均绑 qcom-iris。原包 FFmpeg n9.1 用 video0 解 640×360 H.264。MP4 默认、裸流 -fps_mode passthrough 均与软解 16 帧 NV12 完全相同，5529600 字节，SHA256 为 `360d159db3fd7b72e9e99c3b1c780b5a84dc1064ace7d2ec141a0e04ca956e73`。同源裸流默认模式两次只输出 3 帧，日志 drop=14，退出码仍为 0。需追时间戳，测试后两节点 suspended。 | audio-iris、iris2、extra、final |

## 只读 SSC 与原版代理

包在 /tmp 私有目录解压，仅在独立挂载空间将包内固定 /usr 路径映射到内存。使用原包 prepare --serve，先校验块设备只读，再以 **ro,noload,nodev,nosuid,noexec** 挂载同一设备。dmesg 显示 sda2 在 37.597886 秒以 ro without journal 挂载，37.684921 秒卸载，持续约 87 毫秒。RPC 随后仅见只读 noswap tmpfs，CapEff、CapBnd 均为零，NoNewPrivs=1。固件请求写 registry/DIR 和 cam_registry_dump.txt 被拒。38.606 秒有一次 invalid ipcrouter packet，未见 ADSP 重启。未放宽 FastRPC 权限。

| 接口 | 结果 |
| --- | --- |
| 发行版 ssccli | 加速度 51、陀螺仪 44、磁力计 10、指南针 12 条。加速度首样本约 (0.134, 9.357, 2.964) m/s²。距离依次 NEAR、FAR。标准 light 无候选。 |
| 独立临时探针 | 使用私有 libssc，仅作用于探针。gravity、rotv 各 7 条，首帧模长分别约 9.80665 和 1.00000。rotation_vector 长名无候选。 |
| 前后光学 | TCS3720 配置对应的 wise_rgb 有 1 条，proximity 可读。此前逐机记录指向 TCS3449，rgb_rear、spectral_rear 各 4 条。ambient_light、cct_rear 缺失。型号来自配置及先前记录，未独立读芯片 ID，原始字段不能当作 lux。 |
| 原版 iio-sensor-proxy | 原进程无需重启即识别加速度和指南针，有航向更新。38.61 秒两次提示全零安装矩阵并回退单位矩阵。代理未识别环境光、距离，方向始终 undefined。普通 SSH 会话请求被拒，root 亮屏订阅 12 秒仍无方向事件，未物理转屏。自动旋转未通过。 |

证据见 `sensors.log`、`check.log`、`orientation.log`、`axis.log`、`analysis.log`。原包源码见 `packaging/sensors/native/prepare.c`，既有用料记录见 `out/port74/native30/stage.log`。本次仅证明这次较早手动接入可出样，不能单独归因于时序，未增加常驻依赖。

## 下一步按中低难度排序

1. **低**　固定 MP4、裸流默认和时间戳直通三组回归，按帧数和摘要判定，防止退出码掩盖丢帧。复核 8017 预检的同一监听器整包回读。
2. **中低**　跟踪电池同帧 RM、FCC 与电压单位，解释 4382 mAh 与 SOH 的关系。先核对固件定义，避免写死倍率或改 UPower。
3. **中**　分别查 SSC 安装矩阵、代理方向订阅、proximity 发现顺序和光学事件格式。先证明标准接口可用，再评估是否需发行版适配。
4. **中**　排查 GLINK 三路依赖建链和 QRTR 单包异常。外接 DP、限流 OTG、物理拨挡及转屏、声道实听、温升保护均需相应条件，尚无证据归为驱动缺陷。

页面验证命令为 `node out/port74/native22/check-page.js`。本地 `SHA256SUMS` 覆盖本次证据，`analyze.py` 可离线复核安全快照、温控和样本。
