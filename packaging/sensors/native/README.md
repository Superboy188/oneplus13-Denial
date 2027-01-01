# OnePlus 13 只读 SSC 单包与通用补丁

[Batch 5 验收记录](../../../docs/oneplus13/BATCH-5.md) 区分了 #28 的手动实验和本目录的离线候选。[Batch 7](../../../docs/oneplus13/BATCH-7-SENSORS.md) 记录了 native32 的发现竞态和 native33 真机冷启动通过结果。构建不访问手机。源码和校验值见 [sources.json](../sources.json)。

## 只读运行包

从仓库根目录构建，传入本地 hexagonrpc 598b591 压缩包和一个尚不存在的工作目录。

```sh
p=packaging/sensors/native
"$p/build.sh" "$archive" "$work"
python3 -B -m unittest discover -s tests -p test_oneplus13_ssc_readonly.py
```

构建机需要 Python 3.11+ 且支持 tarfile 的 data 过滤器、patch、Meson、Ninja、C 工具链以及上游构建依赖。交叉编译时给 build.sh 追加 Meson 的 --cross-file 参数，并通过 CC 指定与其一致的助手编译器及 sysroot。交叉文件需要可运行测试的 exe_wrapper。脚本先校验源码，依次调用仓库的 prepare-hexagonrpc-readonly.py、应用 registry-index.patch、运行 9 项 Meson 测试，再生成单个发行版打包目录 `$work/root`。只采用退出码为零的新目录。由发行版在目标 ABI 上重建，将文件属主统一设为 root，由 init 创建 0700 的 /run/oneplus13-ssc。

- `/usr/lib/oneplus13-ssc/` 包含 prepare、专用 hexagonrpcd 和私有 libhexagonrpc.so.0.5。只给这个进程设置库路径。没有全局库替换、Android 属性服务、常驻 Python、额外轮询或安装钩子。
- `/usr/share/hexagonrpc/dodge/` 仅含经审核的 socinfo 和静态配置。data.py 复用仓库的来源校验，逐机分组只提取文件名编译到助手。打包时不包含手机的分组值、原始索引、版本副本或 serial。
- 进程入口为 `/usr/lib/oneplus13-ssc/prepare --serve`。需要目标内核支持私有挂载命名空间、tmpfs noswap、ext4、close_range 和只读块设备。系统须已提供 by-partlabel、ADSP、安全 FastRPC 节点和匹配的固件。运行依赖目标 libc 和随包 RPC 库。[systemd 服务](service/oneplus13-ssc.service) 由 stage.sh 打包、RAM 根装配时启用。注册并初始化 DSP listener 后发送 READY=1，通知失败终止。其他 init 可监督同一前台进程。禁止与其他 ADSP 文件服务并行。代理启动排序不能证明 registry 已就绪。
- 只支持 PJZ110 的实测 DT model、目录布局和校准组。每次启动只在私有 tmpfs 暂存一次，按文件读取会增加启动 I/O。固件版本变化后须重新审核白名单。未加入通用内核或 initramfs。

助手先隔离挂载传播，在空目录上挂 root 专用、不可交换的 tmpfs。只用 O_RDONLY 打开 persist，要求 BLKROGET 已为 1。通过同一文件描述符以 ext4 的 ro,noload,nodev,nosuid,noexec 挂载，核对设备号与挂载标志。它不会设置块设备状态或进行日志恢复。逐级 O_NOFOLLOW，仅检查 sensors/registry 及其 registry 子目录的精确条目，拒绝多硬链接、非普通文件、超长、二进制、转义和敏感标识。索引只保留已暂存名字并保留顺序。必需组缺失直接失败。原分区卸载后才链接静态配置，将整个暂存挂载改为只读，清除额外文件描述符、能力及附加组，再执行 RPC。进程树退出后命名空间销毁。RPC 只映射暂存树，拒绝写入和更新模式。生产构建关闭详细 RPC 日志。

## SSC 冷启动（native33）

用 desktop.py 应用整套系列。最后的 [late-ssc.patch](iio-sensor-proxy/desktop/late-ssc.patch) 区分 FastRPC 就绪和各传感器发布，SSC 只在成功打开后宣布可用。缺失类型最多补查五轮（250 ms 起指数退避，10 秒发现取消期限），已有设备不重开。默认不存在的 ambient_light 会产生五次额外查询，结束后无后台重试。不可用类型仍按缺失处理，不依赖无限重启。升级时保留发行版原 D-Bus 与 PolicyKit 策略。

[test-late-ssc.c](iio-sensor-proxy/desktop/test-late-ssc.c) 包含已打补丁的代理主文件。用启用 SSC 的 Meson 构建参数和对象链接（跳过原 main 对象），以模拟探测回调和 D-Bus 信号接收端验证真实 GLib 调度。覆盖分批注册、永久缺失、无匹配、早到订阅及释放、超时、移除、终止。ARM64 本地复现命令见 out/port74/native33/test-late.sh。

## 快速退出补丁

这对补丁独立于默认 series。native32 通过 desktop.py 配对集成，另含嵌套订阅串行化、冷插拔与后置 lux 选项。约 64 ms 是此前隔离进程三次 SIGTERM 实测，未设置固定延时，也未验证整机关机。

```sh
python3 -B packaging/sensors/native/shutdown.py "$newdir" "$libssc_archive" "$proxy_archive"
```

脚本校验两个本地压缩包，在新目录内按序应用 libssc 0.4.4 的属性修复和 [取消补丁](libssc/shutdown/series)，另对干净 iio-sensor-proxy 3.9 应用 [代理补丁](iio-sensor-proxy/shutdown/series)。分别用 Meson 构建，代理开启 -Dssc-support=enabled，运行时配对使用对应 libssc。原 tools/oneplus13 文件名是指向这里的链接，请勿重复应用。代理用 GLib 信号源取消正在等待的发现与首条上报，libssc 在发起线程的主上下文处理取消，保留正常重试逻辑。嵌套主循环可能导致回调重入，需继续测试并发和关机。

- 运行 [14 项模拟](libssc/shutdown/test-ssc-discovery.c) 的编译命令见文件头。测试替换 QMI 发送，覆盖等待、重试、传输失败、跨线程调度和首个 on-change 报告。
- 运行 libssc 的 `tests/tests-general -p /libssc/sensor/properties` 和代理的 `src/test-orientation`。后者仅覆盖方向处理。Python 回归另检查两份补丁能应用、注册 SIGTERM 并向四种 SSC 驱动传递取消对象。无本地源包时跳过相应源码检查。

## 默认上游补丁

[libssc/series](libssc/series) 只修正 available、stream-type、sample-rate 属性类型。[hexagonrpc/series](hexagonrpc/series) 只改构建工具 sscregistrygen，合并不同子项并拒绝冲突或覆盖。可独立作为 quilt 补丁目录，按 series 顺序对干净源码用 `patch -p1 --batch --forward --fuzz=0` 应用。生成工具需要 json-c，回归命令为 `python3 tools/oneplus13/test-sscregistrygen.py /path/to/sscregistrygen`。只在主机空目录生成测试数据，失败则弃用整批。不要叠加旧 erhai-sensors 诊断补丁。

## 板级桌面包

在独立构建目录执行（示意为原生 /usr/lib 布局，其他 ABI 请用发行版自己的库和服务路径）：

~~~sh
python3 -B "$p/desktop.py" "$pair" "$libssc_archive" "$proxy_archive"
meson setup "$pair/build-libssc" "$pair/libssc" --prefix=/usr --libdir=lib
ninja -C "$pair/build-libssc" src/libssc.so.2
# 让代理使用同一次编译的 libssc 头文件、pkg-config 和库；发行版可先单独打包该库。
meson setup "$pair/build-proxy" "$pair/iio-sensor-proxy" --prefix=/usr --libexecdir=lib -Dssc-support=enabled
ninja -C "$pair/build-proxy" src/iio-sensor-proxy
"$p/stage.sh" "$work/root" "$pair/build-libssc" "$pair/build-proxy" "$destdir"
export OP13_SSC_STAGE="$destdir"
~~~

stage.sh 的输出是 DESTDIR 与 SHA256SUMS；不要将其直接覆盖到运行中的系统。RAM 镜像使用 tools/oneplus13/install-native-desktop.sh 在离线树更新 hwdb、启用服务并装入 UCM 和自检。发行版发布应在其原生包内应用两个系列、保留原有 D-Bus 策略与 udev 规则，并安装板级配置。后置验证只给代理设 LIBSSC_LIGHT_SOURCE=rgb_rear，默认关闭。前置算法离线工具不安装到目标机。
