# oneplus13-Denial

一加 13（PJZ110，dodge / SM8750）的主线 Linux 适配项目。当前在 Linux 7.4、Arch Linux ARM 和 Denial Mobile 上验证，目标是让不同发行版共用内核、设备树和标准 Linux 接口。

[开发进度与功能清单](docs/oneplus13/progress.html#tasks) · [设备说明](docs/oneplus13/README.md) · [许可与第三方来源](docs/LICENSES.md)

## 当前实机状态

参考机为 24 GB 内存、1 TB 存储的 PJZ110。当前使用临时 RAM 引导，手机分区保持只读。其他硬件版本仍需单独验证。请勿分发含逐机校准信息或无线地址的本机镜像。

- 桌面可亮灭屏、长按电源键打开菜单，电量自动刷新正常。DPU 硬件叠加仍待修复。
- 蓝牙控制器初始化已通过，Xbox 无线手柄已验证配对与按键输入。蓝牙耳机另行验证。
- 加速度计仍需临时初始化。自动旋转已验证竖屏和两侧横屏切换，冷启动自动初始化待完成。
- 扬声器和麦克风已有通路测试，仍需实听复核。

## 历史版本

Actions 中标有 **legacy GNOME** 的任务仍用于早期 Ubuntu GNOME 方案，无法生成当前 Denial Mobile 镜像。历史资料包括[构建说明](docs/BUILD.md)、[安装与恢复](docs/INSTALL.md)、[启动机制](docs/ARCHITECTURE.md)和[旧版实机记录](docs/oneplus13/STATUS.md)。旧版安装会写入手机分区，当前 RAM 测试不使用这些安装步骤。

## 分支

- main 保存 OnePlus 13 适配代码与进度记录。
- onepluspad-2pro-mainline 保留原项目 main。Actions 的 **Sync original Pad upstream** 将原项目后续 main 快进同步到该分支。

上游同步由手动工作流触发。出现分叉时工作流报错，维护者需审查后处理。OnePlus 13 的 main 独立维护。

## 致谢

感谢 palazik 和 [OnePlus 13 · Linux 6.18](https://github.com/palazik/op13_kernel_6.18) 的贡献者。他们在 Android Common Kernel（ACK）6.18 上逆向分析一加 13 的原厂驱动行为，移植厂商驱动，并通过 Linux 内核模块机制分阶段加载。我们在适配主线 Linux 7.4 时，参考了他们对电源轨和时钟依赖的排查记录，也借助这些驱动核对外设初始化顺序、验证设备通信协议。

## 来源与许可

本项目衍生于 [yzddmr6/onepluspad-2pro-mainline](https://github.com/yzddmr6/onepluspad-2pro-mainline)。原作者及第三方文件版权声明保留。项目集成代码遵循 [GPL-2.0-only](LICENSE)，具体文件以各自声明为准。单独构建的 qbootctl 遵循 GPL-3.0-or-later。固件及校准数据遵循各自供应商条款，项目 GPL 不授予其额外使用或分发权。详情见 [NOTICE](NOTICE) 和 [许可说明](docs/LICENSES.md)。
