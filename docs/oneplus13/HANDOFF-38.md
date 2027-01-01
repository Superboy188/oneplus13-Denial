# OnePlus 13 主线 7.4 交接 #38

更新于 2026-12-31。两处已确认的错误传播问题已修，#38 r2 已完成构建、打包、反解、临时引导和 devices 自检。手机当前停在 r2 Linux RAM 会话。跨硬复位日志留存尚未验证，未发起 platform 或真实 s2idle，本轮没有新的硬复位。

## 授权与边界

先完整读根 AGENTS.md 和本文件，最新用户授权优先。只对日常/待机功耗、用户态黑盒/兼容层、硬件安全风险请示；Linux 主线常规修法直接执行。允许正常重启 bootloader、fastboot boot 临时引导，以及已授权的 32 秒运行中看门狗短测。严禁刷写、擦除、切槽、写手机分区、NFC NVM、启用马达、卸载/解绑 qcom-iris、PM_TRACE_RTC、deep、git commit/push。桌面挂起保持禁用。所有手机端临时文件均在 RAM；不增加常驻服务或发行版依赖。

工作目录 /home/superboy188/oneplus13-ubuntu-main，HEAD 94ac16e；大量前序未提交修改全部保留。本轮未使用子代理。接近 85 轮主动收尾，下轮不要把尚未验证的项目当作通过。

## 当前交付与会话

- 最终镜像 out/port74/native38/r2/boot/boot-denial-74-e459b09b.img，31989760 字节，SHA256 e459b09be11d3db2fe311ae1b4edcc35db55a6527882867d844c6b3730cf26a2。
- 根镜像 out/port74/native38/r2/rootfs/rootfs.squashfs 与 #35–37、首版 #38 相同，SHA256 9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5。
- r2 下有冻结 artifacts、IMAGE-SHA256SUMS、modules.sha256、check-image.py、validation、live。生成树仍为 out/oneplus13-7.4/build.nUdqZHjj/linux-7.4，同级 obj、artifacts。series 新增 59–62。
- 当前 boot_id=a3778be4-8ca8-419a-96f4-abfe462e3e5c；只能使用 native38/r2/live/session.py 与本会话工具，操作前重新 guard。首版 native38/live 已过期，不能再发手机操作。
- r2 独立 Windows HTTP 8017 已完成 HEAD、两段 Range、完整 GET/hash 预检，供 RAM 引导使用。收尾已写 r2/live/server-stop；下次临时引导须建立新的 live 目录和服务，不要复跑存在 boot-attempt 的目录。
- r2 正常 Linux 重启到 bootloader 6.4627 秒，fastboot boot 到 USB SSH guard 24.2721 秒。最初安卓到首版 bootloader 为 12.9177 秒。

## 修复与诊断

59-dp-phy-init-errors.patch：msm_dp_ctrl_phy_init() 返回 phy_init() 的错误；display host helper 返回负错/0 已有 owner/1 本次新建。detect、HPD、prepare_link、runtime resume 失败停止后续 AUX/训练，归还本次 PM 引用，eDP resume 回滚 host。失败不再把 phy_initialized 置 true。AUX 时钟 -16 的底层原因仍未修好。

60-icc-rpmh-set-errors.patch：qcom_icc_set() 返回 BCM voter commit 错误。核查原生 core 的失败路径会恢复旧请求、重新聚合、重新 apply；qcom pre_aggregate 会重新填充 BCM commit/ws lists。部分 RPMh 批次成功后可以重提旧票；连续提交失败时回滚仍是尽力，不能宣称固件原子事务。

61-pstore-pm-callbacks.patch：默认关闭、root-only 的 /sys/module/pstore/parameters/pm_callbacks。启用后注册 PM enter/end 原生 tracepoint，直接通过现有 pstore console 原子 writer 写 RAM，记录设备、驱动、回调符号、阶段、返回值，WC 写后 wmb。注册失败回滚；关闭或后端卸载时注销并同步在途 probe。保持 console_suspend=Y，不强制切 VT、不触 RTC。

诊断 Kconfig 为 CONFIG_PSTORE_PM_CALLBACKS，依赖 PSTORE_CONSOLE && PM_SLEEP_DEBUG && TRACING_SUPPORT，select TRACING。verify 明确检查 PSTORE_PM_CALLBACKS、TRACEPOINTS、TRACING、EVENT_TRACING。CONFIG_FTRACE=n，函数跟踪器关闭；原生依赖包含事件实现、环形缓冲区及 tasks RCU。默认不注册诊断探针，但仍有内核体积、RAM 缓冲区和少量静态跟踪点成本。压缩 Image.gz 从首版 12830326 增至 14165145 字节，约增加 1.27 MiB，定位结束可关闭。

62-icc-initial-votes-debugfs.patch：只读 /sys/kernel/debug/interconnect/initial_votes，输出全局 synced、预期 provider 数、节点 init_avg/init_peak 和当前聚合。沿用 icc_lock → icc_bw_lock 顺序，只读软件，不写票、不加轮询。

ram-s2idle-check.py 按次启用并清理回调探针，platform/none 缺接口会拒绝。注意：接口存在并不等于跨复位留存已验证。ram-power-snapshot.py 保存 initial_votes 原文。测试文件 test_oneplus13_native38.py 包含实际 C 函数提取后的 DP 失败重试/已有 owner、ICC 传播、pstore 注册失败回滚/注销用例。

## 验证结果

- 修正后 --components、--full、显式 verify-linux-7.4.sh 均通过。全量 unittest 共 1217 项，1184 通过、33 跳过、零失败；页面 99 项渲染与交互检查通过。最终日志见 r2/validation。
- 打包后反解 A、B 与原厂 18/18 DTBO，受保护节点、保留内存未变，马达及校准节点禁用。1188 模块无增删，vermagic、打包内容、实机 sha256 全部匹配。
- 当前初始、基线、devices 后与末次 guard 均通过：145/145 UFS 只读，写/丢弃计数全零，无物理 UFS 或 persist 挂载，RAM overlay。/dev/loop0 的 SHA256 与交付根镜像一致。
- r2 清醒态 RTC 3 秒 alarm IRQ 增加 1，结束清空。
- r2 devices-1 返回成功，耗时 5.3163 秒，success 增加 1，fail 与各阶段错误增量全零。探针注册/注销已实机通过，未见新的 PHY 误初始化 WARN。此测试停在 devices，不覆盖 late/noirq。
- 末次清理实读：watchdog inactive、keep_s2idle_once=N、pm_callbacks=N、pm_test none、console_suspend=Y、RTC wakealarm 空。SSC 与 IIO proxy 均 active、NRestarts=0；屏幕在末次读取时为 Off。
- 自检窗口 DDR 为 1708 MHz 5.748 秒、2092 MHz 0.064 秒；AOSD、CXSD、DDR 深睡计数无增加。不能当作真实睡眠或待机功耗验收。
- r2 initial_votes 再次显示 synced=1、14 个 provider、120 节点 init_avg/init_peak 全零。只排除软件聚合仍保留初始化 floor；icc_sync_state() 清零后仍忽略 p->set(n,n) 返回值，所以不能排除提交失败留下固件旧票，也不能证明其他处理器撤票。本机尚无该次提交实际失败的证据。
- PCIe 实际仍为 Gen3 x1，原生 OPP 中已有 x1 档，但请求仍为 1969000 kB/s 的 x2 档。DDR1708 未解决。

## 挂起与功耗未完成项

跨硬复位的日志留存仍需安全验证。反解和安卓只读参数确认，旧镜像已经有标准 ramoops 区域 0x240000@0x880000000，console 0x40000、pmsg 0x200000、record 0、mem_type 0、no-map。本轮没有修改打包器或保留内存布局。新探针实机可注册，不代表最后一条 PMCB 已经能跨 PS_HOLD 取回。未盲目重跑 platform，没有真实 s2idle、硬件电源键或拔线功耗结果。

详细静态记录在 out/port74/native38/validation/static-findings.md：

- QMP PHY 挂 GCC_USB3_PHY_GDSC，控制器挂 GCC_USB30_PRIM_GDSC；AUX 寄存器属 USB30 组。额外域依赖缺硬件证据，未改父域或常开资源。
- ath12k suspend_late 在 host suspend_noirq 前，恢复顺序反向；MHI 有 AH OFF/INIT_DONE 门控，进入挂起不等于确实停过 MHI。所查 GDSC/RPMh 回调无直接 PS_HOLD 写，不能凭复位方式归因。
- 既有补丁 57 风险：链路保留时，OPP 分支在 s2idle 撤两路径，而旧 ICC 分支保留最低 mem 票。未证明它导致硬复位，已向用户报告，未在本轮改供电/带宽策略。
- ACV bit0 是随 EBI bucket 非零开启的开关；MC0 keepalive 的 1 是零票时 AMC/WAKE 最小编码，不能解释为 1708 MHz。带宽仍按 cmd-db unit/width、vote_scale 换算；DDR MHz 来自固件统计字段，工具没有带宽转频率的步骤。
- PCIe 更新 OPP 仅在 probe/host resume，未接后续链路降宽事件。需原生事件驱动更新；未写死减半、未加轮询、未改 ICC tag。
- hci_qca 时钟空钩子位于 ibs_lock 内，不能直接调用睡眠型 PM。GENI startup 引用、RX wake、重启 RX 和 IBS 首字节保护需一起补；未强关 UART。蓝牙与 Wi-Fi 待机撤票未完成。

## 构建故障与首版记录

首版镜像 native38/boot/boot-denial-74-77ee011d.img，30076928 字节，SHA256 77ee011ded08642dfba2bdf182a8f0c12c8c5b40547136c200e55ba5081a1d8d。首版基线和1188模块匹配、145/145只读零写均通过，九类传感器样本见 native38/live/sensors38.log。不得把首版样本数当作 r2 复验。

首版 devices 在写 pm_callbacks 时返回 ENOSYS，尚未写 /sys/power/state。根因 CONFIG_TRACEPOINTS=n，编入了注册空桩，finally 清理完成。r2 第一次仅 select TRACEPOINTS，又在 modpost 缺 trace_event_* / perf_trace_* 符号；未打包、未重启手机。最后改用 TRACING 原生依赖链，完成上述验收。失败日志保存在 r2/validation/full-tracepoints-only-failed.log。

本轮曾误认为缺 ramoops 节点；反解确认旧镜像已有正确配置后，重复修改已撤销。重复属性候选在 native38/superseded，未引导。DP/ICC 等原始源码备份与生成脚本位于 native38/validation/original、edited、patches.py；不要用新生成树覆盖 original。

## 下一步

先验证跨复位 PMCB 日志可取回，再结合 PCIe 链路保留撤票风险定位 late/noirq。满足条件后按 devices → platform → 短时 RTC 真实 s2idle 推进；禁止直接跳到 platform 或 deep。另查 sync_state 提交错误、MC0/ACV 固件约束和 PCIe 链路事件 OPP 更新，补蓝牙 RX 唤醒与首字节保护。

复现命令：

    bash tools/oneplus13/build-linux-7.4.sh --components
    bash tools/oneplus13/build-linux-7.4.sh --full
    bash tools/oneplus13/verify-linux-7.4.sh out/oneplus13-7.4/build.nUdqZHjj
    TMPDIR="$PWD/test-work" python3 -B -m unittest discover -s tests -v
    node out/port74/native22/check-page.js

没有提交或推送。
