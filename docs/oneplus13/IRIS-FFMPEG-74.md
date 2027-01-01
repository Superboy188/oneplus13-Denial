# 一加 13 硬件解码对照记录

## 2026-12-31　#34：发行版原包保留，独立对照通过

负预滚 PTS 的 timeval 归一化和裸流缺失 PTS 的表达属于 FFmpeg。内核不能从合法的零时间戳反推它是不是占位值。Iris 的内核补丁与 FFmpeg 的发布周期分开。用户只授权独立 RAM 对照。发行版 2:9.1-4 主程序前后 SHA256 均为 `1a336ba284005b9f66940230e82832d15a8b29dd4051ad79ebde8c5a49a9cfc9`。

对干净 9.1 依次应用 [负 PTS](../../tools/oneplus13/video-draft/ffmpeg-9.1-v4l2-pts.patch) 和 [裸流与输入就绪](../../tools/oneplus13/video-draft/ffmpeg-9.1-v4l2-decode.patch)，不要叠加旧 source-change 实验。H.264、HEVC 的 MKV 从头及输入侧跳到 2.5、6、6.3 秒，原包各为 300/240/149/120 帧，对照各为 300/225/120/111，合计 1512 帧 PTS 和 NV12 SHA256 均符合软件参考。裸流原包默认只出 3 帧，独立版恢复 16 和 90 帧，另有 24×90 帧通过。旧断言本轮原包也未复现。未证明混合 PTS、同一播放会话拖动、动态尺寸或长片能耗。原包可在特定命令中使用 -copyts（保留时基）、输出侧 -ss（解码前段）或裸流 -fps_mode passthrough，不是全局修复。

复核 [FFmpeg 发布页](https://ffmpeg.org/download.html) 和 Forgejo：9.1 于 2026-10-24 切分支、11-20 发布。高通 [#24328](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/24328) 11-03 进入主干，修的是编码输入对齐。主干 [v4l2_buffers.c](https://code.ffmpeg.org/FFmpeg/FFmpeg/src/branch/master/libavcodec/v4l2_buffers.c) 仍直接取负余数。[#24742](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/24742) 已关闭未合入；[#24887](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/24887)、[#25012](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/25012)、[#26507](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/26507)、[#27168](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/27168) 仍开放。最后一项第四个改动与包滞留时 EAGAIN 有交集，不能代替两项本地处理。未向上游提交本地候选，无发布日期。现场证据：out/port74/iris34/final34/{ab2,raw2,repeat}-*.log；上游查询存档在上级目录。

## 2026-12-29　#26 已引导，发行版 FFmpeg 输入跳转仍失败

> 用户明确要求保留发行版原包。只用原包验收，优先检查 Linux 标准接口、内核和设备树。不得自行修改、替换或临时绑定用户态组件。遇到专用实现、兼容层、写死逻辑或性能代价，先说明并等用户决定。以下实验结果不计入验收。

#24 经正常模块卸载触发中断同步死锁，关机最终等待同一个 rmmod。禁止复用旧的在线卸载步骤。#26 在原有 01、02 上补入 [高通 v2 系列](https://lore.kernel.org/linux-media/20261218-iris-gen1-fixes-v2-0-5eaaf1d8b652@oss.qualcomm.com/) 的 03–06、08、13、15–20 和 Vishnu Reddy 的运行时电源引用修复。06 在释放锁后同步中断，20 跳过 Gen2 无输出缓冲区，03 保留旧 DPB 到关键帧，可能暂时增加占用。未单独消融每份补丁。实机已确认候选模块及自动挂起，未重做卸载测试。该系列查询时仍为 new。[另一个跳转系列](https://patchwork.linuxtv.org/api/1.2/series/36883/) 仍待上游处理，同一会话向后跳转遇到格式变化需独立验证。

Qualcomm 的 [FFmpeg #24328](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/24328) 于 2026-11-03 合入 b8f159858e2fd29dae4fa34d9e713bbf9bbf190e，处理编码输入对齐和行距，9.1 源码未包含。#21129 已关闭。输入跳转时负时间戳余数进入 timeval 的 tv_usec，经 V4L2 无符号转换会偏移约 4295 秒。[独立 9.1 补丁](../../tools/oneplus13/video-draft/ffmpeg-9.1-v4l2-pts.patch) 将其归一化，不改通用内核 ABI。

| 720p、30 fps、Matroska，H.264 和 HEVC | 每种编码从头、输入跳到 2.5、6、6.3 秒的输出帧数 |
| --- | --- |
| #26 软件参考 | 300、225、120、111 |
| #26 发行版 FFmpeg 9.1 硬解 | 300、240、149、120，只有从头匹配 |
| #26 独立修正时间戳后硬解 | 300、225、120、111，共 1512 帧 NV12 SHA256 和 PTS 逐项匹配 |

#24 相同时间戳修正后，HEVC 开放 GOP 跳转还有额外画面和驱动报错。#26 本轮未再出现。对照日志在本机 out/port74/native26 下的 vid4.log、vid4.err、orig.log、retest.log、retest.err。未替换系统 FFmpeg，以上为各次独立启动解码进程，不代表桌面播放器拖动、长片、尺寸变化或功耗验收。

## 2026-12-29 首选方案已改为内核修复

7.4 补丁队列已按顺序加入高通 [v2 01/26](https://lore-kernel.gnuweeb.org/linux-media/20261218-iris-gen1-fixes-v2-1-5eaaf1d8b652@oss.qualcomm.com/) 和 [v2 02/26](https://lore-kernel.gnuweeb.org/linux-media/20261218-iris-gen1-fixes-v2-2-5eaaf1d8b652@oss.qualcomm.com/)。前者提供共享的延迟配置逻辑，后者启用 Gen2。初次解析码流时先留住已提交的缓冲区，参数匹配后继续。无手机专用分支、定时等待、额外服务或 FFmpeg 改包。Linux Media [Patchwork](https://patchwork.linuxtv.org/project/linux-media/patch/20261218-iris-gen1-fixes-v2-2-5eaaf1d8b652@oss.qualcomm.com/) 查询为 new，勿写成已进主线。升级时核对上游源代码，避免重复套用。

在 #17 手机的 RAM 中卸载空闲驱动并加载新模块，保持系统 FFmpeg n9.1 原包。用下文测试工具的 --compare-player /usr/bin/ffmpeg 路径，H.264 和 HEVC 各四轮 90 帧，合计 720 帧逐字节匹配。此前全黑的两种 16 帧短片各三轮亮度正确。直连 V4L2 四种格式各 16 帧通过。Iris 恢复自动挂起。尚未测试动态分辨率、拖动、桌面播放器默认选择、长时间播放或功耗。测试日志在 out/port74/iris20 的 test.log、repeat.log、short.log 和 direct.log。

同日查询 FFmpeg Forgejo 接口，以下三项均为 open，merged=false。它们与高通内核补丁分别维护。

- [#24742](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/24742) 处理编码输入缓冲区行和高度填充。
- [#24887](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/24887) 处理色彩空间变化。
- [#25012](https://code.ffmpeg.org/FFmpeg/FFmpeg/pulls/25012) 处理视频参数切换和结尾丢帧。

## 历史对照，仅用于未修复的 #17

2026-12-29 在 #17 临时系统上验证，使用同一个 7.4 内核、固件和视频节点。所有素材均为本地生成的测试图。

| 路径 | 结果 |
| --- | --- |
| 直接使用 V4L2，等到视频参数通知再启动 CAPTURE | H.264、HEVC、VP9、AV1 每种 16 帧，逐帧核对时间戳及亮度，重复通过 |
| FFmpeg 9.1 原版 V4L2 M2M | 320×240 的 H.264、HEVC 均只输出 1 帧全零，退出码却为 0 |
| 仅在启动失败后重试的早期实验 | 未解决，HEVC 曾发生固件会话错误 0x4000003，已弃用 |
| FFmpeg 9.1 等待初始尺寸通知 | H.264、HEVC 的 16 帧短片通过。720p 各 90 帧，含 51 和 59 个 B 帧，全部 NV12 字节与独立软件参考相同，结束后 Iris 自动挂起 |

## 归因范围

原版 FFmpeg 在收到 SOURCE_CHANGE 时，若对齐尺寸没有变化，会发 START 并忽略返回值。在本机既有成功也有 EBUSY，随后读到空 LAST 和 ERROR，再读得到 EPIPE。只重试 START 不足以解决。Linux 允许知道编码尺寸的应用提前启用 CAPTURE，空 LAST 不含画面。具体见 Linux 7.4 的 Documentation/userspace-api/media/v4l/dev-decoder.rst 中 Initialization、Capture Setup 和 Dynamic Resolution Change。

本机 iris_hfi_gen2_response.c、iris_vidc.c、iris_state.c 和 iris_buffer.c 与本地原版 7.4 相同。固件的 PSC_LAST 和普通 LAST 都会转换成 V4L2 LAST，但零长度错误判定只豁免普通 LAST。错误路径还可能跳过正常终止处理。没有抓取固件原始标志，不能确认本次 ERROR 的唯一来源。不要简单删除 ERROR 或强制恢复。改动应用启动顺序能解决这两段样片，不能证明驱动毫无问题。

## 复测

单独解压 FFmpeg 9.1，在源目录用 patch -p1 应用 tools/oneplus13/video-draft/ffmpeg-9.1-source-change.patch。只构建临时二进制，不替换系统。需要启用 H.264、HEVC 裸流解析、对应 v4l2m2m 解码器、rawvideo 编码和输出、pipe 协议。系统 FFmpeg 提供 testsrc2、libx264、libx265 和软件参考。生成测试素材及参考比对会占用内存和 CPU，不能据此推断日常播放功耗或吞吐。

用 ARM64 编译 tools/oneplus13/video-draft/decode-one-frame.c 为 iris。将它、实验版 ffmpeg、tools/oneplus13/ram-iris-frame.py 和 devices/oneplus13/video/synthetic-avc-bars.json 放在 RAMOS 普通用户的私有临时目录，确认分区只读后执行。

```sh
./iris --selftest
python3 -B ram-iris-frame.py synthetic-avc-bars.json --client ./iris --clip
python3 -B ram-iris-frame.py synthetic-avc-bars.json --compare-player ./ffmpeg
```

补丁仍是实验版本。缺少事件时 poll 可能阻塞，测试工具逐进程限制时间。尚未验收碎片输入、损坏码流、动态分辨率、拖动、长时间播放、其他驱动与桌面播放器。不能将其作为系统默认。主机日志在 out/port74/batch19 下，分别为 clip1.log、clip2.log、baseff.log、retryff.log、waitff.log、waitmore.log、long.log 和 finalcompare.log。
