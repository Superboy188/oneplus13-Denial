# OnePlus 13 主线 7.4 交接 #36

更新于 2026-12-31 16:00 +0800。当前为 #36 r3。见 [进度看板](progress.html)、[上一轮](HANDOFF-35.md)。

## 用户授权和边界

先完整读根目录 AGENTS.md 和本文件。用户最后的要求优先。直接继续看板未完成项目，约 85 至 90 轮主动收尾写 HANDOFF-37.md。只在涉及日常或待机功耗、引入用户态黑盒或兼容层、硬件安全风险时请示。已批准 DPU 非整数缩放的带宽代价、USB 自动挂起、GPU 过热时 250 毫秒被动轮询。普通主线机制直接处理。偏好跨发行版内核原生实现，零新增常驻依赖。

可以自主正常重启到 bootloader 和 fastboot boot 临时引导。严禁写入任何手机分区、刷写、擦除、切槽、NFC NVM 或固件写入、启用马达、在线卸载或解绑 qcom-iris、擅自换发行版包、提交或推送。只用 s2idle，禁止 deep，桌面睡眠入口继续关闭。操作前重新检查同一台机器、boot_id、RAM 会话、只读及零写。保留前序大量未提交修改和所有旧镜像。

## 交付与入口

- 仓库 /home/superboy188/oneplus13-ubuntu-main，HEAD 94ac16e，WSL2。设备 PJZ110，SM8750，Arch Linux ARM，Denial Mobile，7.4.0-oneplus13-port74。
- 当前镜像 out/port74/native36/r3/boot/boot-denial-74-3e59736f.img，SHA256 为 3e59736fcde19dc9e06848590d427110350709f4ae0e63572a35d2db5259a29b。当前 boot_id 为 8918bfe2-4f0c-4a1a-ac40-73ebb3311e62。手机正在运行此版，USB SSH 已恢复，电脑端传输服务已发停止标记。
- 根镜像 out/port74/native36/r3/rootfs/rootfs.squashfs，SHA256 为 9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5。沿用 #35，USB 根镜像传输耗时 7.58 秒，实机只读 loop0 一致。
- 首版 out/port74/native36/boot/boot-denial-74-5516c4cf.img，至补丁 48。中间版 out/port74/native36/r2/boot/boot-denial-74-13f83001.img，至 51，有已知 USB 恢复告警。r3 至 52。回退另有 out/port74/native35/boot/boot-denial-74-f901e1ab.img。各自的 artifacts、validation、live 分开保存。
- 用 python3 -B out/port74/native36/r3/live/read.py 新标签 root 从标准输入送只读 shell。用 python3 -B out/port74/native36/r3/validation/phone.py 新标签 out/port74/native36/r3/live/guard.py 复核。会话绑定 boot_id，重启需另建目录并适配路径、镜像摘要、序列号校验以及上一版会话。勿照跑旧启动脚本。不要输出凭证或手机地址。
- 编译目录 out/oneplus13-7.4/build.nUdqZHjj。改 devices/oneplus13/kernel-patches-7.4/series 中的补丁、设备树或项目工具。勿直接拿生成树改动交付。旧 validation 生成器依赖当时源码，不能在新树上原样重跑。

## 结果和证据

1. 43 修 DPU 非整数缩放带宽和时钟取整、溢出与消隐保护。双 pipe 3:2 带宽从 2.4192 增至 3.6288 GB/s，SPR 后 533647059 Hz，超过 575 MHz 拒绝。10360 个缩放和预取组合。44 按 frame_pending 归零等待并保留 60 ms 超时，离线提前放行从 8/8 到 0/8。实机快切闪帧尚无目视结论。
2. 45 与 45-1 恢复 PARF_INT_ALL_MASK 并处理 DWC iATU 失败。46 保留 GDSC collapse 写失败，开启失败回退资源。47 传播 Gunyah 看门狗 PM 错误。分别通过 44、36、10 个离线用例。
3. 八个 GPU 温区设 95°C passive、105°C hot、115°C critical，前两档迟滞 5°C。DT 使用 THERMAL_NO_LIMIT，不固定档位。48 扩展通用 step_wise 处理显式映射的 hot trip，直接投票动态上限。五种频表最大档依次 14、13、13、12、10。实机逐区模拟 95/97/105/102°C 时上限依次为 1050/967/160/160 MHz，清除后均恢复 1100 MHz。临界关机只核配置，未实烧，不能据此保证物理温度无超调。常温不新增定时唤醒。
4. 49 修 QCA IBS 发送零字节、等待 WAKE_ACK 和 RX 异常。50 传播 ath12k WoWLAN 的 MHI 错误，区分忙与传输故障。51 避免恢复上电失败后再空等 20 秒。20 和 19 项主机故障注入通过。未在手机上人为制造固件崩溃或 WoWLAN 失败。r2 首次温控与 r3 初次基线采样时 SSH 各短断一次，均以原 boot_id 重连并重测通过。r3 首次安全检查为 22.35 秒，不能视为连接从此稳定。
5. r2 先让 USB 自动挂起，再测 devices，系统 success=2、fail=0，但 failed_resume=1。gcc_usb30_prim_master_clk 启动失败，dwc3_qcom_pm_resume 返回 -16。见 r2/live/usb-pm-stack.log。52 在无 pinctrl 的已挂起 gadget 上保留运行时挂起，由下次 runtime resume 上电。23 项 USB 用例通过。第三版复测通过，USB 恢复返回 0，未再报时钟卡死或 L2 告警。本版 USB auto / 5000 ms，自检窗口挂起计时增量 6017 ms，重连 SuperSpeed 和 SSH。尚未物理拔线。ram-power-snapshot.py 增加各阶段错误增量、IBS 计数、PCI 缓存电源状态和 UFS 域统计，仅按需运行。
6. 三次正常重启到同一台 fastboot 的主机单调计时依次 6.33、6.78、6.61 秒。未复现 90 秒卡顿，不能排除偶发情况。r3 到 USB SSH 安全检查 22.35 秒。145/145 UFS 节点只读且零写零丢弃、六盘全零、物理分区未挂载、马达禁用。实机 1188 个模块哈希全匹配，69/69 依赖已同步，延迟探测空，EAS 开，两簇 schedutil。九类传感器按加速度、陀螺仪、磁力计、指南针、距离、重力、旋转矢量、前后光感顺序出数 53/47/10/13/2/7/7/1/5，SSC 与 IIO 代理零重启。
7. 最新全量构建、verify-linux-7.4.sh 以及 1209 项 unittest 已跑完，1176 通过、33 跳过、零失败。看板 99 项渲染与交互检查通过。反解 A、B 和原厂 DTBO 18/18，受保护节点和保留内存未变。r2 主机 fdtoverlay 一次 FDT_ERR_BADSTRUCTURE，保留 r2/validation/overlay-first-failure.log。同一份包用主机和内核工具各复验均通过。r3 用已编译内核的 obj/scripts/dtc/fdtoverlay 通过，DTB 与前两版字节相同。尚未查明偶发原因。日志见 out/port74/native36/r3/validation/ 和 out/port74/native36/r3/live/。

## 下一轮重点

- 当前 s2idle 下只做了 freezer、devices。r3 总成功 2，fail 0，failed_resume 0。pm_test 已还原 none。检查 pm-details.log、pm-diff.log 与 guard-final.log。未测 platform/noirq、真实 s2idle、RTC 唤醒或整夜功耗。#34 的 deep platform 自检曾重启，禁止重复 deep。Arch 镜像没有旧 ram-guard 和 deadline 服务。Gunyah 32 秒看门狗当前 inactive，挂起时驱动会停表，不能假定 noirq 卡死后必能复位。先解决诊断与恢复条件。不要绕过原保护强行测试。
- 首版 validation/radio-compare.log 和 live/radio-run.log 有熄屏、USB 软断开仍接线供电的五组对照，每组约 14 秒。双开、仅 Wi-Fi、全关、仅蓝牙、恢复双开，DDR 驻留增量均在 1708 MHz，AOSD/CXSD/DDR 深睡计数均未增加。r3 另一次 devices 自检窗口 DDR 1708 MHz 驻留 5.233 秒，2092 MHz 驻留 0.784 秒，不能与五组空闲对照混用。IBS 收发睡眠且投票 N，898000.serial 仍 active、usage=1，关闭蓝牙后串口挂起，两票消失。串口启动时持有 PM 引用，hci_qca 的串口时钟钩子为空。先核对 RX 唤醒与串口 PM 所有权，勿强关串口。
- Wi-Fi 关闭仍 D0，PCIe 端点与根端 usage=2，带宽请求仍 1969000 和 1。开机 Gen3 x2，后来读为 x1，L1 子状态已开。查链路变化后的带宽重算，勿擅降票或强开 PCI runtime PM。UFS 控制器全程挂起，两个 GDSC 软件状态为 on，PHY 与 ICE 显示 unsupported。继续追依赖，勿当作已证实的硬件漏电。
- 其余按看板推进，优先快滑显示和局刷、双光感同步与校准、音频冷启动、Iris 连续播放和 seek、充电与外屏。开机电池温度早期 -61 后恢复，GLINK 链接告警仍需跟踪。遵守 NFC、马达、Iris 和发行版包边界。

## 回归命令

    bash tools/oneplus13/build-linux-7.4.sh --full
    bash tools/oneplus13/verify-linux-7.4.sh out/oneplus13-7.4/build.nUdqZHjj
    TMPDIR="$PWD/test-work" python3 -B -m unittest discover -s tests -v
    node out/port74/native22/check-page.js
