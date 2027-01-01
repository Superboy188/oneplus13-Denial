# OnePlus 13 主线 7.4 交接 #48

2026-12-31，Asia/Shanghai。单线程，无子代理。**受保护的 6 秒 RTC 真 s2idle 安全返回；冻结后完整刷票 20 条全部返回 0，随后 PRE_OFF 拒绝关断，没有进入 system PSCI 0x0200c354。尚未证明具体缺票或修好无限制睡眠。本轮只做一次真实睡眠，入口已封闭。**

## 实现

- 71-rpmh-rsc-sync-errors.patch：同步写返回 -ETIMEDOUT，逐层经 tcs_invalidate / rpmh_rsc_invalidate / rpmh_flush 回传；失败停止写票，保留 dirty 和未确认清除的 slots，现有 notifier 返回 NOTIFY_BAD。
- active 同步触发准备均检查返回。失败尚未发出新 trigger，先取消触发/使能并确认清除 CMD_ENABLE，再释放请求。借用 wake TCS 时标 dirty；回滚也失败则保留占用、记录控制器错误，唤醒等待者并快速报错，不重用不确定硬件。这种极端硬件故障需要重新初始化/重启，不是日常睡眠策略。
- IRQ 清理失败脱离请求指针并回传完成错误；同步 read/write/batch 读取错误，异步提交失败释放请求。另修复 flush_batch 早期组失败后可能被后续成功覆盖返回值。
- 72-rpmh-flush-only-diagnostic.patch：默认关闭的 flush_only_once，权限0600；flush_only_active 权限0400。PM prepare 消费开关，PM post 自动解除，整个周期都拒绝 PRE_OFF，防止重试绕过。冻结后首次 flush 强制完整失效重建，诊断失败在该周期内锁存。拦在 psci_pd_power_off 前，不写死 PSCI 参数或电压，不永久限制睡眠。
- trace 保存全部 cache（包括不刷的项）、控制命令/返回、flush 和拒绝边界，之后用本机只读 cmd-db 解码。关闭 trace 不遍历诊断清单；正常错误检查、静态 tracepoint 和关闭态判断仍有极小开销，没有新轮询/常驻或用户态依赖。

## 构建与镜像

components、full、显式 verify-linux-7.4.sh、全量 unittest **1237项（1204通过，33跳过，零失败）**、check-page.js、18/18 overlay反解通过。新增实际 C 函数故障注入覆盖所有 invalidate 失败位置/重试、active与借用wake的准备/回滚/不可恢复清理、IRQ完成错误、开关默认/消费/多次拒绝/恢复/重设。flush C 测试扩为10场景。初版桩编译失败日志保留，成功标准未放宽。

- 镜像：out/port74/native48/boot/boot-denial-74-b4aaaf2a.img
- SHA256：b4aaaf2a121e82b0c745df78371a3ced0796d285963eb8f2aa2c99639a749b14
- 六份DTB、1188个模块文件及ramdisk中的init/用户态文件保持冻结基线；模块归档仅modules.builtin.modinfo因新增参数而改变；根镜像SHA256：9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5。
- native47 经 systemctl reboot --reboot-argument=bootloader 到同机fastboot：6.827秒；唯一一次 fastboot boot 成功。新RAM会话重建SSH host key，独立known_hosts后guard就绪。boot至guard64.835秒含处理旧key拒绝的等待，不是纯内核启动时间。
- native48 boot_id：41b4eaf5-aaf1-4717-bc5a-64722b4de62a。1188模块逐hash、根镜像hash、九类传感器[68,46,10,13,2,7,7,1,5]、Wi-Fi绑定接口HTTP/HTTPS基线通过；清醒6秒RTC预检IRQ+1。

## 唯一一次真实睡眠

全核state1开启，QoS默认2147483647且无fd，pm_test=none，RTC当前秒数加6，watchdog ioctl设置/读回32秒。

- CLOCK_BOOTTIME−CLOCK_MONOTONIC 增量 **6.725152秒**；RTC IRQ21/pm8xxx_rtc_alarm +1；success+1/fail+0；看门狗解除，Wi-Fi自动恢复并通过绑定接口HTTP/HTTPS。
- 冻结区恰一次完整flush：106条cache、20条实际命令，全部cmd-db可解码。硬件writer的send_msg与命令返回事件逐条一致。begin/end frozen=1、ret=0，随后 flush_gate sequence=1 ret=0 frozen=1 veto=1。
- s2idle PSCI：6次CPU 0x4、2次cluster 0x01000054，没有0x0200c354。trace14318/14318，八核overrun/commit overrun/dropped均0。冻结前后存在运行时flush，不能把它们混成最后一组票。
- AOSD/CXSD/DDR主深睡count与ticks增量均0；APSS+20、ADSP+71是整个采样窗口的其他统计，不当作芯片深睡通过。

清醒运行时同一0x0200c354还有84次入口/84次返回；见audit/runtime-comparison.json。冻结前最后一次运行时cache也单独保存，须结合对应票值和冻结条件继续分析。

本次证明这组票在当前代码中写入没有直接卡死/复位。**不等于所有寄存器值都已独立读回认证，也不能宣布历史故障唯一归因于某条PSCI指令。** 剩余重点为system实际关断/恢复、票值和固件要求。详见 [S2IDLE-AUDIT-48.md](S2IDLE-AUDIT-48.md)。

## 收尾

最终guard全通过：145/145只读、全部UFS节点零写/丢弃、六盘零写、无UFS/persist挂载、RAM overlay、iris始终加载绑定、马达disabled。RTC清空，watchdog inactive，keep_s2idle_once=N，pm_test=none；诊断armed/active均N，PDC/pstore callback关闭，trace instance已删。QoS默认且无fd，全核state1开启。HTTP8017停止，监听检查另存。手机留在native48清醒、USB已连、Wi-Fi正常。

**没有关键缺票实锤，没有追加无限制睡眠。** 下一轮对比清醒CX=5/5、MX=2/2与冻结后的0/0，追查ACTIVE撤票及恢复依赖，并核查、EBI/GFX未配对票与firmware/ARC/BCM依赖，不靠抬电压、永久QoS或删除system state试错。MXC清醒最高票、GFX sync_state跳过是沿用的已知策略，未擅改。

证据：out/port74/native48/{acceptance-summary.json,IMAGE-SHA256SUMS,EVIDENCE-SHA256SUMS}；重点audit/{flush-review.json,static-resources.json,stock-remerge.json,votes48.md}及live48/{diag-flush-stop.log,power-diff-flush.json,guard-final.log,cleanup.log}。原厂DT由原始vendor_boot第2项+dtbo第5项重合并，与此前存档逐字节相同。第一次误用其他SoC的第0项被fdtoverlay拒绝，未用于审计。初版桩、SSH旧key和误混运行时样本的解析失败均保留。Wi-Fi私有资料只在out，不入Git。

保留既有未提交工作区。无刷写/分区写入、无NFC NVM写入、无马达、无iris卸载解绑、无PM_TRACE_RTC、无deep、无git push。
