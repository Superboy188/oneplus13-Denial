# #51：MXC 睡眠票单项对照

2027-01-01，Asia/Shanghai。用户已批准一次 MXC 对照；全程单线程、无子代理。唯一一次真实 s2idle 没有返回，随后只读确认手机回到原厂安卓，启动原因为 hard_reset;Boot RTC_ALARM。已停测，没有重试或第二候选上机。

结论：把 MXC 睡眠票从0提高到 level384/corner7，仍不能阻止这条路径的故障。“仅因 MXC 睡眠0而复位、补这一票即可解决”的单项假设不成立。不能据此排除所有 MXC/固件交互，也没有取得 AOP/TZ 根因或本轮最终 PSCI/TCS 执行记录。

## 单变量与离线验收

证据根：out/port74/native51/。新增73-mxc-sleep-control.patch，位于04-platform之后的最终series末尾：保留原ACTIVE/WAKE策略，只给MXC及MXC_AO聚合加level384睡眠最低票。按cmd-db查精确level，不硬编码corner7；查不到就返回-EINVAL且不发票，已有更高消费者票不会被压低。真实回调测试覆盖两个peer、sync前后、消费者开关/高档、坏映射、非本机、其他rail、传输错误，使用UBSan。

这是临时固定睡眠票，可能增加功耗或挡住深睡，不是最终电源依赖修复。原有清醒MXC最高档和GFX sync跳过逻辑均未改变。73仍保留在series作为本轮实验输入；后续不能把它叠加到另一个单项实验，USB候选应先回到#49/#48冻结基线，并同步撤掉verify中的MXC诊断必验入口。测试和补丁本体可保留供离线复核。

| 验收 | 本轮结果 |
| --- | --- |
| --components、--full、verify-linux-7.4.sh | 全部通过，日志独立保存在validation/ |
| 全量unittest | 1246项，33跳过，零失败；不是1246项全部执行 |
| check-page.js | 通过，文档更新后再次检查 |
| 模块/config/全部DTB | 与native48逐字节一致；1188模块无变化 |
| 根镜像 | 冻结9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5 |
| 打包/反解 | header、chosen、initramfs、模块和安全门通过，18次overlay合并反解通过 |
| native51镜像 | boot-denial-74-9d14709b.img，SHA256 9d14709bc1ff4255ebecd3e01fd4e1255412bd4babffb1f82379b1cf7b538c79 |

SOURCE-INPUTS、SOURCE-SHA256SUMS、audit/source-delta.patch和artifact-delta.json记录构建输入及变化。只有内建rpmhpd诊断发生功能变化，USB供电、PHY父域、DT、用户态和保护配置未改。

## 只读预检、临时引导和两级回环

安卓预检为PJZ110_17.0.2.300(CN01)，boot_id 3c6c601b-f52f-41f2-b23d-b8767a80c81e，电量100%、22°C、RTC alarm为空。live51独立HTTP8017完成HEAD、首尾Range、1.4GB完整GET哈希预检；手机取回镜像也有完整传输记录。只做一次adb reboot bootloader和fastboot boot，没有flash操作。到同机fastboot用时12.588秒。

native51 boot_id：ff7e8692-778b-487e-a60c-46f2a589e293。安全门确认RAM overlay、/run tmpfs、145/145 UFS节点只读、写/丢弃计数全零、无UFS/persist挂载、iris加载且绑定、马达禁用。1188模块逐SHA256匹配，loop根镜像哈希正确。14.270756秒的内核日志确认MXC sleep floor level384 corner7。Wi-Fi基线为接口绑定联网通过；清醒RTC六秒测试IRQ+1。

| 阶段 | 实测 | 结果 |
| --- | --- | --- |
| devices | 5.337592秒调试等待，success+1、fail+0，所有分阶段失败增量0 | 通过；随后145/145只读零写 |
| platform | 6.596331秒调试回环，success+1、fail+0，所有分阶段失败增量0 | 通过；随后145/145只读零写 |
| 真实none，RTC请求6秒 | 唯一一次；无完整返回 | 后续确认安卓硬复位启动；没有正常RTC唤醒证据 |

两级pm_test均不计为深睡：AOSD/CXSD/DDR的count和ticks增量均0。睡前最后一次安全门也为145/145只读零写。

## 真实试验的边界与复位证据

采用主线原生停狗/恢复：keep_s2idle_once始终N，驱动正常suspend负责停狗，未启用睡眠期间看门狗保护。进程在进入PM前按既有方式打开32秒watchdog，最终睡眠中的原生stop执行尾部没有取回，不能伪造hypervisor已停的本轮硬件读数。与#49用户锁定的原生停狗口径一致。

准备阶段熄屏、USB soft disconnect并确认runtime suspended；八个state1均启用、八核在线；QoS=2147483647且无人持有；flush_only_once/active均N，没有system veto或CPU/cluster上限。157.505543秒睡前电源快照中AOSD/CXSD/DDR count/ticks均0。准备状态、idle及power快照先由Wi-Fi收回主机，才发RAM回执允许唯一真实睡眠，保存在real51-host-receipt.json。主机和手机均有一次性门；70秒观察结束即关闭测试入口。

随后安卓ADB出现，只读确认新boot_id为793bdbba-b2a8-45c4-90c9-aa754781029d，/proc/last_boot_reason为hard_reset;Boot RTC_ALARM。新安卓PON日志最新一组再次包含PS_HOLD、HARD_RESET和RTC_ALARM。PMIC两bank只读窗口解码仍是24完整槽、34缺口，不能排除未读故障。PSHOLD只是最终复位出口，不能认定AOP/TZ/HYP中的具体发起者。

这次读到了196340字节console-ramoops-0，原始SHA256为5e03d53aa188b1c2b1c6cb4210aec433a9b2e551f7f4a87223c78890cb72096b。大量字符损坏，清楚可辨的上下文主要是90—96秒的platform回环，而真实试验睡前已157.5秒。它不能提供真实none尾部，不能据此宣称DDR retention损坏、PSCI已执行或最终睡眠票确已刷进TCS。/proc/last_kmsg没有补出有效尾部。

真实试验后的深睡count/ticks、Wi-Fi恢复及native最终零写验收均未知，保留null；不能把睡前0当作增量0，也不能把安卓自身存储活动算为native写入。进度不加分。

## 复位后只做的离线核查

### USB供电：已收窄到模式与关闭顺序

冻结USB QMP phy@88e8000的vdda-phy=L3G/1.2V、vdda-pll=L2D/.88V；上游MTP/QRD均相反。stock vdd=L2D/.88V、core=L3G/1.2V。两条rail对应主线PM8550VE的pmic5_nldo515，HPM门限是30000uA。实际get_optimum_mode C函数四案例+UBSan通过。

| USB消费者自身贡献 | 冻结 | 对齐MTP/QRD后 |
| --- | --- | --- |
| L2D负载 | 36000uA，单独足以HPM | 21800uA，单独为LPM |
| L3G负载 | 21800uA，单独为LPM | 36000uA，单独足以HPM |
| bulk_disable关闭顺序 | L2D→L3G | L3G→L2D，与stock的core→vdd一致 |

其他已启用消费者负载会参与聚合，可能掩盖模式差异。未取到最终冻结时两路实际聚合负载/模式，不能宣称当时已经错误进入LPM。还纠正一个容易误读的细节：主线bulk_enable使用异步worker，数组顺序不保证上电先后；不能拿交换数组顺序当上电时序修复。驱动没有按这两个名字重设电压，交换引用也不改变regulator本身的电压范围。

已生成audit/CANDIDATE-usb-supply-names.patch供审查，**未应用到工作树、没有新镜像/新live或上机授权**。在独立DTS末尾覆写这两处、预处理编译，再逐属性对比冻结树：仅两个supply属性变化，节点/保留内存和其余属性一致，见usb-candidate-check.json。下一项建议只做这一项原生DT对齐，先撤MXC诊断，不与GFX或PHY父域混改。代价：会改变两路LDO模式贡献及关闭顺序，USB可能失联，仍可能硬复位；不固定高电压或追加常驻票，实际功耗须测。须另获批准后才完整构建验收和单次RTC验证。

### 三个PHY GDSC：仍有差异，不能粗暴补MX

原厂PCIE PHY 0x16c000、UFS memory PHY 0x19e000、USB3 PHY 0x150018的parent-supply均MX；冻结/7.4 MTP/QRD经GCC挂CX。厂商gdsc-regulator在切换控制模式前锁父供电，父供电关闭则拒绝寄存器访问。这证明存在顺序约束，但本轮没有最终倒序访问证据。

本轮进一步确认SM8750 GCC绑定只允许一个CX父域；即使扩展绑定后给GCC加MX，gdsc_add_subdomain_list也会给全部六个GDSC加这个父域，并非只修三个PHY。现有struct gdsc的parent可覆盖继承，但不是一个可直接填外部DT phandle的现成接口，需要单独设计逐域映射及probe/unwind/remove。没有引入私有供电兼容层、整GCC留MX或改PWRSTS/HW_CTRL/RETAIN_FF标志。该项留作第二条研究线，不自动排队上机。

## 收尾

live51/session-ended.json与session-tests-closed.json已封口，HTTP主机服务已请求停止。当前手机在原厂安卓；无额外boot、挂起或实体按键试验。没有刷写/分区写入、NFC NVM写入、启用马达、解绑/卸载iris、PM_TRACE_RTC、deep或git push。
