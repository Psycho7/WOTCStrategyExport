# WOTCStrategyExport

XCOM 2: War of the Chosen 的只读 mod，把战略层信息写进 `Launch.log`。
只在本地使用，不上传创意工坊。

## 编译（命令行，不需要 ModBuddy）

```
build.cmd            （默认配置）
build.cmd debug
```

- 使用 X2ModBuildCommon（`.scripts\X2ModBuildCommon`，上游 commit 14e97e1）。
- 把输出重定向到 `build_last.log` 时，编译日志会写在那里。
- 编译成功后，mod 自动复制到
  `D:\SteamLibrary\steamapps\common\XCOM 2\XCom2-WarOfTheChosen\XComGame\Mods\WOTCStrategyExport`。
- `build.cmd` 会清空 `PSModulePath`。否则从 PowerShell 7 启动 Windows PowerShell 5.1 时会找不到 `Get-FileHash`。

## 触发

| 触发方式 | `trigger=` 的值 |
|---|---|
| 复仇者号主界面（UIFacilityGrid）打开或重新获得焦点 | `avenger_open` / `avenger_focus` |
| 地球仪（UIStrategyMap） | `geoscape_open` / `geoscape_focus` |
| 任意任务界面（UIMission 及其子类） | `mission_screen_open` / `..._focus` |
| 编队界面（UISquadSelect） | `squad_select_open` / `..._focus` |
| 控制台命令 `XSEExport`（需要 `-allowconsole`） | `console` |

自动导出会等 0.75 秒并做防抖。如果游戏状态的 history 序号和上一次自动导出时相同，就跳过。控制台命令总是导出。

没有导出时输出一行 `SKIP`。它不在 `BEGIN` / `END` 块里，有两种：

- `SKIP|trigger=<t>|reason=unchanged|history=<h>`：自动导出时 history 序号和上一次自动导出相同。
- `SKIP|trigger=<t>|reason=not_in_strategy`：导出时不在战略层（取不到 `HQPRES` 或 XCOM 总部）。自动导出和控制台导出都可能输出这一种。

## 输出格式

Launch.log 中每行形如 `[时间] XSE: XSE|<记录类型>|key=value|key=value...`。

显示名的转义规则：非 ASCII 字符转成 `\uXXXX`，`\` 转成 `\\`，`|` 转成 `\u007C`，`=` 转成 `\u003D`，换行转成 `\n`，其他控制字符（码位小于 32）和 DEL（127）也转成 `\uXXXX`，CR 直接丢掉。HTML 和颜色标签会被去掉。模板名（`*_t=`）从不转义。显示名都按这个规则转义，只有 `ENCTEST` 的 `raw` 例外。

标"界面不显示"的字段是游戏界面上看不到、或者可能比界面多的信息，旁边写了和界面的差别。要不要用、怎样避免剧透，由读取导出的一方决定。

| 记录 | 含义 |
|---|---|
| `BEGIN` | `v` 格式版本，`export` 随机编号，`trigger`，`date` 游戏内日期时间（`YYYY-MM-DDTHH:MM`，取不到时为 `unknown`），`history` history 序号，`realtime` 真实时间秒数（`WorldInfo.RealTimeSeconds` 取整，游戏暂停时也在走） |
| `ENCTEST` | 编码自检：`raw` 是原文，故意不转义，用来检查 Launch.log 的编码，读取方看到乱码是正常的；`esc` 是同一个字符串转义后的结果。字符串取第一个士兵的兵种名；没有士兵、或第一个士兵没有兵种时，两个都为空 |
| `SECTION` | `name`、`count`（这一段实际输出的计入行数，见下文"段和计数"）。试验场没建、或取不到外星总部时另有 `status`，`count=0`；其他段没有内容时只有 `count=0` |
| `RESOURCES` | supplies、monthly_supplies（顶部栏显示的月收入）、intel、alloys、elerium、elerium_cores、ability_points、scientists、engineers、contacts 当前/上限（研究抵抗通讯后才有）、power 已用/产出、power_state |
| `INV` | 仓库物品：item、item_t、qty（未改装的无限物品为 `inf`）、cat（ItemCat）、weapon_cat（武器才有）、tier、`infinite=1`、`modified=1`，改装过并装了配件的另有 upgrades、upgrades_t。筛选规则和仓库界面一样（HideInInventory、HideIfResearched、HideIfPurchased）；无限物品仓库界面不显示，但这里会导出 |
| `SOLDIER` | id、name、nick、rank/rank_n、class/class_t、char_t、status/status_n/status_unit（界面上显示的状态）、hq_status、mental/mental_t、will 当前/上限、hp 当前/上限、aim、mob、def、dodge、hack、psi、in_squad |
| `S_BOND` | 当前羁绊：id（士兵）、mate、mate_id、level |
| `S_BOND_AVAIL` | 可以建立的羁绊：id（士兵）、mate、mate_id、next_level |
| `S_ABIL` | 已获得的技能：id（士兵）、abil、abil_t |
| `S_ITEM` | 已装备物品：id（士兵）、slot、item、item_t（外观用的副手物品 `item` 为空）；装了配件的另有 upgrades、upgrades_t |
| `STAFF` | 工程师或科学家：id、name、type、char_t、skill、status（`available` / `busy`，和员工槽下拉列表的判断相同）+ status_text（界面上的文字）、location 和 slot_t（分配了员工槽时才有）、room_id（对应 `ROOM`，能找到房间时才有），沈和泰根标 `head=1`（他们不在人员列表里，也不能指派，忽略其 status），`injured=1` |
| `MISSION` | 只导出地球仪上可见的任务（`Available`）：id、source、source_t、mission、mission_t、op、region、region_t、difficulty（文字）、reward、can_launch（任务界面上能点"执行任务"：没有被锁定，也满足任务来源和情境的出击条件）；任务界面显示"任务已锁定"时另有 `locked=1`；会过期的另有 expires_h，有不能出击的原因时另有 launch_block，有军衔限制时另有 rank_limit，限定人数时另有 max_soldiers |
| `M_REWARD` | id（任务）、reward、reward_t |
| `M_SITREP` | id（任务）、sitrep、sitrep_t、negative、desc。任务来源隐藏情境时，任务有情境就只输出一行 id + `hidden=1` |
| `M_DARKEVENT` | 可反制的黑暗事件：id（任务）、hidden（0/1）、de、de_t、pre（游击任务界面上的黑暗事件文字）；不隐藏的另有 summary。隐藏的：`hidden=1`、`de_t=HIDDEN`，de 为界面上的秘密标题 |
| `M_CHOSEN` | 控制该地区的天选者：id、chosen（名字）、class（兵种称号）、chosen_t。只在天选者已处于活动状态、遇到过 XCOM 且未被击败时输出（和任务界面规则相同） |
| `M_ENEMIES` | 影子室信息：id、status（`no_shadow_chamber` / `not_cached` = 游戏还没生成这个任务的影子室数据，先打开那个任务的界面 / `ok`）。`ok` 时另有：shadow_count、shadow_crew（影子室面板上显示的两段文字：敌人数量、敌人类型列表，没见过的类型显示为"未知"）、count（敌人数量，通常和 shadow_count 相同，可能和面板不同）、types / types_t（导出时 XCOM 已见过的类型，界面不显示：可能比面板上显示了名字的多）、unknown_types（导出时还没见过的类型数）、cached_fl（界面不显示：写缓存时的原力等级，即外星人的整体强度）、cached_al（界面不显示：生成敌人阵容用的内部难度。它不等于 `MISSION` 的 `difficulty`：多了战役难度修正，有上限，"武力展示"生效时再加 1）。cached_fl、cached_al 都是写缓存那一刻的值，和同一行的类型、数量出自同一份缓存。见下文"影子室数据" |
| `RESEARCH` | science（含实验室加成的科研值）、shadow_chamber 0/1；如果下次打开研究列表时游戏会随机抽突破科研，标 `tree_exhausted=1`（界面不显示，是导出器按游戏的筛选逻辑推算的） |
| `R_PROJECT` | 进行中或暂停的研究：list（`labs`/`shadow`）、tech、tech_t、paused、hours/days/time、pct、flags |
| `R_AVAIL` | 研究列表中的一项（UIChooseResearch）：list（`labs` / `shadow`）、tech、tech_t、时间字段、费用字段、can_start、meets_req、req、paused、priority、tier、flags、summary。暂停的项目和已完成的非重复科研没有 meets_req 和 req，费用为空，`can_start=1` |
| `R_DONE` | 已完成的研究（研究档案）：tech、tech_t、times（可重复研究的次数，大于 1 时才有） |
| `PG` | 试验场：rate、discount_pct |
| `PG_QUEUE` | 试验场队列，按顺序：pos、tech、tech_t、时间字段（累计时间，和界面一致）、pct（只有第一项） |
| `PG_AVAIL` | 试验场项目列表中的一项（UIChooseProject），字段同 `R_AVAIL`，`list=proving_ground` |
| `ENGINEERING` | engineering（工程值）；"欢迎来到工程部"目标未完成时 `tutorial_lock=1` |
| `BUILD_QUEUE` | 进行中的物品制造项目（WOTC 里很少见）：item、item_t、时间字段 |
| `BUILD` | 工程部制造物品界面中的一项：tab（weapon/armor/misc）、item、item_t、cat、tier、owned（仓库 + 已装备）、时间字段、费用字段、eng_discount_pct（有工程折扣时才有）、can_build、req、`priority=1`、`one_time=1` |
| `AVENGER` | construction_rate、power 已用/产出；下一次挖掘是瞬间完成时 `instant_excavation=1` |
| `ROOM` | 复仇者号每个房间一行，按 `map`（MapIndex）排序：room_id、map、row（格子行，0 = 最上面）、state（`core` / `facility` / `under_construction` / `clearing` / `locked` / `feature` / `empty` / `tutorial_locked`，和设施格一致）、facility、facility_t、power（设施产出，负数 = 消耗）、upkeep、queue（设施格上的状态文字）、`power_coil=1`、feature/feature_t（外星残骸等）、建造或挖掘的时间字段（没有进度时 `paused=1`）；`feature` 房间另有：clear（按钮文字）、费用字段、meets_req、req、loot/loot_t（和设施格一样，只在满足条件时显示）、build_slots、clear_hours/clear_days（按当前已分配的建造槽人数估算，至少 1 人） |
| `R_STAFF` | 员工槽：room_id、kind（`facility` / `build` = 挖掘或建造槽）、slot、type（engineer/scientist/soldier/other）、slot_t、`locked=1` / `empty=1` / unit、unit_id、`ghost=1`、skill（非士兵）、bonus（界面文字）。设施隐藏员工槽时 `ui_hidden=1`（界面不显示这些槽，这里照样导出） |
| `R_UPGRADE` | 设施升级：room_id、status（`installed` / `building` / `available`）、upgrade、upgrade_t；建造中的另有时间字段（没有进度时 `paused=1`）；可建的另有费用字段、power、has_power、upkeep、already_installed、can_build、req、时间字段、summary |
| `FAC_BUILD` | 建造设施列表中的一项：facility、facility_t、费用字段、power、has_power、upkeep、staff_req + has_staffing、can_build、req、时间字段（按未分配建造人员估算）、priority、unique、summary。电力检查按普通房间算：建在电力线圈房间里的设施不耗电 |
| `RES_NETWORK` | contacts（已用/上限，和联系容量检查的算法相同：正在联系的地区算已用）、contact_researched、outpost_researched、`instant_contacts=1`、`free_contact=1` |
| `CONTINENT` | continent_id、continent、continent_t；地图显示大陆信息后（研究了无线电中继且有一个地区已解锁）另有：res_level（x/上限）、relays（x/上限）、bonus / bonus_t / bonus_summary（大陆加成卡，有卡时才有）、bonus_active。否则 `hidden=1` |
| `REGION` | region_id、region、region_t、continent_id、level（`locked` / `unlocked` / `contact` / `outpost`）、`res_hq=1`、linked（相邻地区的 region_id）。`unlocked` 及以上另有：supply（地图上显示的月收入）、chosen / chosen_t（控制该地区的天选者，只在地图显示时输出）、scan（正在进行的 `contact` / `outpost`）+ scan_hours / scan_days，以及地图上提供的下一步：`next=contact` 或 `next=outpost`，带费用字段、next_days（`最少-最多`，0 = 瞬间）、supply_after；联系另有 has_capacity（抵抗通讯容量是否足够） |
| `FACTION` | faction_id；玩家还没揭示的势力只输出 `known=0`。已知的：`known=1`、faction、faction_t、faction_name、influence（文字）、influence_level（0-2）、order_slots；再提升影响力能解锁新槽位时 `next_slot_locked=1` |
| `R_ORDER` | 抵抗命令槽：column（`wild` 或 faction_t）、slot，然后是 card、card_t、card_faction_t、summary，或 `empty=1` |
| `R_HAND` | 手牌中的抵抗命令（未放入槽位）：card、card_t、card_faction_t、summary；取不到卡时 `empty=1` |
| `COVERT` | 隐秘行动界面列出的行动：action_id、status（`in_progress` / `available` / `blocked` = 另一个行动正在进行 / `influence_required` + req_influence）、faction、faction_t、objective（列表文字）、action、action_t、`new=1`、hours / days（进行中为剩余时间，否则为总时长）、`bond_bonus=1`、location、reward、reward_details（有奖励时才有）、费用字段（基础费用，通常为空）、can_begin（未开始的才有）、risks（`名称: 等级`，和界面一致，隐秘行动教程之后才有）+ risks_t（`Template:level`）、`ambush=1`。跳过了 mod 添加的奖励检查时 `availability_unchecked=1`（见下文） |
| `CA_STAFF` | 隐秘行动的人员槽：action_id、slot、required / optional、famous、type、slot_t、unit + unit_id，或 `empty=1` + label（界面文字，含兵种和军衔要求）+ min_rank + req_class_t，reward / reward_t（该槽位自己的奖励） |
| `CA_COST` | 可选费用槽：action_id、slot、费用字段、`purchased=1`、reward / reward_t |
| `AVATAR` | doom（当前/上限，和进度条一致）、进度条出现之前 `meter_hidden=1`、lose_timer（`NdNhNm`，化身计划完成后才有）、new_facility_weeks 和 retaliation_weeks（黑暗事件界面标题栏的倒计时；0 = "即将"；只在界面显示时输出） |
| `DOOM_SOURCE` | 带化身进度的可见任务图标（外星设施等）：mission_id（对应 `MISSION` 的 `id`）、source_t、region、doom |
| `DARK_EVENT` | de_id、list（`pending` = 准备中，`active` = 进行中）、de。秘密事件：`secret=1`，de 为秘密标题，另有揭示费用字段，其他一概不输出。其他事件：de_t、summary，天选者打出的标 `chosen=1` |
| `CHOSEN` | chosen_id；还没遇到的天选者只输出 `known=0`。已知的：`known=1`、chosen（名字）、nickname、class、chosen_t、`defeated=1`、knowledge_pct（情报条，含本月增长）、encounters、extracts、captured、action（本月行动，可能为空）、hunt_stage（0-2 = 敌对势力影响力，3 = 要塞已可进攻）、rival_faction、rival_faction_t |
| `CHOSEN_TRAIT` | chosen_id、kind（`strength` / `weakness`）、slot，然后是 trait、trait_t、desc，未揭示的为 `hidden=1` |
| `END` | `export`（和本块 `BEGIN` 相同）、`lines` = 本次导出的行数（含 `BEGIN` 和 `END` 本身） |
| `SKIP` | 块外，见上文"触发" |

## 段和计数

每段先输出一行 `SECTION`，再输出这一段的记录。段的顺序固定，如下表。`count` 只数"计入"一列的记录，按实际输出的行数算：取不到游戏状态或模板而跳过的条目不计入。

| 段 | 计入 count | 不计入 | `status` |
|---|---|---|---|
| resources | `RESOURCES`（总是 1） | | |
| inventory | `INV` | | |
| soldiers | `SOLDIER` | `S_BOND`、`S_BOND_AVAIL`、`S_ABIL`、`S_ITEM` | |
| staff | `STAFF` | | |
| missions | `MISSION` | `M_REWARD`、`M_SITREP`、`M_DARKEVENT`、`M_CHOSEN`、`M_ENEMIES` | |
| research | `R_AVAIL` + `R_DONE` | `RESEARCH`、`R_PROJECT` | |
| proving_ground | `PG_QUEUE` + `PG_AVAIL` | `PG` | 试验场没建：`no_facility` |
| build_items | `BUILD` | `ENGINEERING`、`BUILD_QUEUE` | |
| facilities | `ROOM` | `AVENGER`、`R_STAFF`、`R_UPGRADE`、`FAC_BUILD` | |
| resistance | `CONTINENT` + `REGION` + `FACTION` | `RES_NETWORK`、`R_ORDER`、`R_HAND` | |
| covert_actions | `COVERT` | `CA_STAFF`、`CA_COST` | |
| threats | `DARK_EVENT` + `CHOSEN` | `AVATAR`、`DOOM_SOURCE`、`CHOSEN_TRAIT` | 取不到外星总部：`no_alien_hq` |

## 共用字段

科研、试验场、制造、设施等记录共用的字段：
- 时间：`hours`（0 = 瞬间完成，并标 `instant=1`；-1 = 无法推进；-2 = 未知），`days`（向上取整，和界面一致），`time`（界面上的文字）。
- 费用：`cost`（界面上的文字），`cost_t`（`Template:qty,...`，已计入倍率和折扣），`afford` 0/1。暂停的项目和已完成的非重复科研费用为空，和界面一致。
- 科研标记：`instant`、`breakthrough`、`inspired`、`repeatable`、`autopsy`（只在为 1 时出现）。
- 表里写成 `x=1` 的标记都只在为 1 时出现；`upkeep`（ROOM、R_UPGRADE、FAC_BUILD）只在大于 0 时出现。
- 研究和制造时间按原版公式只读计算。游戏自带的 `GetResearchHours` / `GetItemBuildTime` 会建临时游戏状态，所以不调用。请用 `time` 和界面对照。

## 影子室数据

`M_ENEMIES` 只读游戏已经写好的影子室缓存，自己从不生成。

- `shadow_count`、`shadow_crew` 是面板上显示的原文，由游戏在写缓存时生成。打开任务界面时，只有原力等级或任务难度变了（或者缓存被清空）游戏才重新生成，否则沿用旧的文字。
- `types`、`types_t`、`unknown_types` 按导出时 XCOM 已经见过哪些敌人来判断（界面不显示）。写缓存之后才见过的类型，面板上还是"未知"，这里却会给出名字。要知道面板上显示的是什么，看 `shadow_crew`。
- `count` 在导出时按缓存里的遭遇数据现算，通常和 `shadow_count` 相同（可能和面板不同）。游戏改了遭遇数据、却没有重新生成那两段文字时，两者会不一样。例如出击时任务还没有缓存，游戏进入战术层时直接写缓存（`XComTacticalMissionManager.InitMission`），不生成文字；这样的任务回到战略层后如果仍在地图上，`shadow_count` 为空，`count` 却有数字。
- 类型列表（`types` 和 `shadow_crew`）不含平民和不在影子室显示的单位（如外星统治者）。`count` 不含平民，但含后者。
- 装了 DLC_2 或某些 mod 时，影子室建成之前打开外星设施的任务界面，游戏也会写缓存，只是面板隐藏。影子室建成后，这些任务导出的是那次缓存的内容，可能早于影子室建成。

## 读取导出

```
pwsh -File tools\Read-XseExport.ps1          # 最新一次导出，已解码
pwsh -File tools\Read-XseExport.ps1 -All
```

## 只读保证

- 不覆盖原版类，不用会改状态的事件监听。不创建、不提交 `XComGameState`。
- 不调用会掷随机数或写缓存的函数。例如影子室数据只在游戏自己缓存过之后才读取。
- 威胁：从不导出秘密黑暗事件背后的模板、未揭示的天选者优缺点、天选者等级、外星设施和要塞的化身进度计时器。倒计时周数和黑暗事件界面用同一个公式。
- 隐秘行动和抵抗命令：不调用 `XComGameState_CovertAction.CanActionBeDisplayed()`，因为它可能调用的工程师、科学家奖励检查会掷随机数。导出器自己重写了这个判断，只调用 7 个已确认只读的原版奖励检查（势力影响力、揭示 / 解锁要塞、取消天选者行动、减少化身进度、寻找势力 ×2）。也不调用 `StrategyCard.CanBeRemoved()`（会建临时游戏状态）。隐秘行动风险只导出界面上显示的等级文字，从不导出预先掷好的结果或具体概率。
- 设施：不调用 `Room.GetLootString`、`Room.GetEstimatedClearHours` 和 `XComHQ.GetFacilityBuildEstimateString`（都会建临时游戏状态）；战利品和时间根据房间里存的数值重新计算。
- 从不调用 `XComHQ.GetAvailableTechsForResearch()`：科研树耗尽时它会随机抽一个突破科研并提交游戏状态。导出器复刻了它的筛选逻辑，但去掉了这个分支。

## v6 → v7 变更

v7 的改动按主题分小节。

### 导出器修正

- `BEGIN`：`v=7`。
- `M_ENEMIES`（`status=ok`）：新增 `shadow_count`、`shadow_crew`（面板原文）。其他字段不变；`types`、`types_t`、`unknown_types` 仍按导出时是否见过来判断，可能比面板多（见"影子室数据"）。
- `M_CHOSEN`：`chosen_class` 改名为 `class`，和 `CHOSEN`、`SOLDIER` 一致。
- `SECTION` 的 `count`：research、proving_ground、threats 改为按实际输出的行数算。v6 按引用个数算，个别条目取不到游戏状态或模板而没有输出时，count 会偏大。
- `MISSION`：`can_launch` 改为和任务界面一致。v6 只看 `CanLaunchMission`（任务来源和情境的条件），界面上"任务已锁定"的任务也是 1：外星设施所在地区还没联系、主线任务和天选者要塞还没满足条件（`bNotAtThreshold`）。锁定时新增 `locked=1`。
- 文档补全：v6 已经输出、但这里之前没写的字段和规则（`BEGIN` 的 `realtime`、`END` 的 `export`、两种 `SKIP`、各条子记录的 `id`、`ENCTEST` 的 `raw` 不转义等）。这些不是格式变化。
