# OnePlus 13 · Linux 7.4 Batch 3 离线交接

2026-12-30。#27 仍是实机基线。仅主机读本地文件、编辑、组件构建和离线测试。未连接手机，未刷写或切槽，未挂载 persist，未卸载或解绑 Iris，未更换发行版包、调整系统策略或增加服务。未运行完整构建，未打包 native28。进度页保留实机评分。

## 交付清单

- devices/oneplus13/kernel-patches-7.4/ 新增 31-dpu-atomic-planes.patch、32-drm-dirtyfb-crop.patch、33-iris-decoder-boundaries.patch、34-ath12k-scan-drain-timeout.patch，更新 series。修订 29-mxm1120-cover.patch，同步 30-qcom-spmi-haptics.patch 所引用的 Kconfig 上下文，马达驱动无功能改动。
- tools/oneplus13/ 更新 build-linux-7.4.sh、verify-linux-7.4.sh、check-batch2.py、check-command-budget.py、check-wcn7860-scan.py，新增 check-batch3.py。
- tests/ 更新 batch2_cover.c，新增 batch3_dpu.c、batch3_iris.c、batch3_hid.c、test_oneplus13_batch3.py。docs/oneplus13/ 更新 BATCH-2.md、progress.html，新增本报告。

## 选板与磁吸配件

主机 stock.py 对 17.0.2.300 的 dtbo.img 按项目 23821、PCB 0x28 和启动记录匹配 Overlay 5。vendor_boot.img 的 DTB 段按 0x0100026a / 0x20000 选中第 2 项 Sun Alt. Thermal Profile v2。未固定选板下标。参考 op13_kernel_6.18-main/device/op13/stock/vendor_dlkm.load 与 scripts/build_vendor.sh 确认厂商模块及外部构建来源。qcacld、oplus_sensor_deviceinfo 和 adsprpc 等模块名不能证明主线已实现相同策略。

按用户纠正，MXM1120 检测官方磁吸手机壳和 AIRVOOC 50W 磁吸配件。保留 i2c_hub_9 的 magneticcover@f、0x0f、GPIO 65 和 150/125 双极迟滞，与 0x10 的 AK09970 独立。注册和上报只使用 EV_SW / SW_DOCK。移除 SW_LID 后本驱动没有向 logind 发送合盖事件的通道。SW_DOCK 可被桌面解释为底座状态，不能辨认配件型号、认证或充电功率，不能保证其他独立电源策略永不息屏。未修改 logind。待验吸附、取下、初始已吸附、滑块干扰、挂起恢复及屏幕保持。

## DRM / DPU

- 对照旧 0006–0011、7.4 的 01、05、spr-aa569、check-dpu.py 和 check-command-budget.py。out/port74/planes 与 kde-drm 中有 2 个 Primary、6 个 Overlay、2 个 Cursor。活动的 plane 43 使用两个 720 像素源矩形，仍是一个 DRM 平面。plane_candidates.rs 与 tagged-plane_probe.rs 说明布局、可独立扫描的客户端缓冲区、遮挡范围和 TEST_ONLY 都影响合成器选择。已合成进同一 FB 的图层无法由内核还原。没有同场景失败的 atomic 请求和 errno，不能把单平面快照归因于某一个内核拒绝条件。
- 31 修正虚拟平面复制旧 SSPP 状态后，隐藏层仍可能清掉新所有者的 multirect 或刷新其 CSC 的路径。按新旋转和裁剪几何检查重分配，90°/270° 不走共享矩形。缩放和 YUV 仍要匹配相应资源。原来 atomic_check 增加 bandwidth_ref，TEST_ONLY、失败或重复检查没有匹配的帧完成。改由 kickoff 持有，失败回退、重叠帧、最后完成、超时禁用及视频模式独立引用分别处理。没有打开 debugfs 的 enable_bw_release。引用错误不能直接换算成功耗。需实机覆盖快速连续提交、异常完成、帧完成与关屏竞争。
- Overlay 5 fragment@111 的量产 AA569 命令面板两个 WQHD 120 Hz 时序均指定 6800 µs。1000000 / (6800 × 120) = 125/102，即约 +22.55%，单层也适用。AA569 取新可见平面所有有效管道的带宽之和，时钟取最大值和双 LM 基线的较大者，保留 120%/105% 裕量、向上取整、峰值下限、575 MHz OPP 和 28500000 kB/s 上限。主机夹具双半幅 1440×3168 RGBA 加 360×120 层使带宽从 3557647059 增至 4447058824 B/s，时钟同为 355764706 Hz。短层按最坏行取数，未按像素面积折减。未更改 DSI 批次、PHY、SPR 恢复、正常亮灭屏和保护。
- 32 针对通用 drm_atomic_helper_dirtyfb。输入裁剪区用 16.16 外取整，所有脏矩形均在源区外时跳过该层，全部未命中时免空提交。缺 clips、异常矩形及 COPY 保守回退。该检查对调用该 helper 的驱动生效，最多每个匹配平面遍历一次 clips，存在额外 CPU 比较。它不改变普通 atomic flip 的事件或栅栏语义。DPU 已暴露 FB_DAMAGE_CLIPS，msm_fb.c 能提交 DIRTYFB，现有命令链仍未把可见 damage 转换为同步的面板局刷。
- 量产参数为 single_roi，panel-roi-alignment 为 1440、22、1440、22、1440、22，每包两个 720×22 DSC 切片。真正局刷须合并旧新层覆盖、缩放、移动和撤层区域，按全宽与 22 行对齐，同步 LM、SPR、DSC、DSI 传输长度、DCS 列页地址与 TE，处理失败后全幅恢复。未单发窗口命令或降低投票。请决定是否批准单独的 RAM 局刷试验。先对照同亮度、同负载的全屏视频与透明手势条，记录 TEST_ONLY、实际 plane/SSPP、underrun、完成间隔、ICC、OPP 和电流。

## Iris 和原包 FFmpeg 9.1

审阅 IRIS-FFMPEG-74.md、19 系列、21-00 至 21-12 与 native26 的 orig、vid4、retest、trace、direct.err、clip、stress、fixdrain.py 和 output-ready 对照。21-04 原样保留，SHA256 为 d3bba0df76576c987fd67ed7cab21bce6e09ff3f762c6077e76dc49b8be47afb。断电 disable_irq_nosync，线程核对 hw_powered，解锁后 synchronize_irq。禁止在线卸载和解绑。

1. 33 对 Gen2 输出先验证索引、地址、偏移和在队标志，再处理 LAST。空 PSC_LAST 不再因长度为零被额外标错，损坏帧仍报错。保留 21-11 的延后 SOURCE_CHANGE 和 21-12 的普通空缓冲重排。两队列缺任一时 STOP 成功且不启动排空，重复排空仍拒绝。成功 START 才清 VB2 和实例末帧标记，排空恢复及解码 CAPTURE 重新启动清 M2M 停止状态。两队均停止回 INIT 后清时间戳环。单停 OUTPUT 时旧 CAPTURE 仍可合法返回。
2. 环写满时 metadata_idx 可等于数组长度，旧查找失败分支会从该位置取无关时码。改为从最新项向后按完整纳秒值匹配，未命中清时码与来源，保留其他标志。重复时间戳优先最近提交的元数据。未用队列序号改写 PTS。尚需验证同会话 STREAMOFF 打断排空、动态尺寸、空尾包、错误恢复和长片，主机模型不能验证固件暂停或并发时序。
3. #26 两编码各从头 300 帧匹配。独立进程输入跳到 2.5、6、6.3 秒，软件 225/120/111，原包硬解 240/149/120。FFmpeg v4l2_buffers.c 对负预滚做 C 余数，vb2 的 __copy_timestamp 经 v4l2_buffer_get_timestamp 将 tv_usec 转成 u32。负 500000 µs 变成 4294467296 µs，与合法正时间戳不可区分，误差恰为 4294.967296 秒。此时 Iris 已无法无损恢复。历史归一化对照合计 1512 帧 PTS 与 NV12 匹配。本轮未改通用 ABI，也未做按应用或时间阈值的猜测。
4. direct.err 有 ffmpeg_dec.c 第 753 行断言。trace.log 记录 packet 5107 后 packet 0、drain 0，再断言。v4l2_context.c 同时监听输入与输出，只有 POLLOUT 时可返回空，v4l2_m2m_dec.c 将 EAGAIN 透传，外层 flush 已无 pkt。属于可复现的用户态控制流风险，缺同次 ioctl 全链跟踪。历史 stress.log 中 drain 和 both 各对两编码跑 16 轮，每轮 90 帧。不能将此对照记作原包通过。驱动若压制合法 POLLOUT 可能阻塞单线程解码。
5. 建议批准将负余数归一化和输出就绪时的重试分别交 FFmpeg 上游评审。保持发行版原包，原六组与裸流结尾仍列未通过。后续 native28 用原包复测逐帧哈希和 PTS，区分独立进程、同会话拖动与分辨率变化。

## 蓝牙与 Wi-Fi

- native22/reconnect22.log 的两次请求到建链 164.804/166.231 ms，到加密 626.883/488.525 ms。加密后约 1.23/1.26 s 才注册。摘要在 #129 至 #172、#619 至 #689 间缺 ACL 细节。gamepad.log 和 keytimes.log 证明有输入，未记录手柄上电、L2CAP 控制和中断通道、UHID_CREATE 与 GET_REPORT 的同轴时刻。两次均在 Inquiry 期间，缺关闭扫描对照。无法再精确拆分。
- #22 走 BlueZ UHID。bluez-input.c 的 REPORT_REQ_TIMEOUT 是 3 秒，内核 uhid.c 和经典 hidp/core.c 的 GET 等待均是 5 × HZ。hid-input.c 的 STATUS 和 CAPACITY 在尚未主动上报且未设置 avoid_query 时可通过 hid-core.c 的 raw_request 请求电量。hid-microsoft.c 的 Xbox 条目使用 MS_QUIRK_FF。一次有效按键早于超时，不能据此把等待归因于电量。未屏蔽合法请求、缩短超时或启用 quirk。需同步带时间戳的 ACL、UHID、输入注册与请求调用栈，保留报告类型和编号，隐去身份与负载，再决定是否适用已有 AVOID_QUERY。
- 0013b–0018、02、15 及 7.4 ath12k 的关联扫描按信道拆分，停 TX、同步网络并排空。匹配 vdev 和 scan_id 的 FOREIGN 后 BSS 可跳过恢复保护，缺事件仍保留 min_rest_time，批次间再休息。50 ms 来源为 wmi.c 默认值，未发现证明它是固件最小安全值的对照。34 只在 TX 排空超时且未发送 WMI START 时立即归还队列，避免多等一次。已发命令失败仍保守等待。正常扫描停顿仍需实机量化。
- wifi7/hw.c 明确支持 AP、STA 与 suspend，挂接 sta_state、wow suspend/resume/set_wakeup。7.4 的 wow.o 由 CONFIG_PM 控制，未找到 CONFIG_CFG80211_WOWLAN 开关。保留 WMI_TLV_SERVICE_WOW 与 NLO 门控，不伪造能力。无已证实的 AP、重连配置缺失。需验实际频段、AP 关联、掉线恢复、唤醒能力与唤醒原因。未开启额外唤醒或变更网络服务。

## SSC、关机与待决策项

- stock17/odm/sensor/config/json_list 和 pakala_mtp_alsps、alsps_hw_tcs3720、cct_rear、oplus_smart_prox 对应配置以 soc_id 618 匹配。前置 sns_alsps 为总线 2、0x39、IRQ 95，boot_config 的 spt_sensors=0x7、spt_hw=0x2。后置 cct_rear 为同总线 0x59、IRQ 12。两者为 SSC I²C 400 kHz，电源客户为 /pmic/client/sensor_vdd 和 sensor_vddio。IRQ 为固件配置值，不能直接映射为 AP GPIO。ODM sensor_config.json 指明 proximity 和 wise_rgb 为 TCS3720，后置 rgb_rear、spectral_rear 列 SIP5009 和 TCS3449。没有该机匹配 ID 的运行记录，不能唯一选料。
- 本地 out/arch/root 固件副本 adsp.b23 有 alsps_tcs3720.c 和后置 ID 匹配及失败分支，b29 有两个后置实现和 I²C 读写错误字符串。仅说明存在实现。ssc/manifest.json 含前后配置和 registry 组。native14/wild.log 与 catalog.log 的 75 项、70 种类型缺 ambient_light 和 proximity。此前 24 项中 22 项匹配，两项逐机差异在 prox 和 cct 的 fac_cal。已有配置及固件字符串无法证明本次成功加载，也不能证明缺校准、供电或时序中的任一是唯一原因。未重复读取逐机私有数据或增加 AP 节点。
- #21 晚接入和 #26 的 ssc-registry.log 能见 registry 而无 accel，#23 只读实验有 51 条测量。旧路径有 218 次改名、211 次双层 registry 目标被拒。优先在一次冷启动对齐 ADSP、RPC、registry 读取与拒绝、两路 ID、SUID 和首个样本。建议审查标准 hexagonrpcd 的只读 ODM、版本文件、索引和启动顺序。是否允许标准组件集成需拍板，不引入私有服务。
- #18 记录连续 89 个采样只剩代理，90.3 s 被终止。原包同步发现无 registry 时可持续约 298 s，SIGTERM 退出外层循环无法直接取消内部等待。fastrpc.c 用户调用等待可中断，内核路径有 10 × HZ 等待，release 与 rpmsg_remove 不能代替 GLib 取消。qcom_q6v5_pas 的 stop、sysmon 与 PAS shutdown 无该代理等待栈证据。未缩短系统超时或提前停 ADSP。#24 Iris 卸载死锁单列。
- packaging/sensors/native 默认仅含属性类型与生成工具补丁。取消实验在 tools/oneplus13 的 libssc-0.4.4-cancellable-discovery.patch 和 iio-sensor-proxy-3.9-cancellable-ssc.patch，历史对照三次约 64 ms 退出。建议授权上游评审，整机停机仍待验。保持现包时保留 90 s 风险。
- RTC 仍有 1970 年记录。先决定是否允许进一步核对只读偏移来源和独立唤醒试验，未校时或设置闹钟。PMIH0108 仍 disabled，须单独批准 2.4 V、7690 µs、250 ms、制动与故障保护后再考虑通电。完整构建和 native28 由总指挥统一安排。

## 离线验收

| 指定命令 | 最终结果 |
| --- | --- |
| `bash tools/oneplus13/build-linux-7.4.sh --components` | 退出 0。组合 DTB 175 项反向校验通过。MXM1120 的 SW_DOCK、2048 组迟滞、13 个启动与 6 个 IRQ 故障点通过。DPU、Iris、HID 实际函数的主机 UBSan 与故意改坏的对照通过。WCN7860 扫描、配置和原有保护测试通过。 |
| `python3 -B -m unittest discover -s tests` | 退出 0。1145 项，1112 通过、33 跳过，零失败、零错误，39.666 秒。 |
| `node out/port74/native22/check-page.js` | 退出 0。12 个模块，97 项，36 项暂缓。渲染、DPU 筛选、重置、搜索和展开通过。 |

主机日志保存在 out/port74/batch3/final-components.log、final-tests.log、final-page.log。主机 C 用例替代了硬件、固件、队列与部分回调边界。无线配置校验无法代替固件事件，离线用例也未证明功耗、并发、显示时序或原包播放器实机通过。
