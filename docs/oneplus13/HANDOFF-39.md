# OnePlus 13 主线 7.4 交接 #39

更新于 2026-12-31。native39 已完成离线构建、回归、打包和反解。本轮确认阻塞项是 **ramoops 跨重启取回的数据严重损坏**，不是“找不到 pstore 文件”。两个普通重启对照均未通过，不能可靠辨认最后设备与回调；没有发起 platform 或真实 s2idle，也没有引导 native39。手机仍在线运行 #38 r2，当前 boot_id 已变更，见下文。

## 最新授权和红线

完整读根 AGENTS.md、本文件，最新用户授权优先。只在日常/待机功耗、用户态黑盒/兼容层、硬件安全风险时请示。常规原生内核修复直接推进。允许正常重启 bootloader、fastboot boot 临时引导、既有 32 秒看门狗保护下的 devices 短测。

本轮用户明确批准：PCIe 链路仍活跃时先保留当前 OPP，接受比旧 ICC 的 1 kB/s mem 保底保留更多带宽、可能影响待机功耗；后续再优化最低票。不要再就同一修法重复请示。

严禁刷写、擦除、切槽、写手机分区、NFC NVM、启用马达、卸载/解绑 qcom-iris、PM_TRACE_RTC、deep、擅自 git commit/push。桌面挂起继续禁用；手机临时文件全部在 RAM。不引入发行版依赖、常驻服务或用户态兼容层。不要改 RAM 保留区、加 ECC 或改固件复位设置来掩盖当前证据不足。

仓库 /home/superboy188/oneplus13-ubuntu-main；前序大量未提交变更全部保留，无提交、推送，无子代理。接近 85 轮主动收尾。

## 当前手机会话

- 仍为 #38 r2 镜像：out/port74/native38/r2/boot/boot-denial-74-e459b09b.img，SHA256 e459b09be11d3db2fe311ae1b4edcc35db55a6527882867d844c6b3730cf26a2。
- **当前 boot_id=d96114ff-d893-4757-b41d-ccf7cce87ec7**；当前连接脚本为 out/port74/native38/r2/retention39warm/session.py。操作前必须重跑同目录 guard.py，并比对当前 boot_id。
- 最初 r2/live 的 a3778be4-8ca8-419a-96f4-abfe462e3e5c 已失效；第一次对照后 retention39 会话 91d1dab4-35b2-4723-a690-63c32eb30b4a 也失效。不得向这两个旧会话直接发操作。
- 两个新 live 目录均有 boot-attempt；HTTP 8017 服务均已写 server-stop，后续引导必须新建目录和独立服务并重做 HEAD、两段 Range、完整 GET/hash 预检，不要复跑旧引导目录。
- 最终 guard、1188 个 r2 实机模块哈希、/dev/loop0 根镜像哈希均通过；145/145 UFS 全只读，写/丢弃统计全零，无 UFS/persist 挂载，RAM overlay。
- 最终清理：watchdog inactive、keep_s2idle_once=N、pm_callbacks=N、pm_test none、console_suspend=Y、RTC alarm 空、reboot mode=cold；qcom-iris 保持加载。SSC/IIO proxy active，NRestarts=0，屏幕 Off。
- 当前会话最后一次 devices 自检 5.2450 秒，success +1，fail 与各阶段错误增量全零；它只证明 r2 的 devices 阶段安全返回，不覆盖 late/noirq。

## 本轮修复

63-pcie-qcom-retain-live-opp.patch：纠正补丁 57 的活跃链路分支。OPP 同时持有 mem、CPU 路径和性能状态，不能对活跃链路调用 set_opp(NULL)。现在仅停止链路才撤 OPP，撤票失败仍走原恢复路径。所有活跃链路挂起都保留协商后的 OPP。**这是用户批准的保守修法，尚不等价于旧 ICC 的最小 1 kB/s 票，不能宣称待机已优化。**

64-icc-sync-state-errors.patch：检查 p->set(n,n) 返回值，失败报告节点和 errno，继续同步其他节点。sync_state 回调为 void，不能向驱动核心返回错误。没有加轮询、定时重试、伪造固件事务回滚。initial_votes 清零仍仅表示软件期望，不保证固件接受；本轮没有新内核实机错误样本。

65-pcie-bandwidth-host-notify.patch：增加通用原生 pci_host_bridge 带宽变化回调；标准 BWCTRL 硬中断清状态后唤醒线程，在线程里更新 OPP/ICC。Qualcomm 复用现有按真实速率/宽度选 OPP 的代码，只处理本 host 根链路，与 root reset 串行。probe/resume 也刷新。共享 PME/AER 向量在挂起时必须先关通知并屏蔽本驱动后续处理，再 synchronize_irq，防止其他服务的中断在 host noirq 后再次触发 OPP 操作。没有 workqueue、定时轮询、写死减半或 ICC tag 改动。

公共 include/linux/pci.h 的结构变化使大量依赖目标需要重编，ccache 输入变化后未命中，首轮 full 有 1706 次未命中、命中率 2.90%。没有清缓存、换构建目录或改编译配置。最后仅改 bwctrl 私有代码，components 命中率已恢复为 99.40%，full 为 98.08%，两步各仅 1 次未命中。新增 components 的 bwctrl.o 目标。

tests/test_oneplus13_native39.py 直接提取并执行实际打补丁后的 C 函数，覆盖活跃/停止链路、错误恢复、ICC 错误继续传播、标准带宽事件的线程上下文/共享中断挂起门控、按 Gen3 x2/x1 选原生档位。既有 tests/pcie_resume.c 的旧“活跃 s2idle 也撤票”预期已纠正，53 个既有 noirq/复位用例通过。

## ramoops 对照证据

完整记录位于 out/port74/native39/retention；不要仅凭 PMCB 字符串存在就判为通过。

1. 原会话 a3778be4… 核对安全基线后跑带 PMCB 的已知安全 devices，5.2426 秒通过。正常 reboot bootloader（约 6.76 秒），随后临时引导相同 r2（约 23.57 秒 USB guard）。新 boot_id=91d1dab4…。
2. sys/fs/pstore/console-ramoops-0 与 RAM 中 systemd 归档均取到 196340 字节，但含 4016 个 NUL、13370 个控制字节。540 条仍以 PMCB 开头，只有 11 条格式完整的 exit，零条可读 enter；末尾设备/符号严重乱码。**留存失败**。
3. 在 91d1dab4… 上重新跑安全 devices，然后仅在 RAM 中选 /sys/kernel/reboot/mode=warm，做一次正常重启对照，仍引导相同 r2。bootloader 约 22.84 秒，USB guard 约 23.71 秒。新 boot_id=d96114ff…，启动后 reboot mode 已回 cold。这不证明固件实际走了哪种复位原语。
4. warm 对照旧日志仍为 196340 字节，4882 个 NUL，PMCB 及普通 printk 都严重损坏，仍未通过。归档在 retention/warm。
5. 为区分“探针产生时坏”还是“跨重启后坏”，当前 d96114ff… 会话又做一次安全 devices，通过后对已知 ramoops console **只读 mmap**：0x40000@0x880000000，O_RDONLY/PROT_READ。按 DBGC 原生 12 字节头重建当前有效环形区，排除未覆盖的旧尾部。得到 262132 字节，3526 条 PMCB 全部格式完整：489 enter、3037 exit，零控制字节。回调名和模块名可读，证明运行中诊断可用；**同一次开机中的完整性不是跨重启留存通过**。完整 ring 已保存在 retention/current/console-current.bin。

新增 tools/oneplus13/check-pmcb-retention.py 检查记录格式和控制字节；返回 pass_integrity，只检查字节可读性，调用方必须另行确认不同 boot_id 和文件来源。它接受合法模块符号后缀、phase 的尾空格、空 driver 名及带空格设备名。前两次旧日志判失败，当前 ring 判通过。不要把当前 ring 的 pass_integrity 用作跨重启证明。

/dev/mem 的 pread 对 no-map 高位 RAM 返回 EFAULT；只读 mmap 可行。没有向保留区做额外写入、没有改布局、没有碰手机分区。当前 kernel 正常通过已有 pstore writer 写保留 RAM，属于用户要求的日志诊断。

## DDR / 参考实现核查

- 当前 r2 只读 PCI 配置：Link Capabilities 0x007a4c23 支持标准带宽通知；Control 0x0c4b 已开启两个通知位；Status 0x3013，实际 Gen3 x1。pcie_bwctrl 已绑定 :pcie010，与 PME/AER 共用 IRQ 212，本次读取时计数为零。能力存在不等于已观测到降宽事件，也不等于 native39 成功降票。
- 原生 DT 已有 Gen3 x1 的 984500 kB/s 和 x2 的 1969000 kB/s 档，补丁按实际宽度选档，不硬编码运行时减半。
- 提供的 op13_kernel_6.18-main 缺 src/common/src/soc。本轮按其 fetch.sh 的精确 ACK pin 8591b9b10dc02509971fa67932853ada7342e29a，从官方 android.googlesource.com 只读取回 pcie-qcom.c，保存 validation/reference/ack-6.18-pcie-qcom.c，SHA256 9f787a4431fc24195b71d14869b336cada4f433d8bbc812faa9858bf0b55b139。参考代码同样有 ICC 最小票与 OPP 撤票不对称，不能将参考实现当作硬件安全证明。该工程另取的 SoC/vendor 源码未在当前 checkout 中取得，不能宣称完整复核了 vendor PCIe。
- 当前 qcom_scm.download_mode=off。参考工程提示其单独 vendor qcom-dload-mode 会破坏 RAM 留存，但未证明主线 SCM 是本机损坏根因。没有修改 SCM/SDI/复位寄存器或固件配置。
- DDR1708、真实深睡、蓝牙 UART/Wi-Fi 待机撤票均未解决。

## 离线交付和验证

native39 是离线候选，**未临时引导**，不得把 r2 的实测套在 native39 上。

- 镜像：out/port74/native39/boot/boot-denial-74-8f6b5210.img，31989760 字节；SHA256 8f6b5210b2ab8a4eb42004dacb512cfcd52053b9c3668a4f1d7dbc01ba3ed189。
- 冻结 artifacts、输入 SHA256SUMS、IMAGE-SHA256SUMS、modules.sha256、check-image.py、根镜像及软件包清单均已放在 out/port74/native39。生成树继续为 out/oneplus13-7.4/build.nUdqZHjj。
- 最后一次共享 IRQ 挂起门控修正后，--components、--full、显式 verify-linux-7.4.sh 全部通过；全量 unittest 共 1222 项，1189 通过、33 跳过、零失败，新增 5 项均实际运行通过。页面最终 99 项通过。日志在 validation/{components,full,verify,unittest,page}.log。
- 打包反解通过 A、B 与原厂 18/18 DTBO 组合；受保护节点与保留内存不变，马达和校准节点禁用。292 项 cpio、ramdisk、DTB 与 r2 一致；1188 个模块的内容、vermagic、权限及摘要核对通过，均无增删改。本轮三个内核源文件均为内建，变化在 Image.gz，新增回调符号已在最终 System.map 确认。
- 根镜像与 r2 逐字节一致，SHA256 9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5；packages.txt、SSC 包及全部交付摘要均通过。见 validation/boot-check.log、root-check.log。
- 首次反解沿用 r2 检查脚本的“模块必须变化”断言而失败；确认本轮改动内建后，改为严格要求 ramdisk 和全部模块与 r2 完全相同，再次反解通过。交付目录起初漏链接 packages.txt，补齐同摘要文件后根镜像校验通过。两份失败日志也保留，没有改内核来迎合检查。

复现命令：

    bash tools/oneplus13/build-linux-7.4.sh --components
    bash tools/oneplus13/build-linux-7.4.sh --full
    bash tools/oneplus13/verify-linux-7.4.sh out/oneplus13-7.4/build.nUdqZHjj
    TMPDIR="$PWD/test-work" python3 -B -m unittest discover -s tests -v
    node out/port74/native22/check-page.js
    python3 -B out/port74/native39/check-image.py

validation/build-succeeded 表示最后一次构建及显式验证通过；打包、反解和根镜像校验以前述最终日志为准。finish.sh 为首次交付脚本，已生成 artifacts 时不要原样重跑 cp -al；只复查可运行上述 check-image.py 及 validation/root-verify.sh。

## 下一步

先处理跨重启 RAM 留存损坏，结合保存的当前完整 ring 与复位后原始数据核查固件/PSCI/Gunyah 复位链。不要盲目重复普通重启，不要根据乱码指认设备，也不要先换 RAM 地址或给损坏数据加纠错掩盖问题。

只有在“跨重启 PMCB 确实完整可读 + PCIe 保票修复已离线通过”两个前提满足后，才能给 native39 新建 live 目录、临时引导，再按 devices → platform → RTC 5–12 秒真实 s2idle。若 platform 复位，先取 console-ramoops 最后有效 enter 的设备和符号，不盲重试。
