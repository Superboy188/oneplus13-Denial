# OnePlus 13 · 7.4 Batch 1 离线交接

本批基于 #27。仅做主机组件构建和离线测试，未生成新启动镜像，未操作手机。进度页保留原实机评分。

## 选板与启动

按项目 23821、PCB 0x28 匹配 PJZ110。17.0.2.300 的 dtbo.img、A 槽和 B 槽分别匹配 5、4、5。vendor_boot 的 0x0100026a / 0x20000 对应第 2 项 Sun Alt. Thermal Profile v2。原厂第 0 项不能用于本板标定。

- #26 的 extra.log 第 41 至 53 行记录了 109ab000.tn 的 AMBA_ID=00000000、三个时钟控制器的 GMU 消费者以及互连的 QCE 消费者。#27 的 live27.log 仍有 TNOC 延迟探测。7.4 的 drivers/amba/bus.c 在无法取得有效 ID 时返回 -EPROBE_DEFER。原厂使用合成 PrimeCell ID 0xf0c00。只在组合板禁用该节点，未伪造 ID。离线证据不足以把原因归于 TZ。
- drivers/crypto/Kconfig 的 CRYPTO_DEV_QCE 受 BROKEN 限制，说明指出安全世界共享硬件的竞争风险。组合 DTS 关闭 1dfa000.crypto。
- 补丁 26 将 PCIe0 的 12 GiB 窗口标为 64 位可预取。仅对 830.1 在 GMU 资源初始化后使用 device_bind_driver，退出时释放。04-platform.patch 的 GFX、MXC 投票和板级 L11B 常开约束保留。后续需复核 GCC、GPUCC、GXCLKCTL、qnoc 的同步日志及 GPU 恢复。#27 RAM 参数使用 deferred_probe_timeout=45，检查时以开机单调时间为准。

## 音频

补丁 25 用 DAPM 的 no_wname_in_kcontrol_name 消除单控件 PGA 重复前缀，保留原 m4、拓扑二进制和 MultiMedia1 Playback Volume 名称。7.4 的 sound/soc/qcom/qdsp6/q6dsp-errno.h 在 0x12 与 0x14 之间没有定义，ADSP_ENOTREADY 为 0x0a，ADSP_ENOTEXIST 为 0x15。AudioReach 的 ar_osal/api/ar_osal_error.h 第 37、55 行分别定义 AR_ENOTREADY 为 10 和 AR_ENOTEXIST 为 19。仅在 SPF 就绪查询且响应类型和原请求均匹配时将 19 降为调试日志，保留错误返回和重试。

AW88461 从原 ACF 读取 Music 0 和 Receiver 10。只有 I²C 0x34 的 Amp0 暴露 Profile，单独的 DAPM 开关默认关闭。Earpiece 先关 Amp1、静音并关闭 Amp0，再选 Receiver 和开启 Amp0。切换时禁用带电重编程，写入失败进入复位保护。1023 表示保留档位原有衰减，离线测试读到 Receiver 的衰减码为 80。没有实测声压或验证原厂动态保护。下次打包需同步板级 HiFi.conf，原 #27 根包缺少新开关序列。声学验证先用低电平信号和外部测量，确认下方功放关闭后再评估近耳使用。

## USB、PD 与供电

- 6.18 参考仓库 README 的 test-95 记录了固件 Apple 类型编号偏移。补丁 28 仅在 Dodge 将 9 映射到 APPLE_BRICK_ID 11。sm8350_usb_psy_desc 已包含该位并排除两个 AVS 位。补丁 09 新增 0x79 和 0x91 引发标准 USB 电源变化通知，不发起 PPS 协商。
- I²C3 地址 0x0e 使用 L15B，原厂基础树与量产覆盖均无 USBSS 复位 GPIO。SBU 经 USBSS 到 WCD9395，DP0 连接组合 PHY。需验证 WCD 模块与 USBSS 的探测顺序、正反插、AUX、模拟附件检测与实际输出。
- 7.4 的 phy-qcom-eusb2-repeater.c 以 u8 读取幅度、断开阈值和预加重。静噪属性读取有符号基点，-2000 才会写入寄存器 0x54 的索引 4。原厂 0x55 的角色相关斜率值 2/3 暂无对应属性，保留上游行为。若信号质量测试表明需要，再单独评估通用的角色切换调参。
- 补丁 27 在 UCSI 角色及伙伴更新后经同一 PMIC GLINK 实例发布快照。补丁 28 与 otg-native.h 由内建 qcom_battmgr 独占租约。7.4 RAM 使用 oneplus13_otg_native 参数，旧内核与旧服务仍使用 oneplus13_otg_auto。两条路径分开，旧测试保留。
- 通知启用后核验 17/18 零基线并逐项写入读回。仅在固件 0x50、主机及供电角色、DWC3 主机模式和同一控制器的已配置根集线器均成立时开始供电。启动前复核代次和未决断开，再确认 24/64 零基线，先设 64 为 1250 mA，确认后设 24 为 1。可撤销写入每次重试均复核，发送不持自旋锁。已上电时单纯根集线器重建不撤电。
- 撤销时按 24、64、18、17 逆序恢复所持项目，每次 SET 后 GET。重复撤销不触发循环重开。失去 PDR 或传输不确定时立即进入回滚路径，禁止再发不可信写入，未确认的恢复锁为 UNKNOWN，传输错误锁到重启。软件无法证明此时物理断电。空闲检测无轮询，供电期间持有唤醒源，每 7.5 秒复核并续期 15 秒软件看门狗。工作队列、总线和互斥锁延迟可能影响断电时序。应先在限流及外部监测条件下验证拔线、角色切换、PDR 异常和关机，再决定是否保留固定电流或改用已验证的固件限流保护。

## 验收记录

- bash tools/oneplus13/build-linux-7.4.sh --components 通过。组合 DTB 的 152 项反向校验通过。主机 C 测试覆盖 APM 状态与命名、真实 ACF、76 个档位写入故障、19 个功放 I/O 故障、OTG 的 20 个事务边界、回包匹配、重试撤销、掉线与关机。
- python3 -B -m unittest discover -s tests 通过。共 1134 项，跳过 33 项，零失败、零错误。
