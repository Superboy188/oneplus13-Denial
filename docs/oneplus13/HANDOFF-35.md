# OnePlus 13 主线 Linux 7.4 开发交接文档

**更新时间：2026-12-31 14:45（北京时间）**

## 一、用户最新要求与授权

本节优先于历史交接文档中的旧限制。

1. 持续修复 [progress.html 进度看板](progress.html) 上的全部未完成项目，包含最高难度项目。
2. 自主决定修复顺序，以实际效率为准，单项阻塞时继续其他项目。
3. **用户已经允许自主重启手机、执行重启到 bootloader 的命令以及 fastboot 临时引导，无需重复确认。**
4. 允许开启多个子代理并行分析和修复。
5. 工具调用达到约 95 轮时主动压缩上下文，保留阶段性成果。
6. 默认使用 `s2idle`，保留已删除的桌面系统睡眠入口，停止使用 `deep` 路径。
7. 用户已明确批准修正 DPU 非整数缩放带宽计算，即使可能增加部分场景功耗，保留旧内核作对照。
8. 用户已批准 USB 自动挂起 udev 规则，默认用于新版 RAM 镜像。
9. **GPU 温控明确口径（95/105/115°C）**：95°C 开始渐进降频，105°C 为硬温度墙（动态压到当前芯片频表允许的最低频，绝不允许越墙），115°C 临界关机；**严禁在板级 DT 中写死某个冷却档位数字（如 13）**，必须用 Linux 标准 `THERMAL_NO_LIMIT` 或驱动动态 `max_state` 兼容全部 5 种 GPU speed-bin（最大档 14/13/12/10）。

### 不可违反的限制

- 严格遵守根目录 `AGENTS.md`。
- 禁止刷写、擦除、切槽、清除数据及任何手机分区持久化写入。
- 手机物理分区只允许读取。
- 重启到 bootloader 命令属于用户明确授权的例外。
- 禁止写入 NFC NVM、刷 NFC 固件。
- 禁止启用尚未完成安全保护的振动马达。
- 禁止在线卸载或解绑 `qcom-iris`，历史版本发生过死锁。
- 不自行替换发行版软件包。
- 优先 Linux 原生、跨发行版、零额外依赖实现。
- 新增兼容层、写死逻辑、额外依赖或性能代价需要先告知用户，由用户判断。
- 不擅自提交或推送代码。

## 二、工作环境

| 项目 | 路径或信息 |
|---|---|
| 工作目录 | `/home/superboy188/oneplus13-ubuntu-main` |
| 当前 Git HEAD | `94ac16e` |
| 系统 | WSL2 Ubuntu |
| 目标机型 | OnePlus 13 PJZ110 |
| SoC | SM8750，平台 sun，soc_id 618 |
| 内存与存储 | 24 GB / 1 TB |
| 目标内核 | `7.4.0-oneplus13-port74` |
| 当前发行版 | Arch Linux ARM |
| 桌面 | Denial Mobile |
| 原厂镜像 | `/mnt/d/PJZ110_17.0.2.300/images` |
| ACK 逆向参考 | `op13_kernel_6.18-main/` |
| 内核构建目录 | `out/oneplus13-7.4/build.nUdqZHjj/` |
| 补丁目录 | `devices/oneplus13/kernel-patches-7.4/` |
| Windows fastboot | `/mnt/c/Users/Administrator/Desktop/platform-tools/fastboot.exe` |

工作区存在大量前序未提交修改和未跟踪文件，必须保留。
禁止直接修改生成的 Linux 源码作为最终交付。通过补丁系列、设备树和项目构建脚本实现修改。

## 三、必读文档

1. `AGENTS.md`
2. `docs/oneplus13/progress.html`
3. `docs/oneplus13/FULL-FEATURE-MAINLINE-ROADMAP.md`
4. `docs/oneplus13/CODEX-HANDOFF.md`
5. `docs/oneplus13/HANDOFF-34.md`
6. `docs/oneplus13/IRIS-FFMPEG-74.md`
7. `docs/oneplus13/BATCH-7-SENSORS.md`
8. `docs/oneplus13/BATCH-6-FIX31.md`
9. `BATCH-1.md` 至 `BATCH-5.md`
10. `op13_kernel_6.18-main/` 中相关驱动及文档。

注意进度看板目前仍主要反映 #34，尚未同步本次 #35 的全部进展。

## 四、当前实机状态

**#35 已成功临时引导并进入 Linux。** 最后一次确认时手机在线，USB SSH 正常。下次接手应重新确认设备状态。

### 当前镜像

- Boot：`out/port74/native35/boot/boot-denial-74-f901e1ab.img`
  - SHA256：`f901e1ab21675f58f2344b8dc111156731993d9cd44a56652b13ca836f0c0436`
- Rootfs：`out/port74/native35/rootfs/rootfs.squashfs`
  - SHA256：`9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5`
- 上一版回退：`out/port74/native34/boot/boot-denial-74-91618606.img`

### #35 已完成验证

- fastboot 临时引导成功，启动至 SSH 安全检查 22.09 秒，systemd `running`
- RAM overlay 正常，UFS 只读 145/145，六盘写入及丢弃全部为零
- 内核模块 1188 个，双槽及原厂 DTBO 18/18 通过，`msm.ko` 摘要与实机核对一致
- 默认挂起模式 `[s2idle] deep`，USB SuperSpeed，USB 自动挂起 `auto` / 5000 ms
- SSC active（零重启）、IIO 代理 active（零重启）、Bluetooth/NetworkManager active
- 设备依赖同步 69/69，延迟探测空，EAS 开启，CPU governor 两簇 `schedutil`，马达 `disabled`
- 自动化测试：1206 项（1173 通过，33 跳过，0 失败）
- 九类传感器实测全出数：加速度计 56、陀螺仪 44、磁力计 10、指南针 12、距离 3、重力 7、旋转矢量 7、前光感 RGB 1、后光感 RGB 5（照度转换、自动亮度与完整校准仍待验收）

## 五、本机实机操作入口

- 辅助目录：`out/port74/native35/live/`（`session.py`, `read.py`, `guard.py`, `tcp-proxy.py`, `boot-run.py`, `http-control.py`, `http-server.py`, 日志等；会检查 `boot_id`，重启后需建立新会话；电脑端镜像服务已停止）
- 第 36 轮参考脚本：`out/port74/native35/validation/`（含 #35 路径/摘要断言，新构建须适配，勿直接照跑旧启动脚本）

## 六、#35 已集成内核补丁

- **37–39**：WCD939x Type-C 耳机检测、USBSS 连通性恢复、Battmgr OTG 应答匹配（已实测四口 Hub + 双 U 盘 + 回切 device）
- **40 — `40-sm8750-dwc3-gadget-l2.patch`**：修复 gadget 停止后 USB2 PHY 缺 L2 握手（16 项离线测试通过；拔线进 L2 与重插恢复待复测）
- **41 — `41-qcom-pcie-resume-errors.patch`**：修复恢复失败后继续访问断电 DBI 寄存器（14 项模拟测试通过）
- **42 — `42-dpu-arm-frame-before-kickoff.patch`**：提前登记帧修提交/完成竞态（离线 15 场景异常 4->0；快切应用闪帧待实测）

## 七、下一步重点：直接开始 #36

### 7.1 DPU 非整数缩放带宽修复（用户已批准，优先实施）
- 源码：`drivers/gpu/drm/msm/disp/dpu1/dpu_plane.c` 的 `_dpu_plane_calc_bw()`（`mult_frac(src_height, 1, dst_height)` 提前截断 1.5x 为 1）。
- 同步核查像素速率整数宽度、`_dpu_plane_calc_clk()`、双 pipe、SPR 预算叠加、最大 OPP 575 MHz、溢出上限，以及 `check-command-budget.py`、`check-batch3.py`、`tests/batch3_frame.c`、`tools/oneplus13/verify.py`。

### 7.2 DPU 旧帧提前放行关屏
- 草案已备好并离线验证通过：`out/port74/review36/display/`（`dpu-drain.patch`, `dpu-drain-tests.patch`），用标准 wait queue 等 `frame_pending == 0`（保留 60 ms 超时），提前放行 8/8 -> 0/8。复核并集成进补丁系列。

### 7.3 PCIe 全局中断及 GDSC
- `drivers/pci/controller/dwc/pcie-qcom.c`：`PARF_INT_ALL_MASK` 重置后恢复遗漏核查；
- `drivers/clk/qcom/gdsc.c`：`gdsc_toggle_logic()` 中 `gdsc_update_collapse_bit()` 错误码覆盖与对称回滚；
- 参考未完成草案 `out/port74/review36/power/generate.py` 与 `out/port74/astra/{platform35,pstore35}/`。

### 7.4 s2idle、Doze 与深睡
- 默认 `mem_sleep_default=s2idle`，已移桌面睡眠入口、开启 Denial 电池熄屏与 USB 自动挂起；但当前 rootfs 仍 `AllowSuspend=no` 且 `idleSuspendEnabled=false`，禁止再测 `deep`。
- 深睡阻塞项：AOSD/CXSD 未增、DDR 停 1708 MHz、蓝牙 UART QCA IBS 时钟、Wi-Fi PCIe/MHI 唤醒。参考 `tools/oneplus13/ram-{power-snapshot,suspend-check}.py` 与 `out/port74/astra/{ufs35,bt35,platform35}/`。

### 7.5 关机卡住 90 秒
- 历史 #17 卡 90.296 秒在 `iio-sensor-proxy.service`；本轮重启至 bootloader 时记录单调耗时与 fastboot 重枚举耗时验证是否已消除。

### 7.6 温控
- `thermal_zone0`（`qcom-battmgr-bat`）开机早期 `-61` 属 GLINK 未就绪，之后正常读数，暂不改 `-ENODATA`。
- **8 个 GPU 温区（95/105/115°C）**：不要写死冷却档位 `13`（5 种 GPU speed-bin 最大档为 14/13/12/10），使用 Linux 标准 `THERMAL_NO_LIMIT` 或驱动动态 `max_state` 实现 95°C 渐进降频、105°C 硬温度墙、115°C 临界关机；如涉及被动轮询新增唤醒须先告知用户。

## 八、其他尚未完成项目

覆盖全看板推进，不要只盯显示和挂起：内核通用化（统一 DTS/模块自动加载/多内存）、存储、显示（LTPO/HBM/PWM/双击唤醒/AOD）、GPU（DDR/LLCC/带宽/PM）、视频（Iris 连续播放/seek/硬编/零拷贝，禁卸载 Iris 及擅改发行版 FFmpeg）、电池（PD/PPS/限充/旁路/快充/无线）、USB（DP Alt Mode/外屏/OTG 恢复）、传感器（前后光感/自动亮度/霍尔/运动）、无线（Wi-Fi 7/6GHz/热点/BT 耳机/LE Audio）、音频（四麦/听筒/通话/DSP）、蜂窝（基带/双 SIM/数据/短信/定位）、相机、指纹、NFC（暂缓持久化 RF）、马达（完成安全互锁前保持禁用）。

## 九、构建及回归命令

- 增量：`bash tools/oneplus13/build-linux-7.4.sh --components`
- 全量：`bash tools/oneplus13/build-linux-7.4.sh --full`
- 单测：`TMPDIR="$PWD/test-work" python3 -B -m unittest discover -s tests -v`
- 看板：`node out/port74/native22/check-page.js`
- 新镜像目录：`out/port74/native36/`（保留所有旧镜像，每次打包后反解核验再 RAM 启动）
