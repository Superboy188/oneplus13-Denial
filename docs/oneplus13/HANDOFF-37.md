# OnePlus 13 主线 7.4 交接 #37

更新于 2026-12-31。#37 已完成构建、打包和临时引导，挂起验收失败。手机当前在安卓，ADB 为 root。见 [进度看板](progress.html) 和 [上一轮](HANDOFF-36.md)。

## 授权与边界

先完整读根 AGENTS.md 和本文件，最新用户授权优先。只对影响日常或待机功耗、引入用户态黑盒或兼容层、硬件安全风险的决策请示。Linux 主线常规做法直接做。用户已接受短测中让已启动的 32 秒看门狗继续计时，并按 RTC、分阶段回调、真实 s2idle 的顺序验证。不要把这项授权误解为看门狗一定能复位，也不要重复询问已有授权。

可以正常重启 bootloader、fastboot boot 临时引导。严禁刷写、擦除、切槽、写手机分区、NFC NVM、启用马达、在线卸载或解绑 qcom-iris、替换发行版包、提交或 push。只测 s2idle，严禁 deep。桌面挂起保持禁用。操作前核对设备、boot_id、RAM 会话、只读及零写。接近 85 轮主动收尾。

仓库 /home/superboy188/oneplus13-ubuntu-main，HEAD 94ac16e，前序大量未提交修改全部保留。

## 交付与当前状态

- 镜像 out/port74/native37/boot/boot-denial-74-e476931d.img，30076928 字节。SHA256 为 e476931ddd366251d7c80564da192e70feed99e3d8309d4d025a8f249d5e51ce。
- 根镜像 out/port74/native37/rootfs/rootfs.squashfs 沿用 #35/#36。SHA256 为 9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5。无新增常驻服务和发行版依赖。
- native37 下保留 artifacts、IMAGE-SHA256SUMS、modules.sha256、check-image.py、validation、baseline、live、android-recovery。保留 #36 r3 和更早镜像。
- 生成树 out/oneplus13-7.4/build.nUdqZHjj/linux-7.4，同级 obj 与 artifacts。交付补丁在 devices/oneplus13/kernel-patches-7.4/series，至 58。
- #37 旧 boot_id 为 09b5edec-5dda-481a-acc0-03e17f6c423d，已结束。安卓读取的 boot_id 为 9109ea14-9c4d-4170-842c-5845cbf9af4e。禁止复用当前 live/read.py 发操作。
- Windows 根镜像服务已写入 live/server-stop。下轮须另建会话目录，更新镜像、旧会话校验并重新验 HTTP。reboot37.py 绑定 #36 r3，不可照跑。

## 已完成的验证

1. 两次 --full、显式 --components、verify-linux-7.4.sh 均成功。最终 artifacts 摘要与已打包 #37 相同。全量 unittest 1213 项，1180 通过、33 跳过、零失败。看板 99 条任务的渲染与交互脚本通过。
2. 反解 A、B 和原厂 DTBO 18/18，受保护节点和保留内存未变，马达禁用。1188 模块打包和实机哈希全部匹配，相对 #36 r3 只改 ath12k.ko、icc-bwmon.ko。
3. 正常重启到同一台 fastboot 用时 6.247 秒。临时引导到 USB SSH guard 为 22.262 秒。根镜像传输约 7.37 秒，实机 loop0 哈希一致。基线与 platform 前 guard 均确认 145 UFS 节点只读、零写零丢弃、未挂载物理分区、RAM overlay、马达禁用。
4. RTC 清醒态 3 秒 alarm 中断增加 1，结束已清除。普通 devices 自检成功，阶段错误增量全零，参数恢复，看门狗解除。其窗口 DDR 为 1708 MHz 6.426 秒、2736 MHz 0.064 秒，AOSD/CXSD/DDR 深睡计数均无增加。自检不能当作真实睡眠。
5. 基线 SSC 和 IIO 代理零重启，延迟探测为空。异常重启后未再跑九类传感器采样或末次 Linux guard，不能沿用 #36 样本数冒充本轮复验。

## DDR 与无线功耗

baseline/idle37c.log 是仍运行 #36 时的约 20 秒熄屏、USB 软断开采样。USB 已 runtime suspend，线仍供电。DDR 增量全部在 1708 MHz。EBI 聚合平均 0、峰值 2188000 kB/s，非零消费者只有 PCIe 1969000、tag 7，以及两路 CPU BWMON 800000 / 2188000、tag 3。DPU、GPU、UFS 此状态已零票。蓝牙两票属于 QUP 和配置通道，未到 EBI。新工具补齐了原先只看 sleep tag 会漏掉的 BWMON，避免逐 hop 重复计数。

2188000 对应 DTS 547 MHz 档，不能解释 DDR 实际 1708 MHz，固件侧约束仍未定位。PCIe 开机 Gen3 x2，配置寄存器实读 Gen3 x1，仍保留 x2 OPP 请求。尚未修复链路变化后的带宽更新，没有擅自减半带宽。

蓝牙 IBS 空闲已 asleep、投票 N，但 UART startup 仍持 runtime 引用，hci_qca 串口时钟钩子为空。RX 唤醒与首字节保护尚未补齐，不能强关 UART。ath12k/MHI runtime PM 也未补齐，系统挂起的 late/noirq 撤票尚未验收。未改 ICC tag、强开 PCI runtime PM 或宣称修复三项阻塞。

另有静态发现。drivers/interconnect/qcom/icc-rpmh.c 的 qcom_icc_set() 调用 qcom_icc_bcm_voter_commit() 后无条件返回 0，OPP 上层检查仍收不到这一层的提交错误。尚未改动，也未证实为 1708 MHz 根因。下轮应一起复核原生错误传播、初始化票、sync_state 和 BCM 实际状态。

## 挂起失败与日志画面

第一轮 devices 使用 --diagnostic-console，console_suspend=N 强制切 VT。uptime 75.819 秒，systemd-logind 经 fbcon 热插拔探测调用 msm_dp_bridge_detect()，进入 QMP combo DP PHY init，gcc_usb3_prim_phy_aux_clk 启动返回 -16。发生在冻结用户进程和设备回调之前，完整栈见 live/warn-full.log。随后设备回调仍返回，81.642 秒退出挂起。看门狗日志显示保留 32 秒、恢复时剩 27 秒。这次未死锁，用户看到的日志界面与控制台切换一致。

之后出现 phy_power_on was called before phy_init。DP 的 msm_dp_display_host_phy_init() 忽略底层 init 错误却把 phy_initialized 置 true，需检查错误传播与共享 PHY 电源域依赖。它与 #36 r2 的 USB master clock 恢复错误不同，不能宣称外屏或共享 PHY 已修复。

第一次诊断在返回后读取空 pm_wakeup_irq 得 ENODATA，已修为只在真实睡眠读取并允许 ENODATA。finally 成功清理，看门狗 inactive、一次性参数 N、pm_test none、PM debug 还原、console_suspend Y。第二次尝试在关屏读回 On 时失败，未进入挂起。显示等待已由固定 2 秒改为最多 8 秒轮询，不反复切换。

随后 console_suspend=Y 的普通 devices 自检成功，没有新增时钟卡死告警。结果和窗口对照在 live/devices3-actual.log，系统 success 总数 2，阶段错误全零。此前调试造成的 PHY 未初始化错误仍有出现，不能宣布整条显示链干净。

主机本地 2026-12-31 16:40:14 发起 platform，自检采用一次性 32 秒看门狗、同步回调和内核日志，没有强制保留控制台。单位为 op13-pm37-platform-1，pm_test 等待 5 秒，未安排 RTC。之后 USB SSH 未恢复，用户确认手机进入安卓。没有取得该次 before/after、noirq 软件票或最后回调日志，不能确认停在 late、noirq、恢复或之前的步骤，不能归因某个设备。

通过同一台手机 root ADB 只读提取安卓 dmesg、pstore 列表、引导日志和复位属性，保存在 android-recovery。pstore 为空，引导程序报 PS_HOLD hard reset，安卓属性报 reboot,userrequested，last_boot_reason 还含 system_server 旧信息。它们不足以证明本轮由看门狗、panic 或具体回调触发。不能把这次复位算作看门狗最终验收。

**真实 s2idle、硬件电源键唤醒、拔线待机功耗均未测。没有再测 deep。** 手机留在安卓，避免没有新增证据时重复同一个 platform 失败。

## 补丁与工具

- 53 gunyah-wdt-bounded-s2idle 加 root-only、默认 N 的一次性保留参数，只用于已启动看门狗的 s2idle，普通挂起不变。离线用例扩展通过，不能等同平台卡死时必能复位。
- 54 pm8941-pwrkey-wake-errors 传播 wake IRQ 设置和清理错误，挂起失败回滚短按状态。
- 55 sm8750-icc-sleep-debug 按 PM debug 开关输出 noirq 各 provider 的 BCM 软件缓存，不读硬件。它们不是原子全局快照或固件确认。
- 56 bwmon-opp-errors 不把失败 OPP 请求缓存为成功，允许重试，不加轮询、不改阈值。仍受上述底层 ICC 错误传播限制。
- 57 pcie-qcom-opp-suspend 检查 OPP 撤票返回，失败尝试恢复控制器，增加 PM 日志。PCIe 53 项离线用例通过，未实机制造故障。为适配旧测试提取器，把 resume 定义移到 suspend 前，diff 较大。
- 58 ath12k-mhi-sleep-debug 区分 MHI power down/up 是否执行，无默认常驻日志。
- validation/patches.py 依赖 original 中保存的原始源码，结果另存 edited。不要用新树覆盖原始备份。
- tools/oneplus13/ram-power-snapshot.py 增加 EBI 请求解析和比较，相应单测增加。
- tools/oneplus13/ram-s2idle-check.py 是 RAM 按需工具，零安装依赖。只接受 rtc/freezer/devices/platform/none，实际写 freeze，RTC 5–12 秒、看门狗 32 秒。三项单测覆盖拒绝非法模式和超时、失败清理。--diagnostic-console 会强制切 VT，当前共享 PHY 有已知问题，不要直接复用该选项升级测试。
- validation/stage.sh 已改成不同尝试分开命名，在失败清理时尽量保存 snapshot、diff、dmesg，再连 USB、恢复屏幕。跨复位 RAM 文件仍会丢失。第一次日志曾被后续尝试覆盖，主机保留文件已有关键结果。
- 根目录误生成的空 panel37.py 已删除，有效脚本在 validation。注入 KEY_POWER 只供合成器开关屏，不能冒充真实硬件唤醒。Denial 不用 kscreen-doctor。

## PID 评估

CONFIG_THERMAL_GOV_POWER_ALLOCATOR 已开。CPU SCMI 能耗表 flags 0x3 和 0x1，有真实微瓦信息，GPU 无能耗表。CPU/GPU 无 dynamic-power-coefficient，各温区 sustainable_power 为 0。CPU 105°C 映射还固定最大降频，GPU 第二档为 hot。直接切换调速器无法保留现有保护语义，也缺持续功耗标定。

本轮保留已验的 95/105/115°C 温度墙，没有切 PID、虚构系数或合并新温控策略。具备 CPU 能耗表不等于整机 PID 已可用，也不能承诺等同安卓效果。

## 下轮重点

先解决 platform 失联的可观测性与危险回调，取得新的定位手段后再测。优先复核共享 PHY init 错误、qcom ICC 错误传播、ath12k/MHI suspend_late 与 PCIe noirq 顺序。不要仅凭设备名或缓存票归因。

重新临时引导须从安卓同一设备只读预检开始，记录正常重启耗时，新建会话，重验镜像、模块、只读、零写和 RAM overlay。当前 ADB 已为 root，无需改包或安装服务。安卓正常启动自身的存储行为与 RAMOS 零写计数必须分开，不能承诺安卓零写。

DDR 继续查 ICC 初始化票、sync_state、MC0/ACV、BWMON OPP 与固件约束。PCIe 沿原生链路状态变化更新 OPP，蓝牙补齐串口时钟及 RX 唤醒。只有分阶段返回和清理可信后，才推进 RTC 短时真实 s2idle，再请用户配合真正的电源键和拔线功耗采样。

## 回归命令

    bash tools/oneplus13/build-linux-7.4.sh --components
    bash tools/oneplus13/build-linux-7.4.sh --full
    bash tools/oneplus13/verify-linux-7.4.sh out/oneplus13-7.4/build.nUdqZHjj
    TMPDIR="$PWD/test-work" python3 -B -m unittest discover -s tests -v
    node out/port74/native22/check-page.js

本轮日志在 native37/validation，包括 components.log、full-final.log、verify-final.log、unittest-final.log、boot-check.log、root-check.log、page-final.log。没有提交或推送。
