# PJZ110 · Batch 6 · native31 离线交接

2026-12-30 · SM8750 / oneplus,dodge / Linux 7.4.0-oneplus13-port74

**边界和风险**　仅离线构建和验证。37 覆盖已定位的空指针路径。38 消除一次可能打断枚举的操作，但 -71 的唯一根因没有得到实机证明。39 隔离未知应答，保留撤电未确认时的安全锁。若 GLINK 仍超时，NCM 仍可能无法恢复。Denial 卡顿与黑屏未定为单一根因。SSH 扩大到全部 IPv4 接口，仅在可信网络使用。未增加常驻服务或轮询，未修改显示栈和 Iris，马达保持禁用。

[进度页](progress.html) · [上轮基线](HANDOFF-30.md)

## 交付与配套关系

相对仓库根目录，校验清单为 `out/port74/native31/IMAGE-SHA256SUMS`。镜像含本机配置，限本机临时 RAM 引导，不公开分发。

| 文件 | 字节 | SHA256 |
| --- | ---: | --- |
| `out/port74/native31/boot/boot-denial-74-f5a99a9a.img` | 30068736 | `f5a99a9a5dc939bafcebba687b0ed29a1cab004ca23b90ea5dd45eee605d0c87` |
| `out/port74/native31/rootfs/rootfs.squashfs` | 1402654720 | `bc4d9b73d74e237f2b96c789143ae3cf152252d082d8a8bfd6208547fa2c2d0f` |

SSH 配置在第二个文件内。只换 boot 仍用 #30 rootfs 会继续只监听 USB。两个 rootfs 字节数相同，要核对摘要。复用原 Denial 包及账号，通过隔离挂载覆盖一个 sshd 配置后压制。忽略 SquashFS 目录记录自身的压缩布局大小后，文件清单只见 10-oneplus13.conf 变化。QEMU 运行镜像内同版 sshd -G 确认 0.0.0.0:22、AllowUsers superboy、AuthenticationMethods publickey，禁用 root、密码和键盘交互。IPv6 未启用监听。使用原公钥，未改实际 PIN、私钥或设备地址。撤销了中断前构建脚本内的固定 PIN 回退。没有联网实测端口。旧 Denial 暂存目录仍是旧配置，复用它重包时须复核，见本地 repack.sh。

## #30 证据和处理

现场资料为 `out/port74/native30/live-diag/` 的 dmesg.log、denial.log、drm.log。下表使用开机单调秒。用户确认双电芯显示正常，Wi-Fi 自动连接成功但略慢，Xbox 蓝牙手柄自动连接正常。94% 与 553 次已见于内核和 UPower。4382/6000 mAh 是锁容比例，固件 SOH 97% 应单列。

| 补丁 | 证据、处理和代价 |
| --- | --- |
| 37 WCD939x / MBHC | 1196.434 秒，pmic_glink_altmode_worker 调用 USBSS 和 codec mux，PC 在 report_plug+8，故障地址 0x49。x0 非空，x1 为零。对照本地 fault.asm，+4 从 mbhc 取 cfg，+8 读取 cfg+73。DP pin D 与模拟音频枚举数值相同。仅无 alt 时识别模拟音频，互斥保护 jack、组件生命周期与延迟上报，检查 started、cfg、jack，停止时同步 IRQ 并排空工作。原生 ASoC/Type-C，增加状态检查、互斥及停止等待。公共 MBHC 路径也影响其他使用者，模拟耳机和热解绑仍待回归。 |
| 38 USBSS | 1196.224 秒开始高速枚举，1196.455 秒 SET_CONFIGURATION 返回 -71 并掉线，1196.906 秒只确认四口 Hub，无法据此认定 U 盘或 USB 3 已就绪。SAFE、USB 和 DP D/F 中 USB2 已通时只切 AUX 和均衡器，避免重置 D+/D−。同时判 SVID，失败后允许重试。原生 regmap，额外缓存状态与分支，切换时仍有寄存器访问和微秒等待，硬件失步、供电、接头、Hub、DP 仍需验证。 |
| 39 battmgr | 1196.045 和 1196.352 秒出现未知 0x10009、0x1000a。Oops 截断 altmode worker，源码末尾的 PAN ACK 有丢失可能。1198.059 秒可选 gauge 失效，1199.083 秒起电池属性 -110 共 1033 条，1207.083 秒 UCSI GET_CONNECTOR_STATUS -110，1208.299 秒撤电未确认锁止，1213.227 秒 UCSI 写超时。另见 BT 超时。现有 OTG 专用匹配器已校验 opcode 和属性，39 阻止未知包完成普通电池请求，保留第一笔真实错误并只打印一次。复用板级私有 GLINK 属性与原有安全状态机，无新增服务。未知包和断链的因果未证实，未放宽超时后禁止继续供电的保护。 |

三处均无新增定时器或常驻唤醒。性能判断来自代码路径，未测真机功耗。主机 C 用例从实际内核提取函数并模拟寄存器、消息及故障，覆盖空值、启动失败、同值不同 alt、连通性、写失败重试、无关包、发送失败、超时、远端错误和锁止。无法模拟物理信号质量或全部 IRQ 竞争。

## 卡片上滑和黑屏

- deniald PID 644 在 1301.407 秒、1315.741 秒记录三个 Flutter output_pipeline 授权过期，completion_id 为 7583、7852、7853，均等候 2001 ms。1303.453 秒窗口恢复并出现新帧，1317.789 秒仍有 88、118、113 个触摸样本的窗口，1323.935 秒报告上一周期 1619 个 Dart 帧和 1531 次 shell 移动绘制。没有逐手势时间标记，不能把每次超时等同于一次上滑。
- drm.log 三份快照均为 active=1、1440×3168@120、XR30、fb=115，命令接口 vsync=20563、underrun=0。相同计数不能证明帧在持续提交。对应内核日志未见 DPU commit、fence、GPU fault、触摸 IRQ 错误或调度锁死。启动时 CPU 提示不支持，不能据此判定调度器故障。31 的 frame_pending 与平面分配、32 的 DIRTYFB 裁剪无直接异常证据。
- 优先排查 Denial 输出完成及窗口恢复。现场已发生内核 Oops、GLINK 和蓝牙超时，缺少同时刻的背光、DPMS、fence 和逐帧追踪，不能宣称纯用户态或黑屏同因。未加兼容层，也未回退 DRM。
- 下一次先不接 OTG，打开多个应用，反复上滑关闭后台卡片，分别记录返回主页、黑屏及恢复时刻。复现前后同步保留单调时间的 Denial 日志、背光、CRTC/plane、vblank/underrun、输入 IRQ、内核错误及线程等待点。区分有触摸无提交、提交无完成和 DPMS 关闭，再对照独立 OTG 会话。

## 可单独复制的按需自检

```sh
python3 tools/oneplus13/hw-test-demo.py --all --dry-run
python3 tools/oneplus13/hw-test-demo.py
python3 tools/oneplus13/hw-test-demo.py health
```

无参数显示菜单。单项可换为 speaker、mic、ir、nfc、flash、receiver。--all 实际执行前六项，排除听筒。--dry-run 仅打印计划，不访问设备。建议按权限分项执行，音频在已登录的普通用户桌面会话运行。避免对眼发光或对准受控电器发码。无需安装 Python 第三方包，不随 rootfs 常驻或自启。

- health 使用 PJZ110 基线 sda–sdf 共 145 节点、六盘写和丢弃次数及扇区、20 个 CPU/CPUSS 热区的 95/105/115°C 类型。电池为整包属性，按系统暴露值报告，无法拆出单芯 SOH。无线、IIO 与 FastRPC 节点仅说明接口可见，不证明实际采样或射频质量。
- speaker 按独立 Speaker 节点输出 48 kHz 左右低幅音，receiver 仅用独立听筒节点。mic 内存录音 3 秒，结束录音后限幅回放，无临时文件。优先 pactl、pacat、parec，未提供 pactl 时使用 aplay/arecord 默认路由，需要事先确认默认设备。全程不改系统音量、默认路由及功放控件。
- ir 使用 Linux LIRC 脉冲接口，NEC 地址 0x34、命令 0x56，38 kHz、33%，1 秒内一帧加八次重复，累计载波包络上限 110 ms。延误时中止，非实时用户态会有抖动。载波和占空比设置可能保留至后续客户端重新配置。
- nfc 查 sysfs、字符节点和可用的 neard 总线信息。仅通过 Linux NFC generic netlink 做最多 5 秒读卡发现，显示 NFCID1 或 ISO15693 UID，无 APDU、写卡和模拟。控制器已上电、被占用或仅有厂商裸节点时退出。可能需要 CAP_NET_ADMIN，UID 属敏感数据。
- flash 仅一组 white:flash，两通道各 12.5 mA。设置总 25 mA 和 40 ms 硬件超时并读回，约 20 ms 后主动关闭，异常清理并恢复设置。拒绝占用、取整不符和无硬件超时的接口。SIGKILL 或驱动故障时用户态不能保证恢复，硬件保护待实测。

## 离线验证和下轮验收

1. `tools/oneplus13/build-linux-7.4.sh --components` 通过，含 WCD、OTG、DPU、Iris 检查。
2. `python3 -m unittest discover -s tests` 共 1163 项，1130 通过，33 跳过，无失败。新增 10 项通过。另验 bash 语法与 Demo --all --dry-run。
3. `node out/port74/native22/check-page.js` 通过，97 项渲染和筛选、重置、搜索、展开正常。
4. `tools/oneplus13/build-linux-7.4.sh --full` 通过。复用 current，最终可缓存调用 51/51 命中。
5. 本地 `out/port74/native31/pack31.sh` 调用 build-ram-7.4.py 并独立回读。DTB 与 #30 字节一致，A/B 各 6 个覆盖层加原厂 6 个均通过。hv-haptics@f000 与校准节点 disabled。ramdisk 共 292 项，仅模块归档变化。1188 个模块中只有 snd-soc-wcd-mbhc 和 snd-soc-wcd939x 改变，USBSS 与 battmgr 内建。#27–#30 启动镜像摘要复查均通过。详见同目录 components-31.log、tests-final.log、page-final.log、full-final.log、check-image.log 和 verification.log。

下一轮仍以 RAM 只读为前提。先确认 145/145、六盘零写零丢弃、马达禁用，验证 USB 与 Wi-Fi 两条公钥连接，先测无 OTG 的 Denial。再分正反插、直连和四口 Hub 测 U 盘只读枚举、撤电、设备角色和 NCM 回切，复核电池更新、UCSI、蓝牙、DP AUX 及耳机。若再现锁止，保留首次 opcode/property/errno 与时间线，停止重复插拔，不绕过供电保护。最后分项验证自检，复核设备状态恢复和 UFS 计数。
