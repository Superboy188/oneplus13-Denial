# OnePlus 13 主线 7.4 交接 #51

2027-01-01，Asia/Shanghai。单线程，无子代理。用户批准的MXC单项实验已完成：睡眠最低票level384/corner7，devices和platform通过，唯一一次6秒RTC真实s2idle后仍硬复位回安卓。已停测、未重试。详见[S2IDLE-AUDIT-51.md](S2IDLE-AUDIT-51.md)，证据根out/port74/native51/。

## 当前可直接使用的结果

- native51镜像boot-denial-74-9d14709b.img，SHA256 9d14709bc1ff4255ebecd3e01fd4e1255412bd4babffb1f82379b1cf7b538c79。仅内建rpmhpd加MXC睡眠票，按cmd-db查level，不硬编码corner；保留更高消费者票及原ACTIVE/WAKE。USB、PHY、GFX、DT、rootfs、1188模块全未改。
- --components、--full、verify、全量1246 unittest（33跳过、零失败）、check-page均通过；打包反解和18次overlay检查通过。真实C的MXC聚合边界测试已接入verify。
- 安卓只读预检后，一次reboot bootloader、一次fastboot boot；独立live51和HTTP8017预检/完整传输。native boot_id ff7e8692-778b-487e-a60c-46f2a589e293；内核日志直接确认level384/corner7。
- 安全基线及devices/platform之后均145/145只读、零写/零discard，1188模块逐hash匹配，iris始终加载绑定，马达禁用，Wi-Fi基线联网及清醒RTC通过。devices 5.337592秒、platform 6.596331秒，均无回调失败。
- 真实试验采用主线原生停狗，不启用keep-s2idle；默认QoS、八个state1启用、无flush-only/system veto。157.5055秒的睡前快照和准备状态先收回主机后才放行，只有一次额度。最终PSCI/TCS/停狗执行尾部仍没有取回，不能冒充硬件确认。
- 新安卓boot_id 793bdbba-b2a8-45c4-90c9-aa754781029d；hard_reset;Boot RTC_ALARM，PON最新组再次出现PS_HOLD/HARD_RESET。排除“只补MXC睡眠0即可解决”的单项假设，不等于排除所有MXC固件问题。
- 这次取得196340字节pstore，但内容损坏，主要仍是90—96秒platform上下文，不能用作157秒后真实试验尾部。真实试验后AOSD/CXSD/DDR增量、Wi-Fi恢复、native最终零写均null，不能填0或宣称深睡成功。

## 下一项精准候选：只对齐USB QMP两路supply名称

冻结vdda-phy=L3G/1.2V、vdda-pll=L2D/.88V，与MTP/QRD相反。新增实证：两路主线LDO都是pmic5_nldo515，HPM阈值30mA；驱动两路负载21.8mA/36mA跨过该门限，实际C四案例+UBSan通过。冻结关闭顺序L2D→L3G，对齐后L3G→L2D，与stock core→vdd一致。其他共享消费者可能掩盖模式差异；最终实际聚合负载未取到，尚非根因实锤。bulk_enable是异步，不能谎称数组顺序保证上电顺序。

具体补丁已放audit/CANDIDATE-usb-supply-names.patch，未应用；独立候选DTB已编译、逐属性对比仅两个supply引用变化。没有新镜像/上机授权。建议下一轮用户只批准这一项：先撤MXC实验票回原基线，再做USB两处对齐，不能叠加GFX或PHY父域。会改变LDO模式贡献/关闭顺序，USB可能失联或再次复位，功耗未知；不追加固定电压或常驻票。完整构建、离线验收后才能另建live52做单次RTC。

73-mxc-sleep-control.patch目前仍在series，仅用于保留本轮可复现实验输入，不是最终电源方案。下轮回基线时需同步撤出series和verify中的MXC诊断必验调用；测试/检查工具和实验补丁本体可留作离线回归。不要直接在73上叠下一项。

另一研究线：三个PHY GDSC原厂父域MX、主线经GCC挂CX。新核实GCC绑定仅一个CX父域，gdsc_add_subdomain_list会把所有父域接到全部六个GDSC；不能整GCC加MX。逐域外部parent映射尚无现成DT接口，需单独设计，未改flags或引入兼容层。

## 收尾状态与纪律

progress.html已据实更新，不提升挂起/深睡分数。acceptance-summary.json、SOURCE-INPUTS、各SHA256SUMS及validation/保留验收；live51已封口，HTTP服务已请求停。手机留在原厂安卓，不在native51。禁止继续复用live51、重试睡眠或实体按键唤醒。

继续严禁子代理、刷写/手机分区写入、NFC NVM写、启用马达、卸载/解绑qcom-iris、PM_TRACE_RTC、deep、擅自push。保留用户大量未提交修改；AGENTS.md原有CRLF/尾空白不动。没有改手机用户态或新增依赖。
