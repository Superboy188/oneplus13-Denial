# OnePlus 13 主线 7.4 交接 #42

2026-12-31，Asia/Shanghai。**走分支 B：卸掉 Wi-Fi 后 devices 通过，唯一一次 platform 仍复位回安卓，已停测。发现实际 C 可复现的活 PCIe 链路保 OPP、genpd 仍请求关域缺口；未证明是本次复位根因。没有新 native42 内核。**

## 接手状态

- 同机 <设备序列号已脱敏> / PJZ110，最终 root ADB 只读确认安卓 boot_id=91ee90f9-fde4-45d7-a374-8600d2193e49。继续操作先重验连接。
- 本轮 RAM Linux boot_id=2c9d0a1b-eb97-48bd-b347-971078bbf0d0 已结束；out/port74/native42/live42/session-ended.json 已保存，禁止复用该会话。
- 全程单线程，无子代理、commit、push。无手机分区写入、NFC NVM、马达、iris 卸载/解绑、PM_TRACE_RTC、deep、SDI/dload/复位寄存器修改。
- 无 platform 重试、无真实 RTC s2idle；桌面挂起继续禁用。HTTP 8017 已停止，端口检查已保存。
- 全部前序未提交修改保留。本轮未改内核源码、补丁 series、用户态镜像或发行版依赖。

## 现场隔离结果

新建 out/port74/native42/live42，仅复制脚本，未复制旧 known_hosts/已消费标记。native42 的 boot/rootfs/modules.sha256/validation 是指向 native41 的链接，**不是新构建产物**。

复用 native41/boot/boot-denial-74-2578fc70.img，SHA256：

    2578fc70c0a9b09c61c53daba3fc89bfbe5d91980110b6902a0790f235647830

同机安卓身份 → HTTP 8017 HEAD、首尾 Range、完整 GET/hash → 正常 adb reboot bootloader → 仅 fastboot boot。安卓到 fastboot 13.293 秒，boot 到 SSH guard 23.290 秒。

基线及各返回检查通过：145/145 UFS 只读、写入/丢弃统计零，6 盘零写，RAM overlay，无 UFS/persist 挂载，马达 disabled，qcom-iris 保持绑定加载。guard 新加 iris 检查。1188 模块逐个 SHA256 匹配，loop0 根镜像匹配。九类传感器样本为 60/47/10/13/2/7/7/1/5；SSC、IIO、蓝牙、NM 基线零重启；清醒 RTC 3 秒闹钟通过并清空，不算真实睡眠。

Wi-Fi 实际模块是 ath12k_wifi7 / ath12k，PCI 驱动是 ath12k_wifi7_pci。先在 /run/systemd/system 中 runtime mask 并停止 NM/wpa_supplicant，确认 inactive、无进程；再普通 rmmod 两模块，无 force。两模块消失、endpoint 无 driver、iris 仍在，无新增 dmesg 错误。USB 独立配置不归 NM 管，控制通道保持。证据在 live42/isolate.py、wifi-unload 与 guard-after-wifi-unload。

无 Wi-Fi devices 仅一次，5.212597 秒通过；success +1、fail +0、阶段错误全 +0。返回后 watchdog inactive、keep_s2idle_once=N、pm_callbacks=N、pm_test none、console_suspend=Y、alarm 空，guard 通过。第一次只读 collect 过早遇 USB banner timeout，early-* 保留失败记录；只重取结果，没重做 devices。

主机 19:54:51.683 写 platform-attempt，随后启动唯一一次无 Wi-Fi platform。这不是精确 freeze 入口。此前 guard 和模块缺席检查通过；沿用屏幕 Off、USB soft disconnect、runtime suspended、32 秒看门狗流程。SSH 未恢复，用户报告回安卓，随后 ADB 确认新 boot_id。未取到 platform RAM 文件，不知道最后回调或看门狗是否触发；没有复位后 Linux 最终 guard。

**对照排除 ath12k 回调作为复现必要条件，不等于整个 Wi-Fi/PCIe 硬件已排除。** 主控、endpoint、PHY 和共享域仍在范围内。

## 新证据与后续方案

详见 [NOIRQ-AUDIT-42.md](NOIRQ-AUDIT-42.md)。

- DWC 在 live link、!d3cold、!suspend_poweroff 时直接成功返回；QCOM 保留 OPP 后返回。genpd 随后仍可请求关 RC GDSC；非零性能票不禁止 noirq 关域。实际 DT、域成员、非零 PCIe clocks 已保存。
- 抽取四个实际 C 函数，以硬件桩执行六组分支，UBSan 通过。证明可达性，不证明物理 collapse 或本次运行走到该分支。PCIe 两域是 VOTABLE，其他投票可能保电。
- 原生 DWC pp.suspend_poweroff=true 在模型中能先停链路再交 genpd，避免活链路关域请求。QCOM 没赋值，同树 i.MX 已用。建议核实 SM8750 失电属性和 endpoint/WoW 约束，再通过标准 SoC 配置接入。**完整停链路可能增加恢复耗时并改变 Wi-Fi 状态/唤醒，按用户要求先报告，由用户决定；本轮未改。**
- 另可诊断性保住 PCIe RC/PHY 两域，会增加功耗，未做；不建议全 GCC 常开。单开 wakeup 或 runtime-only 保域接口不够。
- 六个 GCC 域和 GENI 四路已定向审计；GENI 无直接 GDSC，样本中 I2C SE clocks 无计数。共享资源函数仍吞 OPP 错误、部分失败不回滚，未证实触发，未据此继续堆补丁。

## 跨复位留存与证据

platform 前快照 mem_type=0/vmap，3504/3504 PMCB 格式完整、控制字符零，明确非原子。复位后 pstore 仍坏：196340 字节，4377 NUL、14542 控制字节、725 高位字节；523 个 PMCB 前缀仅 7 条粗略语法匹配。不能认最后回调，未纠错/重建。

bootloader 仍有 PSHOLD、Hard Reset、ddr_init=1 cold boot，本次 PonReason=0x11 / IsColdBoot=1；不单独证明 watchdog 或 SDI 因果。跨复位盲区没有解决，不宣称真实深睡通过。

证据入口：out/port74/native42/acceptance-summary.json、EVIDENCE-SHA256SUMS。

- live42/：HTTP、引导、guard、卸载、devices、platform 发起与安卓重连。
- android-recovery/：只读 pstore、bootloader、dmesg、最终身份。
- audit/actual-dt.json：冻结 combined DTB 的 phandle 依赖。
- audit/reproduce-live-domain.py、live-domain-harness.c、live-domain-actual.c、live-domain-result.json：实际 C、桩范围、六组结果与源码指纹。

复跑离线复现：python3 -B out/port74/native42/audit/reproduce-live-domain.py。本轮无新内核全量构建/整套单测成绩，不沿用 #41 成绩冒充新验证。progress.html 已同步，功能项数量不变。
