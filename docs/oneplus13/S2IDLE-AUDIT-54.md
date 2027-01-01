# #54 LLCC ISLAND1 单变量实机结果

2027-01-01，Asia/Shanghai。未启子代理。证据 out/port74/native54/。

只把 LLCC_ISLAND1 的 bonus_ways 改为 res_ways，其他内核输入不叠加。六份 DTB、配置、1188 模块 tar 与 #52 完全相同，根镜像沿用原数据。--components、--full、显式 verify 全通过；1252 unittest（33跳过，零失败/错误）；check-page通过；打包反解18/18 Overlay通过。镜像 aaaf85d18cf5bb79a961e9c22ca9575ef222d5e1568635b00ce0f8e24bdac510。

## 现场

- 安卓只读预检，独立 live54/HTTP8017，首尾Range及完整GET通过；只执行一次 reboot bootloader、一次 fastboot boot。手机完整读取1402662912字节根镜像并核对哈希。
- native54 boot_id cac8ce37-e0c8-4788-adec-d2457602e4a8。基线145/145 UFS只读、零写/零discard，1188模块逐hash匹配；iris绑定、马达禁用。清醒RTC irq+1；Wi-Fi绑定接口联网通过。
- devices 5.339387秒，platform 6.650448秒；各success+1/fail+0，USB/SSH回来，后置guard仍145/145零写。两级都不算真实深睡。
- 第一次none准备因用户手动亮屏中止，尚未设置RTC，pm54-none-consumed不存在，success仍2/fail0。用户确认误触后保留中止证据，重新准备；它不是第二次真实睡眠。
- 唯一真实试验睡前250.374476秒快照已收回主机；默认QoS=2147483647、无持有者、8个state1启用、flush-only/veto关、keep=N、主线原生停狗。物理USB仍插线，数据软断开。RTC按6秒请求。
- 无完整返回。用户观察安卓重启；USB未自动重新枚举，用户在安卓桌面重新插线后ADB恢复。新安卓boot_id c61d63c1-0416-4e5d-8f48-3ddd7d2eaad3，已停测，不再临时引导或试睡。

## 日志结论与边界

安卓 /proc/last_boot_reason 为 hard_reset;Boot RTC_ALARM。PON只读取回25个完整槽、33个缺口，其中PS_HOLD/HARD_RESET记录存在；不能定位责任设备或固件。/sys/fs/pstore 列表为空；/proc/last_kmsg 不存在，48字节是cat错误文本，不是内核日志。最后硬件停狗、PSCI/TCS和真实none回调尾部未取到。没有Linux成功睡满/RTC唤醒证据。

| 项目 | 睡前 | 真实睡后增量 |
| --- | --- | --- |
| CXSD | count0/ticks0 | null |
| DDR | count0/ticks0 | null |
| AOSD | count0/ticks0 | null |

Wi-Fi/USB真实睡眠恢复与native最终145/145零写均null，不能以睡前安全检查替代。只确认LLCC单项不足，不宣称LLCC修复无效或SoCCP已被证实是根因。分数保持37.9%。

## 优先级2候选

soccp-candidate/ 保存两份未合入patch、原厂只读固件、真实C/UBSan测试、AArch64驱动编译及完整候选DTB编译。当前原厂安卓在handover记录TCSR val=8；565924字节soccp.mbn来自本机 /vendor/firmware_mnt/image，SHA256 fd6fd25a76cc8569e8de3e712847143bb8249329f8201c7e48dbbc1e9cf9ecb6。ELF段均完整，无需照搬平板固件或改分区。

核对本机原厂DT：保留内存9ec00000/180000、SMP2P617/616、IPCC46、pid19、TCSR1fc0000/30000+1a000、DDR启动票1200KB/s。候选PAS+SMP2P+syscon通过原生内核接管并等待D3后撤票；没到D3会保票，可能阻止深睡。参考撤票忽略返回值，候选已补错误检查。无新用户态程序/服务；下一项需要把本机固件数据加入RAM镜像。候选devm回收/rproc_del顺序已核对，完整故障注入和绑定文档未补，仍需获准后的实机验证，未进入series、活动源码、DT或rootfs。
