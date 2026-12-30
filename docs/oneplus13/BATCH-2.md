# OnePlus 13 · Linux 7.4 Batch 2 离线交接

2026-12-30。以 #27 和 Batch 1 为基线，保留原实机评分。未重启或刷写手机，未切槽、挂载 persist、修改发行版或操作在线 Iris。只通过 #27 助手检查保护状态和读取系统信息。没有运行完整构建、打包、发射红外、读卡或给马达通电。

## 证据和选板

主机用 stock.py 按项目 23821 和 PCB 0x28 匹配。17.0.2.300 的 dtbo.img 为 Overlay 5，stock-a.bin 为 4。vendor_boot.img 按 qcom,msm-id 的 0x0100026a / 0x20000 匹配第 2 项 Sun Alt. Thermal Profile v2。未用 T0。6.18 参考仓库的 device/op13/stock/vendor_dlkm.load 和 scripts/build_vendor.sh 用于确认模块及构建路径，仓库本身未包含这些厂商驱动的完整寄存器实现。

在主机上只读提取 vendor_dlkm.img 的模块，未加载。qcom-hv-haptics.ko 与 out/port74/stock17 副本逐字节一致。结合 stock17/oss.json 固定的 OnePlusOSS android_kernel_modules_and_devicetree_oneplus_sm8750 提交 d50b305f7da9e14715a25120a4ac7b1a4b8b97c3，按 Git blob 标识核对 magnetic_cover 和 vendor/nxp/opensource/driver/nfc 源文件。另核对 OnePlusOSS android_kernel_oneplus_sm8750 的 drivers/input/misc/qcom-hv-haptics.c，所用源文件 SHA256 为 8bf939e279ab5fd4bbd7abf9f21af5c3327424789c2e80da713db328b89e79d1。厂商模块、镜像和原始会话日志不随补丁发布。

## 磁吸配件霍尔

Batch 3 更正了配件语义。MXM1120 用于磁吸壳和 AIRVOOC 磁吸配件，当前补丁只报告 EV_SW / SW_DOCK。

- 补丁 29-mxm1120-cover.patch、combined.dtsi、peripherals.config 和 series。fragment@76 的节点名 magneticcover@11 与实际 reg 不同，按 0x0f 接 i2c_hub_9。独立于 0x10 的 AK09970。fragment@77 指定 GPIO 65、2 mA、上拉，0x2002 与厂商默认下降沿和 ONESHOT 一致。按原厂顺序先启用 L2B，再启用 L1B。
- 对照 mxm1120_include.h、magcvr_mxm1120.c 和 oplus_magcvr_mxm1120.ko 的 mxm1120_chip_init，0x4c0 比较 ID 0x9c。驱动在任何寄存器写入前先读 0x09，异常即退出。0x07 软复位后再核 ID。0x00 写 0xf0，0x01 写 0x81，0x08 从 0x40 切至 0x41，80 Hz、10 位。0x10 起读三字节，只接受 DRDY 和 10 位模式。高字节 7:6 为有符号值的 9:8。按 0x05 至 0x02 降序写上下阈值，最后 0x00 写 0xf1 清中断。无 eFuse 或 I²C 禁用操作。
- magnetic_cover_core.c 默认双极性。绝对值大于 150 吸附，小于 125 移除，含边界的迟滞区保持原状态。50 步进窗口在下一切换点截断。farmax_th 的 50 在参考代码仅用于记录和诊断，不充当移除阈值。状态只在阈值和清中断均成功后提交。I²C 出错后延迟重试最多五次，持续故障可能等到下一次恢复才重新初始化。挂起停止采样，恢复重读，未配置配件唤醒。实际磁吸壳和滑块串扰待测。

## S3910 与红外

- dodge-s3910-spi.c、触摸 dtsi、functional-source-lock.json。设备声明 wakeup-source，注册后关闭 power/wakeup，默认仍断电。启用后保留 VDD、AVDD 与复位电平。触摸和手势分开协商并回读描述符。手势报告只含 0x10 的 8 位 ID，动态项 0xfe 仅启用 bit 0，再写 0x09 为 1。仅 REPORT_TOUCH 且长度 1、ID 1 才上报 KEY_WAKEUP 按下和释放。恢复先退出手势再恢复原 LBP。切换失败关电并返回错误或记录错误。
- GPIO 162 为 LEVEL_LOW，SM8750 映射到唤醒线 109。挂起给 IRQ 配置唤醒。线程在总线不可用阶段屏蔽该中断并记下事件。子设备恢复在 spi_geni_resume 之后，检查控制器未挂起，再消费延迟或未决帧，平衡屏蔽深度。未让中断线程在 spi4 和 gpi_dma1 恢复前访问 SPI。仅主机模拟排序，未验证真实 GPI、面板回调时序、功耗和误唤醒。启用手势会增加待机供电，未增加常驻服务。
- ir-dodge-spi.c、sources.json 和 combined.dtsi。基础树 L9B 上限 3008000 µV，Overlay 5 的 fragment@88 覆盖为 2960000 至 3104000 µV。投票、能力与回读均按闭区间。移除无效的 effective_speed_hz 检查，保留 5 MHz 请求、50% 和 500 ms 上限。实际发射频率仍待测。

## NFC 与服务

- fragment@82/nq@28 的 VEN 为 34、CLKREQ 为 35、主 IRQ 为 75。nxp,sn-vbat 的 GPIO 174 为 VBAT 异常监测输入。common.c 读取 vbat_irq，nfc_vbat_monitor.c 第 279、290 至 293 行按 GPIO_IRQ、下降沿和 ONESHOT 请求。nxp-nci.ko 的 nfc_vbat_monitor_init 位于 0x4718，0x4764 装入 0x2002，0x477c 请求中断。处理函数 0x4440 屏蔽中断，工作队列 0x4548 调用 nfcc_vbat_recovery。没有证据将 174 当供电输出或板号输入。下降沿证实事件方向，不能据此推定电源使能极性。
- 7.4 nxp-nci/i2c.c 无独立 .pm 或 regulator，使用 enable 与可选 firmware GPIO。i2c-core-of.c 识别 wakeup-source，i2c-core-base.c 第 549 至 563 行初始化唤醒并登记主 IRQ。#27 只读确认 0x28 的 power/wakeup 为 enabled。没有重复调用 enable_irq_wake。nxp,nci.yaml 只允许一个中断。厂商的第二路异常恢复需要独立协议验证，本批不申请 GPIO 174、不复位 NFC、不增加虚构电源。
- 删除 devices/oneplus13/nfc/oneplus13-nfc.service，更新 package-source-local.py 和 verify-complete-image.py。旧服务强制 modprobe 并最多等待 10 秒。保留 DT 模块别名自动加载和按需 ram-nfc-poll.py，保留旧镜像禁用名单。旧镜像未重新打包，原来声明自动启动的旧清单与新校验器不兼容。标准路径原已排除电池刷新、显示和旧硬件服务。其余有旧测试或旧包依赖的文件保留。
- build-arch-plasma.sh 生成的 oneplus13-arch-keyring.service 在无 trustdb.gpg 时执行密钥初始化、填充和更新 CA。历史 1.541 s 不能直接等同于可节省的启动时间。本次 #27 只读观测起止单调时间为 28176168 和 28566115 µs，差 389947 µs，graphical.target 为 3.722 s，所示关键链没有该服务。未改密钥和发行版包。若继续优化，先对同一冷启动记录关键链和各子命令耗时，避免预制或共享私钥。

## PMIH0108 安全审查，禁止通电

补丁 30-qcom-spmi-haptics.patch 只匹配 PMIH0108 和 Dodge，兼顾 ABL 的精确机型。DT 明确 disabled。原厂 fragment@10 有 f000、f100 和 f200，7.4 qcom,spmi-haptics.yaml 只允许 cfg 和 ptn 两段。保留绑定要求的 fifo-empty 中断声明，驱动不申请 FIFO IRQ。fragment@12 的 SDAM 位于 PMK8550 的 9d00，驱动不访问或映射它，也不操作 HBST。探测只读两个模块的主版本，均为 5 才注册。

1. 仅一个 FF_RUMBLE 效果槽，拒绝延时和零时长，无循环播放。VMAX 按 50000 µV 编码，最大 48 即 2400 mV。无 7490、3600 mV 路径。仅直驱幅度 f126，播放 f04c 写 0x89。未做 feedbackd 实机联调。
2. f049 正弦，f05c/5d 写 0x0602，即 1538 × 5 µs。原厂 7692 µs 向下对齐至 7690 µs。f050 开环正弦制动，f170 起写原厂 ff 3f 1f 及五个零，自动谐振开启。名义周期不保证实际振动频率。
3. f04e 必须为零，f00c 任何故障含短路 bit 2 均拒绝，拒绝接管正在播放的硬件。配置回读，启用前后重查。播放期间每 10 ms 请求复查，空闲无轮询。不清故障或强抢 SWR。异常立即尝试停播、幅度清零并关闭模块。停机错误锁定并重试，不能证明总线失效时已断电。
4. 选择单次 250 ms 软件硬上限。高精度定时器从配置前开始计时，触发高优先级工作队列，拒绝延长。正常停播另留约 23.1 ms 的三周期制动，制动中复查故障。close、suspend、shutdown、remove 阻断新请求并同步取消工作与计时器，已接管时强制停机。调度延迟、SPMI 阻塞和 SWR 检查后的竞争仍可能影响物理安全。软件看门狗无法提供独立硬件断电保障。
5. 未实施厂商 SDAM 校准恢复、阻抗检测、升压和专用规避序列。需用户审查限压、制动、时限、外部限流及故障断电条件并明确授权后，才能另议启用。禁止将离线通过视为可直接通电。

## 电池设计容量裁决

stock-a.bin 覆盖 4 的 fragment@52 和 @57，以及 17.0.2.300 覆盖 5 的 @53 和 @58，分别给出 virtual_gauge/silicon_p_770 的 5920 mAh 和 batt_num=2。oplus_hal_adsp.c 第 6641、6741、6770 行附近分别使用 0x10000 的 word 4、6、8 作为 RM、FCC、SOH。oplus_mms_gauge.c 第 4621 至 4625 行的串联分支使用两路 Qmax 之和计算健康度。

0031-dodge-battery-telemetry.patch 及 7.4 的 03-battmgr.patch 只保留 word 7 和 8，按需缓存一小时。#27 的标准 CHARGE_COUNTER、CHARGE_FULL 分别直接取独立属性 14、17，未从 word 4、6 换算。#27 只读检查时两者都是 2430000 µAh，容量 100%，552 次，SOH 100%，电压 4459000 µV，最大电压 8900000 µV。原始 RM、FCC 未导出，不能把标准属性冒充同帧原始值。未更改跟踪、加载模块或请求新的私有接口。

| 假设分母 | 历史 2480 mAh | 本次 2430 mAh |
|---|---:|---:|
| 旧表 4000 mAh | 62.00% | 60.75% |
| 整包标称 5920 mAh | 41.89% | 41.05% |
| 简单折半 2960 mAh | 83.78% | 82.09% |

均不能证明真实健康度。保留设计容量隐藏和标准 SOH，不新增 monitored-battery 或改用户态。需要下一次获准的 RAM 观测同时取得原始 RM、FCC、SOH、两路 Qmax 和标准属性，核验所选电芯配置及单位后再决定设计容量。

## 最终验收

- `bash tools/oneplus13/build-linux-7.4.sh --components` 通过。编译 MXM1120、PMIH0108、S3910 和 IR 目标，组合 DTB 的 175 项反向校验通过，含误启用马达、越压和添加 NVMEM 访问的拒绝用例。
- `python3 -B -m unittest discover -s tests` 通过。1138 项中 1105 项通过，33 项跳过，零失败、零错误。
- verify-linux-7.4.sh 调用 check-batch2.py 从实际构建树提取 C 逻辑，unittest 从仓库补丁和源文件提取同一逻辑。tests/batch2_* 覆盖霍尔 2048 个有符号输入和历史状态组合、13 个启动及 6 个 IRQ 故障点，马达寄存器顺序、54 个 I/O 故障点、读回异常、SWR、超时和退出，触摸掉电、双击、无效帧、唤醒失败回滚、延迟中断和父控制器不可用，红外电压边界和释放投票。原有 gauge 解析、缓存、超时和设计容量隐藏测试通过。
- 主机测试使用模拟寄存器和调度回调，不能证明物理时序、并发竞争和电气效果。未执行完整构建和实机验收。
