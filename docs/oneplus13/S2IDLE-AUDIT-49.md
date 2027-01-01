# #49：持票者已定位，原生停狗对照仍自行复位

2026-12-31，Asia/Shanghai。审计和唯一一次对照都使用原来在线的 native48，没有新内核镜像。用户确认这次是**手机自行重启到安卓，没有长按电源**。本轮已停测。

## 结果与证据边界

- 清醒时 CX 的主要请求来自 PCIe、USB；MX 来自 GPUCC。全冻结后撤票有原生 genpd/rpmhpd 代码解释，但尚未证明所有硬件都满足撤票条件。
- 未发现消费者必须改接 CX_AO/MX_AO 的实锤；AO 表示 active-only，不表示睡眠常开。
- PDC pin1/SPMI 路由和 RSC 主要配置与原厂相符，没找到可直接修复的配置缺口。
- 用户另行授权的一次 6 秒 RTC、keep_s2idle_once=N、无 system veto 对照已发起，随后手机自行重启。未取回最终 RAM 日志、trace 和前后计数快照。**不能确认这次实际到达 freeze、Gunyah stop 成功或 system PSCI；AOSD/CXSD/DDR 的 count 与 ticks 增量均未知。**
- 没有根因实锤，因此没有增加固定票、修改内核/DT、打包 native49，也没有再触发睡眠。

证据根目录：`out/port74/native49/`。`audit/` 保存静态比对，`live49/` 保存在线快照、单次实验和安卓复位信息，`validation/` 保存离线检查。

## 谁持有 CX=5、MX=2

native48 boot_id：`41b4eaf5-aaf1-4717-bc5a-64722b4de62a`。本轮只读读取了 pm_genpd_summary、各域状态/性能值/设备/子域、消费者依赖、cmd-db、regulator_summary、PDC 和 live DT。各文件依次读取，并非冻结后的同一时刻快照。

| 资源 | 在线 genpd level | ARC corner 对应 | 主要来源 |
| --- | --- | --- | --- |
| CX | 256 | 5 | 1c00000.pcie 经 gcc_pcie_0_gdsc 请求256；a600000.usb 经 gcc_usb30_prim_gdsc 请求256 |
| CX 的其他非零分支 | MMCX 192；GPUCC 64 | 未单独当作 CX 最高票 | ae01000.display-controller 请求MMCX 192；GPUCC 的 CX 虚拟消费者请求64；GCC直接请求0 |
| MX | 64 | 2 | genpd:0:3d90000.clock-controller，即GPUCC；其余MX消费者当时均0 |
| MXC | 0，off | 不是当前活跃持票者 | 当前消费者均0；04-platform的既有清醒最高档策略仍留下WAKE9 |
| CX_AO / MX_AO | 0，off | 无直接消费者 | CX_AO下仅空的MMCX_AO子域；MX_AO无子域 |

level 是通用性能等级，corner 是按本机 cmd-db 映射后的 ARC 索引，不能混用数字。清醒时两路256请求可以解释CX corner5，GPUCC的64请求可以解释MX corner2；不能把这些顺序读取的文件说成逐时刻复现了 #48 的84次入口。

`rpmhpd_power_off()` 调用 `rpmhpd_aggregate_corner(pd, 0)`，后者聚合普通域和AO peer，发送ACTIVE并更新SLEEP/WAKE缓存。系统挂起noirq阶段，消费者和子域释放后即可走到这里。#48最后冻结样本的CX/MX SLEEP=WAKE=0，所以flush将等值项省略；**不是flush单独向CX/MX发出了关断命令**。这解释了票怎样消失，尚未证明撤票时所有硬件都已安全挂起。runtime_status=unsupported也不能单凭名字判为漏挂起。

完整清单见本文末尾及 `audit/consumers.{json,md}`：CX递归25条、MX递归6条、MXC递归5条，AO两域均0。共享的GPU/video子域会出现在多个父域的列表中，不能把条数当作独立硬件数量。

## 原厂、Linux 7.4、参考工程的依赖比对

原厂输入是 vendor_boot 对应SoC DTB加Overlay5，沿用 #48 已从原始镜像重合并核对的 `out/port74/native44/audit/stock-merged.dtb`，SHA256为 `0b1e7471ddd1febc6e3129022964c263a7c1db3688414dc4dd3df029076976af`。本轮没有重新解包或重合并原厂镜像。

7.4原始 sm8750.dtsi、rpmhpd、Gunyah WDT、PDC、RSC 从本地 `out/oneplus13-74-check/linux-7.4.tar.xz` 提取到 `audit/upstream/`；实际已打补丁构建源码是 `out/oneplus13-7.4/build.nUdqZHjj/linux-7.4`。`audit/dt-comparison.json` 对照stock、native48打包DT、native48本次live DT；其中 `live48` 是该JSON中的标签，并非又做了一轮 #48 实验。`audit/dt49.py` 可重跑解析。

| 对象 | 原厂与主线差异 | 判断 |
| --- | --- | --- |
| GCC | 原厂vdd_cx、vdd_mx均接普通rail；7.4 GCC直接父域为CX | MX依赖差异待查，未证明缺票 |
| GPUCC | 原厂普通CX/MX；7.4同为普通MX/CX，required-opps均64 | 当前MX持票来源与DT相符，没有改AO的依据 |
| 显示CC | 原厂MMCX加MX supply；7.4直接MMCX，required-opps64 | 不能把两套驱动供电模型机械等同，额外MX用途待查 |
| 相机CC | 原厂MMCX、MX、MXC；7.4直接MMCX、MXC，required-opps均64 | 原厂额外MX依赖待查；本次相关消费者已suspended且level0 |
| PCIe/UFS PHY相关GDSC | 原厂GCC内0x16c000、0x19e000、0x150018的parent-supply接MX；7.4 GCC子GDSC继承GCC的CX父域 | 需核对PHY时钟/保持模式及驱动语义，尚不能坐实为真CXSD复位原因 |
| AO rail | 原厂定义AO rail，但所查消费者没有引用；live CX_AO/MX_AO也无直接消费者 | 未发现绑错AO；AO本身只向sleep聚合0 |

`gdsc_add_subdomain_list()` 会把每个相关GDSC挂到CC的全部父域。直接给GCC补MX会同时扩大多个GDSC的依赖，无法视为已经验证的最小修复。本轮未这样改。stock部分power-domain节点不使用标准 `#power-domain-cells`，解析器明确标为 `nonstandard_no_cells`，没有硬套成标准genpd参数。

`op13_kernel_6.18-main` 本地是构建/修补工程，没有完整common/soc检出，不能声称已逐行审计ACK所有实际驱动。其 `scripts/soc_fix.py` 保留的GFX/MXC/L11B既有策略未改。按工程锁定的OnePlus官方SM8850 revision `fc30e54174d254ff7f33622a9278e4435f6718d2` 取得generic watchdog源码和相关头文件；出处、SHA256、404/403失败记录均在 `audit/vendor/` 的manifest中。该源码也不等于本机Gunyah固件。

## Gunyah看门狗：静态结论和唯一一次对照

主线 `gunyah_wdt_suspend()` 在watchdog active时调用stop，resume时重新enable；47补丁处理错误返回，53补丁的keep分支则跳过stop。keep=Y确实改变原生流程，但没有取得Hypervisor/AOP要求“进入CXSD必须停此看门狗”的直接约束。

参考工程锁定的厂商generic watchdog，在wakeup_irq_enable且s2idle条件下允许保持运行，Kconfig描述了随系统挂起冻结/恢复的行为。它不是相同的Gunyah SMCCC驱动，不能据此证明本机keep分支安全，也不能证明必然冲突。

用户明确接受风险后，本轮只发起一次对照：

- 使用当前native48，6秒RTC；不设置keep，断言keep=N；flush_only_once/active均N，不做system veto。
- 睡前guard通过：145个块节点只读、所有写入/丢弃计数0、六盘零写、无UFS/persist挂载、RAM overlay、iris加载绑定、马达disabled。清醒RTC预检IRQ增加1。
- 单次脚本先息屏、USB软断连并等待稳定，再采样和请求freeze；八核state1允许、QoS默认且无持有fd。驱动应按原生路径stop/restart。脚本保留32秒watchdog fd用于运行阶段，**不保证原生停狗后的睡眠期受它保护**。
- 主机入口和RAM入口均有一次性消费标记。发起后未取得完整返回，USB观察无完整恢复，Wi-Fi SSH超时。用户随后报告自行重启到安卓。没有重试。

以上后半段是脚本所请求的流程，最终阶段日志未取回，不能把“脚本这样写”说成“每一步都已执行成功”。`pm49-control.partial.log`为空；`power-before/after-control49`、最终trace和`RESULT=0`均未取回。

| 本次指标 | 结果 |
| --- | --- |
| 正常返回、RTC唤醒验证 | 未通过，手机自行重启 |
| 实际进入freeze / Gunyah stop返回 / system PSCI | 未知 |
| AOSD count、ticks增量 | 未知，无前后配对样本 |
| CXSD count、ticks增量 | 未知，无前后配对样本 |
| DDR主深睡count、ticks增量 | 未知，无前后配对样本 |

不能填成0，不能套用 #48受保护实验的零增量，也不能宣布已彻底排除看门狗关系。这次只证明“未请求keep的单次对照也未安全返回”。

## 安卓复位信息

同机恢复到 `PJZ110_17.0.2.300(CN01)`，新boot_id为 `3c6c601b-f52f-41f2-b23d-b8767a80c81e`。只读采集保存在 `live49/android/`：identity、root、bootloader、pstore列表、dmesg，命令和返回码见commands.json。

- ro.boot.bootreason和sys.boot.reason均为bootloader。
- bootloader记录Reset by PSHOLD、Hard Reset、ddr_init=1 cold boot、PonReason=0x5 / IsColdBoot=1。
- pstore为空，/proc/last_kmsg不存在；pstore-list返回1来自后者不存在，不是读到了panic。

这些信息证明新启动及复位类别，**不能单独指认是Gunyah watchdog、AOP拒绝还是其他故障**。没有取到Linux最后的执行边界。睡前guard是最后一次native安全快照；安卓的后续正常存储活动不能算native实验后的零写验收，本轮没有这样的最终guard。

## PDC与RPMh RSC唤醒恢复链

- stock和current均为SPMI汇总中断到PDC pin1、level-high，再到SPI746 / GIC INTID778；PDC ranges和两段reg地址一致。live PDC版本0x30800，pin1 enabled；#48保留的冻结边界样本也有pin1。这不是本次复位前最后一刻的PDC证明。
- RTC中断为[0,0x62,1,1]，pwrkey为[0,0x13,7,3]。SPMI irq_set_wake向汇总IRQ转发；PDC使用IRQCHIP_SKIP_SET_WAKE及ENABLE_WAKEUP_ON_SUSPEND，不能以缺少独立set_wake回调判定漏配。
- RSC使用DRV2、TCS offset0xd00、间距672；其IRQ为SPI5 / GIC INTID37，本机会话Linux IRQ36。ACTIVE3、SLEEP2、WAKE2、CONTROL0与stock一致，system genpd notifier已经存在。
- 原厂额外的 `<4 1>` 按其头文件是 **FAST_PATH_TCS**，不是CONTROL_TCS；两者CONTROL都为 `<3 0>`。未发现可据此补CONTROL唤醒寄存器的依据。

静态路由一致和清醒RTC预检通过，都不能证明CX真正关闭后的恢复链已通过。

## 本轮改动与离线验证

唯一代码修改在主机审计工具：`tools/oneplus13/check-s2idle-routing.py`现在过滤disabled祖先下的节点。live DT的disabled `/oneplus13-abl`下有overlay-sink重复RTC，原检查器将其误计为第二个活RTC；这是离线检查误报，不是内核唤醒修复。新增 `tests/test_oneplus13_native49.py` 验证影子RTC应忽略、启用后重复RTC应拒绝、真实RTC禁用不能通过。

本轮相关unittest共12项通过，零跳过；还运行了实际构建C回调的Gunyah停启/错误/one-shot、PDC 492案例、RPMh flush10案例及RSC故障注入。live DT修正后路由检查通过。初版live DT误报保留于 `validation/routing.log`，修正后为 `routing-live-fixed.log`。页面渲染/筛选/搜索检查通过，99项功能和总进度37.9%不变。全工作区git diff --check仅报原有AGENTS.md的CRLF/行尾空白，未改用户文件；本轮五个文件的空白检查通过。最终记录见acceptance-summary.json。

没有新内核/DT修复，未构建打包native49；没有本轮components/full或18份overlay反解验收。#48的镜像和全量验收仅是历史基线。

## 尚待验证的假设

1. **keep分支是唯一原因**：若确认native stop成功且恢复、计数增加才有强区分力。本轮仍自行复位且stop结果缺失，无法证明或彻底排除。下一步先补可保留下来的执行边界，不能再原样盲试。
2. **有硬件在CX/MX撤票后仍需普通rail**：优先离线核对GCC/显示/相机额外MX supply与PHY GDSC差异，逐项追到时钟、OPP和挂起回调。只有确定具体消费者仍需供电后，才按原生genpd/OPP依赖修复并离线验证；不靠固定票或把消费者改AO试错。
3. **实际CX关闭后的SPMI/PDC/RSC恢复失败**：需要可确认“已进入system且停狗成功”的最后边界和唤醒侧证据。当前DT一致、清醒pin1与RTC通过，证据还不足以落补丁。

后续以只读/离线调查为先。本轮睡眠额度已消费，手机留安卓；重新启动Linux或追加硬件对照都不是自动续跑。

## 完整在线消费者表

以下直接摘自本轮保存的消费者快照；runtime列是设备runtime状态，level列不是ARC corner。

### cx
状态 on，level 256。子域：mmcx, gcc_pcie_0_gdsc, gcc_pcie_0_phy_gdsc, gcc_ufs_mem_phy_gdsc, gcc_ufs_phy_gdsc, gcc_usb30_prim_gdsc, gcc_usb3_phy_gdsc, gpu_cc_cx_gdsc。

| 域 | 设备 | runtime | level |
| --- | --- | --- | --- |
| cx | 100000.clock-controller | active | 0 |
| cx | genpd:1:3d90000.clock-controller | active | 64 |
| mmcx | af00000.clock-controller | active | 64 |
| mmcx | genpd:0:1760000.clock-controller | suspended | 0 |
| mmcx | genpd:0:aaf0000.clock-controller | suspended | 0 |
| mmcx | genpd:0:ade0000.clock-controller | suspended | 0 |
| mmcx | ae01000.display-controller | active | 192 |
| mmcx | ae94000.dsi | active | 0 |
| mmcx | genpd:3:aa00000.video-codec | suspended | 0 |
| mmcx | af54000.displayport-controller | suspended | 0 |
| mdss_gdsc | ae00000.display-subsystem | active | 0 |
| video_cc_mvs0c_gdsc | genpd:0:aa00000.video-codec | suspended | 0 |
| video_cc_mvs0_gdsc | genpd:1:aa00000.video-codec | suspended | 0 |
| gcc_pcie_0_gdsc | 1c00000.pcie | active | 256 |
| gcc_pcie_0_phy_gdsc | 1c06000.phy | unsupported | 0 |
| gcc_ufs_mem_phy_gdsc | 1d80000.phy | unsupported | 0 |
| gcc_ufs_phy_gdsc | 1d88000.crypto | unsupported | 0 |
| gcc_ufs_phy_gdsc | 1d84000.ufs | suspended | 0 |
| gcc_usb30_prim_gdsc | a600000.usb | active | 256 |
| gcc_usb3_phy_gdsc | 88e8000.phy | active | 0 |
| gcc_usb3_phy_gdsc | aux_bridge.aux_bridge.0 | unsupported | 0 |
| gpu_cc_cx_gdsc | genpd:2:3d64000.clock-controller | suspended | 0 |
| gpu_cc_cx_gdsc | 3da0000.iommu | suspended | 0 |
| gpu_cc_cx_gdsc | genpd:0:3d6c000.gmu | suspended | 0 |
| gx_clkctl_gx_gdsc | genpd:1:3d6c000.gmu | suspended | 0 |

### mx
状态 on，level 64。子域：gpu_cc_cx_gdsc。

| 域 | 设备 | runtime | level |
| --- | --- | --- | --- |
| mx | genpd:0:3d90000.clock-controller | active | 64 |
| mx | genpd:1:1760000.clock-controller | suspended | 0 |
| gpu_cc_cx_gdsc | genpd:2:3d64000.clock-controller | suspended | 0 |
| gpu_cc_cx_gdsc | 3da0000.iommu | suspended | 0 |
| gpu_cc_cx_gdsc | genpd:0:3d6c000.gmu | suspended | 0 |
| gx_clkctl_gx_gdsc | genpd:1:3d6c000.gmu | suspended | 0 |

### mxc
状态 off-0，level 0。子域：video_cc_mvs0c_gdsc, cam_cc_titan_top_gdsc。

| 域 | 设备 | runtime | level |
| --- | --- | --- | --- |
| mxc | genpd:1:aaf0000.clock-controller | suspended | 0 |
| mxc | genpd:1:ade0000.clock-controller | suspended | 0 |
| mxc | genpd:2:aa00000.video-codec | suspended | 0 |
| video_cc_mvs0c_gdsc | genpd:0:aa00000.video-codec | suspended | 0 |
| video_cc_mvs0_gdsc | genpd:1:aa00000.video-codec | suspended | 0 |

### cx_ao
状态 off-0，level 0。子域：mmcx_ao。

| 域 | 设备 | runtime | level |
| --- | --- | --- | --- |

### mx_ao
状态 off-0，level 0。子域：无。

| 域 | 设备 | runtime | level |
| --- | --- | --- | --- |
