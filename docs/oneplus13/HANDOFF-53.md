# OnePlus 13 主线 7.4 交接 #53

2027-01-01，Asia/Shanghai。单线程，无子代理。本轮按策略转向完成尔海SM8750参考对表，未碰手机。发现多组独立差异且涉及缓存分配代价，停在用户选择单项阶段。没有native53镜像/live53，不允许把旧镜像算本轮构建。

首要候选改为 **LLCC ISLAND1的bonus_ways→res_ways单行修正**，三个PHY挂MX暂缓，GFX固定保票降级。详细差异表在 [S2IDLE-AUDIT-53.md](S2IDLE-AUDIT-53.md)，证据根 out/port74/native53/。

## 直接成果

- 内核参考锁定 yzddmr6/linux-sm8750 e87020348141086978e542fcd9661fbf4359e82a（7.4-rc2）；母项目 c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a 的source.json也锁同一提交。归档、关键raw、提交记录、manifest全在ref-erhai，不进Git，无.git。
- API403改用固定提交归档/raw/页面。内核归档完整，母项目大归档超时，只有部分成功文本；SUSPEND.md与boot_profiles.py有独立固定提交raw，不能声称母项目归档完整。
- 234份源码对比，182相同、52不同或一侧缺失，逐文件记录原始7.4/参考/生成源码哈希及本地补丁归属；另补查GDSC/common。编译参考DTB并生成有效配置：1382 vs1295节点，743项完整配置差异，关键电源配置另存。
- PSCI状态/拓扑、apps_rsc、PDC、rpmhpd节点一致。参考三个PHY也经GCC挂CX，没有改挂MX。cpuidle核心/firmware PSCI相同，domain文件差异在本机已支持OSI的情况下不改变分支。
- 04-platform还有参考没有的全GDSC NO_STAY_ON（sync_state前可关断）、MXC最高档、GFX跳sync、SCM allowlist绕过；本轮仅报告，不擅自撤销。
- 参考缺省fw_devlink=rpm；本机#52实际on+sync_state=timeout；不能说cmdline等价。reserved-memory按板/固件不同，禁止照抄。参考USB QMP供电名仍与#52相反，不能把#52包装成复刻尔海。

## 单项候选与排序

1. **建议只改LLCC_ISLAND1一行。** 本地原7.4仍bonus=0x7fffffff、reserved=0，参考相反。c57b3a3e21be记载同SM8750释放LPASS票后PS_HOLD复位、修正后CXSD/DDR正常的跨机对照。当前参考用Qualcomm作者完整表修复fe4e21aecb0b；中间revert只是为接完整修复，不是取消预留。候选 candidates/llcc-island-only.patch 已备好，未入series；只影响现有LLCC表，无依赖/用户态/固定电源票，但改变缓存共享/预留策略，性能代价未实测。完整表候选llcc-full-settings.patch另存、互斥，不混用；完整版本还改其他切片，单变量归因较弱。
2. SoCCP D3接管：参考有PAS+SMP2P+TCSR D-state与匹配固件，等D3才撤DDR票；本机没有该路径。参考代码警告bootloader D0固件在塌陷恢复时可挂死，但本机状态未知，不能直接搬平板固件。另需本机固件识别/装载方案，未制作改动。
3. GLINK freezable通知队列：68d095c6e8及有序事件/唤醒后续修复；参考已明确修过USB拔线时关钟MMIO导致复位。本机无最后通知证据，移植还要保充电顺序、回复与PDR，不能单抄会去重的初稿。
4. regulator初始模式73f05c9877、USB两个GDSC retention6117095f746f、PCIe ACTIVE_WAKEUP与配套停链、DWC3/QMP延迟lane协议：均缺少参考行为但各有触发范围/代价，不叠加。

GFX核查：ACK soc_fix.py三轨记录成立，但未隔离三者。真实C验证：参考同步后GFX也写0；本机跳sync加绕过clamp仍会写0，不能说已保票。参考无MXC固定最高档，本机为ACTIVE/WAKE9、SLEEP0；#51单独保MXC睡眠票已失败。ldob11本机已有always-on/boot-on。GFX仍可能有手机特殊需求，但不是当前第一候选。

## 验证与边界

- 提取真实LLCC寄存器函数及SM8750表，主机C+UBSan验证4/8 banks：ISLAND1仅改变ATTR0 reserved和ATTR2 bonus；各14处写失败立即返回。实际RPMh聚合C+UBSan通过。仅主机mock寄存器，无任何手机MMIO写。
- 参考DTB/配置生成、四份候选各自离线patch dry-run、现有native52基线verify通过；全量1250单测（33跳过，零失败/错误，104.653秒）与check-page通过。240条构建输入及活动生成源码未变。初始主机harness编译报错已修复，原日志保留。
- 未做本轮--components/--full、打包反解、临时引导或睡眠；没有新硬件结论。AOSD/CXSD/DDR增量均null，页面分数仍37.9%。参考98.9%是项目报告；插USB样本AOSD不增长。
- 活动内核/DT/series/用户态均未变。progress.html已更新；原#51旧置顶也已替换。本机最后已知状态仍是#52后的原厂安卓，本轮没有重新确认boot_id。

下一步只等用户选择：建议LLCC单行，然后完整构建/校验/打包反解，再建立新临时live目录，devices→platform→唯一一次6秒RTC真实s2idle与三项计数。不要复用已封口live52或在未选定前叠加改动。

硬纪律继续：严禁子代理、刷写/写手机分区、NFC NVM写、启用马达、卸载/解绑qcom-iris、PM_TRACE_RTC、deep、擅自push。保留大量既有用户修改及AGENTS.md原格式。候选只是out里的待选文件，不代表获准上机。
