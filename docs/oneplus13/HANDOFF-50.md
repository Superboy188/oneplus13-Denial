# OnePlus 13 主线 7.4 交接 #50

2026-12-31，Asia/Shanghai。单线程，无子代理。离线审计和安卓只读取证完成；未触发睡眠、boot或reboot，未改内核/DT，未创建native50镜像或live50。根因仍未坐实，不允许原样盲测。

详细证据：[S2IDLE-AUDIT-50.md](S2IDLE-AUDIT-50.md)。根目录 out/port74/native50/。

## 新结论

1. PMK8550 FIFO 直接读到 PS_HOLD(0x0084) → HARD_RESET(7)；/proc/last_boot_reason 为 hard_reset;Boot RTC_ALARM。手机还是#49同一次安卓启动，boot_id未变。sysfs只开放每bank的一部分：58槽中24完整、34缺字节，不能排除缺口内的故障。解码器明确保留null；原始混入dd统计的记录也保留，不能直接当二进制输入。
2. PSHOLD是最终复位入口，不能单凭它区分AOP/TZ/HYP。PonReason0x5不是AOP故障码；Gen3也不能套旧PON reason表。本轮按用户锁定“原生停狗、system PSCI/CX/MX=0后仍保护性复位”的前提研究，未把旧RAM缺失补写成新取回的证据。
3. 三个PHY GDSC原厂父域是MX，冻结和上游MTP/QRD却经GCC挂CX。厂商驱动确有父供电门控保护，但缺本次最终错误顺序证据。别给整个GCC盲加MX，其所有子域都会继承。
4. GCC六域的RETAIN_FF_ENABLE均已具备，未发现漏位；PWRSTS_RET_ON与HW_CTRL不能随意替换。USB v8 AON clamp代码已在7.4。原厂DISPCC的HW_CTRL_SKIP_DIS和主线软件关断存在差别，未证明必须照搬。
5. 实际C回调证明MXC无消费者时ACTIVE/SLEEP/WAKE=9/0/9；GFX跳sync_state仍挡不住runtime poweroff写ACTIVE0。参考工程的三轨proxy保票与当前实现不等价；究竟哪轨必需仍未分离。L11B已always-on且1064mV，不是本轮发现的漏票。
6. 新记录USB QMP两路供电名称与MTP/QRD对调，可能影响负载和顺序；尚未证明供错电，没有交换。原厂额外MX主要是动态时钟电压票，不能一律解读为睡眠常开。

## 待用户拍板

优先候选是一次MXC单项6秒RTC对照：睡眠票0→level384/corner7，其余维持；备选才是GFX单项level64/corner5。两项不能一起改、不能自动接连执行。额外功耗未知，可能抑制深睡或再次自动复位；只有CXSD/AOSD计数增长才有有效区分力。它们是临时固定票诊断，偏离最终原生依赖目标，需用户按本轮要求先选。

**目前没有试验授权、内核诊断补丁、可运行试验脚本或手机RAM标记。** 若获批，先解决最后执行边界的可靠记录，再完成--components、--full、verify-linux-7.4、全量unittest、check-page以及out/port74/native50打包反解；全部通过后才做当时安卓只读预检和live50临时引导。不能把本轮旧构建复核叫新镜像验收。

## 文件、验证和限制

- audit/dt-inventory.json保留5套树全部节点属性和raw hex；dt-differences.json列匹配/未匹配项。冻结1295节点，stock5738；语义结构不同，自动清单不代表所有厂商节点均已审结。
- audit/upstream/来自本地7.4归档；MTP/QRD已编译；头文件/包含DTS归档比对见validation/upstream-includes.log。
- audit/vendor/固定OnePlus公开SM8750 revision 6028f47faddaa27700f8dd3a1d83906ea8f27170，是b16公开参照，不冒充.300精确源码。参考本地仍无完整common/soc；issue API403、若干404均有manifest。固件仅主机读/hash，没有根据字符串猜约束。
- clock-gdsc-matrix.json列完整MX时钟名单、rate_max和GDSC flags。{upstream,frozen}-rpmhpd.c和结果使用提取的真实C函数；厂商PON七案例见validation/pon-source.log。
- 新增主机tools/oneplus13/pmic-pon-decode.py及六项tests/test_oneplus13_native50.py。全量unittest共1245项、33跳过、零失败，跳过原因保留；verify-linux-7.4只复核旧native48构建。最终页面、空白和验收结果见acceptance-summary.json。
- android-readonly/保存只读命令、PMIC分段数据、解码及缺口。IPC debugfs没挂载，未新增挂载。/proc/opbootfrom的安卓reboot,bootloader是临时启动前的历史记录，不能归因给Linux本次复位。

硬纪律继续：禁子代理、手机分区写入/刷写、NFC NVM写、马达、卸载/解绑iris、PM_TRACE_RTC、deep和git push。当前手机仍在原厂安卓；本轮没有native挂起后的零写验收，不能把安卓正常存储活动算作native实验结果。
