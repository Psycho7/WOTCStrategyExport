# WOTCStrategyExport

这是 XCOM 2: War of the Chosen 的只读 mod，把战略层信息写进 `Launch.log`。
只在本地使用，不上传创意工坊。

## 编译（命令行，不需要 ModBuddy）

```
build.cmd            （默认配置）
build.cmd debug
```

- 构建工具使用 X2ModBuildCommon，位于 `.scripts\X2ModBuildCommon`，对应上游 commit 14e97e1。
- 把输出重定向到 `build_last.log` 时，编译日志会写到这个文件里。
- 编译成功后，mod 自动复制到游戏的 `XComGame\Mods\WOTCStrategyExport` 目录。游戏路径在 `build.cmd` 里配置。
- `build.cmd` 会清空 `PSModulePath`。如果不清空，从 PowerShell 7 启动 Windows PowerShell 5.1 时会找不到 `Get-FileHash`。

## 触发

进入下表中的界面会自动导出。界面打开（`open`）或重新获得焦点（`focus`）时，mod 会启动 0.75 秒计时器。计时期间再次触发就重新计时，到点后导出一次。匹配按表内顺序进行：子类按父类算，表里单独列出的子类优先匹配。

| 界面 | 短名 | 触发的事件 |
|---|---|---|
| 复仇者号主界面（`UIFacilityGrid`） | `avenger` | open、focus |
| 地球仪（`UIStrategyMap`） | `geoscape` | open、focus |
| 任务界面（`UIMission` 及其子类） | `mission_screen` | open、focus |
| 编队界面（`UISquadSelect`） | `squad_select` | open、focus |
| 选择研究（`UIChooseResearch`），不含研究档案、影子室档案、图纸档案这三个子类 | `choose_research` | open，focus 见下文 |
| 选择试验场项目（`UIChooseProject`） | `choose_project` | 同上 |
| 抵抗报告（`UIResistanceReport`） | `resistance_report` | 同上 |
| 抵抗命令（`UIStrategyPolicy`） | `resistance_orders` | 同上 |
| 隐秘行动（`UICovertActions`） | `covert_actions` | 同上 |
| 英雄晋升（`UIArmory_PromotionHero`），含派系英雄和训练中心打开的晋升界面 | `promotion_hero` | 同上 |
| 灵能兵晋升（`UIArmory_PromotionPsiOp`） | `promotion_psi` | 同上 |
| 晋升（`UIArmory_Promotion`），不含上面两种 | `promotion` | 同上 |
| 黑市购买（`UIBlackMarket_Buy`） | `black_market_buy` | 同上 |
| 黑市出售（`UIBlackMarket_Sell`） | `black_market_sell` | 同上 |
| 游击战术学院（`UIOfficerTrainingSchool`） | `gts` | 同上 |

在控制台输入 `XSEExport` 总是立即导出，此时 `trigger=console`。该命令需要启动参数 `-allowconsole`。

### 计时器到点时

1. 读取此时最上层的界面，即游戏界面栈的栈顶。
2. 如果最上层界面不在表里，就不导出。例如弹窗 `UIAlert`、研究报告 `UIResearchReport` 或对话框。这时输出 `SKIP|trigger=<t>|reason=not_on_trigger_screen|screen=<类名>`。这里的 `trigger` 是最后一次启动计时器的事件，格式为发出事件的界面短名加 `_open` 或 `_focus`。弹窗关掉后，如果下面是表里的界面，它重新获得焦点时会再触发一次。如果下面不是表里的界面，就不会再触发。例如研究完成时没有可选研究，研究所不会打开选择研究界面。这时关掉研究报告后停在研究所主界面，离开研究所前不会再导出。
3. 如果最上层界面在表里，`trigger` 取它的短名，拼上最后一次启动计时器的事件类型 `_open` 或 `_focus`。接着按下面的规则去重；不跳过就导出，`BEGIN` 会带上 `screen`。

因此，`trigger` 说明导出时玩家停在哪个界面，不一定是发出事件的界面。例如月初报告会一页接一页弹出：每关掉一页，地球仪重新获得焦点，游戏随即打开下一页。天选者活动和黑暗事件两页不在表里，到点时输出 `SKIP|trigger=geoscape_focus|reason=not_on_trigger_screen`。到了抵抗命令这一页，它的 open 事件晚于地球仪重获焦点，记为 `resistance_orders_open`。如果新命令卡弹窗盖在上面，会先 SKIP，关掉弹窗后再记为 `resistance_orders_focus`。

`trigger` 的取值：`console`，或上表短名加 `_open` / `_focus`。

### 决策界面的 focus

上表从选择研究开始的 11 个界面只在打开时触发，重新获得焦点时通常不触发。只有一个例外：如果上一次计时器到点的结果是 `not_on_trigger_screen`，它们的 focus 也会启动计时器，这时 `trigger` 为 `<短名>_focus`。

原因是这些界面打开时常被游戏自己的界面盖住。例如研究完成后进研究所，选择研究上面压着研究报告和解锁弹窗；晋升、抵抗命令、隐秘行动打开时也可能弹出新兵种、新命令卡或教程弹窗。打开时计时器到点，最上层是弹窗，只能跳过。关掉弹窗后，下面的界面只收到 focus。如果这个 focus 不触发，玩家停在这些界面上时就一直不会导出。

### 去重

如果 `load` 和游戏状态的 history 序号都与上一次自动导出相同，就跳过。控制台命令总是导出，且不影响这个去重判断。

### SKIP

没有导出时输出一行 `SKIP`。它不在 `BEGIN` / `END` 块里，有三种：

- `SKIP|trigger=<t>|reason=not_on_trigger_screen|screen=<类名>`：计时器到点时最上层界面不在上表里，见上文。取不到 `screen` 时为空。
- `SKIP|trigger=<t>|reason=unchanged|load=<n>|history=<h>`：自动导出时，`load` 和 history 序号都与上一次自动导出相同。
- `SKIP|trigger=<t>|reason=not_in_strategy`：导出时不在战略层，即取不到 `HQPRES` 或 XCOM 总部。自动导出和控制台导出都可能输出这一种。

### 打开这些界面时游戏自己提交的游戏状态

下面这些界面打开时，游戏自己会提交游戏状态，history 序号随之增加。这不是本 mod 造成的，本 mod 也不调用这些界面上的任何函数。

| 界面 | 游戏提交了什么 |
|---|---|
| 选择研究 | 每次打开都提交 `OpenChooseResearch` 事件。没有可研究的科研、也没有存着的突破科研时，还会随机选一个突破科研并提交 |
| 黑市购买 | 每次打开都提交一次：重算加急科研的价格，并下架已经用不上的天选者情报 |
| 黑市出售 | 有物品还没定价时随机定价并提交 |
| 抵抗报告 | 化身尸检完成之前，打开时提交议会发言的事件 |
| 抵抗命令 | 打开前提交 `OnViewStrategyPolicies`；打开时每次都提交一次，记下当前的命令卡槽。有新命令卡或第一次打开时，还会弹窗并提交 |
| 隐秘行动 | 每次打开都提交一次叙事事件，其中有随机数。打开时弹了教程的，等教程关掉、界面第一次重新获得焦点时才提交 |
| 晋升（三种） | 打开前，游戏先给能晋升的士兵完成晋升并提交，包括随机分配兵种、技能等 |

一般情况下，这些提交都在 mod 收到 open 或 focus 前完成，导出又在那之后至少 0.75 秒，所以导出看到的是提交后的状态。抵抗命令和隐秘行动是例外：它们在界面自己的 OnInit 里提交，而 OnInit 要等界面加载完才发出。在月初报告这类流程里，地球仪先重新获得焦点，游戏才推入这两个界面。如果界面加载超过 0.75 秒，可能先导出一次提交前的 `_focus`，再导出一次提交后的 `_open`。因为 history 序号变了，去重不会跳过第二次导出，日志里会有两份导出，查询工具读后一份。

进入战术地图时，战术界面 `UITacticalHUD` 初始化，此时只输出一行 `PHASE`，不做完整导出，见下文"战役和时间线"。

## 输出格式

Launch.log 中每行形如 `[时间] XSE: XSE|<记录类型>|key=value|key=value...`。

显示名按以下规则转义：非 ASCII 字符转成 `\uXXXX`，`\` 转成 `\\`，`|` 转成 `\u007C`，`=` 转成 `\u003D`，换行转成 `\n`。码位小于 32 的其他控制字符和 DEL（127）也转成 `\uXXXX`，CR 直接丢掉。HTML 和颜色标签会被去掉。模板名 `*_t=` 从不转义。除 `ENCTEST` 的 `raw` 外，所有显示名都按这套规则转义。

标"界面不显示"的字段指游戏界面上看不到、或可能比界面多的信息，旁边写明了与界面的差别。其中游戏随机掷出、界面又不显示的具体值另标"剧透"，例如新兵的意志、开局掷出的大陆加成。查询工具默认不返回剧透，见"查询工具"的 visibility。按固定规则能推出来的内容不算剧透，只标"界面不显示"。例如过多久发生、满足什么条件就发生什么、计数器和配置常量，老玩家或看攻略都能知道。

| 记录 | 含义 |
|---|---|
| `BEGIN` | `v` 格式版本；`seq` 本进程内的序号；`trigger` 触发来源，见上文"触发"；`screen` 导出时最上层界面的类名，不含包名，如 `UIChooseResearch`，控制台导出也有，取不到时为空；`date` 游戏内日期时间，格式 `YYYY-MM-DDTHH:MM`，取不到时为 `unknown`，它是游戏内部 GMT 时间，与复仇者号时钟和存档名显示的当地时间差一个随位置而定的时差；`history` history 序号；`realtime` 真实时间秒数，取 `WorldInfo.RealTimeSeconds` 整数部分，暂停时也在走，每次加载地图后从 0 开始，读档和从战术层回来时都实测如此；`load`、`load_kind`、`rewind`、`campaign_changed` 见下文"战役和时间线"；导出时最上层是任务界面或编队界面时另有 `selected_mission`，见下文"战役和时间线" |
| `CAMPAIGN` | 战役的开局设置，每次导出都有，紧跟 `BEGIN`，字段见下文"战役和时间线"。取不到战役设置时，只有空的 `campaign=` 和 `status=missing` |
| `ENCTEST` | 编码自检，字符串取第一个士兵的兵种名；没有士兵或第一个士兵没有兵种时，两个字段都为空。`raw` 是原文，故意不转义，用来检查 Launch.log 编码，读取方看到乱码属正常；`esc` 是同一字符串转义后的结果 |
| `SECTION` | `name` 段名；`count` 这一段实际输出的计入行数，见下文"段和计数"。试验场没建、取不到外星总部或黑市时另有 `status`，且 `count=0`；其他段没有内容时只有 `count=0` |
| `RESOURCES` | supplies；monthly_supplies 顶部栏显示的月收入，取得到抵抗总部时才有；intel；alloys；elerium；elerium_cores；ability_points；scientists；engineers；contacts 当前/上限，研究抵抗通讯后才有；power 已用/产出；power_state。以下 4 个字段取值为 0/1：modular_weapons 表示研究了模块化武器，军械库的"武器改装"能用；reuse_upgrades 表示替换下的武器配件回仓库不再销毁，由突破科研决定，可在 `R_DONE` 看到，界面不直接显示，只在替换时不弹"会被销毁"确认框；reuse_pcs 表示拆下的芯片回仓库不再销毁，芯片槽已满也能进芯片界面替换，由突破科研决定，可在 `R_DONE` 看到，界面不直接显示，只在替换时不弹"会被销毁"确认框；can_cure_traits 表示建了高级作战中心，负面特质可靠完美任务自然痊愈，界面不直接显示 |
| `INV` | 仓库物品：item；item_t；qty 数量，未改装的无限物品为 `inf`；cat 即 ItemCat；weapon_cat 武器才有；tier；`infinite=1`；`modified=1`。改装并装了配件的武器另有 upgrades、upgrades_t。战术遗产包（TLE）的武器和护甲装不上时标 `tle_lock`，值为要求的天梯编号：武器要天梯 1 铜牌，护甲要天梯 2 铜牌，判断与装备界面的灰色提示"必须完成…解锁"相同，读的是玩家档案里的天梯最高分，不是存档；默认装在主武器槽、能装配件的武器另有 upg_slots（配件槽总数）和 upg_used（已装配件数），这两项界面不显示：仓库里的武器不能改装，这是装成主武器后改装界面显示的数；手枪、电弧剑、小精灵等副武器模板上也写了槽数，但游戏只让改装主武器，所以不输出。筛选规则与仓库界面相同，按 HideInInventory、HideIfResearched、HideIfPurchased 过滤；无限物品仓库界面不显示，但这里会导出 |
| `SOLDIER` | id、name、nick、rank/rank_n、class/class_t、char_t；status/status_n/status_unit 为界面显示的状态；hq_status；can_deploy 为 1 表示能出击，取自游戏的 `CanGoOnMission()`（默认参数），与编队界面换人列表里能不能点一致（列表列出所有士兵，不能出击的显示原因、点不了）：灵能训练中、受伤的 SPARK、强化恢复的和疲惫的都能出击，动摇的、隐秘行动中的不能；保卫复仇者号和最终任务允许伤员出击，这几种任务里所有人都能上，忽略此字段；被俘士兵没有此字段；mental/mental_t；基础属性 will（当前/上限）、hp（当前/上限）、aim、mob、def、dodge、hack、psi、armor（护甲）均不含装备和技能加成；def 界面不显示，面板上没有防御项。士兵面板显示"值 + 技能加成"再接装备加成"+N"，分别输出为 `<属性>_abil` 和 `<属性>_gear`，属性涵盖 will、aim、hp、mob、hack、armor、dodge、psi，非 0 时才有；psi 的两项仅灵能兵有，与面板一致；例如面板"生命值 11+4"对应 `hp=11/11|hp_gear=4`。in_squad 表示在 XCOM 总部的小队名单里，编队界面之外指"上一次出击的小队里还能出任务的人"，见下文"战役和时间线"；util_slots 为通用物品格数，为 0 时军械库不显示，如死神；util_used 为已占通用物品格，不算不占格物品，如骇客手环；`grenade_slot=1`、`ammo_slot=1`、`heavy_slot=1` 表示有手雷、弹药、重武器槽；pcs_slots 为"神经芯片植入"界面的芯片格数，已装芯片是 `slot=eInvSlot_CombatSim` 的 `S_ITEM`。comint / comint_t 为战斗智力，ap 为个人能力点，不用意志的单位如 SPARK 没有这三项；普通兵种在训练中心建成前 ap 换成 ap_hidden，界面不显示，兵营显示"??"；`can_rank_up=1` 表示可以升军衔，`perk_available=1` 表示本军衔还没选技能，界面不显示，界面只有一个晋升图标，两者之一为 1 时显示，perk_available 按 `S_ABIL` 判断是否已选，见 `S_PERK`。被俘士兵排在兵营士兵之后输出：`captured=1` 界面不显示，兵营不列出被俘士兵，此行属性、技能和装备停在被俘前，玩家之前见过故不算剧透，status 与 hq_status 也停在被俘前如"可供使用"，以 `captured=1` 为准；captor / captor_t 为天选者名字和模板名，被 ADVENT 俘虏时为空和 `None`；captor_id 对应 `CHOSEN` 的 chosen_id，ADVENT 俘虏没有；rescue_action_id 对应救回该士兵的 `COVERT` 隐秘行动；rescue_mission_id 对应救回该士兵的 `MISSION` 任务。被俘士兵来自各天选者俘虏名单、ADVENT 俘虏名单，以及已被游戏挪作可见任务奖励的 ADVENT 俘虏；他们不参与 `S_COHESION`，因后者只输出两人都在兵营里的对 |
| `S_BOND` | 当前羁绊：id（士兵）、mate、mate_id、level |
| `S_BOND_AVAIL` | 可以建立的羁绊：id（士兵）、mate、mate_id、next_level。游戏只在一对士兵中的一方记"可以结羁绊"，通常只有一人有此行，另一人没有反向记录；查某士兵能和谁结羁绊，要同时看 `id` 和 `mate_id`。`S_COHESION` 的 `ready=1` 也表示可结成或升级羁绊，按游戏判断函数现算，不分哪一方 |
| `S_COHESION` | 羁绊进度，每对士兵一行，挂在 id 较小的士兵下：id、mate_id 均在本次导出士兵里；mate；level 为当前羁绊等级，0 = 未结；cohesion 为凝聚力；threshold 为下一级门槛，满级时没有；compat 为契合度原始值；compat_label 为羁绊界面的契合度文字，如"高 (6.2)"；`ready=1` 表示可结成或升级羁绊，与"创造羁绊"按钮判断一致，升 2、3 级还要在训练中心训练。只输出两类对：一是已结羁绊的两人；二是两人都没羁绊，且凝聚力大于 0 或 `ready=1`。cohesion、threshold、compat 界面不显示，界面只有 cohesion / threshold 进度条和一位小数契合度；涨分规则见下文"羁绊进度" |
| `S_ABIL` | 已获得的技能：id（士兵）、abil、abil_t |
| `S_TRAIT` | 性格特质，含军械库特质列表全部条目：id（士兵）、trait、trait_t、desc；`positive=1` 为正面特质，原版不会给。新兵即 rank_n=0 时特质列表界面不显示。负面特质另有 perfect_missions，记录带着该特质经历的完美任务数，用于自然痊愈，界面不显示，完美任务结束时，游戏会给所有活着且没被俘的士兵的 perfect_missions 都加 1，不只是出击的 |
| `S_TRAIT_PENDING` | 整条是剧透：任务中满足条件、还没获得的特质，任务后获得负面特质时先从中抽。字段：id（士兵）、trait、trait_t、desc、`positive=1` |
| `S_PERK` | 晋升树里还没学的技能，只含晋升界面或训练中心看得到的格子，灵能兵不输出，见 `S_PSI_NEXT`：id（士兵）；rank_n 为这一格军衔，同 `SOLDIER` 的 rank_n，1 = 列兵；branch 为第几行，从 0 开始；abil、abil_t；ap_cost 为英雄晋升界面和训练中心的价格，界面不显示，普通兵种只在训练中心看得到价格；can_buy 表示军衔已到、个人加共享 AP 够且前置技能已学，普通兵种没建训练中心或进不了训练中心时，只有本级免费的 branch 0、1 算能选；can_buy 不管士兵是否在隐秘行动中，隐秘行动时训练中心里选不了；前置技能没学全时另有 prereq、prereq_t，为逗号分隔的缺的前置技能；随机掷出的格子另有 `rolled=1`，界面不显示，界面能看到技能但不区分是否随机，判断方法见 `S_PERK_ROLLED`。是否已学按 `S_ABIL`（已获得技能）判断；原版用 native 的 `HasSoldierAbility`，还会算上装备等给的同名技能，两者可能不同 |
| `S_PSI_TRAIN` | 灵能实验室里进行中或暂停的训练，新兵转灵能兵也算：id（士兵）；abil、abil_t，新兵转灵能兵时为空和 `None`，学哪个技能转完才定；rank_n、branch 为技能在晋升树的位置，同 `S_PERK`；时间字段，没有进度时标 `paused=1` |
| `S_PSI_NEXT` | 灵能兵下次在灵能实验室选技能时 `UIChoosePsiAbility` 界面列出的技能，最多 3 个：id（士兵）；pos 为界面从上往下的顺序；abil、abil_t、rank_n、branch；时间字段按当前灵能实验室速度算，即基础天数加每高出当前军衔一级的一段，工程师槽有人时减半，界面只显示天数不显示 hours。取法：晋升二等兵时游戏把全部灵能技能洗成固定顺序，界面按此顺序取前 3 个未学的，缺前置的换成前置技能，再照搬 `SortAbilitiesByRank` 按技能层级重排，同层顺序与界面一致。是否已学按 `S_ABIL` 判断，原版用 native 的 `HasSoldierAbility`。正在训练时，按"这次训练完成并升一级"推算下次列表并标 `after_training=1`，界面不显示，因训练期间打不开选技能界面。暂停的训练是界面唯一选项，只输出它一行并标 `resume=1`，时间为剩余时间 |
| `S_PSI_HIDDEN` | 整条是剧透：按上面固定顺序排在前 3 个之后的未学技能，按原顺序列出，不换成前置技能也不重排。字段同 `S_PSI_NEXT`，pos 接着往下数。以后每次实际列出哪 3 个，还取决于玩家之前选了什么 |
| `S_PERK_HIDDEN` | 整条界面不显示：晋升树里界面看不到、按兵种配置固定的未学技能，主要是军衔还没到的格子，界面显示"???"。兵种配置固定，查攻略能知道，不算剧透。字段同 `S_PERK` |
| `S_PERK_ROLLED` | 整条是剧透：晋升树里界面看不到、随机掷出的未学技能，字段同 `S_PERK`。包括两类：一是英雄 XCOM 技能行里军衔还没到的格子，配置为随机牌组 `RandomDeckName`；二是普通兵种的训练中心技能，即游戏在固定格后面追加的跨兵种技能，见 `RollForTrainingCenterAbilities`（branch 2 起），没训练中心或兵种进不了训练中心时全看不到，有训练中心时军衔还没到的看不到。判断方法：branch 超出兵种配置该级格子数、配置为随机牌组、或技能与配置不同，即为随机格子。已学的随机格子只在 `S_ABIL` 里；看得到的随机格子是 `S_PERK` 带 `rolled=1` |
| `S_ITEM` | 已装备物品：id（士兵）、slot、item、item_t，外观用副手物品的 `item` 为空；装在主武器槽（`slot=eInvSlot_PrimaryWeapon`）且能装配件的武器另有 upg_slots（配件槽总数）和 upg_used（已装配件数，可能大于 upg_slots，多出的在界面上锁住），改装界面只处理主武器，其他槽的武器即使模板写了槽数也不输出；装了配件的另有 upgrades、upgrades_t。界面不显示的物品也会输出，例如人人自带的骇客手环 `XPad`（在通用物品格）和外星猎人战斧附带的飞斧 `slot=eInvSlot_TertiaryWeapon`；军械库看不到它们，XPad 也不占通用物品格，不计入 util_used |
| `STAFF` | 工程师或科学家：id、name、type、char_t、skill；status 为 `available` 或 `busy`，判断与员工槽下拉列表相同，另有界面文字 status_text；分配了员工槽时才有 location 和 slot_t；能找到房间时才有 room_id，对应 `ROOM`；沈和泰根标 `head=1`，他们不在人员列表里也不能指派，忽略其 status；受伤时标 `injured=1`；assignable 为 1 表示能指派进员工槽，取自游戏的 `CanBeStaffed()`：活着、没受伤、角色模板允许指派，沈和泰根为 0；所在员工槽不让挪走时标 `movable=0`，取自 `CanStaffBeMoved()`，例如撤走后电力或联络数会不够 |
| `MISSION` | 只导出地球仪上可见的 `Available` 任务：id、source、source_t、mission、mission_t、op、region、region_t、difficulty（文字）、reward；can_launch 表示任务界面能点"执行任务"，即未锁定且满足任务来源和情境的出击条件；界面显示"任务已锁定"时另有 `locked=1`；会过期的任务另有 expires_h，属剧透，为还有几小时过期，过期时间在任务出现时随机掷出，界面只显示"即将过期"标记；地图图标显示"即将过期"时另有 `expiring=1`，即剩不到 `MissionAboutToExpireHours` 小时，原版为 24；有不能出击原因时另有 launch_block；有军衔限制时另有 rank_limit；限定人数时另有 max_soldiers；squad_max 为出击人数上限，界面不显示，进编队界面才看得到且最多画 6 个格子，任务来源隐藏情境时减员情境也会反映在 squad_max 里 |
| `M_REWARD` | id（任务）、reward、reward_t |
| `M_SITREP` | id（任务）、sitrep、sitrep_t、negative、desc。任务来源隐藏情境且任务有情境时，只输出一行 id 和 `hidden=1`，hidden 界面不显示，任务界面不显示情境也看不出有没有 |
| `M_DARKEVENT` | 可反制的黑暗事件：id（任务）、hidden（0/1）、de、de_t；pre 为游击任务界面上的黑暗事件文字；不隐藏的另有 summary；隐藏事件为 `hidden=1`、`de_t=HIDDEN`，de 为界面上的秘密标题 |
| `M_CHOSEN` | 任务相关的天选者：id、chosen（名字）、class（兵种称号）、chosen_t。普通任务是控制该地区的天选者，只在天选者已活动、遇过 XCOM 且未被击败时输出，与任务界面规则一致。天选者要塞（`source_t=MissionSource_ChosenStronghold`）没有地区，输出要塞的主人，即任务所属阵营的宿敌，与要塞任务界面相同 |
| `M_ENEMIES` | 影子室信息：id；status 取 `no_shadow_chamber`、`not_cached`（游戏还没生成影子室数据，先打开该任务界面）或 `ok`。status 为 `ok` 时另有：shadow_count 和 shadow_crew 为影子室面板显示的两段文字，分别是敌人数量和敌人类型列表，没见过的类型显示为"未知"；count 为敌人数量，通常与 shadow_count 相同，可能和面板不同；types / types_t 为导出时 XCOM 已见过的类型，界面不显示，可能比面板显示名字的多；unknown_types 为导出时还没见过的类型数；cached_fl（界面不显示：写缓存时的原力等级，即外星人整体强度）；cached_al 界面不显示，是生成敌人阵容用的内部难度，不等于 `MISSION` 的 `difficulty`，多了战役难度修正且有上限，"武力展示"生效时再加 1。cached_fl 和 cached_al 都是写缓存那一刻的值，与同行类型、数量出自同一缓存，按固定规则算出，不算剧透。剧透字段为 count、types、types_t、unknown_types，详见下文"影子室数据" |
| `RESEARCH` | science 为含实验室加成的科研值，界面不显示，界面只有据此算出的研究天数；shadow_chamber 取 0/1；如果下次打开研究列表时游戏会随机抽突破科研，标 `tree_exhausted=1`，界面不显示，由导出器按游戏筛选逻辑推算：没有可研究的科研、没有存着的突破科研，且有可抽的突破科研 |
| `R_PROJECT` | 进行中或暂停的研究：list 取 `labs`/`shadow`；tech、tech_t、paused、hours/days/time、pct、flags |
| `R_AVAIL` | UIChooseResearch 研究列表中的一项：list 取 `labs` / `shadow`；tech、tech_t、时间字段、费用字段、can_start、meets_req、req、paused、priority、tier、flags、summary。暂停的项目和已完成的非重复科研没有 meets_req 和 req，费用为空，且 `can_start=1` |
| `R_DONE` | 研究档案里已完成的研究：tech、tech_t；times 为可重复研究的次数，大于 1 时才有 |
| `PG` | 试验场：rate 界面不显示，界面只有据此算出的天数；discount_pct |
| `PG_QUEUE` | 试验场队列，按顺序：pos、tech、tech_t；时间字段为累计时间，与界面一致；pct 只有第一项有 |
| `PG_AVAIL` | UIChooseProject 试验场项目列表中的一项，字段同 `R_AVAIL`，且 `list=proving_ground` |
| `ENGINEERING` | engineering 为工程值，界面不显示；"欢迎来到工程部"目标未完成时标 `tutorial_lock=1` |
| `BUILD_QUEUE` | 进行中的物品制造项目，WOTC 里很少见：item、item_t、时间字段 |
| `BUILD` | 工程部制造物品界面中的一项：tab 取 weapon/armor/misc；item、item_t、cat、tier；owned 为仓库加已装备数量；时间字段；费用字段；eng_discount_pct 有工程折扣时才有；can_build、req、`priority=1`、`one_time=1` |
| `AVENGER` | construction_rate 界面不显示，界面只有据此算出的天数；power 已用/产出；下次挖掘为瞬间完成时标 `instant_excavation=1`；at_id 和 at_kind 来自 `XComHQ.CurrentLocation`，表示复仇者号停在哪里或正在哪里扫描，取不到时没有这两项；at_kind 取值同 `SCAN_SITE` 的 kind，另有 `haven`（不属于派系的据点，如开局地区）、`region`、`mission`；at_id 对应 `SCAN_SITE` 的 site_id、`REGION` 的 region_id 或 `MISSION` 的 id，`haven` 时不对应任何记录 |
| `ROOM` | 复仇者号每个房间一行，按 `map`（MapIndex）排序：room_id、map；row 为格子行，0 = 最上面；col 为格子列，0 = 最左，核心设施没有；state 取 `core` / `facility` / `under_construction` / `clearing` / `locked` / `feature` / `empty` / `tutorial_locked`，与设施格一致；有设施时才有 facility、facility_t、power（设施产出，负数 = 消耗）；upkeep 有维护费时才有，建造中不输出，与设施列表一致；queue 为设施格状态文字，state 是 `core` / `facility` 时才有；`power_coil=1`；feature/feature_t 为外星残骸等；建造或挖掘的时间字段，没有进度时标 `paused=1`。`feature` 房间另有：clear 为按钮文字；费用字段；meets_req；req 在 meets_req=0 时才有；loot/loot_t 与设施格一样，只在满足条件时显示；build_slots；clear_hours/clear_days 按当前已分配建造槽人数估算，至少 1 人 |
| `R_STAFF` | 员工槽：room_id；kind 取 `facility` 或 `build`（挖掘或建造槽，建造中只用第一个且只输出它）；slot；type 取 engineer/scientist/soldier/other；slot_t；槽位状态为 `locked=1`、`empty=1` 或 unit 与 unit_id；空槽另有 candidates，为下拉列表里能放进来的人的 id，逗号分隔，羁绊槽一对写作 `id+id`，没人可放时为空，取自游戏的 `GetValidUnitsForSlot()`（含能否从现在的槽挪走），工作间的无人机另计 ghosts 个数；`ghost=1`；skill 非士兵才有；bonus 为界面文字。设施隐藏员工槽时标 `ui_hidden=1`，界面不显示这些槽，但这里照样导出 |
| `R_UPGRADE` | 设施升级：room_id；status 取 `installed` / `building` / `available`；upgrade、upgrade_t。建造中的另有时间字段，没有进度时标 `paused=1`。可建的另有费用字段、power、has_power、upkeep、`already_installed=1`、can_build、req、时间字段、summary |
| `FAC_BUILD` | 建造设施列表中的一项：facility、facility_t、费用字段、power、has_power、upkeep、staff_req + has_staffing、can_build、req、时间字段（按未分配建造人员估算）、priority、unique、summary。电力检查按普通房间算，建在电力线圈房间里的设施不耗电 |
| `GTS_UNLOCK` | 游击战术学院界面里的一项，按模板顺序不按界面排序：unlock、unlock_t、`purchased=1`；没买的另有费用字段、can_buy（满足要求且买得起）、req；只适用于部分兵种的另有 classes_t，为逗号分隔的兵种模板名；summary。抵抗命令卡给的同类解锁不在这里 |
| `RES_NETWORK` | contacts 为已用/上限，与联系容量检查算法相同，正在联系的地区算已用；contact_researched、outpost_researched、`instant_contacts=1`、`free_contact=1`；month_end_h 为离月末还有几小时，即事件列表"空投补给"一项，月末发补给并刷新隐秘行动、新兵和黑市货物等，界面只显示天数不显示小时数 |
| `CONTINENT` | continent_id、continent、continent_t。研究了无线电中继且有一个地区已解锁时，地图显示大陆信息，此时另有：res_level（x/上限）、relays（x/上限）、bonus / bonus_t / bonus_summary（大陆加成卡，有卡时才有）、bonus_active。地图还不显示大陆信息时输出 `hidden=1`，有加成卡时另有 hidden_bonus / hidden_bonus_t / hidden_bonus_summary，属剧透，因加成卡开局就定了但地图还不显示 |
| `REGION` | region_id、region、region_t、continent_id；level 取 `locked` / `unlocked` / `contact` / `outpost`；`res_hq=1`；linked 为相邻地区的 region_id。level 为 `unlocked` 及以上时另有：supply 为地图显示的月收入；chosen / chosen_t 为控制该地区的天选者，只在地图显示时输出；scan 为正在进行的 `contact` / `outpost`，带 scan_hours / scan_days，scan_hours 界面不显示，扫描按钮上是天数；地图提供的下一步为 `next=contact` 或 `next=outpost`，带费用字段、next_days（`最少-最多`，0 = 瞬间）和 supply_after；联系另有 has_capacity，表示抵抗通讯容量是否足够 |
| `FACTION` | faction_id。玩家还没揭示的势力只输出 `known=0`。已知势力输出：`known=1`、faction、faction_t、faction_name、influence（文字）、influence_level（0-2）、order_slots；再提升影响力能解锁新槽位时标 `next_slot_locked=1` |
| `R_ORDER` | 抵抗命令槽：column 取 `wild` 或 faction_t；slot；有卡时输出 card、card_t、card_faction_t、summary，空槽输出 `empty=1` |
| `R_HAND` | 手牌中未放入槽位的抵抗命令：card、card_t、card_faction_t、summary；取不到卡时输出 `empty=1` |
| `COVERT` | 隐秘行动界面列出的行动：action_id；status 取 `in_progress`、`available`、`blocked`（另一个行动正在进行）或 `influence_required`（另带 req_influence）；faction、faction_t；objective 为列表文字；action、action_t；`new=1`；hours / days 进行中为剩余时间，未开始为总时长，hours 界面不显示，界面上是天数；`bond_bonus=1`；location；有奖励时才有 reward 和 reward_details；费用字段为基础费用，通常为空；can_begin 未开始的才有；隐秘行动教程之后才有 risks（`名称: 等级`，与界面一致）和 risks_t（`Template:level`）；`ambush=1`；跳过 mod 添加的奖励检查时标 `availability_unchecked=1`，见下文 |
| `CA_STAFF` | 隐秘行动的人员槽：action_id、slot；`required=1` 或 `optional=1` 二选一；`famous=1`、type、slot_t；有人时输出 unit 和 unit_id，空槽输出 `empty=1`、label（含兵种和军衔要求的界面文字）、min_rank（大于 0 时才有）和 req_class_t（有兵种要求时才有）；槽位自带奖励且行动未完成时另有 reward / reward_t |
| `CA_COST` | 可选费用槽：action_id、slot、费用字段、`purchased=1`、reward / reward_t |
| `AVATAR` | doom 为当前/上限，与进度条一致；进度条出现前标 `meter_hidden=1`；lose_timer 格式 `NdNhNm`，化身计划完成后才有；new_facility_weeks 和 retaliation_weeks 为黑暗事件界面标题栏的倒计时，0 = "即将"，只在界面显示时输出；`accelerating=1` 表示化身计划加速中，有任务过期后直到下次完成战术任务前所有化身计时都加快，界面不显示，只在任务过期时弹窗告知一次，之后没有标记；facility_doom_h 和 fortress_doom_h 为剧透，表示离下一格化身进度还有几小时，外星设施共用一个计时器并在到点时再选给哪座加，要塞另有一个，只在计时器运行时输出（化身计划完成后的失败倒计时期间计时器暂停，不输出），读的是游戏存着的到点时间，之后开始或结束加速时游戏会重算 |
| `DOOM_SOURCE` | 带化身进度的可见任务图标，如外星设施等：mission_id 对应 `MISSION` 的 `id`；source_t、region、doom |
| `DARK_EVENT` | de_id；list 取 `pending`（准备中）或 `active`（进行中）；de。秘密事件标 `secret=1`，de 为秘密标题，另有揭示费用字段，其他一概不输出。其他事件输出 de_t 和 summary，天选者打出的标 `chosen=1` |
| `CHOSEN` | chosen_id。还没遇到的天选者只输出 `known=0`。已知天选者输出：`known=1`；chosen（名字）、nickname、class、chosen_t；`defeated=1`；knowledge_pct 为含本月增长的情报条；encounters、extracts、captured；action 为本月行动，可能为空；action_t 为本月行动模板名，如 `ChosenAction_Retribution`，没行动时为 `None`；hunt_stage 为 0-2 表示敌对势力影响力，3 表示要塞已可进攻；有敌对势力时才有 rival_faction 和 rival_faction_t |
| `CHOSEN_TRAIT` | chosen_id；kind 取 `strength` 或 `weakness`；slot；已揭示的输出 trait、trait_t、desc，未揭示的输出 `hidden=1` |
| `RULER` | DLC_2"外星猎人"的外星统治者，只输出 XCOM 见过或击杀过的，没装 DLC_2 时无此行：ruler、ruler_t；seen 取 0/1，表示 XCOM 是否见过，与影子室显示名字还是"未知"判断相同；`defeated=1` 表示已击杀。战略层界面不显示统治者，这是玩家在战术层见过的信息。逃跑、遭遇次数、剩余血量、在守哪个设施都不导出 |
| `EVENT` | 地球仪右侧的事件列表，按界面顺序：pos；text 为界面文字；kind 为图标类型，取 `staff` / `science` / `engineer` / `construction` / `psi` / `resistance`，认不出的为 `other`；hours 界面不显示，列表上是天数；hours >= 0 时另有 days，hours < 0 时输出 `paused=1`（暂停）或 `prompt=1`（没有进行中的隐秘行动时的提示），界面显示"--"；进行中的隐秘行动另有 action_id（对应 `COVERT`）和 action_t。其他项没有模板名，因游戏事件数据里没有，要看 `R_PROJECT`、`PG_QUEUE`、`ROOM` 等记录 |
| `RECRUIT` | 招募界面的新兵池列表：id、name；country / country_t 为国籍，界面上是国旗；费用字段为招募费用，每人相同；属性有 will、hp（上限）、aim、mob、def、dodge、hack、psi、comint / comint_t（战斗智力）。招募界面只显示名字、国旗、背景和费用，这些属性界面不显示，招募后才看得到。其中 will、comint、comint_t 是剧透，新兵生成时随机掷出；其他属性在原版里是固定初始值，不算剧透 |
| `SCAN_SITE` | 地球仪底部扫描栏列出的可扫描地点，一个一行，来自 `XComHQ.GetAvailableScanningSites`，按游戏内部顺序不按扫描栏排序，且不含地区（地区联络与中继扫描在 `REGION` 里）。共有字段：site_id；kind 取 `poi`（传闻）、`supply_drop`（补给空投点）、`black_market`（黑市）、`faction_hq`（派系总部）或 `other`（mod 加的扫描点）；name；continent / continent_id 对应 `CONTINENT`；复仇者号停在哪看 `AVENGER` 的 at_id。扫描字段：scan_days 为扫描按钮天数；scan_h 为剩余小时数，界面不显示；pct 为 0-100 扫描进度条。补给空投点的 scan_days 是游戏另算的整批补给天数，公式为 `MinScanDays × NumScansPerCache − 已扫次数` 再乘扫描速率，不是 scan_h 换算的天数；scan_h 才是本次扫描剩下的小时数。传闻另有：poi_t；reward 为悬停提示的奖励类型文字；reward_t 为逗号分隔的奖励模板名；reward_amount 是剧透，为奖励具体数量或人员，扫描完成弹窗才显示；despawn_h 是剧透，为复仇者号不在这里时还有几小时消失，每次开始扫描都会重掷，最小为 0，永不消失的传闻没有。补给空投点另有：supplies 为剩余补给总数，与悬停提示一致；next_supplies 为下次扫描完成给的补给，界面不显示；scans_done 和 scans_total 为这一批已扫次数和总次数（含已给的），界面不显示；next_supplies、scans_done 和 scans_total 按固定规则算出。黑市开着时标 `open=1` 且没有扫描字段，状态见 `BLACK_MARKET`。派系总部另有：faction_id（对应 `FACTION`）、faction_t、mode（扫描按钮模式文字）、mode_t（模式模板名）；派系总部扫描按 `XComGameState_Haven.Update` 循环，每扫满一轮就从头再来，"获得情报"模式每轮给一次随机数量情报，其他模式的加成在复仇者号停在该派系总部时生效，扫满一轮什么也不给；因此派系总部的 scan_h 是离本轮扫完的小时数，pct 是本轮进度，地图只显示模式文字，scan_days 和 pct 对派系总部界面不显示；还没遇到的派系总部只输出 site_id、kind、faction_id、`known=0`。mod 加的扫描点另有 class（类名） |
| `BLACK_MARKET` | 黑市一行：site_id；state 取 `hidden`（还没出现）、`needs_scan`（已出现但要扫描才开放）、`open` 或 `closed`（黑暗事件"关门大吉"让它关了）。黑市位置和扫描进度在 kind=black_market 的 `SCAN_SITE` 里，仅 `needs_scan` 和 `open` 时有该行，这里不重复。`new_goods=1` 表示开着且货物刷新后还没去看过，扫描栏黑市图标上有提醒标记；buy_discount_pct 为"交易补偿"购买折扣，sell_bonus_pct 为"台底交易"卖价加成，大于 0 时才有，界面不显示但已计入价格。`hidden` 时另有 appear_h，属剧透，为还有几小时可以出现，最小为 0，游戏在那之后第一次刷出传闻时改为显示黑市，所以只是最早出现时间 |
| `BM_BUY` | 黑市出售的货物，按游戏存的顺序，界面不显示，要把复仇者号开到黑市才看得到：pos、name；kind 取 `item`（物品）、`tech_rush`（加速研究）、`personnel`（人员）、`supplies`（补给）、`chosen_info`（天选者情报）、`mission` 或 `other`，原版不卖任务；reward_t；target_t 为物品、科技或人员模板名，有时才有；qty 物品才有；费用字段的价格和能否买得起与购买界面算法一致，已计入黑市倍率和折扣；`stale=1`；desc 为购买界面说明。与界面可能不同的地方：打开购买界面时，游戏会按当前研究进度重算加速研究价格并把它挪到列表末尾，同时下架已研究完或不能再加速的（导出时标 `stale=1`）和找到要塞后用不上的天选者情报（这一种不标） |
| `BM_BUY_HIDDEN` | 整条是剧透：玩家还没在任何界面见过的黑市货物，字段同 `BM_BUY`，见下文"黑市货物" |
| `BM_SELL` | 黑市出售界面能卖的物品，界面不显示，要把复仇者号开到黑市才看得到：item、item_t；qty 为仓库里的数量；`interest=1` 为黑市感兴趣的物品，价格加倍；price 为单价，与出售界面一致，已加"台底交易"加成且不超过物品补给造价；还没定价的物品没有 price，标 `price_pending=1`；batch 大于 1 时才有，实得补给 = price × 数量 ÷ batch。顺序同出售界面：先是感兴趣的，再是其他已定价的，最后是还没定价的。价格表刷新后才进仓库的物品还没定价，标 `price_pending=1`，打开出售界面时游戏才给它掷价格，导出不代算 |
| `BM_SELL_HIDDEN` | 整条是剧透：玩家还没在任何界面见过的收购价格，字段同 `BM_SELL` |
| `END` | `seq` 与本块 `BEGIN` 相同；`lines` 为本次导出的总行数，含 `BEGIN` 和 `END` 本身 |
| `SKIP` | 块外，见上文"触发" |
| `PHASE` | 块外，进入战术地图时的一行，见下文"战役和时间线" |

## 段和计数

每段先输出一行 `SECTION`，再输出本段记录。段的顺序固定，如下表。`count` 只数"计入"一列的记录，按实际输出的行数算。取不到游戏状态或模板而跳过的条目不计入。

| 段 | 计入 count | 不计入 | `status` |
|---|---|---|---|
| resources | `RESOURCES`（总是 1） | | |
| inventory | `INV` | | |
| soldiers | `SOLDIER`（含被俘的） | `S_BOND`、`S_BOND_AVAIL`、`S_COHESION`、`S_ABIL`、`S_PERK`、`S_PERK_HIDDEN`、`S_PERK_ROLLED`、`S_PSI_TRAIN`、`S_PSI_NEXT`、`S_PSI_HIDDEN`、`S_TRAIT`、`S_TRAIT_PENDING`、`S_ITEM` | |
| staff | `STAFF` | | |
| missions | `MISSION` | `M_REWARD`、`M_SITREP`、`M_DARKEVENT`、`M_CHOSEN`、`M_ENEMIES` | |
| research | `R_AVAIL` + `R_DONE` | `RESEARCH`、`R_PROJECT` | |
| proving_ground | `PG_QUEUE` + `PG_AVAIL` | `PG` | 试验场没建：`no_facility` |
| build_items | `BUILD` | `ENGINEERING`、`BUILD_QUEUE` | |
| facilities | `ROOM` | `AVENGER`、`R_STAFF`、`R_UPGRADE`、`FAC_BUILD` | |
| gts | `GTS_UNLOCK` | | 游击战术学院没建：`no_facility` |
| resistance | `CONTINENT` + `REGION` + `FACTION` | `RES_NETWORK`、`R_ORDER`、`R_HAND` | |
| covert_actions | `COVERT` | `CA_STAFF`、`CA_COST` | |
| threats | `DARK_EVENT` + `CHOSEN` + `RULER` | `AVATAR`、`DOOM_SOURCE`、`CHOSEN_TRAIT` | 取不到外星总部：`no_alien_hq` |
| events | `EVENT` | | |
| recruits | `RECRUIT` | | |
| scan_sites | `SCAN_SITE` | | |
| black_market | `BM_BUY` + `BM_SELL` | `BLACK_MARKET`、`BM_BUY_HIDDEN`、`BM_SELL_HIDDEN` | 取不到黑市：`missing` |

## 共用字段

科研、试验场、制造、设施等记录共用以下字段：
- 时间：`hours` 中 0 表示瞬间完成并标 `instant=1`，-1 表示无法推进，-2 表示未知；`days` 向上取整，与界面一致；`time` 为界面文字。
- 费用：`cost` 为界面文字；`cost_t` 格式为 `Template:qty,...`，已计入倍率和折扣；`afford` 取 0/1。暂停项目和已完成的非重复科研费用为空，与界面一致。
- 科研标记：`instant`、`breakthrough`、`inspired`、`repeatable`、`autopsy`，只在为 1 时出现。
- 空值：显示名取不到时为空。模板名 `*_t` 取不到时为 `None`，这是 UnrealScript 的空名字。例如不属于任何地区的任务输出 `region=|region_t=None`。`Reward_None` 是游戏里"没有奖励"的奖励模板，不是空值，对应的 `reward` 为空。
- 表里写成 `x=1` 的标记只在为 1 时出现。ROOM、R_UPGRADE、FAC_BUILD 的 `upkeep` 只在大于 0 时出现。
- 研究和制造时间按原版公式只读计算。游戏自带的 `GetResearchHours` / `GetItemBuildTime` 会建临时游戏状态，所以不调用。核对时请用 `time` 对照界面。

## 影子室数据

`M_ENEMIES` 只读游戏已经写好的影子室缓存，从不自行生成。

- `shadow_count` 和 `shadow_crew` 是面板显示的原文，由游戏在写缓存时生成。打开任务界面时，只有原力等级或任务难度变化、或缓存被清空，游戏才重新生成；没变时沿用旧文字。
- `types`、`types_t`、`unknown_types` 界面不显示，按导出时 XCOM 已见过的敌人来判断。写缓存后才见过的类型，面板上仍显示"未知"，这里却会给出名字。要知道面板显示什么，看 `shadow_crew`。
- `count` 在导出时按缓存里的遭遇数据现算，通常与 `shadow_count` 相同，但也可能与面板不同。如果游戏改了遭遇数据却没重新生成两段文字，两者就会不一样。例如出击时任务还没缓存，游戏进战术层会通过 `XComTacticalMissionManager.InitMission` 直接写缓存，但不生成文字。这样的任务回到战略层后若仍在地图上，`shadow_count` 为空，`count` 却有数字。
- 类型列表 `types` 和 `shadow_crew` 不含平民，也不含不在影子室显示的单位，如外星统治者。`count` 不含平民，但含后者。
- 装了 DLC_2 或某些 mod 时，影子室建成前打开外星设施的任务界面，游戏也会写缓存，只是面板隐藏。影子室建成后，这些任务导出的是那次缓存，可能早于影子室建成。

## 羁绊进度

`S_COHESION` 的 cohesion 是累计值，升级后不清零。任务结算时，原版按 `AdjustSoldierBonds` 涨分：

- 每次任务掷一次 M = 5–10。抵抗命令"战争纽带"生效时，M 先乘 1.25 再四舍五入，对应卡为 `ResCard_BondsOfWar`，见 `R_ORDER`。
- 活着回来的士兵两两配对，每对增加 Round(M × compat²)。已有羁绊的士兵只和同去的搭档涨分，和别人不涨。
- cohesion 不超过 threshold；满级时不超过最后一级门槛。
- 结成 1 级羁绊时，两人与其他所有人的凝聚力清零。
- 隐秘行动的羁绊奖励直接补到下一级门槛。

还要几次任务：(threshold − cohesion) ÷ Round(M × compat²)，M 取 5 和 10 得到范围。

## 黑市货物

黑市的货物和收购价格在每个月末通过 `ResetBlackMarketGoods` 刷新，即使黑市还没出现、要扫描或关着也照样刷新。刷新后，"已看过新货物"的标志 `bHasSeenNewGoods` 清零，进黑市界面时才重新置上。因此：

- 黑市开着、或这批货物在关门前看过：输出 `BM_BUY` 和 `BM_SELL`。界面不显示，要飞到黑市才看得到，但不算剧透。
- 还没出现、要扫描或关门期间刷新过：这批货物是随机掷出且玩家在任何界面都没见过的，输出 `BM_BUY_HIDDEN` 和 `BM_SELL_HIDDEN`，整条是剧透，不计入 count。

导出不调用会掷价格或改状态的函数。收购价格只读黑市存好的价格表，没定价的物品标 `price_pending=1`。加速研究的价格也读游戏存的值，打开购买界面时游戏才重算。

## 战役和时间线

这些字段帮读取方分清是哪一局、本进程第几次进入战略层，以及有没有回档。所有状态只在本进程内有效，重启游戏后从头算；跨进程比较由读取方自己做。

### seq 和 load

- `seq`：本进程内递增的序号，从 1 开始。`BEGIN` 和 `PHASE` 共用同一个计数器，各占一个号；`SKIP` 不占号。
- `load`：本进程内第几次进入战略层，从 1 开始。0 表示 mod 还没收到过进入战略层或开新战役的通知。进入战术层不增加 `load`。游戏启动初始化玩家配置、或 TLE 天梯开局时，游戏也会发出开新战役通知，但带的是战术层开局状态，不计入。挑战模式和多人对战开局时可能带战略层开局状态，`load` 会加 1，尽管没进战略层，这点未验证。因此 `load` 可用来区分不同加载，但不一定等于进战略层的次数。
- `load_kind`：这次是如何进入战略层的。

| `load_kind` | 含义 |
|---|---|
| `save` | 读了战略层存档 |
| `from_tactical` | 从战术层回到战略层，包括出击回来，或读战术存档打完回来；后一种还没在游戏里验证 |
| `new_campaign` | 开了新战役。跳过教程时先打第一关再进战略层，这次返回不另算一次 `load`，仍是 `new_campaign` |
| `unknown` | `load=0` |

### rewind 和 campaign_changed

两个字段总是输出 0 或 1。控制台导出也参与比较并更新记录，`PHASE` 不参与。

- `rewind=1`：和本战役在本进程内上一次 `BEGIN` 相比，游戏时间更早（精确到秒），或游戏时间相同但 history 更小。在复仇者号里时游戏时间不走，时间相同而 history 不同很常见。
- `campaign_changed=1`：`CAMPAIGN` 的 `campaign` 与本进程内上一次 `BEGIN` 不同。
- 本进程首次导出时两个都是 0；某个战役在本进程首次导出时 `rewind=0`。

### selected_mission

`BEGIN` 的 `selected_mission` 是玩家正在看的任务，对应 `MISSION` 的 `id`。导出时最上层是任务界面，取该界面显示的任务；最上层是编队界面，取这次出击的任务。其他时候不输出。例如出击回来的结算界面期间，XCOM 总部记着的任务还是刚打完的那个，不是玩家在选的任务。

### CAMPAIGN

数据来自战役设置 `XComGameState_CampaignSettings`。开局后界面还能看到的只有难度和铁人：难度在暂停菜单"改变难度"里看，铁人看暂停菜单存档项是否为"保存并退出"。其余字段都标了"开局后界面不显示"。

| 字段 | 含义 |
|---|---|
| `campaign` | 战役开始时间 `StartTime`，游戏用它作战役唯一标识。原样转义输出，格式由游戏决定，实测是开局时的真实日期时间，如 `2026.12.08-19.26.09`。开局后界面不显示 |
| `difficulty` | 难度显示名，取不到时为空 |
| `difficulty_n` | 难度档位，0-3 |
| `tactical_difficulty_n`、`strategy_difficulty_n`、`game_length_n` | 战术难度、战略难度和游戏长度的档位下标。开局后界面不显示 |
| `ironman` | 铁人，0/1 |
| `tutorial` | 开局时开了教程，0/1。开局后界面不显示 |
| `xpack_narrative` | 遗失与被弃剧情，0/1。开局后界面不显示 |
| `integrated_dlc` | 整合 DLC，0/1。开局后界面不显示 |
| `second_wave` / `second_wave_t` | 二周目选项的显示名和内部名，逗号分隔，顺序一致。找不到显示名的项为空，但保留位置。开局后界面不显示 |
| `narrative_dlc_t` | 开启了可选剧情的 DLC，逗号分隔。开局后界面不显示 |
| `required_dlc_t` | 这个战役用到的 DLC 和 mod，逗号分隔。开局后界面不显示 |

- 两个 DLC 列表只有内部名，没有显示名。因为取显示名要调 native 函数 `GetDLCFriendlyName`，还没确认它有没有副作用。这是"每项同时带显示名"的例外。
- 这些设置开局后也可能变化：游戏里改难度会改难度和二周目；读档时如果装了新的 DLC 或 mod，游戏会把它加入 `required_dlc_t`。

### PHASE

`PHASE|phase=tactical|seq=<n>|campaign=<c>|date=<d>[|mission=<m>|mission_id=<id>]`

- 每次进入战术地图（出击或读战术存档）输出一行，只有 `phase=tactical` 一种。回到战略层由下一个 `BEGIN` 表明。
- `campaign` 与 `CAMPAIGN` 相同，取不到时为空。`date` 格式同 `BEGIN`，是出击时从战略层带进战术层的游戏时间。
- `mission` 是作战名，会在战术层任务介绍界面显示。`mission_id` 是该任务在战略层的 id，对应 `MISSION` 的 `id`。取不到战斗数据时两项都没有。

### SOLDIER 的 in_squad

`in_squad` 直接读 XCOM 总部的小队名单 `XComHQ.Squad`，由玩家在编队界面编排。多小队任务另存在 `AllSquads` 里的小队不算。出击回来并关掉结算界面后，阵亡、被俘和当时不能出任务的人会被清出名单，其他人留在名单里直到下次进编队界面。把人指派到设施员工槽也可能将其移出。因此编队界面之外，`in_squad=1` 表示"上一次出击的小队里还能出任务的人"。

## 读取导出

`xse_query.py read` 默认不含剧透，规则与查询命令一致，见"查询工具"的 visibility；加 `--visibility all` 则不过滤。`xse_query.py` 只依赖 Python 3.9+ 标准库。

```
python tools/xse_query.py read                        # 最新一次导出，已解码
python tools/xse_query.py read --all                  # 这个日志里的全部导出
python tools/xse_query.py read --log-path <文件>      # 读别的日志，如某个 Launch-backup-*.log
python tools/xse_query.py read --raw                  # 不解码 \uXXXX
python tools/xse_query.py read --visibility all       # 包括剧透
```

`xse_query.py` 默认读 `Launch.log` 的规则如下：
- 设了环境变量 `XSE_LOG_DIR` 时，读该目录下的 `Launch.log`。
- 未设该变量时，Windows 默认读"文档"下的 `my games\XCOM2 War of the Chosen\XComGame\Logs\Launch.log`，"文档"被 OneDrive 重定向也能找到。
- 其他系统必须设 `XSE_LOG_DIR` 或传 `--log-path`。`--log-path` 也可以传日志目录。

游戏启动时会把上次的 `Launch.log` 改名为 `Launch-backup-<时间>.log`。因此重启游戏后、首次导出前，`Launch.log` 里没有导出。当工具读 `Launch.log`（默认行为）但里面没有完整导出时，会自动改读同目录下文件名最新、且含完整导出的 `Launch-backup-*.log`，并在导出前先输出一行：

```
# Launch.log has no complete export. Reading an earlier game process's log: <文件名> (last written <修改时间>)
```

这行说明读到的是上次游戏进程的导出，不一定反映当前状态。如果 `--log-path` 指向备份日志，就只读那一个文件。都没有导出时输出一行错误，退出码为 1。

### 格式版本

工具和本文只支持当前这一个版本，即 `XseExportSpec.json` 的 `version`，与 mod 的 `XSE_FORMAT_VERSION` 一致，不兼容旧版本。如果读到的导出 `BEGIN` 里的 `v` 不匹配，可能是游戏里装了旧 mod，或 mod 比工具新。此时 `xse_query.py` 所有命令都不输出导出，只输出一行错误并以退出码 1 结束；MCP 工具则返回 `# error: ` 开头的这一行。错误会写明是哪份导出、导出版本、工具版本以及处理方法：导出比工具旧，就部署新版 mod 并重启游戏再导出；导出比工具新，就更新工具到对应版本。`read --all` 里只要有一份版本不对也是如此。

```
This export (seq=53) is format v10, but these tools read only format v11: the mod in the game and the tools do not match. Deploy the newest mod (build.cmd), restart the game and export again.
```

`xse_format.py` 对这类导出只报一个错误，不检查内容。

## 查询工具

`xse_query.py` 还提供几个查询命令，只读最新一份完整导出，按需返回部分内容，或按规则整理出的结果。`explain` 直接返回本文的对应说明。`xse_mcp.py` 把除 `read` 外的命令封装成本地 MCP 服务器的同名工具，返回文本完全相同。找日志和退回备份日志的规则见上一节。

```
python tools/xse_query.py status                      # 最新导出是哪一份，之后日志里又记了什么
python tools/xse_query.py get <段名>... [--full] [--id <id>]... # 按段取；段名见"段和计数"，all = 全部
                                                      # read、get、soldier 都可以加 --visibility all|spoiler
python tools/xse_query.py soldier <id|名字|绰号|squad> # 一个士兵（或小队里的每个士兵）合在一起
python tools/xse_query.py roster [--top 20]           # 主力名单：一人一行，按军衔排序，见下文"主力名单"
python tools/xse_query.py briefing [--top 20]         # 战略概览：一次给出局势事实和按规则算出的值，见下文"战略概览"
python tools/xse_query.py explain <名字>...           # 本文对记录（SOLDIER）、字段（M_ENEMIES.cached_fl 或字段名）、小节标题的说明
uv run tools/xse_mcp.py                               # MCP 服务器（stdio），uv 第一次运行时自动安装依赖
```

### status

```
source=Launch.log old_process=0
export: v=12 seq=53 load=3 load_kind=from_tactical date=2035-08-12T05:11 screen=UIFacilityGrid trigger=avenger_focus rewind=0 history=107589
real_time: exported=2026-12-16 18:49:04 (14 min ago) log_written=2026-12-16 18:49:04 (14 min ago) now=2026-12-16 19:03
campaign=2026.12.08-19.26.09
after_export: none
# nothing was logged after this export; this does not mean the game state is unchanged
```

- `old_process=1`：读的是备份日志 `Launch-backup-*.log`，自动改读和 `--log-path` 指定的都算。只有自动改读时，第一行才是上一节的 `#` 说明行。
- `export`：最新导出的 `BEGIN` 字段，`campaign` 取自 `CAMPAIGN`。
- `selected_mission`：`BEGIN` 带 `selected_mission` 时（停在任务界面或编队界面），下一行给出该任务的 id、mission、op、source_t、region、difficulty，取自同一份导出的 `MISSION`。
- `real_time`：本机时间。`exported` 是导出写入日志的时间，用日志首行 `Log file open` 的时间加上 `BEGIN` 行开头的秒数算出，可能差一两秒；日志缺这两项时不输出。`log_written` 是日志文件的最后写入时间。
- `after_export`：这次导出之后，日志里最后一条已解码的 `SKIP` 或 `PHASE`。读备份日志时，如果当前 `Launch.log` 里有更晚的记录，优先取它的。下一行 `#` 解释状态：`PHASE` 表示已进战术层、导出过时；`not_on_trigger_screen` 表示玩家停在不导出的界面、可能改了东西；`unchanged` 表示那一刻 history 序号没变。
- `after_export: none` 不等于状态没变。例如从复仇者号主界面进军械库改装备，主界面只失去焦点，军械库不在触发表里，日志不会写任何内容。
- 最后一份导出写到一半时（有 `BEGIN` 没 `END`），另有一行 `#` 提示，稍后再读即可。

### get 和 soldier 的输出

- 第一行是 `# export v=… seq=… load=… date=… screen=… trigger=… selected_mission=…`，标明切片出自哪一份导出，没有的字段不写。读备份日志时，前面还有上一节的 `#` 说明行。`get missions` 在有 `selected_mission` 时，`SECTION` 行后另加一行 `# selected_mission=…`。
- 每段先输出 `SECTION` 行，再输出记录。记录保持导出顺序，挂在主记录下面的子记录紧跟其主记录。哪些是子记录由 `XseExportSpec.json` 的 `refs` 推出：不计入 count、且指向本段一种计入 count 的记录，如 `S_ITEM.id` → `SOLDIER.id`、`R_STAFF.room_id` → `ROOM.room_id`。如果一种子记录有两条这类引用，挂在标了 `"parent": true` 的那条指向的记录下。例如 `S_COHESION` 挂在 `id` 的士兵下，不挂在 `mate_id` 的士兵下。找不到所属主记录的子记录留在原处。
- `soldier` 还会返回挂在别人下面、但 `mate_id` 指向这个士兵的 `S_COHESION`，放在他的记录末尾。用 `soldier squad` 时，如果两人都在队里，只返回一次。
- 士兵的技能合成一行 `S_ABILS|id=<士兵>|abil=<显示名,…>|abil_t=<模板名,…>`，两个列表顺序一致，紧跟在该士兵的 `SOLDIER` 后。显示名里的英文逗号写成 `\u002C`。这行由查询工具生成，导出里没有；`explain S_ABILS` 会返回 `S_ABIL` 的说明。
- 字段值已解码，只保留三种转义，防止一条记录被拆开：`\` 写成 `\\`，`|` 写成 `\u007C`，换行和其他控制字符写成 `\n` 或 `\uXXXX`。`read` 命令不受影响，仍全部解码。
- `get --id`（MCP 工具 `ids`）按 id 筛选。主记录和挂在它下面的子记录成组匹配，命中的整组返回，和 `--full` 一样不省略内容。剧透仍按 visibility 过滤。
  - **怎么算命中**
    - 主记录的 id 字段等于这个值，即 `id` 或 `*_id`。
    - 主记录的模板名等于这个值，即 `*_t`。
    - 任意子记录的模板名等于这个值，即 `*_t`。例如 `Chosen_Warlock` 只出现在 `MISSION` 下的 `M_CHOSEN` 里，查它就能找到这个任务。
    - 子记录里指向所属主记录的 id 字段参与匹配，它的值就是主记录的 id。子记录的其他 id 字段不参与匹配。这些字段指向别的记录，例如 `S_BOND.mate_id`。如果这些字段参与匹配，查士兵 1 时会把和 1 结成羁绊的士兵也查出来。
    - 匹配和计数都只看当前 visibility 下输出的组和字段。
    - `player` 下剧透字段和剧透记录不参与匹配，输出和查一个不存在的 id 一样。例如按 `Trait_Cautious` 查不到只在 `S_TRAIT_PENDING` 里有它的士兵。
    - `spoiler` 下，只有剧透子记录的主记录仍能按 id 查到，因为子记录输出了这个 id。
    - `spoiler` 下，如果 id 只在不输出的字段里，就不返回记录。匹配到的组都没有剧透时，输出 `# no spoilers in section '段名'`。匹配到的组有剧透时，输出 `# section '段名': the id is only in fields the spoiler view leaves out`。
  - **作用范围**
    - 不带段名的 id 对所有段生效。
    - 写成 `段名:id` 时只筛选这一段，例如 `build_items:SniperRifle_MG_Schematic`。
    - 没有任何 id 作用于某一段时，这一段整段返回。例如 `get resources build_items --id build_items:X` 会返回全部 resources 和筛选后的 build_items。
  - **输出格式**
    - `SECTION` 行照常输出，`count` 仍是全段的。
    - 下一行输出 `# picked by id: 1 of the 10 records in this section`，两个数分别是筛选后和筛选前的组数。
    - 段名用 `all` 时，没有命中记录的段不输出。都没找到时，输出一行说明。
- `get` 默认省略 `summary`、`desc` 字段、`infinite=1` 的 `INV` 和 `R_DONE`，而 `soldier` 全部返回。有省略时，末尾输出 `# omitted: summary×20, R_DONE×35 (--full to include)`。命令行加 `--full` 取回，MCP 工具传 `full=true`。
- 返回内容含界面不显示的字段时，末尾输出 `# not shown in the game UI …`，列出这些 `记录.字段`。哪些算界面不显示，由 `XseExportSpec.json` 各记录的 `uiHidden` 决定，与本文"界面不显示"标记一致。这只表示可能与界面不同，具体差别看本文。剧透不列在这行，见下面的 visibility。
- 结果为空时会给出说明，不返回空文本：段名写错时列出全部段名；导出缺这一段时说明；段里没记录时说明，且 `SECTION` 行的 `status` 照常输出；`soldier` 找不到人时说明。
- `soldier` 按以下顺序查找，前一种命中就停止：id、完整名字或绰号、名字或绰号的一部分（不分大小写）。都找不到时，按拼写最接近的猜测，并在前面先输出 `# no soldier with id or name '…'`。找到后输出 `# matched '…' by …: N soldier(s)`，写明匹配方式和人数。命中不止一人时，只列名单（id、name、nick、rank、class、status），并在末行提示用 id 再查。
- `soldier squad` 返回 `in_squad=1` 的士兵。如果最上层不是编队界面（`screen` 不是 `UISquadSelect`），会多输出一行 `#` 说明：此时 `in_squad=1` 表示上一次出击的小队里还能出任务的人，见"SOLDIER 的 in_squad"。

### visibility（剧透）

`read`、`get`、`soldier` 都有这个参数：命令行用 `--visibility`，MCP 工具用 `visibility`。它控制是否返回剧透，即本文标"剧透"、`XseExportSpec.json` 里标 `spoiler`（字段）或 `spoilerRecord`（整条记录）的内容：

- `player`（默认）：去掉剧透字段和剧透记录，只返回玩家在游戏里能知道的。输出里不提去掉了什么，以免数量本身泄露信息。
- `all`：全部返回。含剧透时，末尾输出 `# spoilers (the player cannot know these in the game): …`，列出剧透字段（`记录.字段`）和剧透记录类型。
- `spoiler`：只返回剧透。带剧透字段的记录只保留剧透字段、`refs` 用到的关联字段（如 `id`）和模板名 `*_t`；剧透记录整条返回；没有剧透的记录不返回。`summary` 和 `desc` 不省略。

`read` 去掉剧透记录后，`END` 的 `lines` 会大于实际输出行数。

这只是读取方的选择，不是隔离。日志里什么都有，读取方随时可以改用 `all`。

### 主力名单

`roster`（MCP 工具 `roster`）把兵营士兵排成一人一行的精简名单，只给事实，不判断谁值得培养。

- 排序：按 `rank_n` 从高到低；军衔相同时按 `id` 从小到大，大致对应入队先后。导出里没有经验值；任务数和击杀数界面上有，但对战略规划没用，所以未导出。被俘士兵（`SOLDIER` 的 `captured=1`）不在名单里，开头的 `#` 行会列出他们的 id。
- 前 `top` 名为主力，输出 `ROSTER_MAIN`，其余输出 `ROSTER_REST`。默认 20，够两三支小队轮换。战略概览里的"主力"用同一规则。
- `visibility` 只有 `player`（默认）和 `all`，含义同上：先按 visibility 去掉剧透，再生成名单。用到界面不显示或剧透字段时，末尾照常有说明行。
- 字段取自同一份导出的 `SOLDIER`、`S_ITEM`、`S_BOND`，含义与原记录相同；原记录没有的字段不输出。

| 记录 | 含义 |
|---|---|
| `ROSTER_MAIN` | 主力一人一行：id、name、nick、rank、rank_n、class、class_t、status、status_n、status_unit（恢复天数等，同 `SOLDIER`）；can_deploy（同 `SOLDIER`）；mental；will（当前/上限）；comint；ap，或界面不显示的 ap_hidden；pcs_slots；pcs / pcs_t 为已装芯片，来自 `S_ITEM` 的 `slot=eInvSlot_CombatSim`，逗号分隔，没装时没有；weapon / weapon_t 为主武器；upg 为主武器配件已装/槽数，即 `S_ITEM` 的 upg_used/upg_slots；armor_item / armor_item_t 为护甲物品，与 `SOLDIER` 的 armor 属性不同；bond_id / bond / bond_level 为当前羁绊，来自 `S_BOND` |
| `ROSTER_REST` | 主力以外的士兵：id、name、nick、rank、rank_n、class、class_t、comint、will、status、status_n、status_unit、can_deploy、mental |

### 战略概览

`briefing`（MCP 工具 `briefing`）读最新一份导出，把战略层事实整理成一组 `B_` 开头的记录，一次调用就能回答大多数全局战略问题。

- 只给事实和按游戏规则算出的值，不给建议、不排优先级、不设阈值、也不截断。名单全部列出，"急不急""值不值"由读取方判断。按规则推算、导出里没有原值的行标 `est=1`，依据见下表各记录。
- `top`（默认 20）同"主力名单"，用来划定主力，只影响 `B_PCS` 的空芯片槽。
- `visibility` 只有 `player`（默认）和 `all`。`player` 时先去掉剧透字段和剧透记录再计算，结果不含间接剧透；`all` 时在完整数据上计算，用到剧透的行加 `spoiler=1`，末尾照常列出剧透字段。用到界面不显示的字段时，末尾也有说明行。
- 首行是 `# briefing v=4 | export seq=… v=… date=… screen=… | exported … (N min ago) | after: … | top=… visibility=…`，标明导出编号、写入距今多久，以及之后日志最后一条是 `PHASE`（已进战术层）还是 `SKIP`。如果导出已过时或写到一半，下面另有一行 `#` 提示。
- 导出里缺的数据绝不猜测，末尾各输出一行 `B_MISSING`。被俘士兵（`SOLDIER` 的 `captured=1`）不计入任何士兵统计。
- 字段值里的列表用英文逗号分隔，列表项内部子字段用冒号分隔，例如 `70208:blocked`。

| 记录 | 含义 |
|---|---|
| `B_RES` | 资源一行，均取自 `RESOURCES` 等记录原值：supplies；monthly（月收入）；intel；alloys；elerium；cores（超铀核心）；ap（共享能力点）；contacts（已用/上限）；power（已用/产出）；power_state；science 为 `RESEARCH` 科研值；engineering 为 `ENGINEERING` 工程值；scientists；engineers |
| `B_CLOCK` | 时间线，按小时从小到大排列，一项一行，没有 h 的排在最后：h 为还有几小时；days；kind；what 为说明文字；以及 action_id / mission_id / site_id / region_id。来源如下：一是地球仪事件列表 `EVENT` 的每一项，kind 同 `EVENT`，进行中隐秘行动为 `covert`，暂停的标 `paused=1` 且没有 h。二是会过期的任务 `kind=mission_expires`：剩余小时 `MISSION.expires_h` 是剧透，故 `visibility=player` 只列 `expiring=1`（地图"即将过期"标记）的任务且没有 h；`all` 列出所有会过期任务，h 取 expires_h，即将过期的另带 `expiring=1`。三是月末 `kind=month_end`：h 取 `RES_NETWORK.month_end_h`，缺该字段时取事件列表"空投补给"一项并标 `est=1`；rules 写月末结算会发生的事，依据原版 `XComGameState_HeadquartersResistance.OnEndOfMonth` 及其调用函数；命令卡在月末报告后的抵抗命令界面换，由 `UIAdventOperations.CloseScreen` 打开 `UIStrategyPolicy`。四是新外星设施和报复行动，weeks 取自 `AVATAR` 的两个倒计时。五是复仇者号所在地的扫描 `kind=scan`（`est=1`）：扫描只在复仇者号停着且玩家推进时间时才走，h 是停在这里扫完还需的小时数，未开始扫描时也输出开始后所需小时数。位置看 `AVENGER` 的 at_id：停在扫描点时，h 取该 `SCAN_SITE` 的 scan_h，带 site_id 和 site_kind（同 `SCAN_SITE` 的 kind），days 由 h 换算；补给空投点不用它的 scan_days（那是整批补给天数），h 是本次扫描的，what 写本次给多少补给；停在派系总部时，只有"获得情报"模式才列，what 写下次扫描给情报（扫描循环见 `SCAN_SITE`），其他模式扫满一轮不给东西，不列；停在地区（at_kind=region）时，h 取该 `REGION` 正在扫描联络或中继站的 scan_hours，带 region_id 和 `site_kind=region`。`visibility=all` 时另含三类剧透：下一格化身进度 `kind=facility_doom` / `fortress_doom`，取 `AVATAR.facility_doom_h` / `fortress_doom_h`（外星设施共用一个计时器）；传闻消失 `kind=poi_despawn`，取 `SCAN_SITE.despawn_h`，复仇者号停着的传闻不列（停着不会消失）；黑市最早出现 `kind=black_market_appears`，取 `BLACK_MARKET.appear_h` |
| `B_IDLE` | 闲置项，一项一行，科学家空闲不单列（科研值按全部科学家算，不管在不在槽里）。kind 取值：`research` 表示没有进行中的实验室研究，can_start 为可开始研究数，暗影舱项目进行时另有 shadow_project；`proving_ground` 表示试验场已建但无队列，带 cores 和 can_start；`covert` 表示没有进行中的隐秘行动，带 can_begin；`engineer` 为 `STAFF` 里 status=available 且 assignable=1 的工程师（不含沈和受伤的），带 unit_id 和 unit；`slot` 为未上锁且界面不隐藏的空员工槽，按房间和槽类型合并，字段有 room_id、place（设施或房间特征名）、state（挖掘槽才有，即房间 state）、slot_t、type、empty（空槽数）和 effect，以及 candidates（同类槽第一个的 `R_STAFF.candidates`，没人可放时为 `none`）和 ghosts；effect 为放人后的效果，来自查询工具内置对照表，依据原版各员工槽模板的 FillFn（`X2StrategyElement_DefaultStaffSlots`、`X2StrategyElement_XpackStaffSlots`、`X2StrategyElement_DLC_Day90StaffSlots`），具体数值在游戏配置文件里，由读取方自己查 |
| `B_MISSION` | 地球仪上每个可见任务一行：mission_id、mission、source_t、region、difficulty；expires_h 为剧透，`visibility=all` 时才有；expiring `=1` 表示地图图标标了"即将过期"；can_launch、locked、launch_block、rank_limit、squad_max、reward；doom 为 `DOOM_SOURCE` 进度格数；chosen / chosen_t 来自 `M_CHOSEN`；de / de_t 为游击任务可挡的黑暗事件，来自 `M_DARKEVENT`，秘密事件 de_t 为 `HIDDEN`；`selected=1` 对应 `BEGIN` 的 selected_mission |
| `B_COVERT` | 第一行 `kind=slot`：busy_action_id / busy / h 为进行中的隐秘行动和剩余小时，没有时为 `busy=none`；month_end_h；free_before_month_end_h 为行动结束到月末刷新间还剩几小时，这段时间现有行动还能选，标 `est=1`。之后每个列出的隐秘行动一行：action_id、action、action_t、faction、status、h、days、can_begin；min_rank 为 `CA_STAFF` 必需人员槽的最高军衔要求；reward、risks |
| `B_NET` | 联络信息：contacts；free 为剩余联络容量；intel；supplies；contact 为可联络地区，含名字、费用、情报不够时标"不够"、没容量时标"无容量"以及扫描天数；outpost 为可建中继站的地区；scanning 为正在扫描的地区和剩余小时；capacity_sources 为现有加容量的途径，含反抗军通讯没建、通讯工程师槽空着、额外通讯站没装、手牌里的义军崛起和"信号强化"隐秘行动 |
| `B_SCAN` | 地球仪扫描栏每个地点一行，来自 `SCAN_SITE` 且顺序同导出：site_id、kind、name、continent；各类专属字段包括传闻的 poi_t、reward、reward_t 及 `visibility=all` 时的剧透 reward_amount，补给空投点的 supplies、next_supplies、scans_done、scans_total，黑市的 `open=1`，派系总部的 faction_id、faction_t、mode、mode_t（未遇派系只有 faction_id 和 `known=0`），以及 mod 扫描点的 class；扫描进度 scan_h、scan_days、pct，均取 `SCAN_SITE` 原值，含义见那里；复仇者号停在这里时标 `here=1`，由 `AVENGER` 的 at_id 得出。扫描完成和传闻消失时间见 `B_CLOCK` |
| `B_BM` | 黑市一行，字段均为 `BLACK_MARKET` 原值：site_id；state 取 `hidden` / `needs_scan` / `open` / `closed`；`new_goods=1`；buy_discount_pct；sell_bonus_pct。位置和扫描进度见 kind=black_market 的 `B_SCAN` 行。货物和价格不在概览里，用 `get black_market` 查；黑市最早出现时间见 `B_CLOCK`（剧透） |
| `B_DOOM` | 化身计划：doom（当前/上限）；lose_timer；meter_hidden；accelerating 取自 `AVATAR.accelerating`；fortress 为要塞进度格数；facilities 为各外星设施合计；new_facility_weeks；retaliation_weeks；remove_doom_actions 为"延缓化身进度"隐秘行动，格式 action_id:status；命令槽有"破坏行动"卡时标 `sabotage_card=1` |
| `B_DOOM_SRC` | 每个化身进度来源一行：mission_id、source_t、region、doom、can_launch、locked。任务锁着且所在地区未联络时，另按规则推算最便宜联络路径并标 `est=1`：path 为依次要联络的地区和情报费用；intel 为合计费用；contacts_needed 为所需联络容量；contacts_free 为剩余容量。推算规则依据原版 `XComGameState_WorldRegion` 的 `GetContactCostAmount`、`GetLinkCountToOutpost`、`Lock`：联络费用 = 单连接价 × 该地区到最近中继站（起始地区算中继站）的连接数，无路径按 5 个连接算，且只能联络与已联络地区相邻的地区。地图给了费用的地区直接用原值；其他地区的单价取"地图联络费用 ÷ 到中继站连接数"的众数（多地区时取最常见值），因此难度和天选者地盘加价等无法算入的部分会有偏差。正在扫描联络的地区按已联络算，不算一步；不要情报的新联络仍算一步并占一点容量；信号弹生效时，即 `RES_NETWORK` 有 `free_contact=1` 时，地图上的联络费用都是 0，但只有第一次联络免费，所以这个 0 只算路径第一步，不用来推单价；推不出费用的地区绕开，按其余地区找路；仍到不了时输出 `path=unknown` |
| `B_CHOSEN` | 每个天选者一行。没遇到的只有 chosen_id 和 `known=0`。已知天选者输出：chosen、class、chosen_t、defeated；knowledge 为含本月增长的情报条；level 为情报条等级，依据 `MaxScoreAtKnowledgeLevel` 分为 0-24 开始、25-49 破坏者、50-74 哨兵、75-99 收藏家、100 突袭者；next_level 为下一级名和门槛；to_next 为还差几点；month_end 为月末已见面天选者保底 +4 后的值和等级，跨级时括号里写新等级效果，标 `est=1`，未计入"每月最多升一级"上限（导出无月初等级），也未计入本月"报复行动"触发的 +15；action 取自 `CHOSEN.action`，action_t 取自 `CHOSEN.action_t`；counter 标 `可挡`（报复行动、破坏行动、复仇者号突袭等定时行动，宿敌派系"反击天选者活动"在触发前开始即可取消）或 `挡不了`（训练、黑暗事件），依据原版 `X2StrategyElement_DefaultCovertActions.OnCancelChosenActivityStarted` 只取消用计时器 `bActionUsesTimer` 且未触发的行动，具体哪些用计时器看配置，由读取方自查；counter_actions 为宿敌派系"反击天选者活动"列表（action_id:status），行动可挡却没有时为 `none`；hunt_stage；hunt_actions 为宿敌派系狩猎行动（action_id:第几步:status:军衔要求:小时）；stronghold 为要塞任务的 id、can_launch、locked；captured 为被俘人数；captured_ids 为被俘士兵 id，取自 `SOLDIER.captor_id`。另有一行 `kind=rescue`：rescue_actions 为营救隐秘行动，captured_ids 格式 id:captor_t |
| `B_DARK` | 准备中和进行中的黑暗事件，一个一行：de_id、list、de、de_t；秘密事件标 `secret=1` 并带 reveal_cost，只有秘密标题和揭示费用；天选者打出的标 `chosen=1` |
| `B_ORDERS` | 命令卡槽有空或手牌有卡时输出：empty_slots；hand 为手牌卡名 |
| `B_SCHEM` | 工程部可买的一次性图纸，即 `BUILD` 里 `one_time=1` 且 item_t 以 `_Schematic` 结尾的项：item、item_t、cost、afford、can_build、req。图纸升级哪些装备不推断，由读取方自查 |
| `B_GEAR` | 士兵当前装备汇总，slot 为 `primary`（主武器）、`secondary`（副武器）、`armor`（护甲）各一行：items 格式 `item_t:士兵 id 空格分隔`，按人数从多到少，分号分隔 |
| `B_GTS` | 游击战术学院没买的项目，一项一行：unlock、unlock_t、cost、can_buy、req；限兵种的另有 classes_t 和 soldiers_of_class（兵营里这些兵种的人数）。学院没建时只有一行 `status=no_facility` |
| `B_SQUAD` | 出击人数：max 为小队上限，`max_from=gts` 时等于 4 加已买的小队规模 I/II，其他情况取任务里最大的 squad_max；soldiers 为兵营人数；ready 为 `SOLDIER` 里 can_deploy=1 的人数（疲惫、受伤的 SPARK、灵能训练中的都算在内，隐患看主力名单）；can_deploy=0 的人按 hq_status 和 mental_t 分为 shaken / injured / covert / training / on_mission / other，先看 hq_status（治疗中算 injured，隐秘行动和训练同理），待命状态里动摇的算 shaken，其余算 other |
| `B_UNAVAIL` | can_deploy=0 的士兵，一人一行，按主力名单顺序：id、name、rank、class；why 同 `B_SQUAD` 分类；status、status_n、status_unit（恢复天数等）；mental、will |
| `B_PROMO` | 能晋升或本军衔还没选技能的士兵：id、name、rank、class、`can_rank_up=1`、`perk_available=1` |
| `B_BOND` | 可结成或升级羁绊的一对，来自 `S_COHESION` 的 `ready=1`：id、name、mate_id、mate、next_level。升 2、3 级要在训练中心训练 |
| `B_PSI` | 灵能实验室。没建时只有一行 `kind=lab` 和 `status=no_facility`。已建时：每个士兵槽一行 `kind=slot`，含 room_id、slot、state（empty / busy / locked）、unit_id、unit；能进槽的人一人一行：`kind=psi_op` 为灵能兵，training / training_t / training_h / training_paused 为进行中训练（来自 `S_PSI_TRAIN`），next 为下次训练界面列出的技能，格式 `显示名(模板名,rank 层,天数d)`，取自 `S_PSI_NEXT`，没有时为 `none`；`kind=rookie` 为没晋升过的新兵，只有他们能转灵能 |
| `B_UPGRADE` | 武器配件，配件属于武器，换人时跟着武器走。`kind=summary`：idle 为仓库闲置配件总数，modular_weapons，reuse_upgrades（替换下的配件回仓库）。`kind=idle`：仓库每种配件的 item、item_t、qty。`kind=open_slot`：还有空配件槽的武器，只列士兵主武器（owner_id、owner），仓库武器不能改装所以不列，字段有 item、item_t、upg（已装/槽数） |
| `B_PCS` | 神经芯片。`kind=summary`：idle 为仓库闲置芯片总数，reuse_pcs（拆下的芯片回仓库）。`kind=idle`：仓库每种芯片。`kind=open_slot`：主力（主力名单前 top 名）里芯片槽没满的人，字段有 id、name、rank、pcs（已装/槽数） |
| `B_MISSING` | 导出里没有的数据，一项一行：item、what、need。need 目前都是 `导出里没有`，表示这份导出碰巧缺项，例如没有 `month_end_h` 且事件列表也没空投补给时的月末、缺 scan_sites 段，或缺 `BLACK_MARKET`（black_market 段 `status=missing` 时 what 会注明取不到黑市状态） |

### 注册 MCP 服务器

需要 [uv](https://docs.astral.sh/uv/)。`xse_mcp.py` 开头按 PEP 723 写了依赖，要求 MCP 官方 Python SDK 2.x 和 Python 3.11+，`uv run` 会自动配好环境。日志位置规则同上，可通过 `env` 设 `XSE_LOG_DIR`。

Claude Code：

```
claude mcp add --scope user xse -- uv run <仓库目录>\tools\xse_mcp.py
```

Claude 桌面应用：在 `claude_desktop_config.json` 的 `mcpServers` 里加一项，改完后完全退出再重启。桌面应用不一定继承命令行的 `PATH`，`command` 请写 `uv.exe` 的完整路径，可在命令行用 `where.exe uv` 查到：

```json
"xse": { "command": "<uv.exe 的完整路径>", "args": ["run", "<仓库目录>\\tools\\xse_mcp.py"] }
```

## 只读保证

- 不覆盖原版类，不用会改状态的事件监听，也不创建或提交 `XComGameState`。
- 不调用会掷随机数或写缓存的函数。例如影子室数据只在游戏缓存过之后才读取。
- 威胁：从不导出秘密黑暗事件背后的模板、未揭示的天选者优缺点和天选者等级。倒计时周数与黑暗事件界面共用同一公式。化身进度计时器（`AVATAR` 的 facility_doom_h 和 fortress_doom_h）标为剧透：只读游戏存着的到点时间，不调用会掷随机数的 `GetFacilityDoomHours`，也不导出游戏预先掷好的下次加格数 `NextFortressDoomToAdd`。
- 隐秘行动和抵抗命令：不调用 `XComGameState_CovertAction.CanActionBeDisplayed()`，因为它可能调用工程师、科学家奖励检查，而这些检查会掷随机数。导出器重写了这个判断，只调用 7 个已确认只读的原版奖励检查：势力影响力、揭示 / 解锁要塞、取消天选者行动、减少化身进度、寻找势力 ×2。也不调用会建临时游戏状态的 `StrategyCard.CanBeRemoved()`。隐秘行动风险只导出界面显示的等级文字，不导出预先掷好的结果或具体概率。
- 设施：不调用会建临时游戏状态的 `Room.GetLootString`、`Room.GetEstimatedClearHours` 和 `XComHQ.GetFacilityBuildEstimateString`。战利品和时间均按房间存着的数值重新计算。
- 扫描点和黑市：不调用掷派系总部扫描情报数的 `Haven.GetScanIntelReward`，也不调用会掷价格或改货物并提交的黑市函数 `UpdateBuyPrices`、`GetItemPrice`、`UpdateTechRushItems`、`UpdateHuntChosenItems`。只读黑市存好的货物和价格表，见上文"黑市货物"。
- 从不调用 `XComHQ.GetAvailableTechsForResearch()`：科研树耗尽时它会随机抽一个突破科研并提交游戏状态。导出器复刻了它的筛选逻辑，并去掉了这个分支。

