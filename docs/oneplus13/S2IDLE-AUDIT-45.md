# #45 s2idle 末段离线核查

日期：2026-12-31。当前没有找到足以认定 #44 复位根因的代码或 DT 缺陷。本轮新增的是用户同意的诊断，不是已证实的修复；真实睡眠结果以 HANDOFF-45 为准。

- 原厂 vendor_boot SHA256 76e0829a7a3472f5335007e16d3d6e4e6a1949b2e4bb034af0d70a585ea3ba88，13 项基础 DTB 中 index 2 与 #44 冻结基础树逐字节相同；原厂 DTBO SHA256 3a8823d19b5412c802fbcb4d988ef3f45330ba8231890a92c4aed3de6bd0a877，overlay 5 与冻结覆盖逐字节相同。合并树和 native44 路由、参数对照见 out/port74/native45/audit/。
- RTC 0 / 0x62 / 1 / rising；PON 电源键 0 / 0x13 / 7 / both edges。两者在 PMIC 仲裁器的子 IRQ 域，qpnpint_irq_set_wake() 向共享 bus->irq 调用 irq_set_irq_wake()。qcom-spmi-pmic 只提供 regmap 和子设备，没有额外唤醒域或漏掉的 wake 转发回调。
- 两棵 DT 的 interrupts-extended = <&pdc 1 IRQ_TYPE_LEVEL_HIGH>，PDC 首段 <0 745 51>，所以 pin 1 → SPI 746 → GIC INTID 778。这里的直接中断父节点已是 PDC，无需为 RTC/PMIC 虚构 wakeup-parent；TLMM 才通过该属性接 PDC。
- RTC 使用 devm_pm_set_wake_irq，PM 核心在 noirq 前 arm wake IRQ；电源键在 suspend 回调 enable_irq_wake，并传播失败。二者不是 IRQF_NO_SUSPEND。SPMI 汇总 IRQ 是 chained，suspend_device_irq() 保留 chained IRQ，子 IRQ 的 IRQD_WAKEUP_ARMED 负责把唤醒传给 PM 核心。PDC 的 IRQCHIP_SKIP_SET_WAKE 表示不需要另一个 set_wake 回调，硬件使能由 PDC irq_enable/disable 负责；不能把 set_wake 返回 0 当成寄存器已读回。
- PDC >=3.2 的使能在每路 CFG bit3，不在旧 BANK；3.0/2.7 在 BANK。新增诊断依据硬件版本读现有映射，只读不写；实机必须确认 bit1。通用 IRQ debugfs 可对照 PDC/GIC 父链和 wake 状态。编译和 DT 不能证明中断已真正穿透硬件。
- CPU 0x00000004、集群 0x01000054、系统域 0x0200c354 与原厂全部一致。native44 启动日志确认 OSI，CPU domain 按 6+2 拓扑连接系统域。缺少扁平 cpu-idle-states 不构成缺陷：of_get_cpu_state_node() 优先解析 CPU power-domains 中的 domain-idle-states。
- s2idle_enter() 稳定在线 CPU 数并推动全部 CPU idle；cpuidle_enter_s2idle() 选择具有 enter_s2idle 的最深状态；tick_freeze() 最后一核先设置 SYSTEM_SUSPEND 并冻结计时，随后 PSCI driver 的 cpu_pm_enter() / dev_pm_genpd_suspend() 传播 CPU、集群、系统域状态，再调用 PSCI。正常 idle 与这条冻结时间路径不同。
- APSS RSC power-domains 指向系统 CPU domain，软件 solver 分支注册 genpd PRE_OFF；该通知先查 busy，再 rpmh_flush()。无域的控制器才回落到 CPU_PM 的最后一核计数；硬件 solver 分支不注册这两种通知。不能仅凭源码断言本机 solver 分支，需实机 trace。flush 的缓存锁失败、批量失败、sleep/wake 写失败均返回错误；未发现这部分新增本地修改或漏刷的实锤。本 SM8750 DT 的 CONTROL_TCS=0，rpmh_rsc_write_next_wakeup() 会直接返回，不执行写最大截止时间或 hrtimer 的路径，RTC 外部中断必须保持有效。
- 6.18 工程本地是构建/修补脚本，不包含完整 common/soc 源码；不可声称完成了不存在文件的逐行比对。其 soc_fix.py 明确记录 GFX/MXC/LDOB11 保启动票；本树已有 04-platform.patch 按机型拉高清醒 MXC、跳过 GFX 同步等固定策略。已先报告用户，本轮未改这些策略，也未把它们认作复位根因。

新增诊断默认关闭：PDC debugfs 0400，snapshot 参数 0600。开启时挂载现有 PSCI tracepoint 的探针，各 CPU 只采第一次及首次 timekeeping 已冻结的入口，读回 PDC 掩码和实际 PSCI 参数；关闭并同步注销后才能读取稳定样本。RPMh 增加入口/返回 tracepoint，所有原返回路径不变。使用独立 tracefs instance；函数 tracer 仍关闭。采样会增加有限 MMIO/trace 开销，已获用户同意。RAM 样本不能承诺跨冷复位保留。

离线回归执行实际 PDC C 代码，覆盖 2.7/3.0/3.2 版本全部 163 路单路/全关/全开及首次/冻结入口；实际 rpmh_flush C 覆盖锁忙、无脏票、批量错误、sleep/wake 错误、无效票及成功，另外注入 DT 父节点、管脚、极性、映射和状态参数错误。桩测试证明代码行为，不等于硬件唤醒通过。

## 本轮实机结论

native45读回PDC3.8 mode0，清醒pin1确实使能；父链IRQ20→PDC1→GIC778正确。清醒物理键IRQ22增加2，带寄存器采样的清醒8秒RTC IRQ21增加1。首次3秒固定窗口失败仍保留为异常，不宣称根因已明。

唯一8秒真实s2idle未返回，用户短按一次电源键也未亮屏，随后复位回安卓。PDC全核入口样本和RPMh trace在RAM中未取回；pstore仍为空，复位原因未知。清醒使能不能替代全核睡眠时掩码，更不能证明PDC穿透。离线审计没有证明PSCI/RPMh无故障；本轮仍未定位根因，后续先补可跨复位保留的入口证据，不盲重试。
