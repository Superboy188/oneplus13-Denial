# 2026-12-31：native34 已临时引导，开始验收息屏空闲

保留 native27–34。最终版 boot 为 boot-denial-74-91618606.img，配套 rootfs 与 SSC 归档见 out/port74/native34/IMAGE-SHA256SUMS，反解日志 verify.log。最终引导的实测记录在 out/port74/iris34/final34/。电脑端镜像服务已停。用户允许临时引导，不可持久化写入、卸载或解绑 Iris、启用马达或 push。

- 两次 #34 九路 SSC 有样本，冷启动无服务重启；隔离损坏可选注册表和索引项分支仅离线覆盖。最终版只读提取耗时 68.001 ms。Denial 自带 osk.resizeApps 已开启，用户确认键盘避让，保留 Konsole 原滚动行为。系统挂起禁用，禁止重现 #33 故障。
- 红外和闪光灯权限含视频组，NFC 保持受限的本地活动用户被动轮询入口。只查权限，没有下发 RF 命令。电池健康仅显示固件 SOH。音频 UCM 走双路，原厂四麦封堵测试路径不等于四路物理声学已验。
- [Iris / FFmpeg](IRIS-FFMPEG-74.md)：两项用户态补丁仅 RAM 独立验证，未替换或绑定原包。用户未授权安装。不要叠加旧 source-change 实验。
- [息屏与 Doze](DOZE-34.md)：先区分 DPMS、runtime PM、芯片深睡与任务调度。当前镜像不含后续工作树的电池策略。临时确认 Denial 监听 ~/.config/denial/settings.json；/run/user/1000/denial/settings.json 仅发布生效结果。原先用户关闭自动熄屏，测试后已恢复。

## 2026-12-30 夜间暂停（历史）

用户要求停工休息。最后一次实机为临时引导 native33，电脑端临时镜像服务已发停止信号。下次先重新确认设备状态，不假定旧 SSH 会话、boot ID 或 fastboot 仍有效。保留现有未提交改动、原包及 native27–33。此次暂停只保存记录，以下待办均未实施。

## 下次从这里继续

1. **Iris 是用户指定主线。** 原包 FFmpeg 2:9.1-4，MKV 720p30，H.264 / HEVC 各 300 帧从头硬解与软件参考逐帧一致。输入侧 -ss 2.5 / 6 / 6.3 秒得到 240 / 149 / 120 帧，应为 225 / 120 / 111；-copyts 和输出侧 -ss 两种对照均准确。后者需重解前段。重点验证 FFmpeg 对负预滚时间戳的 timeval 规格化（偏移约 4294.967296 秒），不要在内核猜时间戳。裸流缺失 PTS 与排空时的 EAGAIN 另测，不能混淆有效 0 和无时间戳。用户只授权在 RAM 独立对照，不安装、不替换发行版原包。源码已解压在 out/port74/iris34/ffmpeg-9.1；参考 tools/oneplus13/video-draft/ffmpeg-9.1-v4l2-pts.patch、out/port74/native26/ 下的 ffbuild、ffmpeg-9.1-v4l2-output-ready.patch 和本次 out/port74/iris34/mkv.py。候选版尚未做本轮 A/B。
2. **SSC 冷启动有新失败。** 首次 #33 九类传感器、四向旋转及距离 0↔1 已通过，桌面锁定旋转后不跟随属于正常行为。本次再次引导 prepare 两次拒绝 ccd_te0_sensor0，触发 start-limit-hit，IIO 代理依赖失败。只读核对 764 项：759 JSON、2 空或缺失、DIR、2 项被拒（另一项 qsh_camera.dbg_flags）。不推断来源，绝不修盘。检查 packaging/sensors/native/prepare.c：仅隔离内容不合格的可选项并从导出索引排除，必需校准、文件类型、别名及 I/O 错误仍严格拒绝。先补 tests/test_oneplus13_ssc_readonly.py，再验证 RAM 服务与九路样本；热恢复和重新冷启动分开记录。
3. **睡眠风险。** 用户点击桌面睡眠后黑屏重启至 fastboot，pstore 无此次栈，无法确认原因。暂勿再点或复现。计划移除项目睡眠入口，核查系统睡眠策略；屏幕熄灭与系统挂起分开处理，Doze 尚未实现，禁用挂起可能增加待机耗电。快速滑动多个应用消失一两帧单列追踪，不能凭现象归因 DPU 或调度。

## 已决定、尚未落地

- 用户同意开放 NFC 和闪光灯自检。按此前解释，仅本机活动桌面免密码请求这两个固定动作，复用 polkit，严格限制参数，不给 GUI 通用管理权限，不增加常驻进程。只读检查、批量检查均不触发。NFC 仅标准被动轮询，闪光灯保留 20 ms 硬件超时。
- 电池只报固件 SOH（本次 97%，553 循环）；检查 battery-details.py 因存在 charge_full_design 误判旧后端。Wi-Fi 基本通过，重连略慢；DRM 亮灭屏用户已反复验证。双通道增益已验不等于四颗实体麦已核清。更新 progress.html，清理旧文件先查各构建入口和依赖。统一 DTS 继续，WALT 暂缓，UFS 写入不验。
- out/port74/native34/rootfs/root 仅是 #33 解包工作区。extract.log 返回 2，六条 UID/GID 设置失败，重打包前按 out/arch/owners 恢复并反向核验。未产出 #34 镜像、未跑本轮全测。后续跑专项、全套 unittest、check-page.js、镜像反解与 SHA256。

## 证据和边界

电脑本地 out/port74/iris34/live/：guard-initial.json、timing.json、pstore.log、mkv-{h264,hevc}.log、ssc-error.log、registry-check.log、ccd.log、health.log、gauge.log。前轮结果见 out/port74/astra/native33-coldstart-report.md。不要提交带设备标识的现场文件。

遵守 AGENTS.md：仅临时引导和内存操作，不写手机分区、UFS、persist、NFC NVM，不刷固件，不启用马达，不卸载或解绑 qcom-iris，不 push。用户允许重启及临时引导，但不要走可能持久写入 PMIC SDAM 的 reboot bootloader。新增依赖、兼容实现及功耗代价须先说明。
