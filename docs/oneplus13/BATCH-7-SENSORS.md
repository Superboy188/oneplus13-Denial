# Batch 7 · PJZ110 传感器与 native32 / native33 交接（2026-12-30）

**交付边界与代价**：native32 与 native33 已先后临时引导；#33 冷启动验收通过。ADSP 需要常驻的标准 hexagonrpcd 和桌面使用的 iio-sensor-proxy；板级 C 助手每次启动读取一次白名单、在私有 noswap tmpfs 占用少量不可换出内存，随后 exec，不留脚本或额外校准进程。#30 约 87 ms 的只读挂载是历史值，不能推算本版启动耗时。按需订阅仍有 DSP 唤醒与 IPC 开销，未测功耗。取消操作沿用嵌套 GLib 主循环，增加了订阅重入处理。依赖 systemd/udev 的是本次集成；移植需按目标 ABI 重编并适配包路径。RAM 镜像替换了两个发行版文件，包管理器版本记录仍为基线，直接升级会覆盖补丁。未引入 Android 服务或自建亮度守护进程。

**自动亮度未开放默认闭环**。后置 lux 可选接入标准 LightLevel；背面遮挡会偏暗，反射光也可能干扰。前置漏光和原厂副光感修正已能离线回放，已取得完整前置帧，但缺同步局部画面和同窗副通道验证。没有把测试回放当作实机标定。未经评审不引入屏幕抓取、定时轮询或私有显示协议。

## native33 · 冷启动修复与真机验收（2026-12-30）

**新增代价**：只改现有 iio-sensor-proxy 3.9，不加常驻进程或额外服务。仅在带 SSC 标记的设备出现时补查缺失类型，首轮后最多 5 次，GLib 退避 250、500、1000、2000、4000 ms，共用 10 秒取消期限。截止时间用于中断发现，不是整机关机时间保证。此机默认缺 ambient_light，热验实际额外查了 5 次，有短时 QRTR IPC 和 DSP 唤醒开销，未量化耗电；已成功的设备不重开，结束后没有重试定时器。标准 libssc 默认查单次 SUID，没有向代理公开连续 SUID 订阅接口。暂未扩展 ABI。真正永久缺失或超过窗口才发布且无新设备事件时，仍可能缺席。

- #32 实际引导图形目标约 15.12 秒，persist 只读窗口 70.779 ms。13.870309 秒监听器就绪，14.241486 秒固件仍在请求配置，14.244627 秒代理报告无传感器并正常退出，故失败单元列表为空。同次启动稍后隔离代理发现运动、距离、指南针，九类 SSC 直接读取成功。排除了永久缺硬件和服务未启动。代码确认代理对首轮空结果直接退出，libssc 只等 registry；未记录 #32 启动期各 QMI 回复，不能把每个空值或每个配置缺失定为唯一原因。
- [late-ssc.patch](../../packaging/sensors/native/iio-sensor-proxy/desktop/late-ssc.patch) 在桌面系列末尾执行。SSC 按 udev 标签匹配，真正 open 成功才公布，去掉原有探测打开、关闭后又打开的重复操作。缺失项独立重试，处理预先 Claim、首帧前 Release、热拔出及 SIGTERM，超时取消与正常订阅分离。使用 desktop.py 从固定来源重建，保持 libssc、系统服务、板级配置和 boot 不变。专项测试见 test-late-ssc.c 和 out/port74/native33/test-late.sh；脚本在本地构建目录用真实代理对象、GLib 事件源及模拟驱动运行，推进时间源而非等待墙钟。
- #33 代理先在 #32 的 /run 临时热验，首次读到距离、加速度，稍后指南针也可用，方向 normal。SIGTERM 至测试程序回收约 215 ms，已清理。用户手动进入 fastboot 后只执行 fastboot boot；当前 DT 的 mode-bootloader=2 绑定 nvmem-reboot-mode，软件请求会走 PMIC SDAM 0x7100+0x48 的 nvmem_cell_write 路径，未调用。主机 USB 临时服务已关。
- #33 冷启动从 fastboot 到 USB 只读保护核验 23.09 秒，内核起算约 16.31 秒到图形目标。persist 15.142448 至 15.210298 秒 ro without journal，67.850 ms 后卸载。RPC 15.213123 秒、代理 15.303857 秒启动，至 255.64 秒两者仍为原 PID 605 / 660，NRestarts=0，无手动拉起。固件两处写请求拒绝，私有 0700 只读 noswap tmpfs、能力全零、NoNewPrivs=1。145 节点只读、写入及丢弃均零、马达禁用、Iris 仍绑定，手机 loop0 SHA 与交付一致。单次冷启动达标，不能推断所有启动延迟或实际补查轮次。
- 未手动订阅前系统总线已有加速度、距离、指南针，竖屏 normal。monitor-sensor 两个窗口覆盖 normal、right-up、left-up、bottom-up，距离多次 0↔1。用户确认桌面正常识别，旋转锁定开启，未修改偏好；解锁后的画面旋转单独复验。固件全零矩阵回退 identity 的提示来自 libssc，代理另用 hwdb 校正。倾斜值在 vertical 与 tilted-up 间多次变化，暂不改阈值。
- #33 分时读取 accel 69、gyro 48、mag 10、compass 13、proximity 1、gravity 7、rotv 7、wise_rgb 1、rgb_rear 5 帧。rotv 首帧 status 0，不能据此确认校准精度。#32、#33 均取得完整前置 68 字节帧（索引 9 分别为 60.1332、7.5896 lux），并发现 16 字节 ambient_light_rear。#32 后置两通道前三值均为 12.6、12.6、12.9；#33 rgb_rear 为 12.6、12.6、12.1，ambient_light_rear 为 13.5、13.5、12.5。分时采样，不能宣称二者同窗等价。ambient_light、light_rear 未找到，默认 HasAmbientLight=false，未启用自动亮度。两版都读回 ADC1/4=12、TX_DEC0/1=108，未重测声压。

交付 out/port74/native33/IMAGE-SHA256SUMS。相对 #32 只有 usr/lib/iio-sensor-proxy 和 usr/share/oneplus13-ssc/SHA256SUMS 内容变化。实测原始记录在两版 live/ 下。以下镜像复现与历史计划针对 #32，最新验收以上述记录为准。


## 镜像与复现

交付目录为仓库下的 out/port74/native32，以下用 N 指代。只使用 N/IMAGE-SHA256SUMS 中的三个文件。boot 与 rootfs 必须配套；压缩包只是重建 RAM 根的 staged 文件，不需要在手机额外安装。根目录的 SHA256SUMS 是内核输入，rootfs/SHA256SUMS 是根镜像与基础包列表。

~~~sh
N=out/port74/native32
(cd "$N" && sha256sum -c IMAGE-SHA256SUMS)
~~~

1. 参考 packaging/sensors/native/README.md。build.sh 验证 hexagonrpc 598b591 并应用只读、索引与就绪补丁。desktop.py 以固定来源准备 libssc 0.4.4 和 iio-sensor-proxy 3.9，按属性修复、取消、桌面系列顺序打补丁。stage.sh 将 RPC root、两份构建目录及板级服务装为一个 DESTDIR。离线 ARM64 参数见 N/build-paired-ready.sh、stage-ready.sh、run-extra-ready.sh。使用新工作目录，勿覆盖已交付镜像。
2. 设 OP13_SSC_STAGE 为 stage 的绝对路径（缺省 out/oneplus13-ssc/stage）。build-arch-plasma.sh 和 build-denial-ram.sh 调用 install-native-desktop.sh 校验、离线编译 hwdb、启用服务，安装 UCM、CLI、GTK。native32 复用 #31 已验证的 Denial 根和固件，在解包树应用同一入口，按 out/arch/owners 恢复六处特殊属组后重压。跨发行版使用源码补丁、板级数据和服务；发行版自行打包原库和代理，维持其 ABI、D-Bus 策略和 udev 基础规则。ARM64 /usr/lib 二进制包仅适用当前布局。
3. 内核检查：bash tools/oneplus13/build-linux-7.4.sh --components 和 --full。单测：python3 -B -m unittest discover -v -s tests。页面：node out/port74/native22/check-page.js。N/check-image.py、verify.py 分别检查 boot 与两版根镜像（后者需要已解包目录，用户命名空间内读取受限文件）。

## 冷启动链与失败边界

- 板级单元等待 by-partlabel/persist 和 fastrpc-adsp-secure 两个设备单元。#31 已确认设备存在且 FastRPC 为 root:root 0600。核对完整 DT model 后隔离挂载传播。块设备必须已由 RAM 引导置只读，O_RDONLY、BLKROGET=1，使用同一 FD 挂 ext4 ro,noload,nodev,nosuid,noexec，核对设备号及标志。拒绝不符条件，绝不回退到读写或日志恢复。
- 只处理 sensors/registry 下的版本、过滤索引与 764 个候选组名（不代表 764 个必有文件）。逐级拒绝符号链接、多硬链接、非法内容和敏感标识；不复制 serial、原索引或整分区。私有 0700 tmpfs 先卸载源分区，再链接公开静态配置、整体封为只读，关闭额外 FD、清能力和附加组。仅启动后的 RPC 进程树可见该视图。异常退出由私有命名空间回收；禁止并行启动第二个 ADSP 文件服务。
- oneplus13-ssc.service 使用 Type=notify；listener 注册且 adsp_listener_init2 成功后才发 READY=1，错误返回上层。启动限时 30 秒，60 秒内最多两次。代理通过 Requires/After 等待；就绪只保证监听端，不保证所有 SUID 已发布。冷插时保存早到的订阅、释放按发送方撤销、广播可用性，四种 SSC 驱动串行处理嵌套 Claim/Release。约 64 ms 是历史三次隔离代理收到 SIGTERM 后的结果，不是关机 SLA。
- bmi26x 原厂 orient 为 -X,+Y,-Z，已作用于 SSC 设备坐标。#30 竖屏样本 (0.134,9.357,2.964)，代理要求竖屏 -Y。板级 61 规则从 hwdb 键 sensor:modalias:platform:oneplus,dodge:fastrpc-adsp-secure 取 ACCEL_MOUNT_MATRIX=-1,0,0;0,-1,0;0,0,1，补 ssc-accel、ssc-proximity；原有规则提供 ssc-compass、ssc-light。70 规则避免重复。该键为板级包显式导入，不能当作所有 Sun MTP 的通用校正。

## 光感证据与回放

原厂 17.0.2.300：odm/etc/sensor/sensor_config.json 给出 BOE 白屏标定点，my_product/etc/fusionlight_profile/fusionlight_Main_1_3.json 是 23821 / SM8750 / 面板 1 / 模组 3 的 V2.1 参数。#31 只读注册表确认 TCS3720 配置和 devinfo.cct_rear_name=tcs3449。不能把默认模板或另一台手机的逐机值写入包。工具 tools/oneplus13/replay_fusionlight.py 只接受匹配 SHA 的原厂 profile 和单独的 wise_rgb_comp_scale JSON；不读块设备、不截图、不发布 D-Bus、不写亮度。

前置计算仅覆盖亮屏普通分支。读取 /sys/class/backlight/oneplus13-aa569/actual_brightness，同时检查 brightness 一致、bl_power=0、max_brightness=3515。#31 只读时为 914/914，内核发送 DCS 0x51，但无 get_brightness 物理反馈。不能对跨切换的积分窗口做静态扣除。V2.1 需要在 1440×3168 画面 (1010,148) 到 (1048,190) 的局部 RGB 及匹配权重，采样参数 200 ms，并有刷新率和时间偏移。现有 backlight 与标准 SSC 接口不提供这组同步画面信息。用纯白或 DBV 代替真实画面会过扣或欠扣。

- 每个通道按首个 DBV 不高于档上限选择档位。以 LinearityCompensation 的四项计算 L=((P0·DBV+P1)·DBV+P2)·DBV+P3。LightLeakageCalculation 将 (L,r,g,b) 的 0 至 3 次有重复组合按次序展开，与 35 项系数点乘。本 profile 的 LightLeakageRatio 恒为 1。将多项式乘本机 C_comp 对应分量 / LightLeakageGolden，非负截断后乘 max(1,weight/10⁸)，从同窗 RGBC 各通道扣除并限于非负。
- 普通亮屏候选 IR=max(0,(R+G+B−C)/(2C))，按 0.065、0.3 分档用原表点乘。回放对 C<1 拒算，不模拟指纹高亮、灭屏、低计数特殊策略及后续场景滤波。离线用主机浮点而非逐指令模拟 binary128 和 Android float。
- 原厂显示 overlay 23821 启用双光感。SensorDelegate 首选 qti.sensor.bri_light，主备用 android.sensor.light，副 qti.sensor.light_rear。LuxEventResult.calculateAuxLux 五段转换见工具 auxiliary_lux。可信、同时有效、稳定的一对事件取主值与修正副值较大者；真实事件有历史状态、距离遮挡、手电筒、红外、场景与迟滞。单独的 OplusColorAmbientAdapter 比较两边最多十次的平均 lux，用胜出侧最新 CCT/lux 进入色温滤波，不是背光融合公式。
- 后置 rgb_rear 历史样本第 0 项是色温、索引 9 为 lux。原厂 light_rear 有单独 HAL 处理函数，不能保证两个输出完全等价。标准 libssc 扩展只接受明确选择的 10 浮点有效帧，拒绝状态无效、负数和非有限 lux。默认仍为 ambient_light，#30 未发现该标准源。未加软件增益或后台调光。

## 历史验收步骤与后续光感验证

1. 先核对 UFS 全只读及六盘写入/丢弃计数，再看 systemctl status oneplus13-ssc iio-sensor-proxy、journalctl -b -u oneplus13-ssc -u iio-sensor-proxy。核对进程内外 mountinfo 均无 persist 残留，私有 tmpfs 只读，普通用户无校准视图。记录重试、拒写、QRTR、D-Bus 发现耗时；不执行额外挂载和校准写入。
2. 使用现有只读 SSC 客户端分别确认 accel、gyro、mag、compass、gravity、rotv、proximity、wise_rgb、rgb_rear 有有效事件与时间戳；不是九个 D-Bus 属性。monitor-sensor 核实竖屏 normal、倒置 bottom-up、右边朝上 right-up、左边朝上 left-up；桌面实际旋转、遮挡 NEAR/FAR、取消订阅、息屏释放另验。整机关机测试须另行授权，禁止卸载 qcom-iris。
3. 仅在允许临时调整 RAM 服务后测试后置来源。以下操作会重启代理，不重启手机。本轮未执行：

~~~sh
opt=/run/systemd/system/iio-sensor-proxy.service.d/80-rear-lux.conf
sudo install -Dm644 /usr/share/oneplus13-ssc/rear-lux.conf "$opt"
sudo systemctl daemon-reload
sudo systemctl restart iio-sensor-proxy.service
monitor-sensor --light
# 退出监测后恢复
sudo rm -- "$opt"
sudo systemctl daemon-reload
sudo systemctl restart iio-sensor-proxy.service
~~~

4. 保持外部照度、角度和距离固定，外部照度计独立记录；先停桌面自动调节，在黑、白、红和变化画面各做 10%→100%→10% 多轮阶跃，记录 DBV、时间戳、画面统计、前后原始事件和 LightLevel。排除跨切换积分窗，比较各平台中位数与恒亮时的噪声和仪器误差。若随 DBV 单调漂移超过基线、画面数据缺失或遮挡导致错误，禁止默认启用。再独立改变外光确认跟随，最后才验证桌面消费者闭环不自激、不冲顶，测息屏唤醒和功耗。缺粘合接口时先评审合成器侧最小统计接口，不抓取整屏。
5. 用普通用户启动 oneplus13-hw-test 或菜单“硬件自检”。复测 UCM 开关、近讲电平、剪切和有效位；不自动执行 NFC 或闪光。保留 27–31 回退资料。
