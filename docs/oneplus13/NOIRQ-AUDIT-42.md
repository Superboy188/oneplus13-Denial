# #42：无 Wi-Fi 对照后的 noirq 定向审计

2026-12-31，Asia/Shanghai。只查本地 native41 实际源码、冻结 DTB 和本轮现场。

## 对照结论

ath12k_wifi7 / ath12k 干净卸载、PCI endpoint 无驱动后，devices 5.212597 秒通过；唯一一次 platform 仍复位回安卓。**ath12k 回调不是复现的必要条件**。PCIe 主控、仍存在的 endpoint、共享电源依赖和先前硬件状态尚未排除。

platform 测试点在 late / noirq 之后、真正 s2idle_loop 之前；失败也可能在恢复路径。已配置 32 秒看门狗，但没有 Linux 返回日志，不能断言具体复位来源。

## 可复现缺口：活链路保票不阻止 GDSC 关域

源码树：out/oneplus13-7.4/build.nUdqZHjj/linux-7.4/。

1. drivers/pci/controller/dwc/pcie-designware-host.c:1240：链路存活、D3cold 不允许且 pp.suspend_poweroff=false 时，dw_pcie_suspend_noirq 直接返回成功；没有 stop_link / host_deinit，pci->suspended 仍为 false。
2. drivers/pci/controller/dwc/pcie-qcom.c:2544：随后按 63 号策略保留活链路 OPP 并返回成功，保住带宽和性能档位。
3. drivers/pmdomain/core.c:1682：genpd_finish_suspend 在设备回调成功后增加 suspended_count，再执行 genpd_sync_power_off。后者检查 ON、ALWAYS_ON、成员/子域和 governor；**非零 OPP 或性能票不禁止 noirq 关域**。
4. 本机 RC / QMP PHY 分别挂 GCC_PCIE_0_GDSC / GCC_PCIE_0_PHY_GDSC。本轮卸载后两域仍 ON，PCIe AXI、AUX、CFG、PIPE、ref 时钟仍有计数。卸载 ath12k 没有停主控。
5. drivers/clk/qcom/gcc-sm8750.c:2883 起：两个域无 ALWAYS_ON / ACTIVE_WAKEUP，使用 VOTABLE；gdsc_disable 可以撤回 collapse vote。单有 awake_path 也不能满足 genpd 的保域分支。

**实锤是这条资源时序路径可达；本次复位根因仍未坐实。** VOTABLE 撤票不保证物理电源立即关闭，其他固件投票可能保电；没有失败瞬间的 link/D3/GDSC 状态，不能声称两域已实际 collapse。

### 实际 C 复现

运行：

    python3 -B out/port74/native42/audit/reproduce-live-domain.py

直接抽取 native41 的 DWC suspend、QCOM suspend、genpd_finish_suspend、genpd_sync_power_off 四个实际 C 函数。硬件访问和 PCI D3 判定输入用桩，单域无父子拓扑。cc -Wall -Werror -fsanitize=undefined 编译运行通过；源码 SHA256 和结果保存在 audit/live-domain-result.json。

| 条件 | 链路仍活 | OPP 保留 | genpd 请求关域 |
| --- | --- | --- | --- |
| 当前活链路分支 | 是 | 是 | 是 |
| 仅 awake_path，无 ACTIVE_WAKEUP | 是 | 是 | 是 |
| awake_path 且 ACTIVE_WAKEUP | 是 | 是 | 否 |
| 域 ALWAYS_ON | 是 | 是 | 否 |
| D3cold 允许，正常停链路 | 否 | 否 | 是 |
| D3cold 不允许，suspend_poweroff=true | 否 | 否 | 是 |

最后一行只证明现有 DWC 开关能改变控制流，不证明手机设置后能挂起。

### 下一步方案与代价

优先核实 SM8750 挂起时 RC 失电属性，再评估 DWC 已有 pp.suspend_poweroff。该字段用于挂起会失去 RC 供电、必须先通知 endpoint 进入 L2 的平台。QCOM 没有赋值，初始 false；同树 i.MX 已使用。若属性确认，应通过标准 QCOM SoC 配置表达，先完成已有 host_deinit 再交给 genpd，恢复沿已有 host_init 重建。不要按手机型号直接写寄存器，也不要对所有带 pm_domain 的 Qualcomm 控制器一律强停。

**代价先报告，由用户决定**：完整停链路/重建可能增加恢复耗时，影响 endpoint 状态保存和 Wi-Fi 唤醒。还要核对现有 broken_l1ss_resume 与 ath12k 的交互；它也会走已有 PERST/PHY 初始化路径，本轮未启用。

另一个可选诊断是只保住 PCIe RC/PHY 两域，看关域是否必要；有待机功耗代价，不是永久修复。只插 genpd 常开位但不保证初始化时域已 ON，会被 pm_genpd_init 拒绝。未做此修改，也没有新一轮 platform 授权。

若选择长期保活链路，应正确表达 RC/PHY/父域及唤醒依赖。单保 OPP、单开 device wakeup、runtime-only 的 dev_pm_genpd_rpm_always_on 都不能代替它。不把全 GCC 常开作为修复。

## 其余 GDSC 与 GENI

以下是 devices 返回、USB 已重连的只读现场，**不是 noirq 内实际关域记录**：

| GCC 域 | 成员 | 现场与检查重点 |
| --- | --- | --- |
| gcc_pcie_0_gdsc | 1c00000.pcie | ON，runtime active；活链路撤票 |
| gcc_pcie_0_phy_gdsc | 1c06000.phy | ON，runtime unsupported；主控管理 PHY，无独立 sleep PM 回调 |
| gcc_ufs_phy_gdsc | UFS host、ICE | ON；host runtime suspended，ICE unsupported；UFS prepared clocks 样本为零，仍须核对 noirq 顺序 |
| gcc_ufs_mem_phy_gdsc | UFS PHY | ON，runtime unsupported；只读不代表可随意断电 |
| gcc_usb30_prim_gdsc | a600000.usb | ON，重连后 active；阶段脚本在 disconnect 后要求 runtime suspended |
| gcc_usb3_phy_gdsc | QMP USB PHY、aux_bridge | ON；不能把清醒状态当 noirq 的 AUX 依赖证明 |

六域父域来自 GCC 的 CX 附着列表。audit/actual-dt.json 已解冻结 combined DTB 的 phandle，未改 DTB。GPU/视频/相机 GDSC 在取样时 OFF；genpd_sync_power_off 对已 OFF 域跳过。stage 前显示 DPMS Off，但未取到 platform 内完整域记录，故不绝对排除显示。

GENI 四路为 a80000、a8c000、990000、9a4000，后两者是 master hub，均走 geni_se_resources_activate/deactivate，无直接 GCC GDSC。noirq 标记 adapter suspended 后 force_suspend，失败恢复 adapter；恢复先 force_resume 成功再恢复 adapter。runtime suspend 的 power_off 失败会重新开 IRQ。若此前已 runtime suspended，force_suspend 直接返回。

本轮 devices 前后 SE clocks 没有这四路 I2C，只有蓝牙 UART wrap2_s6；这倾向于早已空闲，但时钟样本不等于四个 runtime_status 的逐项证明。

共享资源函数仍有失败原子性缺口：deactivate 忽略 dev_pm_opp_set_rate(...,0) 错误，pinctrl/ICC 失败后没有完整回滚。未证明本机触发；当前四路控制器仅 default pinctrl，无独立 sleep pinctrl。本轮未据此加补丁，也没操作 NFC NVM。

## 日志边界

platform 前 vmap 快照的 3504 条 PMCB 全部格式完整、控制字符零。复位后 console-ramoops-0 为 196340 字节，14542 控制字节、725 高位字节；523 个 PMCB 前缀仅 7 条粗略 ASCII 语法匹配，不能指认最后回调。

bootloader 仍报 Hard Reset / DDR cold，本次 PonReason=0x11，不证明 watchdog 或 SDI 因果。没有纠错/重构日志、新建 /dev/mem 别名或改变保留区。跨复位盲区本轮未解决；二分对照提供了不依赖损坏末尾日志的新证据。

native 会话已结束，禁止在 live42 重跑 platform。未编译或引导新 native42 内核。
