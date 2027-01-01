# OnePlus 13 主线 7.4 交接 #54

2027-01-01，Asia/Shanghai。单线程，无子代理。LLCC ISLAND1单项实机仍复位，已停止，不重试。手机最终原厂安卓。详见 [S2IDLE-AUDIT-54.md](S2IDLE-AUDIT-54.md)，证据 out/port74/native54/。

## 已完成

- active series新增74-sm8750-llcc-island-reserved.patch，仅bonus_ways→res_ways；其余沿用#52，不混SoCCP/GLINK/regulator。改变缓存预留的代价用户已批准，性能未测。
- #53真实LLCC C/UBSan检查正式接入check-llcc-island.py/verify，4/8 banks各两处写值差异和14处错误返回。--components、--full、显式verify、1252 unittest（33跳过，零失败/错误，127.288秒）和check-page通过。
- 18/18 Overlay打包反解、1188模块通过；六份DTB/config/modules.tar.gz与#52逐字节相同，rootfs不变。镜像boot-denial-74-aaaf85d1.img；SHA256 aaaf85d18cf5bb79a961e9c22ca9575ef222d5e1568635b00ce0f8e24bdac510。
- 安卓只读预检、独立live54与HTTP8017预检/完整GET通过。一次reboot bootloader、一次fastboot boot。native boot_id=cac8ce37-e0c8-4788-adec-d2457602e4a8；145/145 UFS只读零写/零discard，1188模块逐hash匹配，iris绑定、马达禁用，Wi-Fi联网及清醒RTC通过。
- devices5.339387秒、platform6.650448秒，各success+1/fail0，后置guard仍145/145零写。首次none准备因用户亮屏中止，RTC未设置、真实入口标记不存在；用户确认误触后保留中止记录。随后只放行一次真正6秒RTC请求，250.374476秒睡前证据已存主机，默认QoS、8个state1开启、主线原生停狗、keep=N、无veto/flush-only。
- 唯一真实试验复位。用户在安卓重新插USB后ADB恢复；新安卓boot_id=c61d63c1-0416-4e5d-8f48-3ddd7d2eaad3。hard_reset;Boot RTC_ALARM；PON有PS_HOLD/HARD_RESET但25完整/33缺口；pstore为空、last_kmsg不存在。没有最终原生停狗/PSCI/TCS尾部，不能凭RTC_ALARM说正常唤醒。三项深睡增量、Wi-Fi/USB睡后恢复、native最终零写均null。LLCC单项不足，不排除其必要性。

## 下一项待用户拍板

soccp-candidate/soccp-pas-d3-disabled.patch + soccp-board-enable.patch 及firmware/为离线候选，未入series/活动源码/DT/rootfs。不是已获准上机：需用户确认临时1200KB/s DDR保票直到D3的代价；未到D3可能常驻挡深睡。参考忽略撤票返回值，候选已补；原生PAS/ICC/SMP2P/syscon，无新用户态程序/服务，但需增加本机固件数据到RAM镜像。devm回收/rproc_del顺序已核对，完整故障注入和绑定文档未补。

新证据：本机原厂安卓SoCCP handover日志TCSR=8(D3)，固件/vendor/firmware_mnt/image/soccp.mbn只读取回565924字节，SHA256 fd6fd25a76cc8569e8de3e712847143bb8249329f8201c7e48dbbc1e9cf9ecb6。原厂DT的保留内存、SMP2P、TCSR区间/偏移和1200带宽均与候选核对；不照抄平板固件。候选patch dry-run、真实D3 release C/UBSan、AArch64 PAS对象、完整候选DTB编译/反解通过。原厂D3不能证明Linux继承状态或本轮根因。

## 收尾与问题记录

progress.html已更新，37.9%不加分。acceptance-summary.json保存验收/未知值，live54已禁止更多试验，HTTP停止已验证。冻结脚本曾误跟随主机构建链接并有绝对路径校验问题，已清理本轮多复制目录、修正后通过；基线SSH短暂断连及旧usb52文件名已修正，同boot_id重新只读核查通过。候选DT初次缺tcsr标签，按本机原厂区间补齐后通过。读取pstore遍历命令超时，改查固定文件；实际目录为空，未产生有效崩溃日志。以上均未改变单变量内核或增加真实睡眠次数。

严禁子代理、刷写/写手机分区、NFC NVM写、启用马达、卸载/解绑qcom-iris、PM_TRACE_RTC、deep、擅自push。保留既有用户修改及AGENTS.md原格式。下一轮不得复用live54重试，先评审SoCCP候选，准备新的完整构建/打包与独立live目录。
