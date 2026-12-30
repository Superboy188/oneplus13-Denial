# USB 主机角色只读验证

这里的函数只用于验证 7.4 内核 API，未注册驱动，也不会打开 VBUS。不要加载为模块。可复制源文件与 Makefile 到临时目录，用已配置的内核树编译。

```sh
work=$(mktemp -d)
cp tools/oneplus13/otg-draft/{Makefile,otg-check.c} "$work"
make -C "$PWD/out/port74/linux-7.4" O="$PWD/out/port74/obj" M="$work" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-port74 otg-check.o
```

在 UCSI 核心已更新 partner 和两个角色后，持 connector 锁取快照。USB 遍历需放在锁外的工作队列，并持有连接器节点引用。只允许图中与该端口相连的控制器和已配置的根集线器通过。调用者需在供电前再次验证连接代次、角色、固件 source 和未决断开事件。角色改变或固件撤回后立即关断。xHCI 重建时仅阻止新供电，不把重建本身当作拔线。

7.4 的运行路径见 [otg-native.h](../usb-draft/otg-native.h) 和补丁 27、28。RAM 打包使用独立参数 `qcom_battmgr.oneplus13_otg_native=1`。旧服务依赖另一个参数，仅为旧内核保留。新路径隐藏手工控制和旧自动供电接口，不需要用户态心跳。

空闲期仅启用 17、18 检测，无周期检查。供电时保持唤醒，每 7.5 秒复核角色，15 秒截止。1250 mA 仍为原有固定值。PDR 掉线或传输不确定时，禁止继续写入，未能确认恢复的租约锁定为 UNKNOWN。详见[离线记录](../../../docs/oneplus13/BATCH-1.md)。
