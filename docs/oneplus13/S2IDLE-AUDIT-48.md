# #48：刷票成功，system实际关断仍待查

2026-12-31。native48一次6秒RTC真s2idle安全返回，冻结计时6.725152秒。冻结区完整flush ret=0，随后PRE_OFF返回NOTIFY_BAD，未设置system的PSCI domain state；CPU/cluster照常进入返回。当前证据证明本轮TCS构建/写入没有直接卡死，不证明无限制system关断或固件票值正确。

## 最后一组真实票

按frozen=1的flush begin/end截取：106条cache、20条实际命令。只有MXC这一条普通cache满足双值有效且不相等；另有9个BCM的双向批量票。全部能对应cmd-db，返回事件与硬件writer trace逐条匹配。完整清单：out/port74/native48/audit/{flush-review.json,votes48.md}。

UINT_MAX表示该方向从未缓存，不是实际硬件票。SLEEP=WAKE的项以及缺一方向的项由原生is_req_valid省略。不能把省略直接说成掉电，也不能把cache中的所有wake值说成已写入WAKE TCS。

| 资源 | 冻结时SLEEP / WAKE缓存 | 实际刷入 | 结论 |
| --- | --- | --- | --- |
| CX 0x30000 | 0 / 0 | 无 | 相等省略；没有flush给CX发送0的命令；所需ARC/消费者约束待查 |
| MX 0x30010 | 0 / 0 | 无 | 同上，0/0本身不能定罪 |
| MXC 0x300a0 | 0 / 9 | 双向，ret=0 | 确有清醒最高档WAKE；睡眠0是既有策略 |
| EBI 0x30020 | 未配置 / 0 | 无 | 缺配对值；是否需要本DRV持票仍需依赖依据 |
| GFX 0x30050 | 未配置 / 0 | 无 | 受既有sync_state策略影响，无本轮误掉电命令 |
| L11B voltage 0x41d00 | 未配置 / 1064mV | 无 | ACTIVE值；本轮无SLEEP/WAKE改写 |
| L11B enable 0x41d04 | 未配置 / 1 | 无 | 常开约束仍在，没有刷enable=0 |
| L11B mode 0x41d08 | 未配置 / 7 | 无 | 原生PMIC mode编码，不是电压档位 |
| MC0 0x50000 | batch | SLEEP valid=0 x/y=0/0；WAKE valid=1 0/1823 | 双向存在，ret=0 |
| SH0 0x50004 | batch | SLEEP valid=0 0/0；WAKE valid=1 0/1823 | 双向存在，ret=0 |
| ACV 0x50068 | batch | SLEEP valid=0 0/0；WAKE valid=1 0/1 | 双向存在，ret=0 |

其他六个BCM为SH1、SN0、CN0、QUP1、QUP2、QUP0：SLEEP均valid=0、x/y=0/0；WAKE SH1为0/1，其余1/1，均valid=1、ret=0。commit边界和wait标志保存于原始清单，不能把同组中间未置commit的命令当作漏提交。

## 原厂、DT和补丁对应

当前六份DTB保持冻结基线。原始vendor_boot.img第2份SoC DTB（按msm-id匹配）+原始dtbo.img第5项重合并，和此前存档stock-merged.dtb逐字节相同：0b1e7471ddd1febc6e3129022964c263a7c1db3688414dc4dd3df029076976af。原始镜像hash、重合并结果和DT属性清单另存。

原厂L11B范围1064000–1292000uV，init-voltage=1064000、init-mode=4（厂商枚举）；当前同电压范围，boot-on/always-on。主线VRM驱动用ACTIVE_ONLY更新。不能机械比较两套mode数字，或因SLEEP未配置就断言L11B关闭。没有补固定票/固定电压。

04-platform.patch的MXC清醒最高档和GFX sync_state跳过与本次清单一致。MC0/SH0/ACV的WAKE非零、SLEEP零符合主线BCM票生成逻辑。CX/MX在消费者挂起后0/0、EBI/GFX未配对是后续核查对象，尚无证据证明它们违背固件约束。

## 原生错误处理

同步读回超时现在返回-ETIMEDOUT；失效失败不清slots、不继续flush、不清dirty，最终NOTIFY_BAD。active触发准备失败在发出新trigger前回滚；回滚失败保持占用和控制器错误，后续请求快速失败。IRQ清理失败回报完成错误并脱离请求指针，防止调用方释放后悬空。批量flush遇错立即返回。

实际构建的C函数由tests/rpmh_rsc.c、rpmh_diagnostic.c、rpmh_flush.c执行离线故障注入，没有对手机注入故障。components/full/显式verify和1237单测通过。

诊断开关覆盖一次完整suspend周期，防止同轮重试绕过拒绝；冻结后的首次强制完整重建，失败在该周期内锁存，PM_POST_SUSPEND解除。关闭态不遍历诊断清单，仍有正常错误检查、静态tracepoint和关闭态判断的极小开销；无新增轮询、常驻进程或发行版依赖。

## 证据边界

完整flush成功且RTC返回，将下一步重点移到system实际关断/唤醒和固件约束。不能宣称每个异步寄存器写都已独立读回认证，也不能把一次受保护成功直接变成某一条PSCI指令或某条轨的唯一根因证明。

AOSD/CXSD/DDR主深睡count与ticks增量均0，符合system被拦截的条件，不计作芯片深睡通过。没有可直接修复的关键缺票，因此不追加无限制睡眠。所有诊断已清理，手机保留native48清醒状态。

补充：同一trace窗口内，清醒运行时0x0200c354有84次入口及84次返回；八次s2idle入口/出口全部匹配。少量其他运行时状态在trace开启/关闭边缘不成对，未冒充完整区间。该参数本身并非一使用就失败。最后一个运行时flush的关键cache和完整片段另存audit/runtime-comparison.json及last-runtime-flush.log；正常运行时与全局冻结的票、唤醒定时和固件条件仍需逐项区分。

最后一次清醒运行时flush的CX为5/5、MX为2/2；全冻结后变成0/0。两种相等票都被cache过滤，不能说是本次flush写0导致。这个变化提示继续追查挂起期间的ACTIVE投票撤回及固件恢复依赖，仍不是直接缺票定罪。
