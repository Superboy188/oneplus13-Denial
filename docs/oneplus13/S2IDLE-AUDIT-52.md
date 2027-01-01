# #52：USB 两路供电名称单项对照

2027-01-01，Asia/Shanghai。用户批准的单项实验已完成：撤回 #51 的 MXC 临时睡眠票，仅对齐 USB QMP 两路 supply。唯一一次请求 6 秒的 RTC 真实 s2idle 后仍复位到安卓。已停测，不重试、不再引导。单线程，无子代理。

证据根：out/port74/native52/。最终手机在原厂安卓。不能宣称睡满、RTC 正常唤醒或深睡恢复成功；进度不加分。

## 改动与离线验收

- series 撤出 73-mxc-sleep-control.patch；verify 撤掉 MXC 实验必验入口。补丁本体和离线回归工具保留。构建后的 rpmhpd.c 与 #51 保存的实验前源码逐字节一致，原有 ACTIVE/WAKE 和 GFX 基线行为保留。
- sm8750-oneplus-dodge.dts：vdda-phy 改为 L2D，vdda-pll 改为 L3G。六份构建 DTB 逐属性对比 #51，每份都只有这两处引用改变；节点集合、保留内存和其余属性一致。未改电压范围、PHY 父域、GDSC flags 或用户态。
- 新增 check-usb-supply-names.py 并接入 verify：核对 DT 引用、电压范围、允许负载设置；提取实际内核 C，执行 LDO 模式、30mA 边界、共享负载、bulk_disable 顺序及失败回滚测试，并模拟两种异步 enable 完成顺序。使用 UBSan。bulk_enable 不保证两路上电先后。
- 新增 4 项 native52 单测。全量测试发现旧 native51 测试在仓库内 TMPDIR 被 Git 路径作用域漏应用补丁；用 GIT_CEILING_DIRECTORIES 隔离后重跑全量通过。首次失败日志保留为 unittest-initial.log，没有修改实验内核来迁就测试。

| 验收 | 结果 |
| --- | --- |
| --components、--full、显式 verify-linux-7.4.sh | 全部通过 |
| 全量 unittest | 1250 项，33 跳过，零错误、零失败，110.749 秒 |
| check-page.js | 通过；文档更新后复查 |
| 配置、模块、根镜像 | 配置不变，1188 模块逐字节不变，根镜像不变 |
| 打包与反解 | header/chosen、newc 所有者/权限、RAM 安全门和模块通过 |
| Overlay 合并反解 | slot A、slot B、原厂镜像各 6，共 18/18；全部检查两路 supply 和保护节点 |
| 源输入 | 240 条构建输入哈希通过；另有 SOURCE-SHA256SUMS |

镜像：boot-denial-74-0e0c660f.img，SHA256：0e0c660f6741d85c9ef1f2f4b3ce352449c9157b39066c94ec7db39028c2daf7。

根镜像：1,402,662,912 字节，SHA256：9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5。

## 预检与常规运行

安卓预检 boot_id：793bdbba-b2a8-45c4-90c9-aa754781029d，系统 PJZ110_17.0.2.300(CN01)，电量 100%、21.7°C、RTC alarm 空。独立 live52、HTTP 8017：HEAD、首尾 Range、完整 GET 哈希通过；手机随后也完整取回根镜像，服务日志记录 1,402,662,912 字节。

一次 adb reboot bootloader、一次 fastboot boot；没有 flash。native52 boot_id：380026ba-2c1e-4049-b5e0-e2ea4272749a。RAM 启动重新生成 SSH host key，沿用旧记录曾导致首次连接拒绝；改用 live52 独立 known_hosts 后安全门通过，未重启。

安全基线和 devices/platform 各次收尾均确认：145/145 UFS 节点只读，写入/丢弃统计零，UFS/persist 未挂载，RAM overlay、/run tmpfs，iris 加载绑定，马达禁用。1188 模块逐 SHA256 匹配，loop0 根镜像哈希正确，在线 DT supply 正确，日志没有 MXC #51 sleep floor。Wi-Fi 接口绑定联网通过；清醒 RTC 6 秒闹钟 IRQ +1。

USB 清醒枚举状态 configured，USB SSH、完整只读镜像传输、两级回环后 USB 重连收证均成功。软件供电快照显示 L2D 为 idle、USB vdda-phy 负载 21.8mA；L3G 为 normal、USB vdda-pll 负载 36mA，另有共享消费者。本次常规运行未见供电修正新增异常；没有验收长期功耗、吞吐、host/OTG 或真实睡眠后的 USB 恢复。

| 阶段 | 实测 | 结果 |
| --- | --- | --- |
| devices | 5.324766 秒 | success +1、fail +0，各失败项 +0；之后 145/145 只读零写 |
| platform | 6.598112 秒 | success +1、fail +0，各失败项 +0；之后 145/145 只读零写 |
| 真实 none，RTC 请求 6 秒 | 仅一次，无完整返回 | 用户观察到安卓重启；随后 ADB 只读确认 |

两级 pm_test 的 AOSD/CXSD/DDR count 与 ticks 增量均为 0，不计深睡。DDR 分频驻留统计另有变化，不能和深睡计数混为一谈。

## 真实试验边界与结果

真实试验采用主线原生停狗/恢复；keep_s2idle_once 始终 N，不启用睡眠保活。进入 PM 前打开 32 秒 watchdog，最终进入睡眠的硬件停狗/TCS/PSCI 尾部没有取回，不能伪造停狗成功或最终固件票确认。

准备时熄屏，USB 数据软断开；物理线仍连接并供电。245.746 秒 USB 软件快照：UDC not attached，a600000.usb runtime suspended，USB online=1、SDP、约 4.929V/494mA（供电接口读数，不是整机功耗）。两路 USB QMP consumer 的 enable count 均 0，21.8/36mA 负载显示为未启用贡献；L2D use_count=0，L3G use_count=1、存在其他消费者，两路均 idle。不能把软断开称作拔线或电池独供，也不能把缓存模式当作最终固件硬件读回。

八核在线、八个 state1 全启用，QoS=2147483647、无持有者，flush_only_once/active=N，无 system veto。246.351793 秒睡前快照的 AOSD/CXSD/DDR count/ticks 均 0。准备状态、USB/负载、idle、电源快照先取回主机并保存 real52-host-receipt.json，才发 RAM 回执放行唯一真实试验。70 秒观察未完整返回即封口；用户随后明确报告又重启安卓。没有第二次额度。

安卓只读确认新 boot_id：60b97000-2e77-496a-a6ec-2d951c5c10ad；/proc/last_boot_reason 为 hard_reset;Boot RTC_ALARM。PMIC 两个 SDAM 窗口解析到 PS_HOLD/HARD_RESET，25 个完整槽、33 个缺口，不能据此认定 AOP/TZ/HYP 中的发起者。

取回 196340 字节 pstore，SHA256：4e14820a2e592437da7c751adfc4e0184c9c88df1dff2873fd9713583a614cd7。内容损坏；可辨上下文主要是约 179—180 秒的 platform 回环，早于 246.35 秒真实试验前快照，不能用于证明真实 none 的最后路径。以 acceptance-summary.json 和原始文件哈希为核对依据。

真实试验后的深睡增量、Wi-Fi 恢复、USB 恢复和 native 最终只读零写验收均未知，JSON 保留 null。睡前 0 不能冒充睡后增量 0；安卓系统自身活动也不能归为 native 写入。

## 停测后的离线定性与下一候选

已运行 audit/offline52.py，报告 offline-qualitative-report.json；输入均为本地原厂镜像、冻结 DT/源码和本轮构建源码，没有获取或改写手机分区。

1. 三个实地址逐一确认：PCIe PHY 0x16c000、UFS memory PHY 0x19e000、USB3 PHY 0x150018。原厂启用节点均挂 MX；native52 经 GCC 挂 CX。不是 UFS 主控制域 0x177004，也不是 USB controller 域 0x139004。
2. 原厂 gdsc-regulator 在切换 HW/SW 控制前锁父供电；父 supply 未启用则拒绝寄存器访问，注释明确说明硬件可能门控寄存器访问。主线绑定只列一个 CX；gdsc_add_subdomain_list 会把 GCC 全部父域加到全部六个 GDSC，不能整 GCC 补 MX。
3. 新核实的实现约束：主线 gdsc_register 先调用 gdsc_init，后建父子关系；gdsc_init 第一阶段就写控制寄存器。只在后面赋 parent 不能保证初始化访问安全。下一实现必须在 init 前获取并临时打开选中的外部父域，完成关联后平衡引用；处理 probe defer、部分初始化、加边/注册 provider 失败和 remove 的完整回滚。
4. aop_config 在 ELF LOAD 边界内找到同布局相邻指针对：vrm.mx/smpf8、vrm.cx/smpj1、vrm.mxc/smpi6、vrm.lcx/smpi5、vrm.lmx/ldoj3。结构布局属于离线推断，证明名称/物理资源对不同，尚未解出依赖表或最低睡眠电压；不能把 MXC 留票当成 MX 依赖修复。
5. devcfg 在 0x1150、0x6c78 有边界自洽的 DAL 属性表；0x9204 的命名标量记录指向 enable_usb，值为 1。尚未解析所属设备及固件运行时选择，不能视为全局 USB 睡眠许可。没有得到足以设定 MX/CX 睡眠阈值的已验证配置；没有从字符串缺失推导“没有约束”。

精准下一候选：**以标准 genpd 建立三个 PHY GDSC 的逐域 MX 父依赖，另外三个域继续 CX**。需要先审查绑定、选择映射和初始化/回滚设计，再实现和完整离线验证。MX 只随依赖需求供电；不追加固定 corner、整 GCC 常驻 MX、用户态服务、兼容层或 GDSC flags 改动。这可能改变 MX 的活动时长和功耗、影响 UFS/USB/PCIe 初始化，必须先说明并由用户判断；本轮没有应用或上机授权。

这仍是最高优先候选，**不是已证实根因**。没有取回最终倒序访问、PSCI/TCS 或固件断言；本轮只排除“仅对齐 USB 两路名称即可解决复位”的假设。

## 封口

live52 的 session-tests-closed.json、session-ended.json 已保存，HTTP 服务已发停止标记。未刷写/写手机分区、未写 NFC NVM、未启用马达、未解绑/卸载 qcom-iris、未用 PM_TRACE_RTC/deep、未 push。手机留在原厂安卓；用户已有未提交修改保留。
