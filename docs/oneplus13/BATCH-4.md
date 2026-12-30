# OnePlus 13 · Batch 4 与 native29 离线验收

2026-12-30，PJZ110，Linux 7.4.0-oneplus13-port74。**已完成 RAM 镜像构建、打包和离线验证。暂不建议批准马达通电。** 本批没有连接手机执行操作，没有引导、刷写、切槽、挂载 persist、读写实机 SDAM、卸载 Iris 或给马达通电。无新增用户态服务、发行版包或 rootfs 改动。

- 镜像为 `out/port74/native29/boot/boot-denial-74-2369b634.img`，30,068,736 字节，主机权限 0600。
- SHA256 为 `2369b634cefa537af368cb3b0e933d373cfb027e53e21d1fa34aaf6c3fbe3881`。
- 真机基线是 `out/port74/native28/live/REPORT.md`。#28 临时引导成功，145/145 块节点只读，0 延迟探测、0 失败单元。仍有 12 次 sync_state 强制同步。#29 尚无实机结果。
- 使用项目 23821、PCB 0x28 匹配 17.0.2.300 的 Overlay 5。vendor_boot DTB 索引 2 为 Sun Alt. Thermal Profile v2，msm-id 为 0x0100026a / 0x20000。A、B 槽历史副本只用于覆盖回归。原厂节点清单与选板脚本见 `out/port74/native29/audit.log` 和 `audit.py`。

## 1. 磁吸霍尔

删除补丁 29、系列项、配置、构建目标、GPIO 65 引脚组、0x0f 节点及专用测试。按用户决定暂缓未来 AIRVOOC 50W 磁吸配件，内核不再启用该传感器的采样或事件。未测量实际省电量。保留 i2c_hub_9 的 AK09970、地址 0x10、GPIO 97 低电平 IRQ 和供电。最终镜像及每次离线覆盖均检查该组合。

## 2. AW88461

#28 的两个 Output Switch 均为 off，旧 HiFi.conf 仅设置音量。两路仍在探测时应用 Music 档 0。改用反相的 SOC_DAPM_SINGLE 虚拟控件。Linux 7.4 的 soc-dapm.c 用 invert 初始化无寄存器路径，读回值为 max 减缓存值，默认 1，写入时按用户逻辑值连接。两路开关独立，空闲不强制功放供电。

新版设备 UCM 的 Earpiece 先关闭 Amp1 并静音，再关闭 Amp0，切换 Amp0 到 Receiver 后仅开启 Amp0。Speaker 也先关闭再切 Music。驱动拒绝 Amp1 选 Receiver，功放已供电或 enabled 时拒绝改档。复用了 #28 的旧 rootfs，未加入新版听筒路由。已测默认控件、路由顺序、真实功率回调、档位、时钟、76 个档位写入失败和 19 个电源 I/O 故障。开机声音、声压和听筒仍待实测。

## 3. 双芯设计容量与计量口径

| 数据 | #28 实测或离线推演 | 含义 |
|---|---|---|
| #28 充电现场 | 84%，24.3°C，553 次，SOH 97% | live/power.log 中的电池 uevent |
| 电压 | NOW 4.219 V，MAX 8.900 V | 符合单芯实时电压与双芯上限混用的特征，无法单凭电压确定容量换算 |
| 旧 COUNTER / FULL | 1834 / 2191 mAh，83.71% | 两者比例符合当时 SOC。FULL 直接除 6000 得 36.52% |
| 把旧数值直接翻倍 | 3668 / 4382 mAh，FULL 占 73.03% | 仅作反例及合成帧测试，不能据此认定损耗 |
| #27 满充及更早记录 | 2430 / 2430 mAh，SOH 100%，历史 FULL 2480 mAh | 翻倍后分别只占设计值 81.00% 和 82.67% |
| #29 | DESIGN 6000000 µAh，COUNTER 和 FULL 等待有效原厂同帧数据 | 未用 SOH 推算或补造 FCC |

1. 量产 fragment@53 的 virtual_gauge 仅列一条 gauge_ic，silicon_p_770 配置 5920 mAh。fragment@58 声明 batt_num=2，@59 的 voocphy_support 为 1。用户选择 6000 mAh 标称单芯等效容量。串联提升电压，原厂按电芯合计的 mAh 与串联端口的 Ah 有不同含义。
2. #28 的 qcom_battmgr 直接请求 0x30 的独立属性 14、17，未做双芯汇总。原厂 `out/denial/gauge/oplus_hal_adsp.c` 的 6641、6751、6770 行附近，ADSP VOOC 分支取 0x10000 缓冲区 word 4 的 RM，FCC 取 word 6，循环数和 SOH 取 7、8。其他 RM 路径包含属性 14 除 1000。11161、11191 附近为 IC 回调。`oplus_mms_gauge.c` 的 4507、4549 行对非并联分支分别乘 batt_num，并联分支已汇总。#28 只留了 7、8，不能证明属性 14、17 与原始 4、6 相同，也不能断言 2191 一定是真实半包 FCC。
3. `combined.dtsi` 用 pmic-glink 的 monitored-battery 指向 simple-battery。Dodge 继续从固件描述符过滤错误的设计容量，Linux 7.4 power_supply_core 在注册电池时解析 battery_info，属性查找和 sysfs 由核心补上 DT 设计值。补丁 35 让 FULL 和 COUNTER 绕过旧属性，共用校验后的同帧 FCC、RM，分别乘 2 × 1000 得 µAh。无效帧、零或越界 FCC、RM 大于 FCC 均不返回容量，允许 RM 为零。原有循环数和 SOH 独立保留。
4. 为避免剩余量停留一小时，有效帧按需缓存 1 秒，失败退避 60 秒，超时锁止，不增加定时轮询。频繁读取时可能增加 GLINK 访问。成对读数共用缓存，跨刷新边界的两次 sysfs 读取不保证原子性。新路径消除了旧属性与 6000 直接混算，但若原始 FCC 也偏低，UPower 的比例仍可能与 SOH 不同。需要下一次获准后核对真机原始帧、标准属性和 UPower，当前无法保证显示的健康度等于 97%。

## 4. OTG 事件与保护

`usb-draft/otg-native.h` 不再调度 7.5 秒检查或 15 秒续期。15 秒仅限一次事务的时间预算，无活跃会话定时器。既有手动试验超时隔离保留。供电期间仍持有 wakeup source，会阻止系统深度挂起。正常目标 1250 mA 沿用 #28，尚未验证实际电流。

- GLINK 0x50、UCSI 连接与双角色、DWC3 host 和已配置根集线器共同放行。0x51、UCSI 断开或角色丢失、过热、无效读数及退出触发撤电。先关 24 再恢复 64、18、17，每步读回。待执行的开启会按代次作废，remove 和 shutdown 同步收尾。
- 直接使用正常 BATT_TEMP / BATT_CAPACITY 回复更新的缓存，未取齐不供电。温度原始值大于 5400 即超过 54°C，SOC 整数值 ≤1% 限到 500 mA。先写 64 并回读再开启 24。运行中可降流，同一次连接不自动升流。原厂 2754–2821 行使用 skin_temp 和多项电流条件，8647–8675 行对 silicon 电池低电限流。这里按工单采用电池温度，测点和判据有差异。
- 事件必须送达，缓存依赖常规电源更新。单独的 DWC3 状态变化若没有通知，只能在下个事件重查。PDR 断连或事务响应不确定时，传输已不可用，禁止继续盲写，锁止为 UNKNOWN，不能保证物理断电。工作队列调度及在途请求也会带来延时。未找到可确认的独立硬件断电保障。
- 主机 C 注入覆盖原有 20 个事务边界、重连与角色竞争、空缓存、54.00/54.01°C、0/1/2%、异常样本、降流读回不符、不同阶段过热与低电、背压、PDR、退出及模拟两小时无定时唤醒。

## 5. PMIH0108 HAP530_HV

**只批准离线审查，建议暂缓通电。** 补丁 30 实现单槽 Linux input_ff / FF_RUMBLE，可供标准输入客户端使用。未验证 feedbackd 实机行为。补丁 36 补充本地 DT 绑定并对标记 read-only 的 SDAM 省略 reg_write，避免 force_ro 覆盖。组合树 DODGE_HAPTICS_STATUS 同时控制马达和校准区，均为 disabled。未来板级使能只涉及这一处值，当前测试、DT 检查和打包复核仍明确拒绝启用，审批后需要同步更新验收条件。

依据为 Overlay 5 的 fragment@10 和 @12、vendor_dlkm 中与 stock17 逐字节相同的 qcom-hv-haptics.ko，以及本地主机 `out/b2/qcom-hv-haptics.c`。

- 原厂 ko SHA256 为 `3d36bf4900d7a51d92868770d1a408fe976baf0842d20b129c165c3c104420d8`。
- OnePlusOSS C SHA256 为 `8bf939e279ab5fd4bbd7abf9f21af5c3327424789c2e80da713db328b89e79d1`。

| 机制 | 实现与边界 |
|---|---|
| 只读校准 | ko 的 b0a4、b104、b17c、b1bc、b1f0 对应原厂手动恢复。0x7e bit 7 选择 RNAT/RCAL 的 78–79 或 61–62，以及 T_WIND 的 6e–6f 或 63–64。52/53 为 RSET 与 AMP0，75 为标称阻抗，250 mΩ/码。读短或关键字段异常拒绝。仅在请求播放时恢复至 f054、f052、f130–131、f170、f053，f072 脉冲 5 µs，校验 0x8006 状态 bit 2。无 SDAM 写、PBS 触发或用户态校准文件。 |
| 驱动与制动 | 两个主版本均为 5 且 HV 位有效。7692 µs 向下对齐到 7690 µs。正弦、开环制动 ff 3f 1f 补零，自动谐振 7 周期、50% 窗口。50 mV 一档且最多 48 档，DIRECT_PLAY 写 f04c=0x89。HPWR 就绪检查与 500 µs 放电等待，调整 ZX 和闭环控制，播放余量 500 mV，停止恢复 1500 mV。 |
| 阻抗和故障 | 原厂独立实时测阻 d6e0，d7e8/d7f8 最低 4500 mV，使用离谐 FIFO，dac4 回写 0x76。超出本批边界，未移植该脉冲和写回。直驱采用原厂 VI 峰值分支，读取 f0c8–cb，V 码 × 50/64 mV，I 码 × 1000/4096 mA，计算 mΩ。无效数据或超出标称 0.5–2 倍即停，此范围为本批保守筛查假设，未获原厂容差认证。极短效果可能在首次采样前结束。f00c 短路 bit 2、谐振 bit 1、供电 bit 0 及其余非零故障均拒播或停播，不清故障、不强占 SWR。 |
| 电池 | 起播前读标准 CAPACITY、TEMP，温度 ≥−5°C 时 SOC <5%，更冷时 SOC <20% 进入保护。原厂 FIFO 低电上限 6700 mV 高于本批直驱上限 2400 mV，未自行指定新降压值，低电直接拒播。读失败、异常或超过 54°C 也拒播。每次起播有两次电源属性访问，运行时不阻塞等待 GLINK。 |
| hBoost 与闪光灯 | 原厂 4417–4432、8085–8118 行区分 HAP530 硬件升压与 VMAX_CLAMP 通知，f270 bit 0 为 5 V 限制。7.4 路径不写 f200、不投票，并读取 PM8550 ee46 bit 7，闪光灯或手电开启时拒播或停播。该采样不能实现并发互锁，也没有复刻原厂充电固件的动态限压通知。 |
| 停机 | 单次最长 250 ms，从寄存器设置前计时。播放期约每 10 ms 检查，空闲无轮询。正常制动另需约 23 ms。close、suspend、shutdown、remove 同步取消并停播。停止时尝试清播放、幅度及模块使能，失败重试并锁止。调度延迟和总线失效仍可能影响断电。 |

测试使用模拟 NVMEM、寄存器、电源及计时器，覆盖两组校准、短读、106 个 I/O 故障位置、回读污染、低温低电、VI 异常、闪光灯、短路、SWR、定时和退出。在确认校准内容、阻抗容差、闪光灯并发互锁、外部限流与独立断电措施之前，不能把这一受限直驱实现认定为原厂全部保护等价。

## 6. ColorOS RTC 和 PMK8550 占用

研究仅使用指定的三份主机镜像、stock17 和 6.18 参考树。未访问 persist 内容。vendor_boot 的压缩 CPIO 提取到本地，`rtc-pm8xxx.ko` SHA256 为 `9ec257e9ec6a7615b65b917647d2891567a22952e4429b930d413634a330ad34`。6.18 的 first_stage.load 与 recovery 清单第 115 行均列出此模块。

1. fragment@12 的 rtc@6100 匹配 qcom,pmk8350-rtc，RTC 6100、alarm 6200，IRQ <0 0x62 1 1>。pmk8350_regs 位于 .rodata+0x510。probe 获取父 regmap，检测 allow-set-time 并尝试获取 offset 单元。0xc0 查询，0xd0–e4 遇到 ENOENT 清空指针，0x13c 仅在具备相应单元时读偏移。0x190 有控制位更新。量产节点没有 allow-set-time、nvmem-cells 或 offset 引用。
2. RTC class → pm8xxx_rtc_read_time (0x338) → regmap_bulk_read(0x6148,4) → 重读低字节、处理进位 → 加内存偏移 → rtc_time64_to_tm。另有 rtc_us_val_show 和 0x6162。set_time (0x40c) 的直接设置路径操作 0x6146、0x6140–43 及闹钟使能，偏移路径在 0x5f8 可调用 nvmem_cell_write。量产配置两者均未授权，空单元分支 0x5b8 返回 -ENODEV。闹钟读写、IRQ 及清除仍涉及 0x6240–43、0x6246、0x6248。模块未见 QMI 导入。RTC 驱动本身有 PMIC 寄存器操作，未发现该板 RTC 使用 SDAM 保存偏移的证据。
3. stock17/vendor/ueventd.rc 第 98 行给 /dev/rtc0 设置 0660 system:system。init/hw/init.qcom.rc 第 197 行创建 /mnt/vendor/persist/time，第 936 行声明服务。init.time_daemon.rc 在加密设备 post-fs-data 启动 /vendor/bin/time_daemon，以 system 和 SYS_TIME 运行。sm8750-common-proprietary-files.txt 列出 TimeService.apk、time_daemon、libtime_genoff.so。限定资料只有清单和配置，缺少这些程序本体。不能证明 ats_1、ats_2 的实际路径、读写方向、顺序，也无法排除守护进程经 QMI 或其他接口访问 PMIC。没有将文件名推测写成实测调用链。

### 全部 12 个量产 SDAM 节点

地址和偏移均为十六进制。整库消费者允许动态索引，表中列出 DT 显式单元及可从本地模块确认的访问。未声明字节和未列出地址均不能视为空闲。

| PMK8550 基址 | 已知偏移与使用方 |
|---|---|
| 7000 | 5d 的 sm1510_present，76–7b 的 ocp-log，供 regulator 和 OPlus OCP 使用 |
| 7100 | 48 bits 1–7 为 restart，58 为热标记，76–7b 为 alarm-log，9a/9c/9f/a2 为 FMD 设置、续启、充电开机及停止计数，蓝牙引用其中三项 |
| 7400 | pon_log0，45–47 元数据，4b–bf 环形日志，另有 OPlus PMIC 监测 |
| 7500 | pon_log1，跨库环形日志 4b–bf，OPlus PMIC 监测亦引用。pmic-pon-log.ko 用 0x75 字节步长 |
| 7c00 | AMOLED ECM SDAM0，三库共享驱动，控制与数据涉及 50–56、5f–62 和动态缓冲区 |
| 7d00 | AMOLED ECM SDAM1，整库引用，动态索引 |
| 8400 | lpg_chan_sdam，PWM 驱动可见 42、47、e5/e6 及通道基址加 0、1、3、4、6、8、9 |
| 8500 | lut_sdam，亮度 LUT 基址加动态索引 |
| 9800 | AMOLED ECM SDAM2，整库引用。ECM 模块 .rodata 尾部有 52、53、61 偏移表，无法仅凭 DT 划出空洞 |
| 9a00 | b8–b9 的 sqm-timer，供 AMOLED 使用 |
| 9d00 | hap_cfg_sdam，52–53、61–64、6e–6f、75–76、78–79、7e，原厂另有 PBS 42、e5/e6 操作 |
| b600 | 50 的 usb-mode，fragment@25 引用 |

**没有任何可由现有资料证明 100% 空闲且不会与 XBL、PBS 或 ColorOS 冲突的连续四字节单元。** 无完整 XBL/PBS 分配契约，整库引用和动态寻址也无法穷尽。建议走现有发行版 NTP，不分配 RTC offset，不更改用户态。断网冷启动的绝对时间问题仍在。

## 离线验收清单

以下日志均位于 `out/port74/native29/`。

| 项目 | 结果 |
|---|---|
| bash tools/oneplus13/build-linux-7.4.sh --components | 通过，components-final.log，组合 DTB 的 178 项反向检查通过 |
| python3 -B -m unittest discover -s tests | tests-final.log，1145 项，1112 通过，33 跳过，零失败、零错误 |
| node out/port74/native22/check-page.js | page.log，12 模块、97 项，渲染、筛选、重置和展开通过 |
| bash tools/oneplus13/build-linux-7.4.sh --full | fullbuild.log，完整 Image.gz、模块安装、depmod 和 9 个构建输入哈希通过 |
| pack-template 与 check-image.py | pack.log、check-image.log，解包后内核、命令行、chosen、校准 DTB、固件和模块归档核对通过 |
| 双槽与量产覆盖 | A、B、原厂各 6/6，匹配 4、5、5。18 次保护区和保留内存不变，马达及校准区禁用 |
| 权限和模块 | 292 个 newc 条目均为 0:0，模式与 #28 相同。模块包目录 0755、文件 0644，均为 0:0。1188 个 ko 的路径、vermagic、逐文件 SHA256 与构建输出一致。仅删除 mxm1120-cover.ko，更新 qcom-spmi-haptics.ko 和 snd-soc-aw88461.ko。battmgr 和 SDAM 内建 |
| 回退与 RAM 保护 | #27、#28 原镜像哈希复核通过。init 与 #28 一致，静态检查块设备只读、传输后复核、只读 squashfs、tmpfs 上层及失败救援路径。未进行 #29 实机验证 |

镜像同目录有 JSON 和 SHA256SUMS。根目录 baseline.sha256 保存两份回退哈希，modules.sha256 保存新模块哈希。实机数据、私有地址及原厂二进制保留在主机本地。
