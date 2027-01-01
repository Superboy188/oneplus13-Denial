# #50：电源依赖与复位源离线审计

2026-12-31，Asia/Shanghai。单线程，无子代理。按用户本轮锁定前提，分析“原生停狗后，system PSCI 0x0200c354、CX/MX=0 边界仍触发保护性复位”。没有重做睡眠，没有 boot/reboot、分区写入或内核/DT 改动。尚未取得能直接认定根因的硬件约束，未打包 native50。

本轮新增的硬证据是 PMIC FIFO 中的 PS_HOLD → HARD_RESET；新增的代码证据是 GFX 跳过 sync_state 不等于保留参考工程的启动票。两者都不能单独指认 AOP/TZ 中的故障模块。

## 输入与覆盖

证据目录：out/port74/native50/。详细清单见 audit/dt-inventory.json、dt-differences.json、clock-gdsc-matrix.json；全部属性另存原始十六进制，未识别的厂商属性也保留。

| 输入 | 节点数 | 属性数（不含 phandle） | SHA256 |
| --- | ---: | ---: | --- |
| 原厂 stock-merged.dtb | 5738 | 28486 | 0b1e7471ddd1febc6e3129022964c263a7c1db3688414dc4dd3df029076976af |
| native48 冻结打包 DTB | 1295 | 4255 | 1efa58806bf3ab0487b0b9c23ec7e8c9e9ff5cf6a5246580dde020488209a34b |
| #49 live DTB | 3523 | 22802 | 2538918b879d37d3f6581a48f1353faea90a82d68fdf00fa019ff17a170a7cf4 |
| 上游 7.4 MTP | 1209 | 4007 | 229655be34a2a6a8bb3f4b637849ff369cf4dfb86bc45c1dc97b747897011c7a |
| 上游 7.4 QRD | 1178 | 3900 | f9a3c4c9bebaa961df4d6f8043aec04d012316431645bbddc5709c821a390770 |

stock 沿用 #48 已重合并核对的历史输入，不冒充本轮重新解包。MTP/QRD 从本地 linux-7.4.tar.xz 提取、预处理并编译；其复用构建树的 include/DTS 与归档核对，结果见 validation/upstream-includes.log。已禁用祖先也计入原始清单，语义审计时单独看 enabled。

节点按规范化路径、随后按唯一 unit-address 辅助匹配：stock/MTP/QRD/live 分别匹配 391/1144/1131/1295 个冻结节点。其余节点明确列为 unmatched；stock 大量厂商节点与主线拆分方式不同，不能宣称逐个已经证明等价。完整属性枚举不等于所有硬件行为均已审结。

本轮厂商源码固定于 OnePlusOSS/android_kernel_oneplus_sm8750 的 6028f47faddaa27700f8dd3a1d83906ea8f27170（oneplus/sm8750_b_16.0.0_oneplus_13）。这是厂商公开源码参照，不是已证明与 .300 固件完全一致的源码。成功文件的 URL/hash 及 404/403 均保留在 audit/vendor/manifest*.json。

## GCC、显示、相机的 MX 到底用在哪里

| 控制器 | 厂商代码直接使用 MX 的时钟数 | 具体用途 | 冻结与上游 7.4 |
| --- | ---: | --- | --- |
| GCC | 24 | PCIe AUX、部分 QUP、SDCC、UFS AXI/ICE/UniPro、USB master 等 | GCC 直接父域均只有 CX |
| DISPCC | 14 | PLL2、esync、byte、pixel、DP link、MDP、osc 等 | 均以 MMCX 为父域并请求 level64 |
| CAMCC | 3 | cphy_rx、csi2phytimer、csi4phytimer | 均为 MMCX+MXC，required-opps 均64 |
| GPUCC | 2 | PLL0、GMU 时钟 | 均已有普通 MX+CX，required-opps 均64 |

完整时钟名称与各档频率上限见 clock-gdsc-matrix.json。厂商 clk-regmap 的 prepare/unprepare 负责申请/撤销这些电压票；存在 MX supply 不能推出整个控制器睡眠时必须留 MX。关闭所有有关时钟后，动态 MX 票也可能合法为0。现在缺的是复位前这些时钟和控制寄存器访问的最后时序。

三个 PHY GDSC 的父域差异已经具体到硬件寄存器：

| GDSC | 物理 GDSCR | stock parent-supply | 冻结/上游的 genpd 祖先 |
| --- | --- | --- | --- |
| gcc_pcie_0_phy_gdsc | 0x16c000 | MX | GCC → CX |
| gcc_ufs_mem_phy_gdsc | 0x19e000 | MX | GCC → CX |
| gcc_usb3_phy_gdsc | 0x150018 | MX | GCC → CX |

原厂 gdsc-regulator.c 在 disable 和模式切换时检查父供电，拒绝父供电已关闭的操作；其注释明确说某些 GDSC 的控制寄存器访问受父供电使能门控。这说明差异有实际顺序意义。**仍缺 SM8750 针对这三个域的具体门控约束，以及最终挂起时发生倒序访问的证据。** 清醒 MX 由 GPUCC 持有，可能掩盖错误依赖，但“可能掩盖”不是已证实。

不能给 GCC 粗暴补一个 MX：gdsc_add_subdomain_list 会把其所有 GDSC 接到控制器全部父域，影响范围超过三个 PHY。没有实施这个改法。

## 保持、硬件控制和 PHY 挂起

- 冻结的 GCC 六个 GDSC 与原始 7.4 逐项相同：全部 PWRSTS_OFF_ON、RETAIN_FF_ENABLE；PCIe 两域和 UFS 控制域还带 VOTABLE。stock 对应节点有 qcom,retain-regs，六个 GCC 节点没有 qcom,support-hw-trigger。没有“冻结树漏加触发器保持位”的证据。
- PWRSTS_RET_ON 表示保留 ON、由父域低功耗触发硬件 retention；RETAIN_FF_ENABLE 是寄存器触发器保持；HW_CTRL 是硬件触发控制。三者不能互换。给所有 PHY 改 PWRSTS_RET_ON 会改变实际关断行为，不能当通用修复。
- 7.4 QMP USB combo 已有 SM8750 v8 PCS AON clamp 的 suspend/resume 路径；之前提到的公开 USB 保持修复线索，本轮没有取得可核验邮件原文，只以归档内实际代码为准。runtime suspend 启 autonomous，再关 pipe/bulk clocks；未初始化会直接返回。不能再按“完全没有 AON 钳位支持”归因。
- 厂商本机实际 USB 驱动是 drivers/usb/phy/phy-msm-ssusb-qmp.c。接线时启 autonomous，未接线时写 PHY POWER_DOWN，再关时钟；未接线且 device 模式才关闭 LDO/GDSC。与主线的通用 PHY 生命周期不同，不能把其 regulator 顺序直接拼进主线。
- 主线 PCIe QMP power_off 会停 pipe clock、复位 PHY、停 SERDES/PCS、置 powerdown；有 nocsr_reset 时分支不同。已有 69 补丁负责 SM8750 host 的挂起 poweroff 顺序；本轮没有修改。
- 主线 UFS 使用通用 PHY 生命周期；厂商 ufs_qcom_phy_power_off 有自己的时钟/模拟供电顺序。普通 runtime_status=unsupported 不证明漏挂起。没有取得 UFS PHY 在 CX=0 时仍须保持 ON 的直接规格。
- 厂商 DISPCC 的两个 GDSC 另带 HW_CTRL_SKIP_DIS：disable 时保留硬件控制，主线则先退出 HW_CTRL 再执行软件关断。厂商 DT 中独立 regulator 影子节点已禁用，不能把影子状态当最终硬件状态；真正控制来自 clock driver。该差异已记录，缺少必须改为厂商路径的证明。

另一个新差异：冻结 USB QMP 的 vdda-phy 接 L3G/1.2V、vdda-pll 接 L2D/0.88V；MTP/QRD 正好相反。主线两路初始负载分别 21800/36000uA，因此名称不只用于展示，还可能影响负载配置/启停顺序。stock 使用 vdd=.88V、core=1.2V 的另一套命名。两路物理电源都存在，尚不能仅凭名称认定供错电或认定复位原因；未交换它们。

## 04-platform 与三条保票策略并不等价

从实际源码提取 rpmhpd_aggregate_corner/to_active_sleep，在主机用 UBSan 执行；代码和结果见 audit/{upstream,frozen}-rpmhpd*。

| 输入场景 | 原始 7.4 ACTIVE/SLEEP/WAKE | 冻结构建树 ACTIVE/SLEEP/WAKE |
| --- | --- | --- |
| 普通 MX，corner0 | 0/0/0 | 0/0/0 |
| MXC，无消费者 | 0/0/0 | 9/0/9 |
| MXC_AO 回调，普通 peer 请求corner3 | 3/3/3 | 9/3/9 |

GFX 没有 peer，运行期 aggregate_corner(gfx,0) 仍发 ACTIVE0，哪怕 state_synced=false。04-platform 只是跳过 GFX 的 sync_state 聚合，并没有建立类似厂商 proxy-consumer 的长期最低票。这里确有策略差异，**尚未证明该票是本次复位必需条件**。

参考工程 scripts/soc_fix.py 保留 gfx.lvl、mxc.lvl、ldob11 三个 regulator proxy 启动票，并明确承认当时没有区分是哪一条导致崩溃。stock GFX/MXC proxy 分别请求 level64/384，qcom,set=3 覆盖 active+sleep；厂商 rpmh-regulator 按两套集合聚合，不能等同“只抬 WAKE”。mainline GFX 是 rpmhpd，MXC 是带硬编码最高档的 rpmhpd，L11B 是 qcom-rpmh-regulator，三者不能只比较同名字符串。

资源逐项结论：

| 资源 | 已核对行为 | 本轮结论 |
| --- | --- | --- |
| CX/MX | 普通域可在 genpd 关断后聚合0，AO不保睡眠票 | 没有改AO或固定留票 |
| MXC | 无消费者时睡0、醒9；参考保留proxy是另一种策略 | 第一候选，尚非根因证明；现有最高档硬编码有清醒功耗代价 |
| GFX | 跳sync不能阻止运行期ACTIVE0；参考保留proxy64 | 第二候选；不能宣称现有补丁已保住GFX |
| L11B | 冻结DT已 boot-on+always-on；#49读到1064mV/use1 | 未发现漏保活；本轮未改 |
| EBI | 原厂普通rail init16、无三轨keep特例；主线独立rpmhpd | 不给DDR盲加固定电压票 |
| MMCX | 主线有CX父域；原厂另有MMCX↔MXC voter链 | 关联不是同一套框架，缺少必须额外留票的证明 |

本轮未更改现有硬编码、兼容匹配或 HW_CTRL 路径；以上差异先报告，由用户决定下一步。

## PMK8550 复位源：新增只读硬件证据

手机仍是 #49 复位后的 Android .300，boot_id 保持 3c6c601b-f52f-41f2-b23d-b8767a80c81e。全部命令/返回码在 android-readonly/commands.json。本轮没有启动 Linux。

- /proc/last_boot_reason：hard_reset;Boot RTC_ALARM。
- PMIC 日志 provider 来自 stock DT 的 PMK8550 SDAM@7400/@7500，只读对应 spmi_sdam2/3；没有读取 NFC NVM，没有写任何 NVM。
- FIFO 元数据：两个 bank，push_ptr=0x69、push_bank=0，容量58条。stock sysfs 文件大小128，只暴露偏移0x40..0x7f；驱动实际 FIFO 是0x4b..0xbf，所以目前仅24条完整记录、34条含缺口。
- 原始 adb exec-out 结果混入远端 dd 的统计文本，原件保留为 pon-sdam*.bin；严格按64字节数据和统计边界分离出 *-data.bin，没有把统计文本算入寄存器。新增主机解码器拒绝超长输入，缺字节始终为null。
- 随后用 count64 并抑制远端统计重新只读采集，得到干净的 pon-bank{0,1}-40-7f.bin，两块都与首次数据逐字节相同；最终 boot_id 也未变。正式 pon-decoded.json 使用这组干净输入。
- 按厂商环形 FIFO 顺序，槽30的完整字节为 04 06 00 84：RESET 状态，RESET_TRIGGER_RECEIVED，触发码0x0084=PS_HOLD；槽31为 04 07 00 07：RESET_TYPE=7=HARD_RESET。更早还保留一组 PS_HOLD/WARM_RESET，不能混为本次。

厂商 pmic-pon-log.c 的实际 C 解码函数已提取编译，验证 PS_HOLD、PMIC_WATCHDOG_S2、HARD_RESET、WARM_RESET、UVLO、PBS_NACK、VREG_FAULT 七种数据，全部通过。PS_HOLD 与 PMIC 本地 watchdog 的0x0083是不同触发源。

**精确语义边界：** PS_HOLD 说明 PMIC 最终接到 SoC 的保持信号撤销；HARD_RESET 是复位类型，厂商头文件说明会复位 MSM 和 PMIC 外设。这是“最后如何复位”，不携带“哪个固件模块先出错”。SoC/AOP/TZ/HYP 仍可能在更上游汇合到同一出口。当前记录不能区分进入与恢复瞬间，也不能因缺口未读到 fault 位就排除 UVLO/OCP/PBS 故障。

PonReason=0x5 是 bootloader 的上电原因字段，不能当成 AOP 错误码或 PMIC RESET_TYPE=5。Gen3 PON 驱动明确没有旧式 PON/POFF reason 寄存器，应以日志事件解码。当前 bootloader 同时打印 SYSOK、RTC 和 HARD_RESET[1]，安卓归因为 hard_reset;Boot RTC_ALARM；尚未取得 .300 固件中该字段的完整 ABI，因此不强套旧 Gen1/2 的位表逐位解释0x5。

/proc/opbootfrom 另保留 23:19:15 的 Android reboot,bootloader 请求，是临时启动前的历史信息，没有据此指认本次 Linux 发起软件重启。IPC debugfs 未挂载，直接读取不存在；没有为了取日志挂载 debugfs 或重绑驱动。

## 上游、参考工程与固件的查证边界

归档内 system PSCI 参数就是0x0200c354，MTP/QRD 未额外覆写。扫描记录保留在 quirk-scan.json；没有在已读取的上游/参考文件中找到能单独解释本机 PSHOLD 的 SM8750 专用补丁。这个结果不代表全互联网不存在 quirk。

参考工程本地仍没有完整 common/soc 检出；已检查其全部相关脚本及README，厂商源码则按固定revision逐文件取得。issue #5 API 因403无法取回，不能把参考工程注释提升为独立硬件验证。厂商旧 lpm 路径和 PCIe 源文件部分404，也明确记在manifest中。

原厂 AOP/AOP_CONFIG/HYP/ABL 镜像只在主机读取、索引并hash，结果见 firmware-string-index.json。找到电源资源字符串不等于反推出固件约束；没有从字符串推断电压或伪造固件反汇编结论。

## 决策与验收

没有直接定位“违反某条 SM8750 CXSD/AOSD 必须条件”的实锤，因此没有内核/DT 修复，也没有 --components/--full、新镜像、overlay反解或 live50。不能用旧构建冒充本轮 native50 验收。verify-linux-7.4 只复核现有 native48 构建树，输出隔离在 validation/baseline74，初次缺 reference 链接的主机检查失败日志也保留。

主机新增 pmic-pon-decode.py，只有标准库、只读保存文件，不接触手机；六项回归覆盖跨 bank、跨环尾、缺字节、PSHOLD/watchdog 区分、坏元数据和统计污染。全量 unittest：1245项，失败0，跳过33（环境依赖，详见validation/unittest-skips.txt）。实际 rpmhpd C 和厂商 PON C 回调检查均通过。页面检查与最终状态见 acceptance-summary.json；进度分数不提升。

仅保留两个待用户选择的电源候选，**没有授权、没有实现可执行试验入口**：

1. 优先 MXC 单项：只在一次6秒RTC对照期间，将 MXC 睡眠票从0改为 stock proxy 的 level384（本机corner7），ACTIVE/WAKE仍沿现有路径；醒来或撤销后恢复。依据是参考三轨策略与实际 C 回调差异。代价是额外睡眠功耗未知，可能阻止某些深睡，仍可能自动硬复位。即便不再复位，也必须看到CXSD/AOSD计数增长才有区分力，留票把CXSD挡住不能算修好。
2. 若第一项获批且仍需另一独立对照，再考虑 GFX 单项保留 level64（本机corner5）。只动这一条，不与MXC一起抬；同样不能承诺能深睡或一定安全返回。它目前只是备选，不自动排队执行。

上述都属于临时固定票诊断，偏离最终原生依赖目标；按本轮“候选先拍板”要求，必须用户先选。若批准，先补可靠执行边界记录、完成内核实现和要求的构建/全量/打包反解，再从当时安卓只读预检开始临时引导；一次额度只对应获批的一项。不得重跑原样全冻结复位。
