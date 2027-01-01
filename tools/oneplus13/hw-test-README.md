# 按需硬件自检

图形界面为 hw-test-ui.py，后端为同目录的 hw-test-demo.py。两者一起复制即可使用，无需安装服务。界面沿用“电池详情”的 Python、PyGObject、GTK 3 和系统主题，波形使用现成 GdkPixbuf，从内存生成，无需 Python Cairo、Qt 或浏览器。

## 运行

~~~sh
python3 -B /usr/lib/oneplus13-hw-test/hw-test-ui.py
~~~

用桌面普通用户打开。启动时只读设备和权限，窗口打开期间每 3 秒读取状态。测试动作串行执行，期间暂停自动读取。窗口关闭会等待正在运行的有时限测试完成清理，随后线程、计时器和界面一起退出，没有后台常驻。

录音与波形只留在进程内存。录音按钮采集 3 秒，回放需另点按钮。新一轮录音替换旧录音，关闭界面后释放。回放只限幅、不做自动增益，归一化波形不会改变回放或绝对电平。

实时表与波形展示两路整体电平，录完后分别显示两路 RMS 和峰值。回放保留原声道，统一衰减。一路全静音或两路逐样本相同会提示；桌面音频服务可能重映射声道，不能据此确定物理麦克风位置或判定四麦通过。

IR 直接复用 LIRC 后端、发送预算和冷却逻辑。NFC 仅被动发现标签，不连接应用或写卡。闪光灯复用 25 mA 和 20 ms 硬件超时请求，回读不符就停止，不退回 torch。sysfs 回读不能替代物理脉宽测量。

## 权限

普通应用可直接打开 /dev/lirc0，或通过 /sys/class/leds/white:flash-{0,1}/ 的 brightness、flash_brightness、flash_timeout、flash_strobe 使用手电筒和闪光灯。71-oneplus13-media.rules 只对匹配的驱动授予 video 组读写，含组内 SSH 会话。驱动限制和自检限制不同，直接调用者负责关闭手电筒并协调并发。

应用可直接执行 /usr/bin/oneplus13-nfc-poll，不传参数，标准输出为 JSON 数组（index、protocols、mask、kind、identifier），超时无卡返回 []，错误返回非零。安装版使用已有 polkit 仅放行本机活动桌面的固定被动轮询；不授权解释器和其他网络操作。窗口刷新用 pkcheck 查询权限，单项调用由 pkexec 再确认，离开窗口不常驻。--check、--dry-run 和 --all 不请求提权。

本机活动桌面可在终端明确执行下面的单项命令。它们会实际操作对应外设。

~~~sh
/usr/bin/oneplus13-hw-test nfc
/usr/bin/oneplus13-hw-test flash
~~~

健康页展示内核已有的双电芯整包数据。没有单电芯遥测时不会虚构两个独立电芯读数。IIO ADC 或 FastRPC 节点存在也不会被当作运动传感器正常的证据。

## 离线验证

测试只使用 Python 标准库和模拟设备树，不打开实体设备，也无需 GTK 显示环境。

~~~sh
python3 -B -m unittest discover -s tests -p 'test_oneplus13_hw_*.py' -v
~~~

下面两个检查读取本机状态。第一个不打开窗口，第二个只打开并关闭界面，均不触发播放、录音、IR、NFC 轮询或闪光。

~~~sh
python3 -B /usr/lib/oneplus13-hw-test/hw-test-ui.py --snapshot
python3 -B /usr/lib/oneplus13-hw-test/hw-test-ui.py --smoke-test
~~~

该工具不包含内核、设备树或 UCM 的修复，不能用来绕过未解决的低电平录音或显示闪帧问题。
