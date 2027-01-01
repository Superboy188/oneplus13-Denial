# #53：尔海 SM8750 休眠对表

2027-01-01，Asia/Shanghai。本轮只做主机离线对表，没有接触手机。发现多组独立差异，按用户第3条停在单项选择阶段。三个 PHY 改挂 MX 暂缓。没有改内核、DT、series 或用户态，没有 native53 镜像或 live53；不增加验收分数。

最强线索是 **LLCC ISLAND1 预留配置缺失**。参考提交直接记载“LPASS 票释放后 PS_HOLD 复位；修正预留后 CXSD/DDR 驻留接近睡眠时长”。现象比固定 GFX/MXC 票更贴近，但还不是本机根因证明。

## 固定输入

证据根 out/port74/native53/；参考全部放 ref-erhai/，被 Git 忽略，没有 clone/fetch/add/push。

| 输入 | 身份 |
| --- | --- |
| yzddmr6/linux-sm8750 | e87020348141086978e542fcd9661fbf4359e82a，7.4-rc2 |
| yzddmr6/onepluspad-2pro-mainline | c0285888fde6e0a6e980d8f86f8dc9eef89f9d1a；其 kernel/source.json 同样锁定上述内核 |
| 内核归档 | 275306340字节；SHA256 d8143abfab9b1c54f15e9faaa44f31b7da41dcbe51f5a88b519c86e11fbd55aa |
| 本地生成树 | out/oneplus13-7.4/build.nUdqZHjj/linux-7.4；另对照原始7.4归档区分基线与本地补丁 |
| native52冻结combined DTB | SHA256 9c7ff32d7f01576e15628ac76cfd5bf8e59510032850fc555301cb80c6e3e2ae |
| native52冻结配置 | SHA256 9b46ce4585488d57f4c9f55affecaba6458bef51e849c5c41a154d19bdca58a4 |

API额度耗尽返回403，改用固定提交归档、raw文件和提交页面。内核归档完整解包且没有.git；母项目大归档超时，只读取其中已完整取得的几个文本文件，不称其归档完整；SUSPEND.md、boot_profiles.py另由固定提交raw取得。URL、错误及哈希留在manifest和清单。

源码清单 audit/source-comparison.json 共234文件，182逐字节相同，52不同或只在一侧。覆盖要求的rpmh/pmic_glink通配、全部PSCI/看门狗目录，并额外查LLCC、SoCCP PAS、UFS、QCE、SMP2P、SCM。diff同时关联当前series补丁。多数其他看门狗差异只是版本变化，不能都算休眠问题。另补查GDSC/common：common.c相同，gdsc.c多本地错误回滚及04-platform加的GENPD_FLAG_NO_STAY_ON（允许初始化已开域在sync_state前关断，参考没有此特例）；没有外部MX改挂代码。

从参考原树defconfig按其source.json七个fragment生成有效配置，并编译参考DTB。参考1382节点、冻结1295节点、1163路径直接匹配，651路径有属性差异或只在一侧；全部属性、原始字节、phandle解析及743项完整配置差异均留档，关键电源配置单列config-power.json。

对比对象是参考源码/生成配置/编译DTB与本机冻结产物。没有参考机最终运行DT、/proc/config.gz或23次试验原始日志。SUSPEND.md的98.0–98.9%与DDR成功是原项目报告，不能算成本机验证。

## 差异与优先级

| 优先级 | 项目 | 尔海 | 我们当前 | 判断与代价 |
| --- | --- | --- | --- | --- |
| 1 | LLCC ISLAND1 | SCID12：res_ways=0x7fffffff，bonus=0 | res=0，bonus=0x7fffffff；同原始7.4 | 缺失配置修复，外部复位现象相似；改变缓存分配，容量/吞吐代价未测 |
| 2 | SoCCP固件接管 | PAS+SMP2P+TCSR D-state，加载匹配固件并等D3后撤DDR总线票 | 缺对应节点及boot-vote/D3路径 | 参考驱动警告bootloader遗留D0固件可在塌陷恢复时挂死。未知本机D-state，不可照搬平板固件；另需本机固件识别与装载研究 |
| 3 | GLINK通知冻结 | 68d095c6e8及后续顺序/唤醒修复 | rpmsg直接分发，客户端普通work可在挂起期间工作 | 参考报告USB拔线导致关钟后访问寄存器复位；本机最后通知未知。通知会延迟到恢复后，需保序且同步回复不能冻结 |
| 4 | regulator初始模式 | 73f05c9877保留约束阶段已设置的mode | 无条件用启动读回值覆盖缓存 | 明确通用bug，4行修复缺失；会改变后续模式/负载决策，未证本次复位由它造成 |
| 5 | USB两个GDSC | 6117095f746f：PWRSTS_RET_ON | PWRSTS_OFF_ON | host保持状态时掉电会导致SMMU/xHCI错误；改变真实保持/关断行为，功耗未测；不是挂MX |
| 6 | PCIe保持与唤醒 | RC/PHY带GENPD_FLAG_ACTIVE_WAKEUP，配合控制器out-of-band wake | 无该flag，本地69停链/PHY，另有OPP和错误恢复 | 成套策略不同，不能单抄flag |
| 7 | DWC3/QMP Type-C/DP | 7651007e22、c58736b7cc等完整延迟lane/restart协议 | 没有该协议，另有本地gadget L2/挂起修复 | 两提交有前置协议依赖，主要针对DP/lane与xHCI重建，不是孤立补丁 |
| 降级 | GFX/MXC特例 | 通用rpmhpd，同步后可归零 | 04-platform跳GFX sync、MXC清醒最高档，另有提前释放GFX/GMXC条件 | 参考没有固定GFX票；不能由ACK三轨记录推出本机必须保GFX |

LLCC历史原始patch已保存：

- c57b3a3e21be：仅ISLAND1 bonus改reserved。作者报告Xiaomi Pad 8 Pro释放LPASS票后16次入睡均复位，PON为PS_HOLD；保LPASS票虽避复位却挡CX塌陷；修正后六次s2idle正常，CXSD/DDR驻留接近睡眠时长。这是提交作者的跨机实证，非本轮手机实测。
- 5a104d88b53b：先撤回单行改动，为接完整表修复；不是证明该预留不应存在。
- fe4e21aecb0b：Qualcomm作者的完整SM8750表修正，包含ISLAND1预留和其他切片的over-capacity、parent、优先级修正。参考当前用此版本，本地7.4缺失。不宣称它已进入Linus正式发布树。

**建议A：先仅改ISLAND1一行做单变量验证。** 候选为 candidates/llcc-island-only.patch；完整表为 llcc-full-settings.patch，二者互斥。使用现有原生LLCC表字段，不加依赖、兼容层或常驻电源票；缓存共享策略改变，不能保证性能零影响。完整版本更适合整体对齐，但多切片同时变化会削弱单变量归因。候选未进入series，未应用到活动源码。

## 核心、DT与配置对表

| 项目 | 结果 |
| --- | --- |
| apps_rsc | drv-id=2、TCS配置、寄存器区间、system genpd相同 |
| rpmhpd节点/OPP | 相同，差异在驱动特例 |
| PDC | ranges、父中断及两段reg相同 |
| idle/domain-idle、PSCI拓扑 | 相同；CPU参数4，cluster=0x01000054，system=0x0200c354，延迟/驻留门限相同 |
| cpuidle/PSCI代码 | cpuidle-psci.c及firmware/psci全目录逐字节相同。domain文件只差不支持OSI时是否set_osi(false)；本机#52确认使用OSI，两树该分支相同 |
| GCC/三个PHY父域 | 两边GCC只挂CX；三个PHY经GCC依赖CX，无独立MX边。另查GDSC/genpd连接代码，未发现暗接MX的替代路径 |
| 04-platform的GDSC策略 | 本机全体GDSC加NO_STAY_ON，允许sync_state前关断；参考没有。它不是ACTIVE_WAKEUP，也不改变父域。另有MXC最高档、GFX跳sync与SCM allowlist绕过等本地特例，均未擅改 |
| RPMh/RSC | 参考没有本地71/72错误传播和诊断；未撤销本地修复，默认关闭的诊断不能当参考成功必要条件 |
| 看门狗 | 两边GUNYAH_WATCHDOG=y、nowayout=n；参考原生停狗/恢复，本地多错误传播和默认关闭的一次保活诊断；#52 keep=N |
| 关键配置 | PM/SUSPEND、PSCI idle/domain、LLCC、RPMh、SCM、PMIC GLINK、QCOM_STATS等一致；PAS参考built-in、本机module。参考另有Gunyah虚拟机扩展，不等于本机缺watchdog |
| cmdline/fw_devlink | 都指定s2idle。参考共用cmdline不指定fw_devlink，两份core.c默认均rpm；本机#52实际显式on、sync_state=timeout、deferred_probe_timeout=45，运行期设备链接策略并不相同 |
| reserved-memory/gunyah | 参考hyp=18MiB，本机14MiB并另有4MiB cpusys-vm；ADSP窗口参考80.5MiB、本机90.5MiB。是板级固件布局差异，不照抄 |
| PCIe0 | 都启用；GPIO、资源、供电按各板接线不同，另有iommu-map和窗口差异；不照抄平板GPIO/供电 |
| USB | 参考动态角色且多HS termination修复，本机冻结gadget策略。参考QMP supply仍vdda-phy=L3G、vdda-pll=L2D，与#52结果相反；不能说#52就是复刻尔海，也不能把反接认定为成功条件 |
| UFS | 参考有MCQ区域/MSI，本机原7.4布局并另接ICE；驱动也有版本差异，未换存储路径 |
| qcom_scm | 参考走allowlist，本地04-platform有if(false)绕过allowlist的已有开发特例；已报告，未擅改 |

参考发布说明给出的成功链是：LLCC预留让音频可以撤票，QCE/UFS/串口/WCN/PCIe/GPU等各自释放无用票，SoCCP进入D3，GLINK/USB遵守挂起与恢复时序；不是改挂三个MX，也不是固定保GFX。没有逐项消融或本机最后现场，不能声称其中一项解释全部成功。

参考SUSPEND.md明确说插USB样本AOSD不增长、CXSD/DDR增长；所以98.9%不等于AOSD也成功。将来本机必须分别报告三项增量。

## GFX与ACK三轨记录

已核对op13_kernel_6.18-main/scripts/soc_fix.py L184–204：保票名单确为gfx.lvl、mxc.lvl、ldob11。注释说释放全部会崩、同时保三条后计数正常，也明确不知道哪一条必要。它仍是本地二手记录，未取得issue #5原始完整试验日志。

提取两树真实RPMh C回调并用UBSan执行，结果在validation/*-rpmhpd.log：

| 合成场景，不冒充本机电压 | 尔海 | 冻结树 |
| --- | --- | --- |
| GFX未同步、关域corner0、level_count=16 | ACTIVE15 | ACTIVE0 |
| GFX已同步、关域corner0 | ACTIVE0 | ACTIVE0 |
| MXC已同步、无消费者、level_count=10 | ACTIVE/SLEEP/WAKE=0/0/0 | 9/0/9 |

#50“跳GFX sync不等于保启动票”成立；本地绕过未同步clamp的条件也参与其中。但参考同步后一样可撤GFX，不能据ACK记录认定GFX就是主因。ldob11本机已有boot-on/always-on，#52快照use1/1064mV；#51单独保MXC睡眠票未避复位。故优先查LLCC，GFX降级而非排除。

## 离线验证与交付边界

- 真实_qcom_llcc_cfg_program函数两树完全相同，连同真实SM8750表提取编译，模拟v5寄存器和4/8 banks。ISLAND1差异精确落ATTR0 reserved、ATTR2 bonus两处；容量与其他写值不变，每种banks的14处写失败均验证立即返回；UBSan通过。只证明发出的配置不同，不模拟硬件成功深睡。
- 真实RPMh聚合C/UBSan、参考DTB/有效配置生成通过；四份候选各自在离线副本patch --dry-run通过，未改活动源码。
- verify-linux-7.4.sh复核现有native52基线通过，输出隔离在validation/baseline74；全量1250项unittest通过（33跳过、零失败/错误，104.653秒），check-page通过，进度仍37.9%。240条构建输入及审计生成源码未变。详见acceptance-summary.json。
- 主机分析脚本初次复用旧DT解码器有变量覆盖，RPMh harness初次有unused-variable编译报错，均修正重跑；初始C报错日志保留，未为过检查更改内核。
- 发现多组独立差异与缓存分配代价，等待用户选择。没有本轮--components/--full、打包反解或硬件睡眠；旧镜像不能冒充native53，AOSD/CXSD/DDR本轮增量均null。

候选获选后再完整构建、校验、打包反解，只为获选改动建立新的临时live目录，执行devices→platform→唯一一次6秒RTC s2idle，采三项计数。后续轮次不复用已封口live52。
