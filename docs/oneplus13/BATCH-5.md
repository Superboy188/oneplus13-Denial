# OnePlus 13 · Batch 5 温控、只读 SSC 与屏下光感

2026-12-30，PJZ110，Linux 7.4。**#30 仅离线验收，传感器记录来自仍在运行的 #28。** 本次收口没有连接手机、修改分区、部署服务或重编内核。以下日志相对于 `out/port74/native30/`。

## CPU 温控

| 触发点 | #29 | #30 | 行为 |
| --- | --- | --- | --- |
| cpu-passive | 90°C passive | **95°C passive** | 交给 step_wise 逐级请求降频，回差 5°C |
| trip-point0 | 120°C hot | **105°C passive** | 请求本簇冷却状态至少为 15，回差 5°C |
| critical | 125°C | **115°C** | critical-action 为 shutdown，回差 0°C |

覆盖 16 个核内测点和 4 个 CPUSS 测点，按簇映射到 CPU0 和 CPU6，进入被动调节后每 250 ms 轮询。原 hot 点不参与 step_wise 的被动调节。状态 15 是这台设备两簇 SCMI 的已知最大值，写死在板级 DTS，频表变化时必须复核。250 ms 轮询也有唤醒成本。不能由 DT 声称 105°C 瞬间达到最低频率或 115°C 已验证物理断电。

`thermal.log` 的原厂 CPU0 示例有 thermal-hal 105、emerg 118 / 120、reset-mon 125 和 thermal-engine 135°C，属于不同消费者。表中 95 / 105 / 115 是 Linux 板级策略。依据为 [power.dtsi](../../devices/oneplus13/kernel-patches-7.4/sm8750-oneplus-dodge-power.dtsi) 和 [combined74.py](../../tools/oneplus13/combined74.py) 的 cpu_zones、cpu_trips、inspect。#30 未做热负载实测。

## #28 的只读实机结果

`live.log` 第 165–225 行记录本次探测。开机约 2944 秒时才接入 INIT_ATTACH_SNS，等待约 16 秒后查询。登记服务可见，通配返回 12 项，包括 suid、registry、诊断和相机服务等。通配的 available=1 不能归给目标传感器。

| 目标 | 本轮证据 | 判定 |
| --- | --- | --- |
| 加速度 | accel 候选 0，ssccli 发现 registry 后报 No 'accel' sensor available | 无采样，不能复现 #23 的 51 条测量 |
| 陀螺仪、指南针 / 磁力计、重力、旋转向量 | 通配均未枚举，本轮没有分别定向订阅 | 均未证实可用，不能据此判为硬件故障 |
| 前置光感与距离 | ambient_light、wise_rgb、proximity 各 0 | 未见 lux、RGB 或远近事件 |
| 后置光感 | rgb_rear、spectral_rear、cct_rear 各 0 | 未见后置数据，未单独测 flicker_rear |

本机准备程序按白名单暂存 763 组，过滤后索引 760 行，其中 alsps 17、cct_rear 30，版本 2。devinfo.als 和 ps 分别指向 alsps_platform 的 als.fac_cal、prox.fac_cal，devinfo.rgb_rear 指向 cct_rear_platform.ch_scale.fac_cal。**devinfo.cct_rear_name 给出 tcs3449**，比产品候选表更具体，仍缺本次芯片 ID 回读。

`rpc.log` 第 2–13 行可见只读 tmpfs、加载 sns_reg_config、找不到 oemconfig.so，以及拒绝对 registry/registry/DIR 的写打开。之后仍读取 vendor 和 ODM 列表。累计 28 次 Could not open，包括 20 个带 # 前缀的名字、7 个其他 vendor JSON 和 oemconfig.so。没有读开逐机 registry 分组、sns_reg_version 或 parsed_file_list.csv 的记录。不能将已暂存等同于固件已消费，也不能断言 DIR 拒写或某个缺件就是根因。

| ODM 配置文件 | 按 open 到 close 累计读取 | 能确认的最后一步 |
| --- | ---: | --- |
| pakala_mtp_alsps.json | 5,115 B | 前置公共配置读完 |
| pakala_mtp_alsps_hw_tcs3720.json | 10,458 B | 前置芯片参数读完 |
| pakala_mtp_cct_rear.json | 7,409 B | 后置候选配置读完 |

三项均与实际文件长度一致。尚无证据区分配置匹配、上电、总线探测和发布阶段的失败。下一次如获准做 RAM 实验，应先对齐启动时序、按请求记录所读组名的分类计数、核对配置选择与 SUID 发布时间。禁止放开 persist 写入、伪造写成功或从 AP 抢用 SSC 总线。

`index.log` 记录 ext4 ro,nosuid,nodev,noexec,norecovery。RPC 启动时 CapEff 和 CapBnd 均为零，NoNewPrivs 为 1。机上缺 diff，本地比较 live 与 post 的 25 行筛选内核消息完全相同。`guard-after.log` 和 `post.log` 同一启动会话均有 RAM-RO-PASS、FastRPC root:root 0600、ADSP running，live 末尾 cleanup OK。该检查只覆盖日志筛选范围。

## ColorOS 17 屏下光感证据

本节只检查 `op13_kernel_6.18-main/` 与 `out/port74/stock17/`。**可以确定前置有按亮度分档的漏光校准，无法确定当前 DBV 的传输协议、补偿执行端或前后融合算法。** 以下路径除注明外均相对于 stock17。

### 前置与后置

- `odm/sensor/sensor_config.json` 中 android.sensor.light 使用 module_ignore。proximity 对应 TCS3720 的 under_screen。qti.sensor.wise_rgb 类型 33171028，TCS3720 模式列出 hight_speed_pwm、rgb_in_service、support_multi_bri、support_nine_bri、clock_cali_60hz、gain_cali 和 factory_cali。第 96–104 行的 BOE 漏光标定亮度依次为 **255、599、836、1027、1225、1578、2154、3004、3515**，增益标定亮度 1578。每档 W_VIEW_R/G/B/C 的配置初值为 -1。九个数字是亮度坐标，不能直接当作应扣除的 lux，亦未证实与面板 DCS 码值等比例。
- `odm/sensor/config/pakala_mtp_alsps.json` 将前置放在 SSC 总线 2、地址 57 即 0x39、IRQ 95，owner 有 sns_alsps 和 oplus_alsps。boot_config 中 als_type 与 ps_type 均为 2，use_fifo_scheme 与 sup_remote_proc 均为 1。
- 同目录 `pakala_mtp_alsps_hw_tcs3720.json` 的 key_config 给出 als_lb_algo=1、als_algo_ver=2、als_ud_buf_len=10、als_timer_ms=20、ps_timer_ms=70、pwm_freq=360、need_gain_cali=1。hw_cfg 有 lux_bri_level=1223、always_lb=0。algo_para_0 给出 sync_delay_us=[400,400,400,3500,3500,3500]、lb_brl_thrd=[1,65536]、duty_cycle=[50,50] 和多组高低红外 lux / CCT 系数。可确认存在同步、增益和分段换算参数，未证明运行时按某个公式插值，也不能把 1223 与工厂标定 1225 合并。
- `pakala_mtp_cct_rear.json` 定义独立的 ALS、RGB、flicker、spectral 配置，总线 2、地址 89 即 0x59、IRQ 12。publish_sns=0xf，device_id / device_id_1 为 0x20 / 0x08，矩阵索引 0 / 1。sensor_config 的 rgb_rear 与 spectral_rear 列出 SIP5009 或 TCS3449 两种用料。没有两颗后置同时工作的证据，也没有 ID 与型号的一一对应实测。lux_aod.json 的 12 / 50 是 AOD 配置，不能移作前后融合阈值。

### DBV 从哪里来

1. `op13_kernel_6.18-main/scripts/build_display.sh` 第 2–4、22 行指向外部 SM8750 display-drivers 源树。脚本提及亮度、PWM、AOD，vendor_fix.py 引用了 oplus_display_bl.c。当前目录缺少该通知发送端及相应 SSC 接收端的完整实现。
2. `vendor/init/init.vendor.sensors.rc` 第 49–52 行设置 /dev/ssc_interactive 和 /dev/ssc_screenshot_info 权限。`vendor/selinux/vendor_file_contexts` 将二者同标为 ssc_interactive_device。`vendor/selinux/vendor_sepolicy.cil` 第 18859–18863、19059–19063 行允许 hal_sensors_default 读取该设备类型和 vendor_sysfs_graphics，允许 hal_oplus_sensor_aidl_default 读写该设备类型、执行 ioctl 并写 graphics 文件。`odm/init/vendor-oplus-hardware-oplusSensor-V1-service.rc` 声明 ISensorFeature/default。
3. 优先核对显示事件经 SSC 字符设备进入传感器 HAL 的路径，同时保留 HAL 读取 graphics 属性的可能。权限只说明可访问。两个节点同标签，不能仅靠 SELinux 判定谁读了哪一个、是否传递像素统计或哪一个发送 DBV。rgb_in_service 也不足以证明补偿全在 ADSP。缺少 HAL 实现、面板通知结构、SSC 消息定义或调用时序，以及自动亮度策略代码。无法从这两棵树确认 DBV 到 sns_alsps 的消息号、载荷、时钟、逐机曲线、前后权重，甚至无法确认后置参与自动亮度。不能把后置直接取最大、平均或限幅描述成原厂实现。

### Linux 原生验证路线，尚未启用

1. 先恢复稳定 SUID 和时间戳，分别验证亮屏、息屏、近远遮挡及后置遮挡。不向未确认的 SSC 消息号写入。拿到配套显示通知端、HAL 收发代码或授权的只读事件记录后，用固定环境光下的 DBV 阶跃核对消息字段、单位、同步关系及固件是否已补偿。
2. 以 DRM 面板成功提交后的有效亮度为准，核对 backlight actual_brightness 与 HBM、PWM、熄屏切换。若硬件另有亮度映射，必须从驱动取已应用值。按变化通知并合并过时事件，按传感器积分窗口对齐，避免高频轮询和常态截屏。仅在协议明确后通过现有 SSC 客户端发送所需状态。若固件已输出校正 lux，禁止二次扣除。
3. 在恒定外光、不同 DBV、纯黑 / 白 / 彩色及局部画面、两种遮挡方向下比较前后通道。若固定 DBV 时读数随内容改变，单变量 DBV 表不足。以实测逐机标定、曝光和增益验证通道残差，缺项则保持手动。背面受桌面、手掌和逆光影响，不能直接作为前置真值。
4. 建议将方向不同的后置读数仅作变化一致性检查。亮度刚改变时丢弃跨越切换的积分窗口。若前置只随自身亮度持续抬升，外光未证实变化，冻结继续上调。稳定后再经滞回和速率限制恢复。后置被遮挡或过期时不据此强制降亮。用恒照度下的多次阶跃确认无自激，再测真实环境光变化能正常跟随。此为防正反馈设计，未作为 ColorOS 事实或已落地功能计分。
5. 保留标准 backlight 和传感器接口，能取得可信 lux 后供 libssc / iio-sensor-proxy 或原生 IIO 消费。桌面亮度策略留在现有消费者，内核不硬编码融合权重，不引入 Android 兼容服务。若最终必须增加专有报文或常驻用户态组件，先单独评审。

## 单包与验收

[只读单包说明](../../packaging/sensors/native/README.md) 和 [离线测试](../../tests/test_oneplus13_ssc_readonly.py) 已落盘。候选 `oneplus13-ssc-readonly-aarch64.tar.gz` 配套 `readonly.sha256`。这是本地 ARM64 ABI 暂存包，跨发行版应重编。私有 RPC 库与静态配置随包，快速退出补丁单独供发行版配对构建。新助手仅接受 --serve，在独立命名空间中先检查块只读，挂载同一设备，只复制允许的传感器文本到 noswap tmpfs，过滤索引，卸载后封为只读，去除能力再执行 RPC。没有原始 serial 文件、整分区映射或常驻校准脚本。机型、764 个可选及必需组名、静态 socinfo 和目录是板级约束。准备时逐文件打开有一次性成本。此封装尚未在手机上运行。

| 检查 | 结果 |
| --- | --- |
| python3 -B -m unittest discover -s tests | 1153 项，跳过 33，失败 0。含 8 项新回归。见 unittest.log |
| node out/port74/native22/check-page.js | 97 项渲染、问题筛选、重置、搜索、展开通过。见 check-page.log |
| ARM64 交叉构建和 QEMU | readonly.log 中 RPC 9/9，含写模式及索引隔离。shutdown.log 中属性 1、取消模拟 14、代理方向 3 项通过 |
| 快速退出 | 既往独立进程在启动 0.4、1.5、2.5 秒后收到 SIGTERM，三次约 64 ms 退出。此轮没有重复真机计时，不能外推到整机关机。嵌套 GLib 循环的重入风险待复测 |
| 构建限制 | 助手单独通过 -Wall -Wextra -Werror。首次给整个 RPC 构建强加 -Werror 时上游存在未检查 I/O 返回值的告警，按标准选项重建通过。代理构建有 GLib 版本探测和未使用变量告警 |

## 镜像

- `out/port74/native30/boot/boot-denial-74-25b212f7.img`，30,072,832 B。
- SHA256 为 `25b212f730446a62b35e720b86e42b62e3cc703c8bd74391b27d4bdb8ae4cbba`。
- 已有 components-final.log、fullbuild.log、check-combined.json 记录组件及完整构建和 418 项负例。复核 boot/SHA256SUMS、镜像 JSON、9 项输入、#27–29 基线，重跑 check-image.py 与原 check-image.log 一致。1188 模块、12 个覆盖项，A / B / 原厂 17.0.2.300 的保护节点及保留区检查通过，马达仍禁用。镜像不包含本次用户态候选。未改内核或 DT，无需重复构建。
