# OnePlus 13 主线 7.4 交接 #43

2026-12-31，Asia/Shanghai。**新native43已临时引导；devices通过，platform和8秒RTC均完成noirq停链路/撤票/重建且未复位。但根端口GPIO104/IRQ225提前唤醒，platform未停满5秒，RTC没真正入睡；完整platform和深睡均未验收。已结束本轮睡眠测试。**

## 接手状态

- 手机仍在native43 RAM Linux，boot_id=f9cf84a2-4e0a-4a68-a9d7-950f34c7db09，非安卓。最终USB公钥guard通过，Wi-Fi实网恢复；未发起返回安卓或其他重启。新操作前重验身份。
- live43/session-tests-closed.json已写入；devices/platform/none各一次均已消费，禁止在live43重做。accept.py已拒绝新的stage，仍可只读采集。初始过宽的platform-passed标记已改名platform-passed-initially-reported，复核结果另存platform-short-return-reviewed.json。
- 单线程，无子代理、commit、push。前序未提交修改全部保留。无刷写/写手机分区、NFC NVM、马达启用、iris卸载/解绑、PM_TRACE_RTC、deep。无新增发行版依赖或用户态改动。桌面系统挂起继续禁用。

## 补丁和测试

69-pcie-qcom-sm8750-suspend-poweroff.patch加入series：标准SoC cfg选项，仅qcom,pcie-sm8750启用pp.suspend_poweroff；已有DT compatible不变，其他SoC与firmware-managed不变。沿用DWC PME/L2/stop_link/host_deinit，再QCOM撤OPP，交genpd；恢复host_init/setup/train。没有按机型硬编码寄存器。

broken_l1ss_resume是端点上下文不可靠声明，ath12k不直接读取；WCN7860使用共享PCI PM的late/early断电重建，不能仅凭标志推断无线恢复。详细核对在audit/pcie-policy.md。

新增check-pcie-poweroff.py、tests/pcie_poweroff.c、test_oneplus13_native43.py，接verify。直接抽取DWC/QCOM/genpd六个实际C函数，22组UBSan场景含停链路/撤票/重建、PME/L2、失败回滚/重试和其他平台负对照。Python从校验归档顺序打全链补丁。硬件/PCI D3和单域拓扑用桩，不作为物理因果证明。

--components、--full、显式verify-linux-7.4.sh全部通过。全量unittest **1227项，1194通过、33跳过、零失败**。check-page.js通过，99项功能数量和评分未提高；见validation/。

已报告未扩大修改：重建失败可能保留最大OPP；独立ICC分支仍有错误覆盖/回滚缺口（本机走OPP）；本轮L2等待有约10ms超时，沿用DWC既有非致命策略。普通路径代价还包括无线重关联慢。

## 镜像冻结和引导

out/port74/native43/boot/boot-denial-74-3ee5844e.img，31993856字节：

    3ee5844e189a517f173174b4df91692d0d1dd7e61231d835141ee2f2e1caf9cb

artifacts是本轮新构建的冻结产物。反解kernel匹配；ramdisk、1188模块、校准DTB与旧镜像一致，newc权限、三套共18个overlay保护验证通过。rootfs原样复用native41，1402662912字节，SHA256=9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5；SSC不重建。

安卓预检同机<设备序列号已脱敏>/PJZ110，boot_id=91ee90f9-fde4-45d7-a374-8600d2193e49。独立live43仅复制脚本，不复用known_hosts或已消费标记；HTTP8017 HEAD、首尾Range、完整GET/hash通过，正常adb reboot bootloader，仅fastboot boot。安卓到bootloader12.670秒，boot到SSH guard22.234秒；手机HTTP GET约7.627秒。服务已停，Windows PID20484与8017监听均确认消失。

基线1188模块逐个hash匹配、loop0根镜像匹配，九类传感器样本[55, 47, 10, 13, 2, 7, 7, 1, 5]，SSC/IIO/蓝牙/NM基线零重启。用户在桌面连Wi-Fi，挂起前接口绑定HTTP/HTTPS200。清醒RTC3秒alarm通过，不算睡眠。

## 唯一devices、platform和RTC

- devices：5.378073秒，success+1、fail+0、各阶段错误零，Wi-Fi返回实网通过。
- 主机20:22:30.608（Asia/Shanghai）写platform-attempt后发起单次platform。完整noirq进入/恢复，link stopped=1, OPP release=0；恢复Gen3 x2，RC noirq367.523ms、整个noirq373.225ms；guard通过，未复位。
- **platform等待不完整**：IRQ225在RC停链路前已触发。日志打印“等5秒”后立即恢复；suspend_test循环因pm_wakeup_pending跳过停留。内核success+1与初始测试器pass=true只说明回调返回，不够报完整platform通过。初始日志和失败的首次联网观察均保留。
- Wi-Fi在platform返回后约28.240秒自动重关联，稍后接口绑定HTTP/HTTPS200；未手动reconnect、重启服务或卸载模块。最初NM显示连接而iw未关联，是过渡状态。
- 唯一8秒RTC：376.603912进入、376.795323被IRQ225提前唤醒，378.051770返回，总约1.447751秒；boottime-monotonic约0，测试器pass=false，wake_actions=0000:00:00.0:wakeup。RTC未到期，**没有可报告的真实睡眠/RTC唤醒耗时**。RC noirq恢复365.329ms。
- RTC前后AOSD/CXSD/DDR count与sleep ticks增量均0；DDR LPM各模式count增量均0。不把活跃DDR驻留ticks变化当深睡。最终Wi-Fi再次接口绑定HTTP/HTTPS成功。

## 新定位与下一步

详见NOIRQ-AUDIT-43.md和audit/wake43.md。IRQ225=msmgpio/hwirq104/level，根端口wakeup enabled而endpoint disabled。PCI OF标准路径从wake-gpios注册专用wakeIRQ并默认启用。冻结DT和现有源码使用GPIO104 **ACTIVE_HIGH**，同时bias-pull-up；极性存在疑点，已第一时间报告，尚未对照原厂/ACK和失败瞬间电平，不能擅自改成ACTIVE_LOW或直接屏蔽IRQ。

下一步先只读核对原厂极性/电平，再设计正确GPIO极性或完整停链路下的系统wake策略，并保留runtime wake语义；不按机型写寄存器、不全局禁止PCIe wake。当前未改任何wake/IRQ/DT策略，没有第二次platform/RTC。物理电源键测试准备在audit/power-key-next.md，需先解决提前唤醒再配合；本轮未测试实体按键唤醒。

本次未触发“platform仍复位”分支，因此未追加UFS/USB GDSC补丁；本次其noirq回调均返回。两次安全noirq往返不能证明前轮复位唯一根因、完整停留稳定或深睡稳定。跨复位pstore可靠性也没有新结论。

## 最终安全与证据

RTC返回后最终guard全通过：145/145 UFS只读零写/丢弃，六盘零写，无UFS/persist挂载，RAM overlay，马达disabled，iris保持加载绑定。watchdog inactive、keep_s2idle_once=N、pm_callbacks=N、pm_test none、console_suspend=Y、RTC alarm空。session-tests-closed记录内核仍运行。

platform前同映射vmap快照3526/3526条PMCB完整、控制字符零，明确非原子。复制主机脚本时误替换日志签名常量，被预检拦住，核对真实头并修正后才发起platform；镜像和手机未改，脚本失败日志保留。首次联网观察失败后只重取状态，没有重跑platform。

证据入口：acceptance-summary.json、EVIDENCE-SHA256SUMS、IMAGE-SHA256SUMS、validation/source-SHA256SUMS。live43保存原始pm38/dmesg/power前后快照、IRQ、Wi-Fi与各guard；audit保存补丁前/期望源码、源码指纹、冻结DT和wake-gpios解码。
