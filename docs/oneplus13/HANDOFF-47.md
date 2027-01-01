# OnePlus 13 主线 7.4 交接 #47

2026-12-31，Asia/Shanghai。单线程，无子代理。**两阶真实 s2idle 均由 RTC 唤醒；CPU 0x4 + tick_freeze 和两个 cluster 0x01000054 已分别验证通过，剩余故障范围在 system 组合路径。尚未证明具体根因或修复。两次已封闭，不追加睡眠。**

## 关键结果

- 1000us：冻结计时 6.742096 秒；8 次 s2idle PSCI 全为 0x4，入口/出口匹配；两个 cluster 和 system usage / s2idle 增量均0，rpmh_flush 无事件。
- 5000us：冻结计时 6.733932 秒；6次0x4、2次0x01000054，入口/出口匹配；两个 cluster 的 s2idle 各+1，system usage / s2idle 增量0，rpmh_flush 无事件。
- 均为全核 state1 开启、pm_test=none、6秒RTC、32秒watchdog；timekeeping_freeze begin/end 完整，IRQ21/pm8xxx_rtc_alarm 各+1，success各+1/fail+0。Wi-Fi 自动恢复，绑定接口 HTTP/HTTPS 结果见各自日志。
- 每次结束关闭 QoS fd，读回默认2147483647，扫描无残留持有者。两次前后及最终 guard 均145/145只读零写/丢弃、六盘零写、无UFS/persist挂载、RAM overlay、iris始终加载绑定、马达disabled。
- AOSD/CXSD/APSS/DDR 主睡眠计数和 ticks 两阶均无增量；其他 DDR LPM/ADSP 数据见 power-diff，不计作芯片深睡通过。

结合 #45/#46 相同驱动/DT 的无限制用例失败，可以把剩余故障增量收窄至 system_pd 的 PRE_OFF/rpmh_flush、0x0200c354、固件关断和对应唤醒/恢复链。**本轮没跑无限制 native47；此前失败的最后入口未知，不能写成已定罪某个函数。**

## 构建与镜像

唯一配置差异是 CONFIG_PM_QOS_CPU_SYSTEM_WAKEUP=y。保留原有 DT、驱动、用户态和根镜像。components、full、显式 verify-linux-7.4.sh、全量1236单测（1203通过/33跳过/零失败）、check-page.js 全部通过。

- 镜像：out/port74/native47/boot/boot-denial-74-6206eaa4.img
- SHA256：6206eaa4cf7e786cb3b30368df27619e072500ba2d1c5de6c29b30f61033793a
- 18/18 overlay 反解检查通过；6份DTB与native45逐字节一致，1188模块内容也完全一致，ramdisk完整逐字节一致；内核镜像改变。
- rootfs 原样，SHA256：9616ae56f22fd9c5224b3475d63abeeb9773c20e9f3fb86d11a1d1dac1d2ffe5。
- 独立 live47、known_hosts、消费标记及 HTTP8017 的 HEAD、首尾Range、完整GET/hash 预检通过。安卓至同机 fastboot 13.583101秒，唯一 fastboot boot 至新 SSH guard 24.222695秒。
- native boot_id：64216d34-092c-4cd4-abbf-921466a8adea；1188模块逐SHA256与loop0根镜像hash通过；九类传感器样本[50,47,10,13,2,7,7,1,5]。
- 清醒RTC只做一次6秒预检，IRQ+1，耗时6.358008秒；QoS 1000/5000 写入读回及关闭释放预检通过。Wi-Fi 配置只在/run。

## 定向分析与修法

详见 [S2IDLE-AUDIT-47.md](S2IDLE-AUDIT-47.md)。已确认 QoS 在 genpd notifier 前过滤掉 system，PSCI tracepoint 又在刷票后，因此不能用此前缺少PSCI尾迹排除刷票卡住。原厂与本树共同TCS数量、drv-id、offset及三个PSCI参数一致；原厂另外有类型4资源和drv/channel层级，不能宣称RSC整树完全一致。CONTROL_TCS=0 不走下一唤醒定时器分支。

发现并以实际C函数离线故障注入复现一个错误传播缺口：write_tcs_reg_sync 超时只打日志；4组清除均失败后，rpmh_flush 仍可返回0并清掉dirty。测试在主机运行，没有给手机注入错误；两次受限实测没有触发flush，之前失败尾迹缺失，因此这还不是本机根因证明。

干净修法应逐层回传 -ETIMEDOUT，保留待重建状态，停止继续写票，用已有genpd notifier中止本次不可靠关断；同时审核 active/借用wake TCS 调用的回滚。正常成功路径不加轮询和依赖。本轮先报告方案，未改驱动、未套永久QoS、未删除system状态，也没有把此方案算作睡眠修复。既有MXC最高票/GFX sync_state跳过保留，后续若票值证据指向它们，用真实消费者依赖替换固定策略。

新增离线验证：验收器2份真样本和12份破坏负控全部符合预期；实际RSC/flush C故障注入覆盖正常读回与4组清除失败。初版C桩编译失败日志保留，补齐桩后严格编译及运行通过。没有修改或放宽通用睡眠验收脚本。

## 最终状态与接续

手机留在 native47 清醒状态，USB已重连；最终guard通过。state1全核开启，QoS默认且无fd持有者；RTC清空、watchdog inactive、keep_s2idle_once=N、pm_test=none、PDC snapshot与pstore callback诊断关闭。两个trace instance已禁事件并移除，避免继续承担诊断开销。HTTP8017已关闭，session-tests-closed.json与session-ended.json已写入，无待执行睡眠或自动重启。

后续工作聚焦system层最后边界及资源票，先解决失败尾迹保存，再区分flush前/后、PSCI进入/返回、唤醒恢复。本轮只消耗两次授权睡眠，没有新的复位。不要重用live47消费标记。

证据入口：out/port74/native47/{acceptance-summary.json,IMAGE-SHA256SUMS,EVIDENCE-SHA256SUMS}；重点看live47/{1000,5000}-review.json、diag-*-stop.log、power-diff-*.json及audit/。私有Wi-Fi资料只在out，不入Git。

保留工作区原有未提交修改。无子代理、不刷写/写手机分区、不写NFC NVM、不启马达、不卸载/解绑iris、不PM_TRACE_RTC、不deep、不git push。
