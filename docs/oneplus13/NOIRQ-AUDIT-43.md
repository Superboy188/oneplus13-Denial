# #43：停链路策略实机与提前唤醒

2026-12-31，Asia/Shanghai。本轮没有复位；两次完整 noirq 回调返回，真实深睡仍未通过。

## 能确认的变化

69 号补丁只在标准 qcom_pcie_cfg / qcom,pcie-sm8750 匹配中启用 DWC suspend_poweroff，沿用 ops_1_9_0。DT、寄存器和用户态未改；其他 QCOM SoC 保持原行为。原先缺口与新控制流见 HANDOFF-43 和 native43/audit/pcie-policy.md。

22 组实际 C 故障注入验证 stop_link -> host_deinit -> OPP release -> genpd off；恢复沿最大 OPP -> host_init -> setup/train -> 恢复 IRQ/协商票。覆盖 PME/L2、已掉链、撤票失败回滚、重建各阶段失败重试、回滚失败及其他平台负对照。硬件/PCI D3 与单域拓扑仍是桩。

broken_l1ss_resume 已存在，但 ath12k 不读这个 API。WCN7860 用共享 ath12k PCI PM，普通挂起经 mac80211 停硬件，late 断电，控制器 noirq 重建后 endpoint early 重新上电。实机保留模块与 NM，用户连接普通 Wi-Fi，未做隔离卸载。

## 平台往返与 RTC 边界

devices 5.378秒，success+1、fail+0。platform 完成所有 noirq 回调：RC 停链路/撤票成功；恢复 Gen3 x2，RC365–368ms，endpoint 早期恢复成功。Wi-Fi 约28秒后自动重关联，接口绑定 HTTP/HTTPS 200。L2 等待出现原生10ms超时，当前 DWC 按既有非致命策略继续。最终未重启服务或手动 reconnect。

**不能宣称完整 platform 通过**：IRQ225在244.444007已触发，早于RC noirq；打印等待5秒后约0.1ms已开始恢复。suspend.c:suspend_test 的循环要求 !pm_wakeup_pending()，因此实际停留被略过。测试器最初只看 success/错误计数而报 pass=true，已根据原始日志纠正；初始标记改名保留，交接以复核结论为准。

唯一一次8秒RTC尝试：376.603912进入，376.795323同IRQ提前触发，376.808585才进入RC noirq，378.051770已返回；测试器明确pass=false。wake_irq=225，actions=0000:00:00.0:wakeup，RTC未到期；没有可验收的真实睡眠或RTC唤醒耗时。AOSD/CXSD/DDR计数和睡眠时长增量均0；DDR LPM各模式count增量也0。不把内核success计数当深睡证据。

## 当前定位

标准只读 IRQ 接口确认 IRQ225=msmgpio/hwirq104/level；根端口wakeup enabled，endpoint disabled。PCI OF 核心从根端口wake-gpios注册专用wake IRQ并默认启用设备唤醒；因此只禁用endpoint不足以消除此源。

冻结DT及现有源码配置GPIO104 ACTIVE_HIGH，pinctrl同时bias-pull-up，存在明确极性疑点，已报告用户。标准PCI路径按这个极性配置高电平触发。尚未对照原厂定义、失败瞬间电平或线路连接，不直接推断改成ACTIVE_LOW一定正确。

下一步优先只读核对原厂/ACK极性和GPIO电平，再决定正确极性或完整停链路时的系统wake策略，保留runtime wake语义；不全局禁用PCIe唤醒。当前未改DT/GPIO/IRQ/wakeup策略，也未重复platform或RTC。根端口触发在host停链路前，不能把它叫做“关域后硬件故障”。

本轮没有触发“platform仍复位”的分支，因此没有为UFS/USB GDSC追加补丁；相关noirq回调在本次正常日志中均返回。两次往返也不能证明前几轮复位的唯一因果或长期深睡稳定。

## 证据和安全

out/port74/native43/acceptance-summary.json、EVIDENCE-SHA256SUMS；live43原始pm38-*日志、前后power快照、dmesg38-*、irq225-final.log、最终guard/Wi-Fi；audit/{actual-dt.json,wake-gpios.json,wake43.md,source-sha256.json}。

RTC返回后145/145只读零写/丢弃，6盘零写，无UFS/persist挂载，RAM overlay，马达disabled、iris绑定加载；watchdog inactive，one-shot=N，pm_callbacks=N，pm_test none，RTC alarm空，console_suspend=Y。HTTP8017服务已停，PID与监听均确认消失。跨复位pstore可靠性没有新增结论。
