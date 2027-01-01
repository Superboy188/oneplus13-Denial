# OnePlus 13 主线 7.4 交接 #40

更新于 2026-12-31（Asia/Shanghai）。**native39 已按最新授权临时引导并完成基线、devices 验收；唯一一次 platform 测试仍复位回安卓。已停止重试，未做真实 s2idle。** 手机目前为安卓，root ADB 在线。本轮已取回损坏的 pstore 和当前 bootloader 日志，重点转向跨复位 RAM 留存。根因尚未定案，不能根据乱码指认最后设备。

## 最新授权与红线

先完整读根 AGENTS.md、本文件。用户在 #40 明确覆盖 #39 末尾的前置条件：**不等 ramoops 跨重启乱码修好，直接临时引导已打包反解通过的 native39**。已执行，不要再把它当作未引导候选，也不要重问同一授权。

本轮分支约定：devices → platform → RTC 5–12 秒真实 s2idle，既有 32 秒看门狗保护；platform 若复位回安卓，停止重复 platform，集中查 mem_type/写入顺序、PSCI/冷热复位与 DDR 保持。当前已进入这一失败分支。物理电源键、真实 RTC s2idle 和 Modem 均未放行到实测阶段。

严禁刷写、擦除、切槽、写手机分区、NFC NVM、启用马达、卸载或解绑 qcom-iris、PM_TRACE_RTC、deep、擅自 git commit/push。桌面挂起继续禁用。手机测试文件只能放 RAM，不新增用户态常驻服务或发行版依赖。不要瞎换保留地址、加 ECC、改 SDI/dload/复位寄存器来掩盖证据不足。

63 号补丁在活跃 PCIe 链路保留当前 OPP 的额外带宽及可能待机代价，已获用户批准。不要重复请示；这仍不是待机最低票优化。仓库前序大量未提交修改全部保留，本轮没有子代理、commit、push 或新内核补丁。

## 当前手机与失效会话

- 手机序列号 <设备序列号已脱敏>，型号 PJZ110。**当前安卓 boot_id=3d37ac9b-246d-41f7-a356-3b400b27ca29**，ADB 已为 root。后续只读操作仍须重验身份与 boot_id。
- 本轮 native39 boot_id=410f2456-857c-4bc1-9231-9b983be94509，已经结束。连接和验收文件在 out/port74/native39/live40，禁止对该旧会话发操作。
- #39 最后 r2 boot_id=d96114ff-d893-4757-b41d-ccf7cce87ec7 也已结束。
- live40 已有 boot-attempt、platform-attempt、server-stop。8017 服务已停止；没有 platform-passed 或 none-attempt。下次引导须新建独立目录和服务，重做 HTTP 全套预检，不复跑 live40。
- RAM 根镜像每次生成 SSH host key，**不要复制旧启动的 known_hosts 来固定新启动身份**。本轮误复制后触发严格校验拒绝，旧记录已另存 known_hosts-previous-boot；在本轮独立文件首次登记后继续严格检查，没有关闭 host key 检查。
- 安卓自身正常运行的存储行为与 RAMOS 的零写验收分开。没有对安卓作 UFS 零写承诺；本轮 ADB 仅作读取，没有 adb push、安装或分区写入。

## 引导与安全基线

镜像仍是 out/port74/native39/boot/boot-denial-74-8f6b5210.img，31989760 字节，SHA256：

    8f6b5210b2ab8a4eb42004dacb512cfcd52053b9c3668a4f1d7dbc01ba3ed189

1. 重跑 r2 guard 并核对 boot_id。新建 native39/live40，独立 Windows HTTP 8017 服务通过 HEAD、首尾两段 4096 字节 Range、完整 GET/hash，根镜像 1402662912 字节。
2. 正常重启到同一台 fastboot 用时 6.872 秒。只运行 fastboot boot；sending/booting 均成功。手机完整 GET 约 7.168 秒。
3. boot 命令到 SSH guard 84.711 秒包含上述旧 host key 拒绝和人工修正，**不能据此认定内核启动性能回退**。
4. 新启动、基线、devices 返回及 platform 发起前的 guard 均通过：145/145 UFS 只读、写入及丢弃统计全零，六盘全部零写，无 UFS/persist 挂载，RAM overlay，马达禁用。platform 复位后没有 Linux 最终 guard，不能虚构。
5. 实机 1188 个模块逐个 SHA256 全匹配，实际文件数 1188；/dev/loop0 SHA256 为 9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5，与冻结根镜像一致。qcom-iris 保持加载。
6. 基线 SSC、IIO 代理、蓝牙、NetworkManager 均 active，NRestarts=0。九类传感器依次取得：加速度 59、陀螺仪 47、磁力计 10、指南针 13、距离 2、重力 7、旋转矢量 7、前光感 1、后光感 5。不是沿用前轮样本。

证据：live40/{http-preflight-final.log,http-server.log,fastboot.log,timing.json,baseline-passed,modules-all.log,module-count.log,root-hash.log,sensors.log,guard-stage.log}。

## 64 / 65 / DDR 核对

**64：本次完整启动 dmesg 没有 failed to sync 节点提交错误。** initial_votes 为 synced=1、expected_providers=14，各节点 init_avg/init_peak 全零。这表示没有捕获到该返回错误，不等于逐项证明固件实际带宽状态。

**65：恢复刷新通过，开机自主降宽事件仍未验收。**

- 启动日志 Gen3 x2；基线 PCI 配置实读 Gen3 x1，Root Port Link Status=0xb013（LABS 位存在），ICC 仍请求 1969000 kB/s。不能声称一开机就随 x1 自动降票。
- devices 返回时日志出现 negotiated Gen3 x1, OPP=1；实际 ICC/EBI 的 PCIe 请求已从 1969000 原生降到 **984500 kB/s**，没有用户态写票或写死减半。
- 共享 IRQ 227 的 PCIe PME/aerdrv/bwctrl 总计数仍为零，所以当前结果只证明恢复时重新查询链路并刷新 OPP 生效，**没有证明标准带宽中断线程跑通过**。不要为了补测而重启或强制重训链路。
- devices 的 6.374 秒采样窗口里，DDR1708 驻留增量 5.896 秒，1353 为 0.259 秒、547 为 0.120 秒、2736 为 0.064 秒。该窗口横跨旧票与恢复降票，未取得降票后独立稳定空闲窗口，不能声称 DDR1708 已解决或把剩余约束归因于单一消费者。

证据：live40/{dmesg-baseline.log,link.log,opp-icc-ddr-inspect.log,icc-irq-after-devices.log,dmesg38-devices-40.log,diff38-devices-40.json}。本轮失败后没有转去改 65，主线任务仍是留存。

## 分阶段结果

RTC 清醒态 3 秒 alarm 已通过，中断 +1，alarm 已清；它不是真实睡眠。

devices 只测一次，32 秒看门狗保护，console_suspend=Y，无强制切 VT：

- 5.246737 秒安全返回，success +1、fail +0，所有阶段错误增量零。
- one_shot_consumed=true，返回后 watchdog inactive、keep_s2idle_once=N、pm_callbacks=N、pm_test none、console_suspend=Y、RTC alarm 空。
- AOSD、CXSD、DDR 深睡计数均 0→0；不能把 devices 自检计作真实睡眠。

主机 2026-12-31 18:49:17.925 启动唯一一次 platform 分离测试单元 op13-pm38-platform-40。流程沿用已核查脚本：屏幕 Off、USB soft disconnect、等待 runtime suspended、保存 before，再由 ram-s2idle-check.py 启动 32 秒看门狗并写 freeze。该时间是单元启动时间，不是精确 suspend enter 时间。

USB SSH 没有恢复，用户确认“重启到安卓了”。没有取回本次 platform RAM 文件，不能证明最终执行到哪一个回调，也不能把此次复位直接算成看门狗触发验收。**未重试 platform，未启动真实 RTC s2idle、硬件电源键或 Modem。**

## ramoops：本轮新增证据

本轮只读证据集中在 out/port74/native40/android-recovery。pstore 原文件与第二次 ADB 直接 cat 的内容逐字节一致，排除了这两次提取方式产生不同结果，但不排除内核早期 save_old 读取阶段的问题。

- platform 前用既有只读 /dev/mem 方式保存原始 console 区及按 DBGC 12 字节头还原的当前 ring：262132 字节、3526/3526 条 PMCB 格式完整（489 enter、3037 exit），零控制字节。文件为 live40/console-before-platform.{raw,bin}。这不是精确复位前快照。
- 复位后安卓 console-ramoops-0 为 196340 字节，4463 个 NUL、14876 个控制字节、700 个高位字节；413 条 PMCB 前缀仅 4 条格式完整，全为 exit，没有完整 enter。**仍不具备可靠最后回调证据。**
- 满 ring 长度为 0x3fff4，取回长度 0x2fef4，相差 0x10100，与计数发生位丢失相容；没有取回复位后的原始 12 字节头，不能直接断言头部哪几位如何损坏。
- 只做离线字节比较，没有修复、重建或 ECC。45 个唯一 12 字节匹配锚点中 39 个具有同一偏移；这些锚点附近的 27 KiB 样本约 72.5% 字节相同，位差以 1→0 为主。比较对象是较早的 devices ring，期间确有新日志，不能把每个差异当作硬件翻转率。结果见 native40/anchor-analysis.json。

**本次 bootloader 日志明确显示冷初始化：**

    PM: Reset by PSHOLD
    PM: Reset Type: Hard Reset
    ddr_init = 1 cold boot
    DDR: Start of DDR Training Restore
    PonReason=0x11, IsColdBoot=1

它说明这次安卓启动走了 DDR 冷初始化及训练恢复路径，增加了复位/固件保持方向的排查权重；**不证明具体哪一步损坏、不证明硬件故障、不证明是 watchdog，也不证明改 warm 就能修好。** #39 软件写 warm 的对照也没有通过，而且没有证据确认固件实际使用了 SYSTEM_RESET2。

## mem_type、写入顺序与取样方式核查

本轮未改这些内核实现；以下是已读生成树源码得出的结论：

1. native39 现有 DT 为 no-map、mem_type 默认 0。安卓实读同为 mem_type=0、console=0x40000、pmsg=0x200000、总区 0x240000@0x880000000、ECC=0，布局相符，不是换到了另一个地址。
2. fs/pstore/ram_core.c 的 mem_type=0，无论 vmap 或 iomap 分支，在 ARM64 均为 Normal Non-Cacheable（pgprot_writecombine / ioremap_wc），不是普通可缓存内存。PMCB 写后已经 wmb()；ARM64 展开是 dsb(st)。目前没有“只缺一条常规写屏障”的证据；该屏障也不保证 DDR 经冷初始化后保持内容，不能把加全缓存刷写当作已证实的修复。
3. **既有 /dev/mem 取样有属性不同的问题。** arch/arm64/mm/mmu.c 的 phys_mem_access_prot() 对 no-map 内存返回 pgprot_noncached，在 ARM64 是 Device-nGnRnE，与 ramoops 的 Normal-NC 不同。O_RDONLY 不会自动让两者属性一致。后续不要继续用这个不同属性的别名作为唯一可靠性证据，改在驱动现有映射上只读取样。前两次 #39 重启损坏早于首次这种 mmap，故也不能把它断言为唯一根因。
4. 不要直接把 mem_type 改 1：Device 类型涉及 ramoops 原子头操作的架构限制。也不要未经实际分支确认就把 2 等同于“开启缓存”：现有源码 iomap 分支对任何非零值都调用 ioremap，只有 vmap 分支单独处理 normal cached。本机具体走哪一支未观测。
5. drivers/firmware/psci/psci.c 只在 warm/soft 且运行时支持 RESET2 时调用 SYSTEM_RESET2，否则 SYSTEM_RESET。之前 sysfs 写 warm 不是实际固件调用或 DDR 保持证明。
6. qcom_scm.c 的 download_mode=off 初始化路径会调用 disable_sdi（Disable watchdog debug / Disable SDI）。参考工程也记录 crash-dump/重启路径会影响留存，但没有本机因果对照。**没有修改 SCM、SDI、dload 或复位配置。**

代码位置均在 out/oneplus13-7.4/build.nUdqZHjj/linux-7.4：fs/pstore/{ram.c,ram_core.c,platform.c}、arch/arm64/{mm/mmu.c,include/asm/pgtable.h,include/asm/barrier.h}、drivers/firmware/{psci/psci.c,qcom/qcom_scm.c}。op13_kernel_6.18-main/tools/prep_common.sh 另有“软件/看门狗复位丢日志，特定物理组合键保留”的参考记录；只能作为待核假设，不能移植它的挂住重启或黑盒行为。

## 下一步与交付验证

先保持手机在安卓，不要继续重复 platform。优先补上**通过 ramoops 现有映射读取的受控快照，以及实际 RESET/RESET2 和固件保持路径的可观测性**，使下一次普通重启对照能区分 writer/读取映射与复位后 DDR 内容。任何需要改变固件复位设置、硬件风险或新增兼容层的方案先说明代价再请用户判断，不用改地址、加 ECC 或乱码猜设备绕过。

63 没有直接修通 platform；目前不进入用户配合的物理电源键测试，也不宣称可以转攻 Modem。65 自主带宽事件仍有缺口，后续留存问题解决后另验。

本轮未改内核、ramdisk、根镜像或发行版包，沿用 #39 的离线构建与反解结果。新增的是主机侧实机验收/证据及本交接文档，progress.html 已同步；页面渲染检查通过情况见 native40/page.log。最终证据摘要见 native40/acceptance-summary.json，原文件摘要见 native40/EVIDENCE-SHA256SUMS。没有为仅更新文档重跑整套内核编译和 1222 项回归。
