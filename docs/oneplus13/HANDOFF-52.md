# OnePlus 13 主线 7.4 交接 #52

2027-01-01，Asia/Shanghai。单线程，无子代理。本轮完成 USB 两路 supply 单项对照：先撤 MXC 临时票，再只落 USB 名称对齐。devices/platform 通过，唯一一次请求 6 秒 RTC 真实 s2idle 仍复位回安卓，已停测不重试。详见 [S2IDLE-AUDIT-52.md](S2IDLE-AUDIT-52.md)，证据根 out/port74/native52/。

## 已完成

- series 撤出 73-mxc-sleep-control.patch，verify 移除 MXC 实验必验调用；实验补丁与回归工具留档。构建 rpmhpd.c 与 #51 实验前源码完全一致。
- 正式修改 USB QMP：vdda-phy=L2D、vdda-pll=L3G。六份 DTB 每份都仅这两个引用变化，未改电压、PHY 父域或 GDSC flags。配置、1188 模块、根镜像不变。
- 新增供电 DT 校验、真实 C + UBSan 负载门限/关闭顺序/失败回滚/异步 enable 测试，接入 verify；4 项新单测。旧 native51 测试补充 Git 临时目录隔离，修正仓库内 TMPDIR 漏应用测试补丁的问题。
- --components、--full、显式 verify、全量 1250 unittest（33 跳过，零失败/错误）、check-page 均通过；打包反解及 18/18 Overlay 检查通过。validation/ 有完整日志，240 条构建输入哈希核对通过。
- 镜像 boot-denial-74-0e0c660f.img，SHA256 0e0c660f6741d85c9ef1f2f4b3ce352449c9157b39066c94ec7db39028c2daf7。

## 本轮实机结果

- 安卓只读预检后，一次 reboot bootloader、一次 fastboot boot；独立 live52、HTTP8017 首尾 Range/完整 GET 与手机完整根镜像传输通过。
- native52 boot_id 380026ba-2c1e-4049-b5e0-e2ea4272749a。基线及两级回环后均 145/145 UFS 只读零写/零discard，1188 模块逐 hash 匹配，iris 始终绑定，马达禁用，Wi-Fi 接口绑定联网及清醒 RTC 通过。
- devices 5.324766 秒、platform 6.598112 秒，均 success+1/fail+0，USB 重新枚举和 SSH 收证通过。USB supply 修正在这些常规路径中未见新增异常；不等于长期功耗、OTG/吞吐或真实睡眠恢复通过。
- 真实睡前物理 USB 仍供电，约4.929V/494mA；数据软断开、控制器 runtime suspended。两路 QMP consumer enable count=0、负载不参与聚合；L2D use_count=0，L3G use_count=1，两路 idle。在线清醒时负载21.8/36mA分别落L2D/L3G，模式idle/normal。
- 246.351793秒睡前快照、USB/负载和准备状态先收回主机才放行唯一真实试验。默认 QoS、八个 state1 启用、无 flush-only/system veto。主线原生停狗/恢复，keep=N，不启用睡眠保活；最终硬件停狗/PSCI/TCS 尾部仍未取回。
- 用户观察并随后 ADB 只读确认安卓新 boot_id 60b97000-2e77-496a-a6ec-2d951c5c10ad；hard_reset;Boot RTC_ALARM。PON 有 PS_HOLD/HARD_RESET，25 完整槽、33 缺口。196340字节 pstore 损坏，可辨约179—180秒platform上下文，不能当成246秒后真实试验尾部。
- 真实深睡增量、Wi-Fi/USB恢复和native最终零写均为 null。没有成功睡满/RTC唤醒证据，不加分。只排除“单改USB两路名称即可解决复位”的假设。

## 下一项精准候选，尚未应用

三个 PHY GDSC 的逐域 MX 父依赖：PCIe PHY 0x16c000、UFS memory PHY 0x19e000、USB3 PHY 0x150018，原厂均挂MX，主线经GCC挂CX。其余三个GCC域保持CX；不能整GCC加MX，否则现有公共代码会让全部六域继承。

新核实的设计障碍：gdsc_register 先 gdsc_init 寄存器读写、后建父子关系。只赋外部 parent 不够，必须保证 init 前父域已打开，并正确处理 probe defer、部分初始化、加边/注册失败及 remove 的引用/回滚。应使用原生genpd，避免常驻票、固定corner、用户态服务或私有兼容层；这项会改变MX占用及功耗、可能影响存储/USB/PCIe初始化，下一轮先向用户说明，由用户判断是否改。

离线 audit/offline52.py 已核查本地 aop_config/devcfg：aop_config 同布局相邻指针对分别为 MX/S8F、CX/S1J、MXC/S6I、LCX/S5I、LMX/L3J（结构推断，未解出睡眠电压/依赖约束）；devcfg 0x9204 命名标量 enable_usb=1，但所属设备/运行时选择未解析。没有足够证据指定MX/CX最低睡眠票，更不能修改固件。结果在 audit/offline-qualitative-report.json，输入hash在OFFLINE-SOURCE-SHA256SUMS。

父域差异仍非根因实锤；本轮未取得真实none最终访问顺序或固件断言。不再安排额外上机/睡眠。

## 收尾

progress.html已据实更新，分数保持不变。acceptance-summary.json、SHA清单、validation/和live52/保留。live52已封口，HTTP停止标记已写；手机留在原厂安卓。不要复用live52或重试本轮睡眠。

严禁子代理、刷写/手机分区写入、NFC NVM写、启用马达、卸载/解绑iris、PM_TRACE_RTC、deep、擅自push。未改根镜像/用户态、无新增依赖。保留用户大量未提交修改及AGENTS.md原CRLF/尾空白。
