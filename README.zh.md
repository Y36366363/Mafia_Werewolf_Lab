# Mafia / Werewolf Lab

研究隐藏身份游戏中的策略与均衡，建立可验证的教学任务，最终检验推理训练向德州扑克的迁移。当前实现警匪游戏；狼人杀技能尚未加入。

**项目总览** · [规则、策略机制与主要结果（英文，截至 v50）](docs/rules_and_evidence_v50.md)

**跨版型协调研究** · [v72 只交流理由、选择性伪装和有效反馈](docs/select_results_v72.md) · [v71 平民分布伪装、单局反馈与三人交流](docs/mimic_results_v71.md) · [v70 安全投队友、警匪共同适应与模型偏好控制](docs/ally_results_v70.md) · [v69 警票的平民解释和模型选择性交流](docs/cover_results_v69.md) · [v68 来源信用、关键警票、跨局追刀与模型复议](docs/credibility_results_v68.md) · [v67 部分伪装、匪方学习与双轮模型共脑](docs/partial_results_v67.md) · [v66 查杀与金水、噪声下的反制和共脑四项测量](docs/adaptation_results_v66.md) · [v65 追刀下的跳警时机与重复补跳](docs/disclosure_results_v65.md) · [v64 反投反转、翻牌使用方与夜刀协调](docs/mechanisms_results_v64.md) · [v64 冻结协议](docs/mechanisms_protocol_v64.md) · [v63 警民混合发言、强基线下的翻牌与同步投票、224 和 336 迁移](docs/coordination_results_v63.md) · [v63 冻结协议](docs/coordination_protocol_v63.md) · [v62 模型提议与 PASS 反制](docs/proposals_v62.md) · [v61 共同抽签、分票与死亡翻牌](docs/coordination_results_v61.md) · [此前公开反投研究的复现说明](workshop/countervotes/REPRODUCE.md) · [使用 R 复算三图六表](workshop/countervotes/artwork_r/README.md)

**2026-11-24历史更新：** [v50 反推出票代价与当天支持](docs/response_cost_results_v50.md)。2,743个合格新种子各七组。匪可反推时，新增证据净增胜179→35；保护当前领先只挡住5次。当天支持的第三人改归覆盖531局，未获得平民实票。459项测试通过。

**2026-11-23历史更新：** [v49 首日反推反制与有旧票依据的归票](docs/adaptive_counter_results_v49.md)。2,786个合格新种子各五组。匪方能在首日反推并兑现后，采纳反推记录的净增胜从139局降到37局。按旧票改归第三人只在7局触发，未拉到平民票。456项测试通过。

**2026-11-22历史更新：** [v48 新座位优先消融与公开反推记录](docs/novelty_ablation_results_v48.md)。2,704个合格新种子各六组。对预备编报，取消新座位优先343→412胜，再用首日反推记录412→574胜；有被真查杀的匪反推导致误判的反例。454项测试通过。

**2026-11-21历史更新：** [v47 原对跳者续报完整方法与结果](docs/returning_sources_results_v47.md)。4警4匪8民条件实验，2,720个新种子各四组。核对报告与归票对普通编报420→490胜；匪方提前准备自洽报告时，两组348胜且逐局同轨。452项测试通过。

**2026-11-20历史更新：** [v46 报验时点与接续风险完整报告](docs/report_timing_results_v46.md)。448板子，2048个新种子各六组。接续预警维持第二天出匪数，第三天多出34场匪，终局82→87胜，区间含零。来源时点规则对重报对手177→247胜；可另编新目标时完整轨迹逐局相同。450项测试通过。

**2026-11-19历史更新：** [v45 六局协调损失完整审计](docs/continuation_audit_results_v45.md)，[六局逐日案例](docs/continuation_audit_cases_v45.md)。24条旧轨迹完整重放一致：当日多一票换出不同匪，次日触发接续假查杀，平民按位置错投；警队统一且知道剩余匪。漏报新金水的同一时点诊断只纠正1局投票，未测终局增益。另复算161对同输但轨迹不同的旧记录。447项测试通过；实际策略、共同查杀、q和信用均不改，无新增留出胜率。

**2026-11-18历史更新：** [v44 共同查杀与警队协调完整报告](docs/corroborated_hit_results_v44.md)，[通俗逐局案例](docs/corroborated_hit_cases_v44.md)。2,048 组配对、六组策略。共同查杀优先把旧例第二日出人从 15 号民改为 16 号匪。复制对手下，新批第二日多出 137 场匪，终局 93→101 胜，区间含零。按预测票数归已知匪的方案提升当日出匪，但终局 93→87 胜。445 项测试通过。

**2026-11-17历史更新：** [v43 接续匪复制遗言完整报告](docs/succession_copy_results_v43.md)，[通俗案例](docs/succession_copy_cases_v43.md)。2,048 个新种子的四组对照。一致优先在旧报告下 79→100 胜，复制下 79→90 胜，复制条件下剩余的 11 胜都来自无改报机会局。1,368 张票由真警唯一匹配变为多匹配。443 项测试通过。

**2026-11-16历史更新：** [v42 来源资格与 q 小试完整报告](docs/source_evidence_pilot_results_v42.md)，[通俗案例](docs/source_evidence_pilot_cases_v42.md)。七组各 768 局。第二日公开报告与夜间遗言一致的优先规则在固定普通刀下使当日多出 113 场匪，终局 32→38 胜，区间含零。现有 q 在普通刀下零触发，在自刀复制下进入真实回应选择。核查历史 17 场的归票前缀与 105 张改票，信用未参与。441 项测试通过。

**2026-11-15历史更新：** [v41 接续报告机制消融完整报告](docs/succession_channels_results_v41.md)，[通俗案例](docs/succession_channels_cases_v41.md)。2,048 组五策略留出。只开建议门槛重现好人 281→80 胜，只开冲突边的完整轨迹逐局相同。重放 v40 的全部 17 场翻转，首次差异都是第二日平民移走匪票。440 项测试通过。

**2026-11-14历史更新：** [v40 归票映射与接续假验人完整报告](docs/paired_source_routing_results_v40.md)，[逐局案例](docs/paired_source_routing_cases_v40.md)。4,096 组四策略对局。来源放逐改投正式归票目标，第二日 84 对由出警变为出民，终局逐局相同。独立改动接续匪发言后，好人胜率 14.45%→4.39%。438 项测试通过。

**2026-11-13历史更新：** [v39 活来源正式对立完整报告](docs/formal_source_conflict_results_v39.md)，[通俗案例](docs/formal_source_conflict_cases_v39.md)。修订版 4,096 对新留出逐局首日一致。第二日首轮跟真警正式归票 90.20%→88.17%，终局好人胜率 14.60%→14.18%。把正式对立送入原位置排序后，部分平民改投了真警。同概率 A→C 替换作为独立首日问题说明。初版冻结与修订版结果均保留。

**2026-11-12历史更新：** [v38同日出匪续局审计完整报告](docs/continuation_forensics_results_v38.md)，[四个通俗案例](docs/continuation_forensics_cases_v38.md)。4,096局历史完整重放全部匹配＋2,048局新固定策略确认；重点91对旧胜新负续局中警方已知匪优先与团队归票未违规，平民跟真警正式归票1,890/1,890→1,034/1,597。差异涉及旧活假警已有验人记录、接续匪只跳警的门槛，以及53次正式活来源对立未入图；不将全部损失归为必然代价。单列14对出警改出民，保警及多出匪的过程改善存在、未转终局。新增每日人数和时点审计，429项测试通过；q、信用、查杀候选和行动规则不变，无新均衡。

**2026-11-11历史更新：** [v37活来源冲突保留查杀对象完整报告](docs/hit_candidates_results_v37.md)，[逐局阅读版](docs/hit_candidates_cases_v37.md)。冻结投票接收器单项消融，16,384局新完整终局：两个自刀条件净变化各1胜，普通后位刀两条件下降约9.13个百分点；真查杀采纳增加，假查杀也更容易进入轮次，同出匪亦有续局差异。不升级为强制出查杀铁律，不据此认证旧排序最优。419项测试、8,192对同开局/公开前缀、24次抽样重放、12次v35原API重放及606,362次投票约束核验通过。q固定50%，信用、金水双目标及day2自动公开继续冻结，未求新均衡。

**2026-11-10历史更新：** [v36真实查杀采纳与金水续局完整审计](docs/continuation_audit_results_v36.md)，[逐局阅读版](docs/continuation_audit_cases_v36.md)。8,192局旧留出全部重放匹配＋4,096局新固定策略确认，未改q或扩大打平衡。首日大量平民票进入活来源候选对比，未跟真查杀的票有别匪也有真警；后续旧事实保留、旧活查杀会重申。发现同slot金水accuse／relay双正式目标与day2起自动公开两个独立续局约束。新批首日出匪提升仍成立，终局降幅未获新同时区间确认；不升级旧q结论。410项测试、12次新批原API重放、482,719次票约束及8项区间核验通过；动态q(I)仅保留为后续条件策略表达，无新均衡。

**2026-11-09历史更新：** [v35私人条件跳藏概率完整报告](docs/private_response_results_v35.md)，[逐局阅读版](docs/private_response_cases_v35.md)。76,160局新冻结评估：只在警察私知首死跳警者非队友时比较一次局部q0／50／100，普通刀下三个新q与旧规则19,584对完整轨迹一致。新q50不等于旧含q50规则，自刀复制非匪金水时q0→q50终局36.87%→31.74%，同时区间支持下降；q100清除合格假金水未自动转成普遍胜率收益。打平衡只保留一条q50窄对照，仍分支正负；信用冻结、未选最优混合。401项测试、210条预定重放、42次v34兼容、70个身份前缀和224项区间核验通过。

**2026-11-08历史更新：** [v34首日风险控制与假金水接力完整报告](docs/day1_risk_results_v34.md)，[逐局阅读版](docs/day1_risk_cases_v34.md)。91,392局新冻结评估：比较原接收器／首日处理第一活来源／有条件金水优先，假金水也可同窗接力。积极回应下2048局假金水均失去新增资格；克制模式仍220局通过，且四警都有回应机会，暴露旧q50生成限制。首日处理第一活来源有明显分支得失；有条件金水本批终局逐局不变，但10对过程改变。假接力存在1胜1负抵消，未据零净值宣称无效。第二日起回原信息更新；信用冻结，无新均衡。390项测试、252条预定重放、72次v33兼容、168个逻辑前缀、272项区间核验通过。

**2026-11-07历史更新：** [v33来源生成与条件回应完整报告](docs/source_generation_results_v33.md)，[逐局阅读版](docs/source_generation_cases_v33.md)。新增自刀后活匪前／后位复制、假查杀及共同给匪金水，比较隐藏／死警后本人防御／首位有机会回应。62,208局新冻结评估：三个预设条件出现首日出匪提升而终局好人胜率下降；普通复制金水条件71.5%→81.3%出匪、22.5%→20.4%终局，两方向均获同时区间支持。两匪共同金水实际可为匪，时点与共同背书都不认证来源。本轮未执行打平衡、未加信用、未学混合或求均衡。378项测试、162条预定重放、18次旧基线兼容、216个逻辑前缀及144项区间核验通过。

**2026-11-06历史更新：** [v32来源假设与回应时点完整报告](docs/source_hypotheses_results_v32.md)，[两个逐局案例](docs/source_hypotheses_cases_v32.md)。36,864局新冻结评估：不再重复补跳尚无稳定终局收益；后置刀条件48→49胜，伪装刀首日出匪26→0而终局均0胜。固定平民前缀审计揭示同声明可对应相反来源身份，时点频率依赖生成策略，不能把样本零频率当认证。旧授权接收器有方向性偏置，不回滚恢复旧优势。369项测试、96次预定重放、48次v31兼容重放、256个逻辑前缀检查通过；未部署信用分或诊断概率，q与混合继续保留。

**2026-11-05历史更新：** [v31死/活来源未决与归票一致性完整报告](docs/unresolved_conflict_results_v31.md)，[逐局阅读版](docs/unresolved_conflict_cases_v31.md)。冻结三套好人接收/意图规则、八项原匪策略，50,688局新模拟。取消授权触发及孤立死/活冲突指定活来源后，假授权条件好人改善，但真死警旧假查杀条件下降；不能靠认证死者保留旧收益。统一选择器使本批金水/警方第一轮归票不一致为0，终局增量尚无同时区间支持。自刀授权比两种普通位置刀且首日静默更不利匪，不能由“能迷惑”推出主策略；copy收益随接收器改变，未接近均衡。359项测试、144次抽样完整重放、41例细节重放、24次授权删除不变性及148个区间核验通过。信用冻结，q三档保留，未在验收后调规则。

**2026-11-04历史更新：** [v30金水接力、来源冲突与兼容回应完整报告](docs/relay_receiver_results_v30.md)，[旧502局及新完整案例解释](docs/relay_receiver_cases_v30.md)。67,584局新冻结评估：接回接力后只区分软硬建议仍会重新合并冲突来源，保留来源检查恢复首日出匪；本轮相应终局增量的同时区间含0。兼容复制金水及首日静默回应暴露旧池边界，假授权无实际接力也能激活首日来源比较偏置。公开归票与实际票尚未完全统一，先记录待修，未在同一验收批次追数字。347项测试、192次抽样完整重放、25例详细重放、176个区间交叉核验通过；信用冻结，q三档保留，未求新均衡。

**2026-11-03历史更新：** [v29内推语义与来源冲突2×2消融完整报告](docs/advice_semantics_results_v29.md)：固定同一首次投票前信息，分别开启备选/明确建议区分、来源相容性门。新留出8个匪条件首日出匪均有统计支持；其中decoy_far_claim终局13/502→52/502，但原参考也为52胜，属于修复新内推被错误合并的损失。两个单开和双开同轨、收益不叠加，未超原参考；80项同时区间分别报告过程与终局。87,040次正式模拟、338项测试、240次抽样重放、32次旧控制兼容及40个条件案例重放通过。首日最终金水槽为隔离因素暂不启用，机制保留待接回；信用冻结，主样本q50，三档q参数及死警分支一致性保留。

**2026-11-02历史更新：** [v28首夜死警金水与改归完整报告](docs/dead_gold_results_v28.md)：先审计2048对旧公开轨迹，发现死警金水432个条件局中有60局在后续发言后改变目标。新208,896次正式运行单列遗言内推/委托、名单内最终归票和有依据改归；部分样本出现终局相同但行动不同，有依据改归恢复原参考轨迹，未见净提升，预设同时区间仍含0。已解释内推与假查杀重合触发旧共同建议优先的路径；不把改归包当纯名单外权限消融。326项测试、576条抽样重放、48条旧控制兼容及32个案例重放通过；接力保留，信用冻结，跳藏三档不重新择优。

**2026-11-01历史更新：** [v27金水委托与接力归票完整报告](docs/gold_relay_results_v27.md)：单独比较不委托、金水重申名单首选、金水按自身信息重选；保留匪不接续及跳藏0/50/100%，信用分冻结。165,888局正式模拟中未发现接力改票或终局增量；q50验收约53%—83%的局确有接力，当前选择规则产生了重复作用，不能外推金水归票无用。315项测试、432条抽样重放、48条旧控制兼容核查通过；8个条件案例另作事后只读冗余审计。首日接力、名单外改归及假金水授权反制仍待独立验证。

**2026-10-31历史更新：** [v26警方明确执行归票与来源条件票型完整报告](docs/police_execution_results_v26.md)：保留验人/内推并补明确执行目标，在固定接续跳警四条件下提高14—19个百分点；原人重申条件未分辨稳定增量，最差条件仍约6%，不能外推整体胜率。票型小试验在伪装刀下约增1.27个百分点，后置刀尚未分辨；有限倒钩确能洗掉局部信号。138,240局正式模拟、307项测试、324条抽样轨迹与144条v25兼容通过。金水接力另待验证；LLM暂未接入主模拟，后续可先做冻结信息集的影子语言任务。

**2026-10-30历史更新：** [v25来源资格消融、票型与警方目标审计完整报告](docs/source_advice_results_v25.md)：先重放4096条旧轨迹，区分新来源打散共同建议与警队公开目标/投票不同。新留出仅改一项建议资格后，q50接续反制下好人胜率回升3.0—8.6个百分点；支持反制对接收协议敏感，非已击败完善最佳应对。假验人仍可绕过，不能把资格开关当最终稳健规则。透明票型有潜力，但大量集中组为纯好人，未部署任意怀疑分。122,880局新模拟、299项测试、288条抽样完整重放通过；跳藏三档保留，不选新最佳q、不新求均衡。

**2026-10-29历史更新：** [v24接续反制覆盖与跳藏完整报告](docs/succession_counter_results_v24.md)：队友仅提旧目标未改变q50留出终局；自己接续跳警则覆盖约89%—95%的原赢局，好人胜率下降3.2—8.6个百分点。新来源可打散共同建议，旧两项目标漏洞未复发；不能恢复机械轮出或把结果当真人胜率。训练选该窄回应节点q0，留出仅支持冻结池内端点表现，非完整GTO。245,760局正式模拟、293项测试、288条抽样无包装器完整重放及30条案例夜行动审计通过。

**2026-10-28历史更新：** [v23修复覆盖、匪方重申与局部跳藏完整报告](docs/restatement_response_results_v23.md)：旧32,768个配对局面未见目标路径残留；新测试中重申确能改变出人顺序，但未改变所测终局胜负，不能据此称全面抗反制。修复收益保留；跳藏训练选出50%混合候选，留出未确认该精确比例优于端点。245,760局正式模拟、286项测试及288个抽样完整轨迹核验通过。仅2×8受限经验矩阵分析，不是完整GTO。

**2026-10-27历史更新：** [v22续局修复完整报告](docs/continuation_repair_results_v22.md)：将历史不相容与今日出人指令分开，比较取消死—活冲突轮出、建议时效及双修复。两批全新种子下双修复对四个冻结匪条件均提高胜率，增量约3.8—9.3个百分点；首日及第二天投票前轨迹逐局相同。131,072局正式模拟、279项测试、96个抽样完整轨迹与24个旧API兼容比较通过。匪方未针对新规则重新学习，不是完整GTO，信用与q均保持冻结。

**2026-10-26历史更新：** [v21完整续局审计报告](docs/continuation_audit_results_v21.md)：不改策略，完整重放16,384局旧实验并逐局核对原记录，另用4,096局新种子核查异常路径。已定位历史声明冲突仅剩活来源时机械出人的风险；未发现合法已知匪被忽略、警投私有好人或已知匪时警队分票。270项测试通过，48局无包装器抽样完整重放一致。结论为续局审计，不是策略改进或GTO。

**2026-10-25历史更新：** [v20私人记忆、信息采纳与单警局部混合完整报告](docs/evidence_memory_results_v20.md)：修复跨日私人假警证据，冻结旧信用仅作对照，测试不按数值门槛采纳信息的协议。新协议未普遍改善终局；首验一致性补测显著改善首日出匪却未普遍改善整局，下一步应审计固定续局。229,376次正式终局模拟、265项测试与228局归档抽样重放通过。训练与留出端点矩阵的经验gap为0，仅限2×4子博弈，有限样本不确定性仍在。

**2026-10-24历史更新：** [v19／v19b真警回应与暂缓跳警完整报告](docs/reply_results_v19.md)：保留固定信用、金水保护、真实验人与内推，区分首个真警回应和额外暴露队友；早跳回应尚无稳定整局收益，真正隐藏的补充比较显示刀法条件下明显不同的收益权衡。229,376次正式终局模拟、247项测试及168局归档抽样重放通过。条件分支样本有限，仅固定策略评估，未求均衡。

**2026-10-19历史更新：** [v14位置刀修复完整方法及结果报告](docs/position_repair_results_v14.md)：不暴露首位匪徒的安全位置刀在全部验人行均优于随机刀；最大空隙验人下，安全末段刀把好人胜率从5.91%降到1.15%，主要机制是把公共首位锚点系统性转移给非匪，而非提高首刀中警。143,360次完整执行、195项测试及168局归档抽样重放通过。冻结训练混合的留出gap为0.579个百分点，结论是有限策略池证据，不是完整游戏GTO。

**已实现可运行裁判、观察权限、完整对局、小模型精确求解、16人固定策略实验和反制评估。完整16人GTO与人类教学效果尚未得到验证。**

v10历史阶段执行232,960次16人终局模拟，并对7×13经验矩阵求受限混合。训练矩阵值27.41%，冻结混合在评估矩阵的下界26.74%、上界30.64%。评估种子与训练分离，但开发中曾被旧试跑使用；公共协调失败的机制尚未确认，不能把权重排序复现当作稳定最优的证明。数值与历史说明见[v10报告](docs/equilibrium_results_v10.md)，解释限制以[证据更正](docs/evidence_corrections_20261016.md)为准。

## 使用

Python 3.10+，运行和有理数求解不依赖第三方包。在项目根目录执行：

```sh
python3 -m mafia_lab demo --seed 20261010 --pk
python3 -m mafia_lab tiny
python3 -m mafia_lab controls
python3 -m unittest discover -s tests -v
python3 -m mafia_lab suite --config configs/experiment_v02.json --output results/reproduction_current
python3 scripts/run_signal_counter.py
python3 scripts/verify_results.py
python3 scripts/run_large_game_v04.py --output results/v04_reproduction --workers 4
python3 scripts/verify_large_game_v04.py results/v04 --replay --output results/v04_integrity_audit.json
python3 scripts/build_large_game_report_v04.py
python3 scripts/run_refinement_v05.py --output results/v05_reproduction --workers 4
python3 scripts/analyze_restricted_matrix_v05.py
python3 scripts/verify_refinement_v05.py results/v05 --replay --output results/v05_integrity_audit.json
python3 scripts/build_refinement_report_v05.py
python3 scripts/run_local_pool_v06.py --output results/v06_reproduction --workers 4
python3 scripts/analyze_local_pool_v06.py
python3 scripts/verify_local_pool_v06.py results/v06 --replay --output results/v06_integrity_audit.json
python3 scripts/build_local_pool_report_v06.py
python3 scripts/run_adaptive_v07.py --output results/v07_reproduction --workers 4
python3 scripts/analyze_adaptive_v07.py
python3 scripts/verify_adaptive_v07.py results/v07 --replay --output results/v07_integrity_audit.json
python3 scripts/build_adaptive_report_v07.py
python3 scripts/run_crossfit_v08.py --output results/v08_reproduction --workers 4
python3 scripts/analyze_crossfit_v08.py
python3 scripts/verify_crossfit_v08.py results/v08 --replay --output results/v08_integrity_audit.json
python3 scripts/build_crossfit_report_v08.py
python3 scripts/run_replication_v09.py --output results/v09_reproduction --workers 4
python3 scripts/analyze_replication_v09.py
python3 scripts/verify_replication_v09.py results/v09 --replay --output results/v09_integrity_audit.json
python3 scripts/build_replication_report_v09.py
python3 scripts/run_equilibrium_v10.py --output results/v10_reproduction --workers 4
python3 scripts/analyze_equilibrium_v10.py
python3 scripts/verify_equilibrium_v10.py results/v10 --replay --output results/v10_integrity_audit.json
python3 scripts/build_equilibrium_report_v10.py
```

`demo` 输出完整对局的公开发言和票型；其中验人声明不代表裁判认证。最外层结果包含赛后评价标签。`suite` 会完整重算实验并覆盖指定输出目录中的同名结果；使用新目录保留不同版本。

精确复现已冻结v02时，先 `cd results/v02/source`，再运行 `python3 -m mafia_lab suite --config configs/experiment_v02.json --output ../reproduction`。v03脚本重跑会覆盖其输出路径中的同名结果；当时源码、脚本和配置已单独保存在 `results/v03_source/`。v04拒绝覆盖已完成的结果目录，精确复现命令见最新报告；其 `source/` 保留完整源码、入口脚本和规范化配置。

可选安装 `analysis` 依赖用于 SciPy/HiGHS 独立交叉验证；没有 SciPy 时仅跳过这一项，仍执行有理数证书和跨裁判逐项核对。

## 当前范围

| 层次 | 实现 | 证据含义 |
| --- | --- | --- |
| 1警1匪2民 | 全部机会分支、18×8策略池、有理数矩阵解 | 明确受限模型的精确结果，非全动作GTO |
| 2警1匪3民、2警2匪4民 | 完整到终局的模拟与合法性测试 | 死警遗言、自刀机制的过渡模型 |
| 4警4匪8民首日 | 同一首夜状态配对改变遗言 | 固定后续策略下的条件胜率差 |
| 16人反制 | 7×7策略池，训练选回应、独立种子评估；另测追刀提名者 | 候选池内找到的利用和反利用 |
| 16人掩护与票型 | 11×6策略池，局部角色条件随机化、公开历史推理、匪方同步反制 | 独立留出验证，115项预声明配对比较，非均衡混合频率 |
| 16人策略拆分与顺序反制 | 11×7策略池，警/民票型拆分、验人单独开关、发起者识别、匪方散票 | 139项预声明比较、首夜条件分支、训练矩阵受限混合解 |
| 16人局部混合与信息时点 | 9×7候选池、独立本地抽样、双发起确认、有限3+1散票、固定首夜配对干预 | 新种子留出与增量扩池；非完整CFR/GTO |
| 16人公开票差与自适应表 | 公开顺序票、票差安全装饰、五种平民首发、训练生成条件表 | 独立留出拦截过拟合；规则变体策略评估，非完整GTO |
| 16人交叉拟合与覆盖收益 | 公共确定性匪目标、坐标独立拟合/验证、平民多窗口公开首发 | 完全未读留出；候选池纯策略评估，非受限混合或完整GTO |
| 16人多区块复验与自然开局 | 四组外层复验、公开重复提名追踪/诱饵、同窗口目标覆盖控制 | 三折选择和自然开局留出；机制拆分与候选池反制，非完整GTO |
| 16人公共协调与受限混合 | 好人公共协议、三类匪方专门回应、7×13经验矩阵精确解 | 冻结混合独立留出；有限候选受限均衡，非完整GTO |
| 16人位置验刀与死警内推 | 4×4位置矩阵、6×4条件内推矩阵、警察/金水摘出及匪方位置回应 | 新seed修复混杂并独立留出；条件受限均衡，非完整GTO |
| 16人安全位置刀 | 首位非匪约束下的前段、中段、末段、包夹、均衡与混合刀法 | 4×7根节点矩阵和冻结留出；位置机制修复，非完整GTO |
| 机制比较 | PK、3/4遗言、方向、近远验人、位置刀、自刀 | 固定策略下的开局胜率比较 |

用户确认：匪胜条件为警察全灭；好人胜以匪全灭建模；夜晚共同验一人；不翻身份；允许自刀和假跳警。首夜被刀警察得到当夜验人。遗言包含夜死和白天放逐、前三次死亡可说；四次作为对照。发言从最近死者旁开始；左右固定方向均支持。基线同时投票、唯一最高票出局；PK变体对平票者再发言和复投，仍平则无人出局。

## 文档与结果

- [v10最新实验报告](docs/equilibrium_results_v10.md)：公共协调、三类专门反制与扩展矩阵受限均衡。
- [v10冻结协议](docs/equilibrium_protocol_v10.md)、[配置](configs/equilibrium_v10.json)、[结果清单](results/v10/manifest.json)、[独立核验](results/v10_integrity_audit.json)：91个训练单元、91个留出单元、3条回应选择、2个精确矩阵证书和182局归档重放通过。
- [v09最新实验报告](docs/replication_results_v09.md)：多区块复验、自然开局探测与公开反制。
- [v09冻结协议](docs/replication_protocol_v09.md)、[配置](configs/replication_v09.json)、[结果清单](results/v09/manifest.json)、[独立核验](results/v09_integrity_audit.json)：128个复验单元、105个选择/验证单元、30个留出单元、9个种子区块和263局归档重放通过。
- [v08最新实验报告](docs/crossfit_results_v08.md)：公共匪目标、坐标交叉拟合与平民首发覆盖收益。
- [v08冻结协议](docs/crossfit_protocol_v08.md)、[配置](configs/crossfit_v08.json)、[结果清单](results/v08/manifest.json)、[独立核验](results/v08_integrity_audit.json)：476个训练单元、24个矩阵单元、21个首发单元、7,168个开局和81局归档重放通过。
- [v07最新实验报告](docs/adaptive_results_v07.md)：实时票差装饰、公开平民首发与训练生成条件表。
- [v07冻结协议](docs/adaptive_protocol_v07.md)、[配置](configs/adaptive_v07.json)、[结果清单](results/v07/manifest.json)、[独立核验](results/v07_integrity_audit.json)：360个训练候选单元、24个留出单元、21个首发单元、4,096个开局和63局归档重放通过。
- [v06最新实验报告](docs/local_pool_results_v06.md)：局部混合、反诱饵、有限散票、查杀释放时点与增量反制池。
- [v06冻结协议](docs/local_pool_protocol_v06.md)、[配置](configs/local_pool_v06.json)、[结果清单](results/v06/manifest.json)、[独立核验](results/v06_integrity_audit.json)：126个矩阵单元、21个时点单元、2,304个固定首夜状态与147局归档重放通过。
- [v12首夜死亡声明与自刀可信度报告](docs/declaration_results_v12.md)、[冻结协议](docs/declaration_protocol_v12.md)、[配置](configs/declaration_v12.json)、[审计](results/v12_integrity_audit.json)：死警遗言配对干预、4×5自刀可信度训练／留出矩阵及冻结混合评价；不是完整游戏GTO。
- [v13位置与内推完整报告](docs/position_nomination_results_v13.md)、[位置冻结协议](docs/position_nomination_protocol_v13.md)、[内推修复协议](docs/nomination_followup_protocol_v13b.md)、[v13审计](results/v13_integrity_audit.json)、[v13b审计](results/v13b_integrity_audit.json)：位置化验刀、死警内推、确定性警察诱饵泄漏及独立seed修复验证。
- [v14安全位置刀完整报告](docs/position_repair_results_v14.md)、[冻结协议](docs/position_repair_protocol_v14.md)、[配置](configs/position_repair_v14.json)、[审计](results/v14_integrity_audit.json)：修复匪首发暴露，比较前中后段控制与随机刀，并报告冻结混合的独立留出上下界。
- [v05最新实验报告](docs/refinement_results_v05.md)：反制循环、角色拆分、首夜条件分支、全16人规则敏感性与受限矩阵混合解。
- [v05冻结协议](docs/refinement_protocol_v05.md)、[配置](configs/refinement_v05.json)、[结果清单](results/v05/manifest.json)、[独立核验](results/v05_integrity_audit.json)：170个实验单元、680个条件摘要、142项配对统计及340局归档重放通过。
- [v04最新实验报告](docs/large_game_results_v04.md)：完整矩阵、反制链、掩护/混合/票型效果、保留决策与规则敏感性。
- [v04实验协议](docs/large_game_protocol_v04.md)、[配置](configs/large_game_v04.json)、[结果清单](results/v04/manifest.json)、[独立核验](results/v04_integrity_audit.json)：148个实验单元、118项配对统计和296条归档重放通过。
- [首轮实验报告](docs/experiment_report_v02.md)：实测结果、样本数、误差与下一步。
- [框架与策略目录](docs/framework_v01.md)：模块边界、完整回合、策略的具体决策规则。
- [规则合同](docs/rules_and_first_experiments_20261010.md)：用户确认、实验假设及未实现变体。
- [精确小模型](docs/tiny_model.md)：限制条件、18×8矩阵及证书解释。
- [方法审计](docs/methodology_audit_20261010.md)：独立验证与结论边界。
- [原始研究设计](docs/mafia_research_design_20261010.md)：长期路线与教学目标。
- [实验配置](configs/experiment_v02.json) 与 [结果清单](results/v02/manifest.json)：固定预算、随机种子、源码及结果哈希。
- [提名信号反制](results/signal_counter_v03.json)：后续公开行动也会泄露信息的针对性测试。
- [最终产物核验](results/final_integrity_audit.json)：哈希、原始样本分母和报告统计复算。

v01的弱策略基线及补充实验保留；v02修正了警察误信队外验人的问题；v03展示提名信号可被追刀利用；v04加入掩护、局部混合和票型；v05拆分角色动作并加入发言顺序与散票反制；v06加入可执行本地混合、反诱饵确认、受控时点干预与增量扩池；v07加入公开顺序票、实时票差门控、公开平民规则和训练生成条件表；v08统一匪方主目标，并以不复用坐标子批次和未读留出选择条件表与覆盖型首发；v09用多区块复验和自然开局揭示公开探测的协调机制；v10加入好人公共协议、三类专门反制和扩展经验矩阵受限混合。各代冻结来源与结果分别保留。现有报告共记录1,341,696次终局执行；不同格子的共享种子不构成额外独立开局。

沿用 AIP 与 Poker Analysis 的 `GameSpec → AlgorithmSpec → SolverArtifact → IndependentEvaluationReport → PromotionDecision` 思路。当前模块不直接导入其他项目代码。解析概率、固定策略胜率、受限均衡和完整声明游戏均衡分别标注；未经认证的模拟结果不自动成为教学标准答案。
