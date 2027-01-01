# OnePlus 13 主线 7.4 交接 #41

更新于 2026-12-31（Asia/Shanghai）。**#41 已完成修复、离线验收、打包反解和一次 native41 临时引导。基线、同映射只读快照、devices 通过；唯一一次 platform 仍复位回安卓，已停测，未进入真实 RTC s2idle。复位根因和跨复位留存仍未解决。**

## 接手时先看这里

- 手机序列号 <设备序列号已脱敏>，PJZ110，最后确认回到安卓，root ADB 在线时 boot_id=43ff0ef7-7892-429d-88ce-6943428297ad；收尾只读复查时 ADB 已离线，当前连接/状态需重新确认，未发起新重启。继续读取前重验身份。
- native41 boot_id=f9e26a1c-ce6e-4848-aa77-fca7c15fdc7d 已结束。out/port74/native41/live41/session-ended.json 已落盘，禁止对旧会话继续操作；没有 platform-passed 或 none-attempt。
- 本轮严格单线程，没有子代理、commit 或 push。严禁写手机分区、NFC NVM、启用马达、卸载或解绑 qcom-iris、PM_TRACE_RTC、deep。手机测试文件只放 RAM，不新增发行版依赖或用户态常驻服务。桌面挂起继续禁用。
- 本轮授权允许新修复后单次 devices → platform → 成功后 5–12 秒 RTC s2idle，均用已有 32 秒看门狗。platform 已失败，**不要复跑旧 live 目录或盲重试 platform**，也不要声称看门狗触发原因已验证。物理电源键、Modem 未测。
- 63 号保留活跃 PCIe OPP 的可能功耗代价已获用户批准，不要重复请示。其他前序未提交修改全部保留。

## 本轮实际修了什么

**66-genpd-sync-power-on-errors.patch** 补齐此前仅在生成树里的半成品。原同步上电函数丢弃本域/父域失败，仍置 GENPD_STATE_ON，设备 noirq 恢复会继续访问未必上电的硬件。现在传播错误，平衡/回滚父域子域引用，失败保持 OFF，并跳过设备 start/noirq 恢复；suspended_count 仍配平，允许随后重试。另修正 genpd_finish_resume 最终忽略传入 thaw/restore 回调、固定调用 resume 的问题。原有 void syscore 导出接口不变，只能记录错误；不能把它说成所有 syscore 调用者均已能停止后续访问。

**67-ramoops-readonly-snapshot.patch** 已加入 series 并编译集成。root 读取 debugfs/ramoops/console_snapshot 时，通过驱动现有映射复制原始头和整个 console 区；每次 open 固定一份私有副本，seek/分段读使用此副本。没有新 /dev/mem 映射，也不写环形区、修 ECC 或改复位设置。元数据明确 non-atomic；前后头相同仍不保证没有并发写。正常 writer 未加锁或分支，仅主动取样分配/复制 256 KiB。新增测试覆盖分配失败、只读门控、vmap/iomap、逐段读、seek，以及原区变化/移除后私有副本仍可读。

**68-bam-dma-sleep-errors.patch** 是本轮静态审计发现的另一处通用错误：late 忽略 force_suspend 失败仍 unprepare 时钟；early 忽略 force_resume/clk_enable 失败仍报成功。现按错误返回并配平本次 prepare。**本机 BAM DT 为 controlled-remotely、没有 clocks 属性；这是确定的通用错误路径缺陷，不是已证实的本机复位原因。** 正常成功路径策略不变。

tools/oneplus13/check-genpd-sync.py、check-bam-pm.py 已接入 verify；tests/genpd_sync.c、bam_pm.c 直接执行实际打补丁后的 C。涵盖本域/多级父域失败、共享父域引用、递归回滚、重试、两种锁模式、设备回调门控，以及 BAM PM/时钟失败。tests/test_oneplus13_native41.py 与既有 snapshot 单测均实际运行。

## 其余 late/noirq 静态审计

pm-callback-inventory.py 已修正两个清单问题：同尺寸非 PM 结构误报、跨对象外部函数重定位遗漏。最终取得 **28 个编译候选表**，其中 **9 个表源**与本机驱动/总线相关：simple-pm-bus、BAM、GENI I2C、SM8750 ICC、IPCC、ath12k、QCOM PCIe、PCI core、PCIe portdrv；其余19个候选在本机无对应绑定证据。native41 当前绑定清单已保存，不是仅沿用 #40。

genpd 动态赋值 ops 另查。ICC noirq 只读软件聚合，不取 BCM mutex 或访问硬件；GENI 传播 force-PM 错误并在成功上电后恢复 adapter；IPCC DT 无可切换电源域/时钟；PCIe/ath12k 现有修复及故障注入仍通过。没有找到另一条足以确认的 noirq 死锁。**这不是对所有固件/IRQ 时序安全的证明。**

全树只有 ACPI 和 ACPI x86 注册 platform_s2idle_ops；本机 DT 启动未初始化 ACPI sleep，也没有 Qualcomm 专用 s2idle_ops 注册。PSCI cpuidle/genpd/syscore 路径已另查，不将 cpuidle 回调误写成 s2idle_ops。

证据：out/port74/native41/audit/{compiled-pm-tables.json,pm-audit.json,ipcc-bam-psci-dt.json}、live41/bound-drivers.json。

## RESET2、SDI 和冷启动

标准只读 /sys/kernel/debug/psci 查询明确返回 **SYSTEM_RESET2 is supported**，PSCIv1.1、SMCCCv1.3。当前 /sys/kernel/reboot/mode=cold、qcom_scm.download_mode=off，DT 无 qcom,sdi-enabled。没有改这些值，也没有直接调用 reset/SMC。

Linux 只在 warm/soft 且支持 RESET2 时走 SYSTEM_RESET2；默认 cold 走 SYSTEM_RESET。能力存在和之前写 warm，都不是实际固件调用被观测到的证据；Gunyah watchdog 也不等同于这条 PSCI 重启函数。

SCM probe 在 off/默认0，或 DT 声明 sdi-enabled 时请求 disable_sdi；该函数参数注释分别为 Disable watchdog debug / Disable SDI。probe 忽略其返回，故不能证明固件请求成功。运行时改 download_mode 也不会撤销 probe 时的 SDI 请求。**不能从 off 推导 IsColdBoot=1 的因果。** 改 SDI/dload/复位寄存器会改变崩溃和重启行为，本轮未做这些实验；也未改 mem_type、保留地址或 ECC。

证据：audit/reset-findings.md、live41/{reset-capabilities.log,reset-read.log}；相关源码 drivers/firmware/{psci/psci.c,qcom/qcom_scm.c}。

## 构建、冻结与反解

out/port74/native41/boot/boot-denial-74-2578fc70.img：31993856 字节，SHA256：

    2578fc70c0a9b09c61c53daba3fc89bfbe5d91980110b6902a0790f235647830

最终 --components、--full、显式 verify-linux-7.4.sh 全部通过；全量 unittest **1226 项，1193 通过、33 跳过、零失败**。新增4项（snapshot 1 + native41 3）均运行。页面仍为99项，最终渲染检查见 validation/page.log。

生成树仍 out/oneplus13-7.4/build.nUdqZHjj；artifacts 已冻结在 native41，SHA256SUMS、IMAGE-SHA256SUMS、modules.sha256、check-image.py 均在。反解验证 kernel、ramdisk、新 cpio 权限、1188模块、校准DTB和三套共18个overlay保护结果。ramdisk、模块、DTB和根镜像与 native39 相同，66/67/68 均 built-in。rootfs 1402662912字节，SHA256=9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5；SSC包也未重建。

第一遍 full 的 verify 因构建运行中修改校验脚本产生 EOF，失败日志保留为 validation/full-interrupted-script-edit.log；停止修改后已完整重跑三步并通过，不以该失败遍作为最终验收。最终源码指纹为 validation/source-SHA256SUMS。

## 临时引导与实机验收

从安卓 boot_id=3d37ac9b-246d-41f7-a356-3b400b27ca29 只读预检出发，新建独立 live41 与 Windows 8017 服务；没有复制旧 known_hosts。HEAD、首尾各4096字节 Range、完整GET/hash通过后，正常重启同机 bootloader，只执行 fastboot boot。

- 安卓→fastboot **12.622 秒**，比 #40 的6.872秒慢，原因未定位；这发生在新内核运行前，不据此宣称 native41 内核启动退化。
- fastboot boot→SSH guard **23.174 秒**；手机完整HTTP GET约6.662秒。服务已停止，live41/server-stop 存在。
- 初始、基线、devices返回及platform前 guard均通过：145/145 UFS只读、写入和丢弃统计零，6盘零写，无UFS/persist挂载，RAM overlay，马达禁用；qcom-iris保持绑定/加载。
- 1188模块逐个SHA256全匹配，实际文件数1188；loop0根镜像匹配。SSC、IIO代理、蓝牙、NetworkManager active且NRestarts=0。
- 九类传感器本轮样本数：46/44/10/12/3/7/7/1/5。RTC清醒态3秒alarm通过、中断+1并清空；不算真实睡眠。
- devices仅一次，**5.342513秒**安全返回；success+1、fail+0、各阶段错误增量零。one-shot已消费，返回后watchdog inactive、keep_s2idle_once=N、pm_callbacks=N、pm_test none、console_suspend=Y、alarm空。AOSD/CXSD等未证明进入真实深睡。

新同映射快照实际为 **mem_type=0 / vmap**，即现有 ARM64 Normal-NC 映射；0x40000@0x880000000，头12字节，buffer_size=262132，ECC0。基线ring75365字节；devices后与platform前满ring均为262132字节，3526/3526条PMCB格式完整、控制字节0，前后头相同。**它验证了该时刻现有映射上的只读取样，不验证跨复位保持，也不保证原子一致性。** 文件为 console-{baseline,after-devices,before-platform}.{log,raw,ring,json}。

主机 **19:23:35.909（Asia/Shanghai）** 写 platform-attempt，随后启动单元 op13-pm38-platform-41。这是发起时间，不是精确freeze进入时间。沿用屏幕Off、USB soft disconnect、runtime suspended预检和32秒看门狗流程。SSH未恢复，随后只读ADB证实回安卓，新boot_id如顶部。没有取回platform RAM文件，无法证明最后回调、是否触发genpd错误或看门狗复位。**未重试platform，未启动真实RTC s2idle。platform复位后没有Linux最终guard，不能虚构。**

## 复位后留存：仍失败，但排除了一项必要条件

本次 native41 没有创建 /dev/mem 别名，仍在复位后取回损坏的pstore；所以属性别名不是**本次**损坏的必要条件。不能据此认定DDR硬件故障：早期save_old、固件复位/冷初始化等仍未区分。

- console-ramoops-0为196340字节，4068个NUL、13396个控制字节、694个高位字节。
- 605条PMCB前缀仅14条粗略ASCII语法匹配（2 enter / 12 exit），其中也有变形设备名；**不能将它们当成完整可信记录，更不能指认最后设备。** 没有修复、重建或ECC纠错。
- 本次取回 /proc/bootloader_log 再含 Reset by PSHOLD、Hard Reset、ddr_init=1 cold boot、DDR Training Restore、PonReason=0x1 / IsColdBoot=1。安卓属性bootreason为bootloader；都不能单独证明watchdog原因，也不能建立SDI因果。
- 安卓提取只读；安卓正常存储活动不属于RAMOS零写承诺。收尾尝试第二次提取时 ADB 已离线（device not found），0字节失败输出已保留，不能声称两次提取一致；原始首次样本和统计完整保存。

证据：native41/android-recovery/ 原始console、bootloader-log、dmesg、identity及配置；pmcb-check.json只是损坏统计。全轮摘要 acceptance-summary.json，证据索引 EVIDENCE-SHA256SUMS。

## 下一步

以最后确认的安卓状态为起点，先重验连接，不再重复没有新证据的platform。先区分早期pstore读取与固件冷初始化造成的内容变化；RESET2能力已确认，下一轮不必重做能力猜测。任何改变SDI/dload/复位配置、保留地址、ECC或内存属性的对照都先向用户说明风险，不能当作现成修复。genpd/BAM的通用修复可继续保留，但其与本机复位的因果未证实。65号自主带宽IRQ、DDR1708和真实s2idle仍有验收缺口；不要把devices或恢复降票说成这些目标已完成。
