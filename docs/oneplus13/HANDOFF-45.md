# OnePlus 13 主线 7.4 交接 #45

2026-12-31，Asia/Shanghai。单线程，无子代理。**离线核查和只读诊断完成；devices/platform通过。唯一8秒RTC真正s2idle仍未返回，用户短按电源键也不亮屏，随后复位回安卓。本轮没有证实根因，没有修复验收，不得重试本会话。**

## 已确认的边界

- 原厂vendor_boot/DTBO与冻结树核对完成。RTC与PON电源键经SPMI汇总到PDC pin1→SPI746/GIC INTID778，CPU/cluster/system PSCI参数为4/0x01000054/0x0200c354，与原厂一致。APSS RSC CONTROL_TCS=0；未找到可定罪的路由、参数或刷票代码缺陷。详细证据见S2IDLE-AUDIT-45.md及native45/audit。
- 实机PDC版本3.8、mode0，清醒时使能首word=00000002；IRQ20父链PDC hwirq1/GIC hwirq0x30a正确。**这只证明清醒时pin1已使能，不证明全核s2idle后的掩码或唤醒穿透。**
- 清醒时用户短按一次电源键，IRQ22计数0→2，共用中断链在清醒时可用。唯一睡眠中用户另短按一次后屏幕未恢复；不能据此断言CPU必定已进入深睡或PDC必定故障。
- 首次清醒3秒RTC固定等4秒检查失败，IRQ仍0；失败日志保留，原因未定性。随后只进行一次带寄存器与RTC trace的清醒8秒诊断：deadline30159231写入6240..6243读回一致，6246=0x80；RTC IRQ21从0→1，触发后自动清使能，确认清醒闹钟可用。没有把最初失败删除或伪写通过。

## 新增补丁与离线验证

70-s2idle-readonly-diagnostics.patch默认关闭，提供PDC debugfs0400和snapshot参数0600，通过原生PSCI tracepoint采集各CPU首次/首次冻结入口掩码，新增RPMh flush入口与返回tracepoint。用户已同意其MMIO/trace开销。CONFIG_FTRACE=y但FUNCTION_TRACER未启用，GENERIC_IRQ_DEBUGFS=y。未改IRQ路由、PSCI参数、RPMh票或根镜像。RAM样本不能保证冷复位后保留；本次复位确实未能取回。

components、full、显式verify-linux-7.4.sh通过；全量1236单测，1203通过、33跳过、零失败；check-page通过。实际PDC C覆盖492单路/全关场景及全开/首次/冻结/退出，实际rpmh_flush C覆盖7分支；另有DT父节点/管脚/极性/映射/参数负控及保存日志parser负控。标准邮件头副本checkpatch零错误零警告；仓库既有原始patch头会报元数据错误。两次初始生成/编译错误均已修复，initial日志保留。

镜像out/port74/native45/boot/boot-denial-74-560186d7.img，SHA256=560186d795f5eca42870ba7e3022c8e15c102a027f8668baa07430f81e0630df。反解18/18 Overlay、1188模块通过；DTB与native44逐字节相同，内核/模块因诊断配置改变；ramdisk除模块包外相同。rootfs原样，SHA256=9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5。

## 本次实机结果

独立live45目录、known_hosts和消费标记。HTTP8017的HEAD、首尾Range、完整GET/hash通过；首轮主机80秒总上限打断完整GET，保留失败说明，放宽后通过。临时服务已发停止标记并核验端口关闭。一次adb reboot bootloader耗时12.909秒；唯一fastboot boot至新SSH guard24.050秒，native boot_id=ba15fbf2-dba5-4cd2-aa33-f53339f33935。

145/145 UFS只读零写/丢弃、6盘零写、无UFS/persist挂载、RAM overlay、iris保持加载绑定、马达disabled均通过；1188模块逐hash和loop0根镜像hash通过。九类传感器样本[49,46,10,13,2,7,7,1,5]。Wi-Fi配置仅写/run，接口绑定HTTP/HTTPS通过。

- devices总5.333488秒；完整等待5.114051秒，success+1/fail+0。
- platform总6.558272秒，完整等待5.099986秒，success+1/fail+0。IRQ225在恢复开始约171ms后触发，没有提前打断等待。两阶段返回后Wi-Fi自动恢复，最终guard仍零写。
- platform AOSD/CXSD/DDR count和sleep ticks均0，pm_test不作深睡；DDR频率驻留等其他活动计数另见diff，不能统称所有DDR数值都为零。
- 唯一none/8秒RTC attempt已消费，设置32秒watchdog，PDC清醒pin1使能复核后才开启诊断。未取回RESULT；用户按约定短按一次电源键仍未亮屏，随后明确确认复位至安卓。没有第二次真正睡眠。
- Android同机PJZ110，boot_id=5a1ebc5b-d1b7-4d00-979c-efc0d1d63a9a；pstore为空、无last_kmsg，bootreason=bootloader。不能由此认定看门狗或32秒睡眠。未取回Linux尾日志、前后power快照、全核入口PDC样本及RPMh trace，因此它们均未知，不能填0或通过。最终native guard无法补采；最后安全guard在none发起前通过。

## 收尾与下一轮

live45/session-ended.json和session-tests-closed.json已封闭；devices/platform/none各一次，不复用消费标记。手机留在安卓，无待执行睡眠或自动重启。HTTP已停止。诊断/trace/RTC/watchdog所在RAM内核已随复位消失，未往安卓装入工具。

下一轮首先解决最后入口证据跨复位丢失的问题：设计默认关闭、最小开销的已有ramoops RAM保留记录或可用串口取证，捕获冻结后最后CPU的PDC掩码、实际PSCI状态、RPMh结果及返回边界；先离线验证，不直接再来一轮RTC。清醒PDC使能和清醒电源键成功不足以排除睡眠路由问题，电源键救不回也不足以区分固件入睡与恢复卡死。最初3秒RTC失败单独保留为异常。

原有04-platform.patch固定MXC清醒票/GFX同步跳过及6.18脚本LDOB11策略已向用户报告，本轮未改；6.18目录没有完整common/soc源码，不声称逐行审阅缺失文件。未新增用户态常驻组件或发行版依赖。

硬纪律：无子代理；不刷写/写手机分区、不写NFC NVM、不启马达、不卸载/解绑iris、不PM_TRACE_RTC、不deep、不push。工作区其他未提交修改保留。证据入口out/port74/native45/{acceptance-summary.json,IMAGE-SHA256SUMS,EVIDENCE-SHA256SUMS}，私有资料不入Git。
