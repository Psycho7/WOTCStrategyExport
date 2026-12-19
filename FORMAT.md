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

自动导出由下表中的界面触发：界面打开（`open`）或重新获得焦点（`focus`）时启动一个 0.75 秒的计时器，期间再有触发就重新计时，到点时导出一次。判断按表的顺序，子类按父类算，表里单列的子类先判断。

| 界面 | 短名 | 触发的事件 |
|---|---|---|
| 复仇者号主界面（`UIFacilityGrid`） | `avenger` | open、focus |
| 地球仪（`UIStrategyMap`） | `geoscape` | open、focus |
| 任务界面（`UIMission` 及其子类） | `mission_screen` | open、focus |
| 编队界面（`UISquadSelect`） | `squad_select` | open、focus |
| 选择研究（`UIChooseResearch`，不含它的三个子类：研究档案、影子室档案、图纸档案） | `choose_research` | open（focus 见下） |
| 选择试验场项目（`UIChooseProject`） | `choose_project` | 同上 |
| 抵抗报告（`UIResistanceReport`） | `resistance_report` | 同上 |
| 抵抗命令（`UIStrategyPolicy`） | `resistance_orders` | 同上 |
| 隐秘行动（`UICovertActions`） | `covert_actions` | 同上 |
| 英雄晋升（`UIArmory_PromotionHero`，派系英雄，以及训练中心里打开的晋升界面） | `promotion_hero` | 同上 |
| 灵能兵晋升（`UIArmory_PromotionPsiOp`） | `promotion_psi` | 同上 |
| 晋升（`UIArmory_Promotion`，不含上面两种） | `promotion` | 同上 |
| 黑市购买（`UIBlackMarket_Buy`） | `black_market_buy` | 同上 |
| 黑市出售（`UIBlackMarket_Sell`） | `black_market_sell` | 同上 |
| 游击战术学院（`UIOfficerTrainingSchool`） | `gts` | 同上 |

控制台命令 `XSEExport`（需要 `-allowconsole`）总是立即导出，`trigger=console`。

### 计时器到点时

1. 取这时最上层的界面（游戏界面栈的栈顶）。
2. 最上层的界面不在表里（比如弹窗 `UIAlert`、研究报告 `UIResearchReport`、对话框）：不导出，输出 `SKIP|trigger=<t>|reason=not_on_trigger_screen|screen=<类名>`。`trigger` 是最后一次启动计时器的事件：发出事件的界面的短名加 `_open` 或 `_focus`。弹窗关掉后，如果下面是上表里的界面，它重新获得焦点时会再触发一次。下面不是表里的界面时不会再触发：例如研究完成时没有可选的研究，研究所就不会打开选择研究界面，关掉研究报告后停在研究所主界面，离开研究所之前不会再导出。
3. 最上层的界面在表里：`trigger` 取最上层界面的短名，加上最后一次启动计时器的事件类型（`_open` 或 `_focus`）。然后按下面的规则去重，不跳过就导出，`BEGIN` 带 `screen`。

所以 `trigger` 说明的是导出时玩家停在哪个界面，不一定是发出事件的那个界面。例如月初报告是一页接一页的：每关掉一页，地球仪重新获得焦点，游戏随即打开下一页。天选者活动、黑暗事件两页不在表里，到点时输出 `SKIP|trigger=geoscape_focus|reason=not_on_trigger_screen`。到了抵抗命令这一页，它的 open 事件在地球仪重新获得焦点之后才到，记成 `resistance_orders_open`；如果新命令卡的弹窗盖在上面，就先 SKIP，关掉弹窗后再记 `resistance_orders_focus`。

`trigger` 的取值：`console`，或者上表的短名加 `_open` / `_focus`。

### 决策界面的 focus

上表从选择研究开始的 11 个界面只在打开时触发，重新获得焦点时一般不触发。例外：上一次计时器到点的结果是 `not_on_trigger_screen` 时，它们的 focus 也启动计时器，这时 `trigger` 是 `<短名>_focus`。

原因是这些界面打开时常被游戏自己推出的界面盖住：研究完成后去研究所，选择研究上面压着研究报告和解锁弹窗；晋升、抵抗命令、隐秘行动打开时也可能弹出新兵种、新命令卡或教程弹窗。打开的那次计时器到点时最上层是弹窗，只能跳过；等弹窗关掉，界面收到的只有 focus。如果这个 focus 也不触发，玩家停在这些界面上时就一直不会导出。

### 去重

如果 `load` 和游戏状态的 history 序号都和上一次自动导出时相同，就跳过。控制台命令总是导出，也不影响这个判断。

### SKIP

没有导出时输出一行 `SKIP`。它不在 `BEGIN` / `END` 块里，有三种：

- `SKIP|trigger=<t>|reason=not_on_trigger_screen|screen=<类名>`：计时器到点时最上层的界面不在上表里，见上文。`screen` 取不到时为空。
- `SKIP|trigger=<t>|reason=unchanged|load=<n>|history=<h>`：自动导出时 `load` 和 history 序号都和上一次自动导出相同。
- `SKIP|trigger=<t>|reason=not_in_strategy`：导出时不在战略层（取不到 `HQPRES` 或 XCOM 总部）。自动导出和控制台导出都可能输出这一种。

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
| 晋升（三种） | 打开之前，游戏先给能晋升的士兵完成晋升（随机分配兵种、技能等）并提交 |

一般情况下，这些提交都在本 mod 收到 open 或 focus 之前完成，导出又在那之后至少 0.75 秒，所以导出看到的是提交之后的状态。抵抗命令和隐秘行动是例外：它们在界面自己的 OnInit 里提交，而 OnInit 要等界面加载完才发出。在月初报告这类流程里，地球仪先重新获得焦点，游戏才推入这两个界面；如果界面加载超过 0.75 秒，可能先导出一次 `_focus`（在提交之前），再导出一次 `_open`（在提交之后）。因为 history 序号变了，这种导出不会被去重跳过，日志里会有两份导出，查询工具读后一份。

进入战术地图时（战术界面 `UITacticalHUD` 初始化）只输出一行 `PHASE`，不做完整导出，见下文"战役和时间线"。

## 输出格式

Launch.log 中每行形如 `[时间] XSE: XSE|<记录类型>|key=value|key=value...`。

显示名的转义规则：非 ASCII 字符转成 `\uXXXX`，`\` 转成 `\\`，`|` 转成 `\u007C`，`=` 转成 `\u003D`，换行转成 `\n`，其他控制字符（码位小于 32）和 DEL（127）也转成 `\uXXXX`，CR 直接丢掉。HTML 和颜色标签会被去掉。模板名（`*_t=`）从不转义。显示名都按这个规则转义，只有 `ENCTEST` 的 `raw` 例外。

标"界面不显示"的字段是游戏界面上看不到、或者可能比界面多的信息，旁边写了和界面的差别。其中游戏随机掷出、界面又不显示的具体值另标"剧透"（例如新兵的意志，开局时掷出的大陆加成），查询工具默认不返回，见"查询工具"的 visibility。按固定规则能推出来的（过多久发生、满足什么条件就发生什么、计数器、配置常量）老玩家或看攻略能知道，不算剧透，只标"界面不显示"。

| 记录 | 含义 |
|---|---|
| `BEGIN` | `v` 格式版本，`seq` 本进程内的序号，`trigger`（见上文"触发"），`screen` 导出时最上层界面的类名（不含包名，如 `UIChooseResearch`；控制台导出也有，取不到时为空），`date` 游戏内日期时间（`YYYY-MM-DDTHH:MM`，取不到时为 `unknown`；是游戏内部的 GMT 时间，和界面不同：复仇者号上的时钟和存档名显示的是复仇者号所在地的当地时间，两者差一个随位置而定的时差），`history` history 序号，`realtime` 真实时间秒数（`WorldInfo.RealTimeSeconds` 取整，游戏暂停时也在走；每次加载地图后从 0 开始，读档、从战术层回来时都实测如此），`load`、`load_kind`、`rewind`、`campaign_changed`；导出时最上层是任务界面或编队界面时另有 `selected_mission`。见下文"战役和时间线" |
| `CAMPAIGN` | 战役的开局设置，每次导出都有，紧跟 `BEGIN`。字段见下文"战役和时间线"。取不到战役设置时只有 `campaign=`（空）和 `status=missing` |
| `ENCTEST` | 编码自检：`raw` 是原文，故意不转义，用来检查 Launch.log 的编码，读取方看到乱码是正常的；`esc` 是同一个字符串转义后的结果。字符串取第一个士兵的兵种名；没有士兵、或第一个士兵没有兵种时，两个都为空 |
| `SECTION` | `name`、`count`（这一段实际输出的计入行数，见下文"段和计数"）。试验场没建、取不到外星总部或黑市时另有 `status`，`count=0`；其他段没有内容时只有 `count=0` |
| `RESOURCES` | supplies、monthly_supplies（顶部栏显示的月收入，取得到抵抗总部时才有）、intel、alloys、elerium、elerium_cores、ability_points、scientists、engineers、contacts 当前/上限（研究抵抗通讯后才有）、power 已用/产出、power_state；以下 4 个是 0/1：modular_weapons（研究了模块化武器，军械库的"武器改装"能用）、reuse_upgrades（替换下的武器配件回到仓库，不再销毁）、reuse_pcs（拆下的芯片回到仓库，不再销毁；芯片槽已满也能进芯片界面替换）、can_cure_traits（建了高级作战中心，负面特质可以靠完美任务自然痊愈）。后三个界面不直接显示：前两个由突破科研决定（`R_DONE` 里能看到），只在替换时不再弹"会被销毁"的确认框 |
| `INV` | 仓库物品：item、item_t、qty（未改装的无限物品为 `inf`）、cat（ItemCat）、weapon_cat（武器才有）、tier、`infinite=1`、`modified=1`，改装过并装了配件的另有 upgrades、upgrades_t。能装配件的武器另有 upg_slots（配件槽总数）和 upg_used（已装配件数），界面不显示：仓库里的武器要装到士兵身上才看得到，数值就是装上后改装界面显示的。筛选规则和仓库界面一样（HideInInventory、HideIfResearched、HideIfPurchased）；无限物品仓库界面不显示，但这里会导出 |
| `SOLDIER` | id、name、nick、rank/rank_n、class/class_t、char_t、status/status_n/status_unit（界面上显示的状态）、hq_status、mental/mental_t、will 当前/上限、hp 当前/上限、aim、mob、def、dodge、hack、psi、armor（护甲），这些都不含装备和技能给的加成：士兵面板上显示的是"值 + 技能加成"，后面再接装备加成"+N"，两种加成分别输出为 `<属性>_abil` 和 `<属性>_gear`（属性是 will、aim、hp、mob、hack、armor、dodge、psi，非 0 时才有；psi 的两项只有灵能兵有，和面板一样；def 界面不显示：面板上没有防御这一项），例如面板上的"生命值 11+4"是 `hp=11/11|hp_gear=4`、in_squad（在 XCOM 总部的小队名单里。编队界面之外，它表示"上一次出击的小队里还能出任务的人"，见下文"战役和时间线"）、util_slots（通用物品格数，0 时军械库不显示这一栏，如死神）、util_used（已占的通用物品格，不算不占格的物品，如骇客手环）、`grenade_slot=1`、`ammo_slot=1`、`heavy_slot=1`（有手雷、弹药、重武器槽）、pcs_slots（芯片格数，在"神经芯片植入"界面里；已装的芯片是 `slot=eInvSlot_CombatSim` 的 `S_ITEM`）、comint / comint_t（战斗智力）、ap（个人能力点）；不用意志的单位（如 SPARK）没有这三项。普通兵种在训练中心建成前 ap 换成 ap_hidden（界面不显示：兵营显示"??"）。`can_rank_up=1`（可以升军衔）、`perk_available=1`（本军衔还没选技能），界面不显示：界面上只有一个晋升图标，两者之一为 1 时显示；perk_available 是否已选按 `S_ABIL` 判断，见 `S_PERK`。被俘的士兵也输出，排在兵营士兵之后：`captured=1`（界面不显示：兵营不列出被俘士兵，这一行的属性、技能和装备是被俘时的，玩家被俘前在界面上见过，不算剧透；status、hq_status 也停在被俘前，如"可供使用"，以 `captured=1` 为准）、captor / captor_t（天选者的名字和模板名；被 ADVENT 俘虏的为空和 `None`）、captor_id（天选者，对应 `CHOSEN` 的 chosen_id，ADVENT 没有）、rescue_action_id（奖励是救回这个士兵的隐秘行动，对应 `COVERT`）、rescue_mission_id（奖励是救回这个士兵的任务，对应 `MISSION`）。被俘士兵来自每个天选者的俘虏名单、ADVENT 的俘虏名单，以及已经被游戏挪作某个可见任务奖励的 ADVENT 俘虏；他们不参与 `S_COHESION`（只输出两人都在兵营里的对） |
| `S_BOND` | 当前羁绊：id（士兵）、mate、mate_id、level |
| `S_BOND_AVAIL` | 可以建立的羁绊：id（士兵）、mate、mate_id、next_level。游戏只在一对士兵中的一方记"可以结羁绊"，所以通常只有其中一人有这一行，另一人身上没有反向的记录；要知道某个士兵能和谁结羁绊，两个方向都要找（`id` 或 `mate_id` 是他）。`S_COHESION` 的 `ready=1` 也表示这一对可以结成或升级羁绊，按游戏的判断函数现算，不分哪一方 |
| `S_COHESION` | 羁绊进度，每对士兵一行，挂在 id 较小的那个士兵下：id、mate_id（两人都在本次导出的士兵里）、mate、level（当前羁绊等级，0 = 未结）、cohesion（凝聚力）、threshold（下一级的门槛，满级时没有）、compat（契合度原始值）、compat_label（羁绊界面上的契合度文字，如"高 (6.2)"）、`ready=1`（可以结成或升级羁绊，和羁绊界面"创造羁绊"按钮同一个判断；升 2、3 级还要在康复中心训练）。只输出两种对：已结羁绊的两人；两人都没有羁绊，且凝聚力大于 0 或 `ready=1`。cohesion、threshold、compat 界面不显示：羁绊界面只有进度条（cohesion / threshold）和一位小数的契合度。涨分规则见下文"羁绊进度" |
| `S_ABIL` | 已获得的技能：id（士兵）、abil、abil_t |
| `S_TRAIT` | 性格特质：id（士兵）、trait、trait_t、desc、`positive=1`（正面特质；原版不会给）。军械库特质列表里的全部条目。新兵（rank_n=0）的特质列表界面不显示。负面特质另有 perfect_missions（带着这个特质经历的完美任务数，用于自然痊愈；界面不显示。游戏在完美任务结束时给所有活着、没被俘的士兵都加 1，不只是出击的） |
| `S_TRAIT_PENDING` | 整条是剧透：任务中满足了条件、还没获得的特质，任务后获得负面特质时先从这些里抽。id（士兵）、trait、trait_t、desc、`positive=1` |
| `S_PERK` | 晋升树里还没学的技能，晋升界面或训练中心能看到的格子：id（士兵）、rank_n（这一格的军衔，同 `SOLDIER` 的 rank_n，1 = 列兵）、branch（第几行，从 0 开始）、abil、abil_t、ap_cost（英雄晋升界面和训练中心的价格）、can_buy（军衔已到、个人加共享 AP 够、前置技能已学；普通兵种没有训练中心、或兵种进不了训练中心时，只有本级免费的 branch 0、1 算能选）；前置技能没学全时另有 prereq、prereq_t（缺的前置技能，逗号分隔）。ap_cost 界面不显示：普通兵种只在训练中心看得到价格。是否已学按 `S_ABIL`（已获得的技能）判断；原版用 native 的 `HasSoldierAbility`，还会算上装备等给的同名技能，两者可能不同。can_buy 不管士兵是否在隐秘行动中（训练中心里这时选不了）。随机掷出的格子另有 `rolled=1`（界面不显示：界面上看得到这个技能，但不区分是不是随机来的。判断方法见 `S_PERK_ROLLED`）。灵能兵不输出，见 `S_PSI_NEXT` |
| `S_PSI_TRAIN` | 灵能实验室里进行中或暂停的训练（新兵转灵能兵也算）：id（士兵）、abil、abil_t（新兵转灵能兵时为空和 `None`，学哪个技能要转完才定）、rank_n、branch（技能在晋升树里的位置，同 `S_PERK`）、时间字段（没有进度时 `paused=1`） |
| `S_PSI_NEXT` | 灵能兵下一次在灵能实验室选技能时界面列出的技能（`UIChoosePsiAbility`，最多 3 个）：id（士兵）、pos（界面上的顺序，从上往下）、abil、abil_t、rank_n、branch、时间字段（按当前灵能实验室的速度算的训练时间：基础天数 + 每高出当前军衔一级加一段，工程师槽有人时减半；界面不显示 hours，界面上是天数）。取法：晋升二等兵时游戏把全部灵能技能洗成一个固定顺序，界面按这个顺序取前 3 个还没学的，缺前置技能的换成前置技能，再按技能层级重新排列（照搬 `SortAbilitiesByRank`，同层的顺序也和界面一致）。是否已学按 `S_ABIL` 判断（原版用 native 的 `HasSoldierAbility`）。正在训练时，按"这次训练完成、并升一级"推算下一次的列表，另有 `after_training=1`（界面不显示：训练期间打不开这个界面）。暂停的训练是界面唯一的选项，只输出它一行，`resume=1`，时间是剩余时间 |
| `S_PSI_HIDDEN` | 整条是剧透：上面那个顺序里排在前 3 个之后、还没学的技能，按原顺序列出（不换成前置技能）。字段同 `S_PSI_NEXT`，pos 接着往下数，按原顺序不重排。以后每次实际列出哪 3 个，还取决于玩家之前选了什么 |
| `S_PERK_HIDDEN` | 整条界面不显示：晋升树里界面上看不到、按兵种配置固定的未学技能，主要是军衔还没到的格子（界面显示"???"）。兵种配置是固定的，查攻略就能知道，不算剧透。字段同 `S_PERK` |
| `S_PERK_ROLLED` | 整条是剧透：晋升树里界面上看不到、随机掷出的未学技能。字段同 `S_PERK`。包括英雄 XCOM 技能那一行（配置里是随机牌组 `RandomDeckName` 的格子）军衔还没到的格子；还有普通兵种的训练中心技能，就是游戏给普通兵种在固定格后面追加的跨兵种技能（`RollForTrainingCenterAbilities`，branch 2 起），没有训练中心、或兵种进不了训练中心时这些格子都看不到，有训练中心时军衔还没到的看不到。判断方法：格子的 branch 超出兵种配置这一级的格子数，或者配置的格子是随机牌组，或者技能和配置的不一样，就是随机格子。已学的随机格子只在 `S_ABIL` 里；看得到的随机格子是 `S_PERK` 带 `rolled=1` |
| `S_ITEM` | 已装备物品：id（士兵）、slot、item、item_t（外观用的副手物品 `item` 为空）；能装配件的武器另有 upg_slots（配件槽总数）、upg_used（已装配件数，可能大于 upg_slots，多出的在界面上是锁住的）；装了配件的另有 upgrades、upgrades_t。界面不显示的物品也会输出，例如人人自带的骇客手环（`XPad`，在通用物品格）、外星猎人战斧附带的飞斧（`slot=eInvSlot_TertiaryWeapon`）：军械库里看不到它们，XPad 也不占通用物品格（不计入 util_used） |
| `STAFF` | 工程师或科学家：id、name、type、char_t、skill、status（`available` / `busy`，和员工槽下拉列表的判断相同）+ status_text（界面上的文字）、location 和 slot_t（分配了员工槽时才有）、room_id（对应 `ROOM`，能找到房间时才有），沈和泰根标 `head=1`（他们不在人员列表里，也不能指派，忽略其 status），`injured=1` |
| `MISSION` | 只导出地球仪上可见的任务（`Available`）：id、source、source_t、mission、mission_t、op、region、region_t、difficulty（文字）、reward、can_launch（任务界面上能点"执行任务"：没有被锁定，也满足任务来源和情境的出击条件）；任务界面显示"任务已锁定"时另有 `locked=1`；会过期的另有 expires_h（剧透：还有几小时过期。过期时间是任务出现时随机掷出的，界面只显示下面的"即将过期"标记），地图图标上有"即将过期"标记时另有 `expiring=1`（剩不到 `MissionAboutToExpireHours` 小时，原版是 24），有不能出击的原因时另有 launch_block，有军衔限制时另有 rank_limit，限定人数时另有 max_soldiers；squad_max（出击人数上限。界面不显示：进编队界面才看得到，编队界面最多画 6 个格子；任务来源隐藏情境时，减员情境也会反映在这里） |
| `M_REWARD` | id（任务）、reward、reward_t |
| `M_SITREP` | id（任务）、sitrep、sitrep_t、negative、desc。任务来源隐藏情境时，任务有情境就只输出一行 id + `hidden=1`（界面不显示：任务界面上不显示情境，也看不出有没有） |
| `M_DARKEVENT` | 可反制的黑暗事件：id（任务）、hidden（0/1）、de、de_t、pre（游击任务界面上的黑暗事件文字）；不隐藏的另有 summary。隐藏的：`hidden=1`、`de_t=HIDDEN`，de 为界面上的秘密标题 |
| `M_CHOSEN` | 控制该地区的天选者：id、chosen（名字）、class（兵种称号）、chosen_t。只在天选者已处于活动状态、遇到过 XCOM 且未被击败时输出（和任务界面规则相同） |
| `M_ENEMIES` | 影子室信息：id、status（`no_shadow_chamber` / `not_cached` = 游戏还没生成这个任务的影子室数据，先打开那个任务的界面 / `ok`）。`ok` 时另有：shadow_count、shadow_crew（影子室面板上显示的两段文字：敌人数量、敌人类型列表，没见过的类型显示为"未知"）、count（敌人数量，通常和 shadow_count 相同，可能和面板不同）、types / types_t（导出时 XCOM 已见过的类型，界面不显示：可能比面板上显示了名字的多）、unknown_types（导出时还没见过的类型数）、cached_fl（界面不显示：写缓存时的原力等级，即外星人的整体强度）、cached_al（界面不显示：生成敌人阵容用的内部难度。它不等于 `MISSION` 的 `difficulty`：多了战役难度修正，有上限，"武力展示"生效时再加 1）。cached_fl、cached_al 都是写缓存那一刻的值，和同一行的类型、数量出自同一份缓存，按固定规则算出，不算剧透。剧透：count、types、types_t、unknown_types。见下文"影子室数据" |
| `RESEARCH` | science（含实验室加成的科研值；界面不显示，界面上只有据此算出的研究天数）、shadow_chamber 0/1；如果下次打开研究列表时游戏会随机抽突破科研，标 `tree_exhausted=1`（界面不显示，是导出器按游戏的筛选逻辑推算的：没有可研究的科研、没有存着的突破科研，并且有可抽的突破科研） |
| `R_PROJECT` | 进行中或暂停的研究：list（`labs`/`shadow`）、tech、tech_t、paused、hours/days/time、pct、flags |
| `R_AVAIL` | 研究列表中的一项（UIChooseResearch）：list（`labs` / `shadow`）、tech、tech_t、时间字段、费用字段、can_start、meets_req、req、paused、priority、tier、flags、summary。暂停的项目和已完成的非重复科研没有 meets_req 和 req，费用为空，`can_start=1` |
| `R_DONE` | 已完成的研究（研究档案）：tech、tech_t、times（可重复研究的次数，大于 1 时才有） |
| `PG` | 试验场：rate（界面不显示，界面上只有据此算出的天数）、discount_pct |
| `PG_QUEUE` | 试验场队列，按顺序：pos、tech、tech_t、时间字段（累计时间，和界面一致）、pct（只有第一项） |
| `PG_AVAIL` | 试验场项目列表中的一项（UIChooseProject），字段同 `R_AVAIL`，`list=proving_ground` |
| `ENGINEERING` | engineering（工程值；界面不显示）；"欢迎来到工程部"目标未完成时 `tutorial_lock=1` |
| `BUILD_QUEUE` | 进行中的物品制造项目（WOTC 里很少见）：item、item_t、时间字段 |
| `BUILD` | 工程部制造物品界面中的一项：tab（weapon/armor/misc）、item、item_t、cat、tier、owned（仓库 + 已装备）、时间字段、费用字段、eng_discount_pct（有工程折扣时才有）、can_build、req、`priority=1`、`one_time=1` |
| `AVENGER` | construction_rate（界面不显示，界面上只有据此算出的天数）、power 已用/产出；下一次挖掘是瞬间完成时 `instant_excavation=1`；at_id、at_kind（复仇者号停在哪里或正在哪里扫描，`XComHQ.CurrentLocation`；at_kind 取值同 `SCAN_SITE` 的 kind，另有 `haven`（不属于派系的据点，如开局地区）、`region`、`mission`；at_id 是 `SCAN_SITE` 的 site_id、`REGION` 的 region_id 或 `MISSION` 的 id，`haven` 时不对应任何记录；取不到时没有这两项） |
| `ROOM` | 复仇者号每个房间一行，按 `map`（MapIndex）排序：room_id、map、row（格子行，0 = 最上面）、col（格子列，0 = 最左；核心设施没有）、state（`core` / `facility` / `under_construction` / `clearing` / `locked` / `feature` / `empty` / `tutorial_locked`，和设施格一致）、facility、facility_t、power（设施产出，负数 = 消耗；这三项有设施时才有）、upkeep（有维护费时才有；建造中的不输出，和设施列表一致）、queue（设施格上的状态文字，state 是 `core` / `facility` 时才有）、`power_coil=1`、feature/feature_t（外星残骸等）、建造或挖掘的时间字段（没有进度时 `paused=1`）；`feature` 房间另有：clear（按钮文字）、费用字段、meets_req、req（meets_req=0 时才有）、loot/loot_t（和设施格一样，只在满足条件时显示）、build_slots、clear_hours/clear_days（按当前已分配的建造槽人数估算，至少 1 人） |
| `R_STAFF` | 员工槽：room_id、kind（`facility` / `build` = 挖掘或建造槽；建造中只用第一个，只输出它）、slot、type（engineer/scientist/soldier/other）、slot_t、`locked=1` / `empty=1` / unit、unit_id、`ghost=1`、skill（非士兵）、bonus（界面文字）。设施隐藏员工槽时 `ui_hidden=1`（界面不显示这些槽，这里照样导出） |
| `R_UPGRADE` | 设施升级：room_id、status（`installed` / `building` / `available`）、upgrade、upgrade_t；建造中的另有时间字段（没有进度时 `paused=1`）；可建的另有费用字段、power、has_power、upkeep、`already_installed=1`、can_build、req、时间字段、summary |
| `FAC_BUILD` | 建造设施列表中的一项：facility、facility_t、费用字段、power、has_power、upkeep、staff_req + has_staffing、can_build、req、时间字段（按未分配建造人员估算）、priority、unique、summary。电力检查按普通房间算：建在电力线圈房间里的设施不耗电 |
| `GTS_UNLOCK` | 游击战术学院界面里的一项，按模板顺序，不按界面的排序：unlock、unlock_t、`purchased=1`；没买的另有费用字段、can_buy（满足要求且买得起）、req；只适用于某些兵种的另有 classes_t（兵种模板名，逗号分隔）；summary。抵抗命令卡给的同类解锁不在这里 |
| `RES_NETWORK` | contacts（已用/上限，和联系容量检查的算法相同：正在联系的地区算已用）、contact_researched、outpost_researched、`instant_contacts=1`、`free_contact=1`、month_end_h（离月末还有几小时，即事件列表里"空投补给"那一项：月末发补给、刷新隐秘行动、新兵和黑市货物等；界面不显示小时数，事件列表上是天数） |
| `CONTINENT` | continent_id、continent、continent_t；地图显示大陆信息后（研究了无线电中继且有一个地区已解锁）另有：res_level（x/上限）、relays（x/上限）、bonus / bonus_t / bonus_summary（大陆加成卡，有卡时才有）、bonus_active。否则 `hidden=1`，有加成卡时另有 hidden_bonus / hidden_bonus_t / hidden_bonus_summary（剧透：加成卡开局就定了，地图还不显示） |
| `REGION` | region_id、region、region_t、continent_id、level（`locked` / `unlocked` / `contact` / `outpost`）、`res_hq=1`、linked（相邻地区的 region_id）。`unlocked` 及以上另有：supply（地图上显示的月收入）、chosen / chosen_t（控制该地区的天选者，只在地图显示时输出）、scan（正在进行的 `contact` / `outpost`）+ scan_hours / scan_days（scan_hours 界面不显示，扫描按钮上是天数），以及地图上提供的下一步：`next=contact` 或 `next=outpost`，带费用字段、next_days（`最少-最多`，0 = 瞬间）、supply_after；联系另有 has_capacity（抵抗通讯容量是否足够） |
| `FACTION` | faction_id；玩家还没揭示的势力只输出 `known=0`。已知的：`known=1`、faction、faction_t、faction_name、influence（文字）、influence_level（0-2）、order_slots；再提升影响力能解锁新槽位时 `next_slot_locked=1` |
| `R_ORDER` | 抵抗命令槽：column（`wild` 或 faction_t）、slot，然后是 card、card_t、card_faction_t、summary，或 `empty=1` |
| `R_HAND` | 手牌中的抵抗命令（未放入槽位）：card、card_t、card_faction_t、summary；取不到卡时 `empty=1` |
| `COVERT` | 隐秘行动界面列出的行动：action_id、status（`in_progress` / `available` / `blocked` = 另一个行动正在进行 / `influence_required` + req_influence）、faction、faction_t、objective（列表文字）、action、action_t、`new=1`、hours / days（进行中为剩余时间，否则为总时长；hours 界面不显示，界面上是天数）、`bond_bonus=1`、location、reward、reward_details（有奖励时才有）、费用字段（基础费用，通常为空）、can_begin（未开始的才有）、risks（`名称: 等级`，和界面一致，隐秘行动教程之后才有）+ risks_t（`Template:level`）、`ambush=1`。跳过了 mod 添加的奖励检查时 `availability_unchecked=1`（见下文） |
| `CA_STAFF` | 隐秘行动的人员槽：action_id、slot、`required=1` / `optional=1`（二选一）、`famous=1`、type、slot_t、unit + unit_id，或 `empty=1` + label（界面文字，含兵种和军衔要求）+ min_rank（大于 0 时才有）+ req_class_t（有兵种要求时才有），reward / reward_t（该槽位自己的奖励；槽位有奖励且行动没完成时才有） |
| `CA_COST` | 可选费用槽：action_id、slot、费用字段、`purchased=1`、reward / reward_t |
| `AVATAR` | doom（当前/上限，和进度条一致）、进度条出现之前 `meter_hidden=1`、lose_timer（`NdNhNm`，化身计划完成后才有）、new_facility_weeks 和 retaliation_weeks（黑暗事件界面标题栏的倒计时；0 = "即将"；只在界面显示时输出）、`accelerating=1`（化身计划加速中：有任务过期后，到下一次完成战术任务为止，所有化身计时都加快；界面不显示：只在任务过期时弹窗告知一次，之后没有标记）、facility_doom_h 和 fortress_doom_h（剧透：离下一格化身进度还有几小时。外星设施共用一个计时器，到点时游戏再选给哪座设施加；要塞另有一个。只在计时器运行时输出。读的是游戏存着的到点时间，之后开始或结束加速时游戏会重算） |
| `DOOM_SOURCE` | 带化身进度的可见任务图标（外星设施等）：mission_id（对应 `MISSION` 的 `id`）、source_t、region、doom |
| `DARK_EVENT` | de_id、list（`pending` = 准备中，`active` = 进行中）、de。秘密事件：`secret=1`，de 为秘密标题，另有揭示费用字段，其他一概不输出。其他事件：de_t、summary，天选者打出的标 `chosen=1` |
| `CHOSEN` | chosen_id；还没遇到的天选者只输出 `known=0`。已知的：`known=1`、chosen（名字）、nickname、class、chosen_t、`defeated=1`、knowledge_pct（情报条，含本月增长）、encounters、extracts、captured、action（本月行动，可能为空）、action_t（本月行动的模板名，如 `ChosenAction_Retribution`；没有行动时为 `None`）、hunt_stage（0-2 = 敌对势力影响力，3 = 要塞已可进攻）、rival_faction、rival_faction_t（有敌对势力时才有） |
| `CHOSEN_TRAIT` | chosen_id、kind（`strength` / `weakness`）、slot，然后是 trait、trait_t、desc，未揭示的为 `hidden=1` |
| `RULER` | 外星统治者（DLC_2"外星猎人"），只输出 XCOM 见过或击杀过的：ruler、ruler_t、seen（0/1，XCOM 见过这种敌人，和影子室显示名字还是"未知"同一个判断）、`defeated=1`（已击杀）。没装 DLC_2 时没有这一行。战略层界面不显示统治者，这是玩家在战术层见过的信息。逃跑、遭遇次数、剩余血量、在守哪个设施都不导出 |
| `EVENT` | 地球仪右侧的事件列表，按界面顺序：pos、text（界面文字）、kind（图标：`staff` / `science` / `engineer` / `construction` / `psi` / `resistance`，认不出的为 `other`）、hours（界面不显示，列表上是天数）；hours >= 0 时另有 days，否则为 `paused=1`（暂停）或 `prompt=1`（没有进行中的隐秘行动时的提示），界面显示"--"；进行中的隐秘行动另有 action_id（对应 `COVERT`）、action_t。其他项没有模板名：游戏的事件数据里没有，要看 `R_PROJECT`、`PG_QUEUE`、`ROOM` 等记录 |
| `RECRUIT` | 新兵池（招募界面的列表）：id、name、country / country_t（国籍，界面上是国旗）、费用字段（招募费用，每人相同）；will、hp（上限）、aim、mob、def、dodge、hack、psi、comint / comint_t（战斗智力）。招募界面只显示名字、国旗、背景和费用，这些属性都界面不显示，招募后才看得到。其中 will、comint、comint_t 是剧透（新兵生成时随机掷出）；其他属性在原版里是新兵的固定初始值，不算剧透 |
| `SCAN_SITE` | 地球仪上可以扫描的地点，一个一行：就是地球仪底部扫描栏列出的地点（`XComHQ.GetAvailableScanningSites`，按游戏内部顺序，不按扫描栏的排序），去掉地区（地区的联络、中继扫描在 `REGION` 里）。site_id、kind（`poi` = 传闻 / `supply_drop` = 补给空投点 / `black_market` = 黑市 / `faction_hq` = 派系总部 / `other` = mod 加的扫描点）、name、continent / continent_id（对应 `CONTINENT`）、扫描字段。复仇者号停在哪里看 `AVENGER` 的 at_id。扫描字段：scan_days（扫描按钮上的天数）、scan_h（剩余小时数，界面不显示）、pct（扫描进度条，0-100）。补给空投点的 scan_days 是游戏为它另算的整批补给的天数（`MinScanDays × NumScansPerCache − 已扫次数`，再乘扫描速率），不是 scan_h 换算的天数；scan_h 是当前这一次扫描剩下的小时数。各类另有：传闻：poi_t、reward（奖励类型，悬停提示里的文字）、reward_t（奖励模板名，逗号分隔）、reward_amount（剧透：奖励的具体数量或人员，扫描完成的弹窗里才显示）、despawn_h（剧透：复仇者号不在这里时，还有几小时消失。每次开始扫描都会重新掷；最小为 0；永不消失的传闻没有这一项）。补给空投点：supplies（剩余补给总数，和悬停提示一致）、next_supplies（下一次扫描完成时给多少）、scans_done、scans_total（这一批分几次给完，含已给的），后三项界面不显示，按固定规则算出。黑市：开着时 `open=1`，没有扫描字段；状态见 `BLACK_MARKET`。派系总部：faction_id（对应 `FACTION`）、faction_t、mode（扫描按钮上的模式文字）、mode_t（模式模板名）；派系总部的扫描是循环的：每扫满一轮就从头再来（`XComGameState_Haven.Update`）；"获得情报"模式下每轮给一次情报（数量随机），其他模式的加成在复仇者号停在那里时生效，扫满一轮什么也不给。所以派系总部的 scan_h 是离这一轮扫完还有几小时，pct 是这一轮的进度；地图上派系总部只显示模式文字，scan_days、pct 对派系总部界面不显示。还没遇到的派系的总部只输出 site_id、kind、faction_id、`known=0`。mod 加的扫描点另有 class（类名） |
| `BLACK_MARKET` | 黑市一行：site_id、state（`hidden` = 还没出现 / `needs_scan` = 出现了，要扫描才开放 / `open` / `closed` = 黑暗事件"关门大吉"让它关了）。黑市的位置和扫描进度在 kind=black_market 的 `SCAN_SITE` 里（`needs_scan` 和 `open` 时才有这一行），这里不重复；`new_goods=1`（开着，货物刷新后还没去看过，扫描栏的黑市图标上有提醒标记）；buy_discount_pct（"交易补偿"的购买折扣）、sell_bonus_pct（"台底交易"的卖价加成），大于 0 时才有，界面不显示，已计入价格。`hidden` 时另有 appear_h（剧透：还有几小时可以出现，最小为 0；游戏在那之后第一次刷出传闻时改为显示黑市，所以只是最早出现的时间） |
| `BM_BUY` | 黑市出售的货物，按游戏存的顺序：pos、name、kind（`item` = 物品 / `tech_rush` = 加速研究 / `personnel` = 人员 / `supplies` = 补给 / `chosen_info` = 天选者情报 / `mission` / `other`；原版不卖任务）、reward_t、target_t（物品、科技或人员的模板名，有时才有）、qty（物品才有）、费用字段（和购买界面的价格、能否买得起是同一个算法，已计入黑市的倍率和折扣）、`stale=1`、desc（购买界面上的说明）。界面不显示：要把复仇者号开到黑市才看得到。和界面可能不同的地方：打开购买界面时，游戏会按当前研究进度重算加速研究的价格、把它挪到列表末尾，并下架已经研究完或不能再加速的（导出时标 `stale=1`）和找到要塞后用不上的天选者情报（这一种不标） |
| `BM_BUY_HIDDEN` | 整条是剧透：玩家还没在任何界面上见过的黑市货物，字段同 `BM_BUY`。见下文"黑市货物" |
| `BM_SELL` | 黑市出售界面上能卖的物品：item、item_t、qty（仓库里的数量）、`interest=1`（黑市感兴趣的物品，价格加倍）、price（单价，和出售界面一致：已加"台底交易"的加成，并且不超过物品的补给造价）或 `price_pending=1`、batch（大于 1 时才有：实得补给 = price × 数量 ÷ batch）。顺序同出售界面：先是感兴趣的，再是其他已定价的，最后是还没定价的。还没定价的物品（价格表刷新后才进仓库的）没有 price，标 `price_pending=1`：打开出售界面时游戏才给它掷价格，导出不代算。界面不显示：要把复仇者号开到黑市才看得到 |
| `BM_SELL_HIDDEN` | 整条是剧透：玩家还没在任何界面上见过的收购价格，字段同 `BM_SELL` |
| `END` | `seq`（和本块 `BEGIN` 相同）、`lines` = 本次导出的行数（含 `BEGIN` 和 `END` 本身） |
| `SKIP` | 块外，见上文"触发" |
| `PHASE` | 块外，进入战术地图时的一行，见下文"战役和时间线" |

## 段和计数

每段先输出一行 `SECTION`，再输出这一段的记录。段的顺序固定，如下表。`count` 只数"计入"一列的记录，按实际输出的行数算：取不到游戏状态或模板而跳过的条目不计入。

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

科研、试验场、制造、设施等记录共用的字段：
- 时间：`hours`（0 = 瞬间完成，并标 `instant=1`；-1 = 无法推进；-2 = 未知），`days`（向上取整，和界面一致），`time`（界面上的文字）。
- 费用：`cost`（界面上的文字），`cost_t`（`Template:qty,...`，已计入倍率和折扣），`afford` 0/1。暂停的项目和已完成的非重复科研费用为空，和界面一致。
- 科研标记：`instant`、`breakthrough`、`inspired`、`repeatable`、`autopsy`（只在为 1 时出现）。
- 空值：显示名取不到时为空；模板名（`*_t`）取不到时为 `None`（UnrealScript 的空名字），例如不属于任何地区的任务是 `region=|region_t=None`。`Reward_None` 是游戏里"没有奖励"的奖励模板，不是空值，对应的 `reward` 为空。
- 表里写成 `x=1` 的标记都只在为 1 时出现；`upkeep`（ROOM、R_UPGRADE、FAC_BUILD）只在大于 0 时出现。
- 研究和制造时间按原版公式只读计算。游戏自带的 `GetResearchHours` / `GetItemBuildTime` 会建临时游戏状态，所以不调用。请用 `time` 和界面对照。

## 影子室数据

`M_ENEMIES` 只读游戏已经写好的影子室缓存，自己从不生成。

- `shadow_count`、`shadow_crew` 是面板上显示的原文，由游戏在写缓存时生成。打开任务界面时，只有原力等级或任务难度变了（或者缓存被清空）游戏才重新生成，否则沿用旧的文字。
- `types`、`types_t`、`unknown_types` 按导出时 XCOM 已经见过哪些敌人来判断（界面不显示）。写缓存之后才见过的类型，面板上还是"未知"，这里却会给出名字。要知道面板上显示的是什么，看 `shadow_crew`。
- `count` 在导出时按缓存里的遭遇数据现算，通常和 `shadow_count` 相同（可能和面板不同）。游戏改了遭遇数据、却没有重新生成那两段文字时，两者会不一样。例如出击时任务还没有缓存，游戏进入战术层时直接写缓存（`XComTacticalMissionManager.InitMission`），不生成文字；这样的任务回到战略层后如果仍在地图上，`shadow_count` 为空，`count` 却有数字。
- 类型列表（`types` 和 `shadow_crew`）不含平民和不在影子室显示的单位（如外星统治者）。`count` 不含平民，但含后者。
- 装了 DLC_2 或某些 mod 时，影子室建成之前打开外星设施的任务界面，游戏也会写缓存，只是面板隐藏。影子室建成后，这些任务导出的是那次缓存的内容，可能早于影子室建成。

## 羁绊进度

`S_COHESION` 的 cohesion 是累计值，升级后不清零。原版的涨分规则（任务结算时，`AdjustSoldierBonds`）：

- 每次任务掷一次 M = 5–10。抵抗命令"战争纽带"（`ResCard_BondsOfWar`，见 `R_ORDER`）生效时 M 先乘 1.25 再四舍五入。
- 活着回来的士兵两两之间，每对增加 Round(M × compat²)。已有羁绊的士兵只和同去的搭档涨，和别人不涨。
- cohesion 不会超过 threshold（满级时不超过最后一级的门槛）。
- 结成 1 级羁绊时，两人和其他所有人的凝聚力清零。
- 隐秘行动的羁绊奖励直接补到下一级门槛。

还要几次任务：(threshold − cohesion) ÷ Round(M × compat²)，M 取 5 和 10 得到范围。

## 黑市货物

黑市的货物和收购价格在每个月末刷新，黑市还没出现、要扫描或关着的时候也照样刷新（`ResetBlackMarketGoods`）；刷新后"已看过新货物"的标志（`bHasSeenNewGoods`）清零，进黑市界面时才置上。所以：

- 黑市开着，或者这批货物在关门前看过：输出 `BM_BUY`、`BM_SELL`，界面不显示（要飞到黑市才看得到），不算剧透。
- 其他时候（还没出现、要扫描、关门期间刷新过）：这批货物是随机掷出、玩家在任何界面上都还没见过的，输出 `BM_BUY_HIDDEN`、`BM_SELL_HIDDEN`，整条是剧透，不计入 count。

导出不调用会掷价格或改状态的函数：收购价格只读黑市已经存好的价格表，还没定价的物品标 `price_pending=1`；加速研究的价格是游戏存着的值，打开购买界面时游戏才重算。

## 战役和时间线

这些字段让读取方分清是哪一局、本进程里第几次进入战略层、有没有回档。所有状态只在本进程内有效，重启游戏后从头算；跨进程的比较由读取方自己做。

### seq 和 load

- `seq`：本进程内递增的序号，从 1 开始。`BEGIN` 和 `PHASE` 共用一个计数器，各占一个号；`SKIP` 不占号。
- `load`：本进程内第几次进入战略层，从 1 开始。0 表示 mod 还没收到过进入战略层或开新战役的通知。进入战术层不增加 `load`。游戏启动时初始化玩家配置、TLE 天梯开局时，游戏也会发出开新战役的通知，但带的是战术层的开局状态，不计入。挑战模式、多人对战开局时带的可能是战略层的开局状态，`load` 会加 1，尽管这时没有进入战略层（未验证）。所以 `load` 可以用来区分不同的加载，但不一定等于进入战略层的次数。
- `load_kind`：这次是怎样进入战略层的。

| `load_kind` | 含义 |
|---|---|
| `save` | 读了战略层存档 |
| `from_tactical` | 从战术层回到战略层：出击回来，或读战术存档打完回来（后一种还没在游戏里验证） |
| `new_campaign` | 开了新战役。跳过教程时，新战役先打第一关再进入战略层，这次返回不另算一次 `load`，仍是 `new_campaign` |
| `unknown` | `load=0` |

### rewind 和 campaign_changed

两个字段总是输出 0 或 1。控制台导出也参与比较，并更新记录；`PHASE` 不参与。

- `rewind=1`：和这个战役在本进程内上一次 `BEGIN` 相比，游戏时间更早（比到秒），或者游戏时间相同而 history 更小。在复仇者号里时游戏时间不走，所以时间相同、history 不同是常见情况。
- `campaign_changed=1`：`CAMPAIGN` 的 `campaign` 和本进程内上一次 `BEGIN` 不同。
- 本进程内第一次导出两个都是 0；某个战役在本进程内第一次导出时 `rewind=0`。

### selected_mission

`BEGIN` 的 `selected_mission` 是玩家正在看的任务，值对应 `MISSION` 的 `id`。导出时最上层是任务界面，取那个界面显示的任务；最上层是编队界面，取这次出击的任务。其他时候不输出：比如出击回来的结算界面期间，XCOM 总部记着的任务还是刚打完的那个，并不是玩家在选的任务。

### CAMPAIGN

数据来自战役设置（`XComGameState_CampaignSettings`）。开局后界面上还能看到的只有难度（暂停菜单"改变难度"）和铁人（铁人时暂停菜单的存档项是"保存并退出"），其他字段都标了"开局后界面不显示"。

| 字段 | 含义 |
|---|---|
| `campaign` | 战役开始的时间（`StartTime`），游戏用它作战役的唯一标识。原样转义输出，格式由游戏决定，实测是开局时的真实日期时间，如 `2026.12.08-19.26.09`。开局后界面不显示 |
| `difficulty` | 难度显示名，取不到时为空 |
| `difficulty_n` | 难度档位，0-3 |
| `tactical_difficulty_n`、`strategy_difficulty_n`、`game_length_n` | 战术难度、战略难度、游戏长度的档位下标。开局后界面不显示 |
| `ironman` | 铁人，0/1 |
| `tutorial` | 开局时开了教程，0/1。开局后界面不显示 |
| `xpack_narrative` | 遗失与被弃剧情，0/1。开局后界面不显示 |
| `integrated_dlc` | 整合 DLC，0/1。开局后界面不显示 |
| `second_wave` / `second_wave_t` | 二周目选项的显示名和内部名，逗号分隔，顺序一致；找不到显示名的项为空，但保留位置。开局后界面不显示 |
| `narrative_dlc_t` | 开启了可选剧情的 DLC，逗号分隔。开局后界面不显示 |
| `required_dlc_t` | 这个战役用到的 DLC 和 mod，逗号分隔。开局后界面不显示 |

- 两个 DLC 列表只有内部名，没有显示名：取显示名要调用 native 函数 `GetDLCFriendlyName`，它有没有副作用还没确认。这是"每项同时带显示名"的例外。
- 这些设置开局后也可能变：游戏里改难度会改难度和二周目；读档时如果装了新的 DLC 或 mod，游戏会把它加进 `required_dlc_t`。

### PHASE

`PHASE|phase=tactical|seq=<n>|campaign=<c>|date=<d>[|mission=<m>|mission_id=<id>]`

- 每次进入战术地图（出击或读战术存档）时输出一行，只有 `phase=tactical` 一种。回到战略层由下一个 `BEGIN` 表明。
- `campaign` 和 `CAMPAIGN` 的相同（取不到时为空）；`date` 格式同 `BEGIN`，是出击时从战略层带进战术层的游戏时间。
- `mission` 是作战名（战术层任务介绍界面会显示），`mission_id` 是这个任务在战略层的 id，对应 `MISSION` 的 `id`。取不到战斗数据时两个都没有。

### SOLDIER 的 in_squad

`in_squad` 直接读 XCOM 总部的小队名单 `XComHQ.Squad`，玩家在编队界面里编排它。多小队任务另外存的小队（`AllSquads`）不算。出击回来、结算界面关掉后，阵亡、被俘和当时不能出任务的人的位置被清空，其他人留在名单里，直到下次进编队界面；设施员工槽指派也可能把人移出。所以在编队界面之外，`in_squad=1` 的意思是"上一次出击的小队里还能出任务的人"。

## 读取导出

`xse_query.py read` 默认不含剧透，规则和查询命令一样（见"查询工具"的 visibility）；`--visibility all` 时不过滤。`xse_query.py` 只用 Python 3.9+ 标准库。

```
python tools/xse_query.py read                        # 最新一次导出，已解码
python tools/xse_query.py read --all                  # 这个日志里的全部导出
python tools/xse_query.py read --log-path <文件>      # 读别的日志，如某个 Launch-backup-*.log
python tools/xse_query.py read --raw                  # 不解码 \uXXXX
python tools/xse_query.py read --visibility all       # 包括剧透
```

`xse_query.py` 默认读 `Launch.log` 的位置：设了环境变量 `XSE_LOG_DIR` 时是这个目录下的 `Launch.log`；否则（Windows）是"文档"文件夹下的 `my games\XCOM2 War of the Chosen\XComGame\Logs\Launch.log`，"文档"被 OneDrive 重定向时也能找到。其他系统上必须设 `XSE_LOG_DIR` 或用 `--log-path`。`--log-path` 也可以是日志目录。

游戏启动时会把上一次的 `Launch.log` 改名成 `Launch-backup-<时间>.log`，所以重启游戏后、触发第一次导出之前，`Launch.log` 里没有导出。读的是 `Launch.log`（默认如此）而其中没有完整的导出时，脚本改读同一目录下文件名最新、且有完整导出的 `Launch-backup-*.log`，并在导出前先输出一行：

```
# Launch.log has no complete export. Reading an earlier game process's log: <文件名> (last written <修改时间>)
```

这一行说明读到的是上一次游戏进程的导出，不一定是玩家现在的状态。`--log-path` 指向备份日志时只读那一个文件。都没有导出时输出一行错误，退出码为 1。

### 格式版本

工具和本文只支持一个格式版本，即 `XseExportSpec.json` 的 `version`（和 mod 的 `XSE_FORMAT_VERSION` 一致），不兼容旧版本。读到的导出 `BEGIN` 的 `v` 不是这个版本时（游戏里装的是旧 mod，或者 mod 比工具新），`xse_query.py` 的所有命令都不输出导出，只输出一行错误，退出码为 1；MCP 工具返回 `# error: ` 开头的这一行。错误写明是哪一份导出、它的版本和工具的版本，以及该怎么做：导出比工具旧时部署新版 mod、重启游戏再导出一次，比工具新时把工具更新到 mod 对应的版本。`read --all` 里只要有一份不是这个版本也是这样。

```
This export (seq=53) is format v10, but these tools read only format v11: the mod in the game and the tools do not match. Deploy the newest mod (build.cmd), restart the game and export again.
```

`xse_format.py` 对这样的导出报一个错误，不检查它的内容。

## 查询工具

`xse_query.py` 还有几个命令，只看最新的一份完整导出，按需要返回其中一部分或按规则整理出的结果；`explain` 返回本文的相应部分。`xse_mcp.py` 把 `read` 以外的命令做成本地 MCP 服务器的同名工具，返回的文本完全相同。找日志和退回备份日志的规则同上一节。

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
export: v=11 seq=53 load=3 load_kind=from_tactical date=2035-08-12T05:11 screen=UIFacilityGrid trigger=avenger_focus rewind=0 history=107589
real_time: exported=2026-12-16 18:49:04 (14 min ago) log_written=2026-12-16 18:49:04 (14 min ago) now=2026-12-16 19:03
campaign=2026.12.08-19.26.09
after_export: none
# nothing was logged after this export; this does not mean the game state is unchanged
```

- `old_process=1`：读的是备份日志（`Launch-backup-*.log`），自动改读的和用 `--log-path` 指定的都算。只有自动改读时，第一行才是上一节的 `#` 说明行。
- `export`：最新导出的 `BEGIN` 字段，`campaign` 取自 `CAMPAIGN`。
- `selected_mission`：`BEGIN` 有 `selected_mission` 时（停在任务界面或编队界面），下一行给出这个任务的 id、mission、op、source_t、region、difficulty（取自同一份导出的 `MISSION`）。
- `real_time`：本机时间。`exported` 是导出写进日志的时间，由日志第一行 `Log file open` 的时间加上 `BEGIN` 行开头的秒数算出，可能差一两秒；日志里没有这两样时不输出。`log_written` 是日志文件最后写入的时间。
- `after_export`：这份导出之后，日志里最后一条 `SKIP` 或 `PHASE`，已解码。读备份日志时，当前 `Launch.log` 里的记录更晚，优先取它的。下一行 `#` 是说明：`PHASE` 表示已经进了战术层，导出已经过时；`not_on_trigger_screen` 表示玩家停在不导出的界面上，可能改了东西；`unchanged` 表示那一刻 history 序号没变。
- `after_export: none` 不等于状态没变：比如从复仇者号主界面进军械库改装备，主界面只是失去焦点，军械库也不在触发表里，日志里什么都不会写。
- 最后一份导出写到一半（有 `BEGIN` 没有 `END`）时，另有一行 `#` 说明，过一会儿再读。

### get 和 soldier 的输出

- 第一行是 `# export v=… seq=… load=… date=… screen=… trigger=… selected_mission=…`，说明这份切片出自哪一份导出，没有的字段不写。读备份日志时，前面还有上一节的 `#` 说明行。`get missions` 在有 `selected_mission` 时，`SECTION` 行后另有一行 `# selected_mission=…`。
- 每段先输出它的 `SECTION` 行，再输出记录。记录保持导出里的顺序，子记录紧跟在所属的主记录后面。哪些是子记录，由 `XseExportSpec.json` 的 `refs` 推出：不计入 count、而且指向本段一种计入 count 的记录（如 `S_ITEM.id` → `SOLDIER.id`，`R_STAFF.room_id` → `ROOM.room_id`）。一种子记录有两条这样的引用时，挂在标了 `"parent": true` 的那条指向的记录下。例如 `S_COHESION` 挂在 `id` 的士兵下，不挂在 `mate_id` 的士兵下。找不到所属主记录的子记录留在原处。
- `soldier` 还返回挂在别的士兵下、但另一方是这个士兵的 `S_COHESION`（`mate_id` 是他），放在他的记录最后；`soldier squad` 里两人都在时只返回一次。
- 士兵的技能合成一行 `S_ABILS|id=<士兵>|abil=<显示名,…>|abil_t=<模板名,…>`，两个列表顺序一致，放在这个士兵的 `SOLDIER` 之后。显示名里的英文逗号写成 `\u002C`。这一行是查询工具生成的，导出里没有；`explain S_ABILS` 返回 `S_ABIL` 的说明。
- 字段值已解码，只有三种字符保留转义，以免一条记录被拆开：`\` 写成 `\\`，`|` 写成 `\u007C`，换行和其他控制字符写成 `\n` 或 `\uXXXX`。`read` 命令不受影响，仍全部解码。
- `get --id`（MCP 工具 `ids`）：按主记录和它的子记录成组匹配，匹配的组整组返回，不省略任何东西。主记录的 id 字段（`id`、`*_id`）或模板名（`*_t`）是这个值，或者某条子记录的模板名（`*_t`）是这个值，这一组就匹配；例如 `Chosen_Warlock` 只出现在 `MISSION` 下的 `M_CHOSEN` 里，按它能查到这个任务。子记录的 id 字段不参与匹配：它们是所属主记录的 id 或指向别的记录（如 `S_BOND.mate_id`），参与的话，按士兵 1 查会把和 1 结成羁绊的士兵也查出来。`SECTION` 行照常输出，`count` 仍是全段的；紧接着有一行 `# picked by id: 1 of the 10 records in this section`，两个数是筛选后和筛选前的组数。匹配和计数都只看当前 visibility 下输出的组和字段。`player` 时剧透字段和剧透记录不参与匹配，例如按 `Trait_Cautious` 查不到只在 `S_TRAIT_PENDING` 里有它的士兵，输出和查一个不存在的 id 一样。`spoiler` 时只有剧透子记录的主记录仍能按 id 查到，因为子记录输出了这个 id。id 只在 `spoiler` 不输出的字段里时不返回记录：匹配到的组都没有剧透，输出 `# no spoilers in section '段名'`；否则输出 `# section '段名': the id is only in fields the spoiler view leaves out`。段名用 `all` 时，没有匹配记录的段不输出；都没找到时有一行说明。写成 `段名:id`（如 `build_items:SniperRifle_MG_Schematic`）时只在这一段里筛选；不加段名的 id 对所有段生效。没有任何 id 作用于的段整段返回，所以 `get resources build_items --id build_items:X` 返回全部 resources 和筛选后的 build_items。
- `get` 默认省略（`soldier` 全部返回）：`summary`、`desc` 字段，`infinite=1` 的 `INV`，`R_DONE`。省略了东西时，末尾有一行 `# omitted: summary×20, R_DONE×35 (--full to include)`。命令行用 `--full` 取回，MCP 工具用 `full=true`。
- 返回的记录里出现了界面不显示的字段时，末尾有一行 `# not shown in the game UI …`，列出这些字段（`记录.字段`）。哪些字段算界面不显示，由 `XseExportSpec.json` 里各记录的 `uiHidden` 决定，和本文标"界面不显示"的字段一致；只表示可能和界面不同，具体差别看本文。剧透不列在这一行，见下面的 visibility。
- 结果为空时有说明，不返回空文本：段名写错时列出全部段名；导出里没有这一段时说明；段里没有记录时说明（`SECTION` 行的 `status` 照常输出）；`soldier` 找不到人时说明。
- `soldier` 依次按 id、完整的名字或绰号、名字或绰号的一部分（不分大小写）查找，前一种找到了就不再往下找；都找不到时，按拼写最接近的猜，前面先有一行 `# no soldier with id or name '…'`。找到时有一行 `# matched '…' by …: N soldier(s)`，写明按哪种方式、匹配到几个人。匹配到不止一个人时，只列出名单（id、name、nick、rank、class、status），最后一行请用 id 再查。
- `soldier squad` 返回 `in_squad=1` 的士兵。最上层不是编队界面（`screen` 不是 `UISquadSelect`）时，另有一行 `#` 说明：这时 `in_squad=1` 表示上一次出击的小队里还能出任务的人，见"SOLDIER 的 in_squad"。

### visibility（剧透）

`read`、`get`、`soldier` 都有这个参数（命令行 `--visibility`，MCP 工具 `visibility`），决定返回不返回剧透，也就是本文标"剧透"、`XseExportSpec.json` 里标 `spoiler`（字段）或 `spoilerRecord`（整条记录）的信息：

- `player`（默认）：去掉剧透字段和剧透记录，只返回玩家在游戏里能知道的。输出里不提去掉了什么，以免数量本身透露信息。
- `all`：全部返回。出现了剧透时，末尾有一行 `# spoilers (the player cannot know these in the game): …`，列出剧透字段（`记录.字段`）和剧透记录（记录类型）。
- `spoiler`：只返回剧透。有剧透字段的记录只保留剧透字段、`refs` 用到的关联字段（如 `id`）和模板名（`*_t`）；剧透记录整条返回；没有剧透的记录不返回。`summary`、`desc` 不省略。

`read` 去掉剧透记录后，`END` 的 `lines` 会比实际输出的行数多。

这只是读取方的选择，不是隔离：日志里什么都有，读取方随时可以改用 `all`。

### 主力名单

`roster`（MCP 工具 `roster`）把兵营里的士兵排成一人一行的精简名单，只给事实，不判断谁值得培养。

- 排序：`rank_n` 从高到低；军衔相同时按 `id` 从小到大（大致是入队先后）。导出里没有经验值；任务数和击杀数界面上有，但对战略规划没有用，没有导出。被俘的士兵（`SOLDIER` 的 `captured=1`）不在名单里，开头的 `#` 行列出他们的 id。
- 前 `top` 名（默认 20，够两三支小队轮换）是主力，输出 `ROSTER_MAIN`；其余输出 `ROSTER_REST`。战略概览里的"主力"用同一条规则。
- 参数 `visibility` 只有 `player`（默认）和 `all`，含义同上：先按 visibility 去掉剧透，再生成名单。用到界面不显示或剧透的字段时，末尾照样有说明行。
- 字段都取自同一份导出的 `SOLDIER`、`S_ITEM`、`S_BOND`，含义和原记录相同；原记录里没有的字段不输出。

| 记录 | 含义 |
|---|---|
| `ROSTER_MAIN` | 主力一人一行：id、name、nick、rank、rank_n、class、class_t、status、status_n、status_unit（恢复天数等，同 `SOLDIER`）、mental、will（当前/上限）、comint、ap（或 ap_hidden，界面不显示）、pcs_slots、pcs / pcs_t（已装的芯片，`S_ITEM` 的 `slot=eInvSlot_CombatSim`，逗号分隔；没装时没有这两项）、weapon / weapon_t（主武器）、upg（主武器配件 已装/槽数，`S_ITEM` 的 upg_used/upg_slots）、armor_item / armor_item_t（护甲，和 `SOLDIER` 的 armor 属性不同）、bond_id / bond / bond_level（当前羁绊，`S_BOND`） |
| `ROSTER_REST` | 主力以外的士兵：id、name、nick、rank、rank_n、class、class_t、comint、will、status、status_n、status_unit、mental |

### 战略概览

`briefing`（MCP 工具 `briefing`）读最新的一份导出，把战略层的事实整理成一组 `B_` 开头的记录，一次调用回答大多数笼统的战略问题。

- 只给事实和按游戏规则算出的值，不给建议、不排优先级、不设阈值、不截断：名单全列，"急不急""值不值"由读取方判断。按规则从导出推算、导出里没有原值的，标 `est=1`，依据见下面各记录。
- 参数：`top`（默认 20）同"主力名单"，决定哪些人算主力（只用于 `B_PCS` 的空芯片槽）；`visibility` 只有 `player`（默认）和 `all`。`player` 时先按 visibility 去掉剧透字段和剧透记录，再在剩下的记录上计算，所以结果里连间接的剧透也没有；`all` 时在完整数据上计算，用到剧透的行加 `spoiler=1`，末尾照样列出剧透字段。用到界面不显示的字段时，末尾也有说明行。
- 第一行是 `# briefing v=3 | export seq=… v=… date=… screen=… | exported … (N min ago) | after: … | top=… visibility=…`：导出是哪一份、写了多久、之后日志里最后一条是 `PHASE`（已进战术层）还是 `SKIP`。导出已过时或写到一半时，下面另有 `#` 行。
- 导出里没有的数据，不猜，末尾各输出一行 `B_MISSING`。被俘士兵（`SOLDIER` 的 `captured=1`）不计入任何士兵统计。
- 字段值里的列表用英文逗号分隔；列表项内部的子字段用冒号分隔（如 `70208:blocked`）。

| 记录 | 含义 |
|---|---|
| `B_RES` | 资源一行：supplies、monthly（月收入）、intel、alloys、elerium、cores（超铀核心）、ap（共享能力点）、contacts（已用/上限）、power（已用/产出）、power_state、science（科研值，`RESEARCH`）、engineering（工程值，`ENGINEERING`）、scientists、engineers。都是 `RESOURCES` 等记录的原值 |
| `B_CLOCK` | 时间线，按小时从小到大，一项一行：h（还有几小时）、days、kind、what（文字），以及 action_id / mission_id / site_id / region_id；没有 h 的排在最后。来源：地球仪事件列表 `EVENT` 的每一项（kind 同 `EVENT`，进行中的隐秘行动为 `covert`；暂停的另有 `paused=1`，没有 h）；会过期的任务（`kind=mission_expires`）：剩余小时 `MISSION.expires_h` 是剧透，所以 `visibility=player` 时只列 `expiring=1`（地图图标上"即将过期"的标记）的任务，没有 h；`all` 时列出每个会过期的任务，h 取 expires_h，即将过期的另带 `expiring=1`；月末（`kind=month_end`，h 取 `RES_NETWORK.month_end_h`；没有这个字段时取事件列表里"空投补给"那一项并标 `est=1`；rules 是月末结算会发生的事，依据原版 `XComGameState_HeadquartersResistance.OnEndOfMonth` 和它调用的函数；命令卡在月末报告之后的抵抗命令界面里换（`UIAdventOperations.CloseScreen` 打开 `UIStrategyPolicy`））；新外星设施、报复行动（weeks，`AVATAR` 的两个倒计时）；复仇者号所在地点的扫描（`kind=scan`，`est=1`）：扫描只在复仇者号停着的地点推进，而且只在玩家让时间流逝时推进，h 是停在这里扫描还需要的小时数（还没开始扫描时也输出，是开始扫描后需要的小时数）。复仇者号停在哪里看 `AVENGER` 的 at_id：停在扫描点时，h 取那个 `SCAN_SITE` 的 scan_h，带 site_id、site_kind（同 `SCAN_SITE` 的 kind）；days 由 h 换算，补给空投点不用它的 scan_days（那是整批补给的天数），h 是这一次扫描的，what 里写这次扫描给多少补给；停在派系总部时，只有"获得情报"模式才列，what 写下一次扫描给情报（扫描是循环的，见 `SCAN_SITE`）；其他模式扫满一轮什么也不给，不列。停在地区（at_kind=region）时，h 取那个 `REGION` 的 scan_hours（正在扫描联络或中继站），带 region_id、`site_kind=region`。`visibility=all` 时另有剧透：下一格化身进度（`kind=facility_doom` / `fortress_doom`，`AVATAR.facility_doom_h` / `fortress_doom_h`；外星设施共用一个计时器）；传闻消失（`kind=poi_despawn`，`SCAN_SITE.despawn_h`；复仇者号停着的传闻不列，停着时不会消失）；黑市最早出现（`kind=black_market_appears`，`BLACK_MARKET.appear_h`） |
| `B_IDLE` | 闲着的东西，一项一行，kind：`research`（没有进行中的实验室研究；can_start 是能开始的研究数，暗影舱项目在进行时另有 shadow_project）、`proving_ground`（试验场建了但没有队列；cores、can_start）、`covert`（没有进行中的隐秘行动；can_begin）、`engineer`（`STAFF` 里 status=available 的工程师，不含沈；unit_id、unit）、`slot`（没上锁、界面不隐藏的空员工槽，按房间和槽类型合并：room_id、place（设施或房间特征名）、state（挖掘槽才有，房间的 state）、slot_t、type、empty（空槽数）、effect（放人后的效果，查询工具内置的对照表：效果来自原版各员工槽模板的 FillFn（`X2StrategyElement_DefaultStaffSlots`、`X2StrategyElement_XpackStaffSlots`、`X2StrategyElement_DLC_Day90StaffSlots`），数值在游戏的配置文件里，由读取方自己查））。科学家空闲不单列：科研值按所有科学家算，在不在槽里都算 |
| `B_MISSION` | 地球仪上每个可见任务一行：mission_id、mission、source_t、region、difficulty、expires_h（剧透，`visibility=all` 时才有）、expiring（`=1`：即将过期，地图图标上的标记）、can_launch、locked、launch_block、rank_limit、squad_max、reward、doom（`DOOM_SOURCE` 的进度格数）、chosen / chosen_t（`M_CHOSEN`）、de / de_t（游击任务能挡的黑暗事件，`M_DARKEVENT`；秘密事件 de_t 为 `HIDDEN`）、`selected=1`（`BEGIN` 的 selected_mission） |
| `B_COVERT` | 第一行 `kind=slot`：busy_action_id / busy / h（进行中的隐秘行动和剩余小时；没有时 `busy=none`），month_end_h，free_before_month_end_h（行动结束到月末刷新之间还有几小时，这段时间现有的行动还能选；`est=1`）。之后每个列出的隐秘行动一行：action_id、action、action_t、faction、status、h、days、can_begin、min_rank（必需人员槽里最高的军衔要求，`CA_STAFF`）、reward、risks |
| `B_NET` | 联络：contacts、free（还剩几点容量）、intel、supplies、contact（可以联络的地区：名字、费用、情报不够时"不够"、没容量时"无容量"、扫描天数）、outpost（可以建中继站的地区）、scanning（正在扫描的地区和剩余小时）、capacity_sources（能加联络容量的现有途径：反抗军通讯没建、通讯工程师槽空着、额外通讯站没装、手牌里的义军崛起、"信号强化"隐秘行动） |
| `B_SCAN` | 地球仪扫描栏的每个地点一行（`SCAN_SITE`，顺序同导出）：site_id、kind、name、continent，各类的字段（传闻：poi_t、reward、reward_t，`visibility=all` 时另有 reward_amount（剧透）；补给空投点：supplies、next_supplies、scans_done、scans_total；黑市：`open=1`；派系总部：faction_id、faction_t、mode、mode_t，没遇到的派系只有 faction_id、`known=0`；mod 加的扫描点：class），scan_h、scan_days、pct，都是 `SCAN_SITE` 的原值，含义见那里；另有 `here=1`（复仇者号停在这里，由 `AVENGER` 的 at_id 得出）。扫描完成和传闻消失的时间在 `B_CLOCK` |
| `B_BM` | 黑市一行（`BLACK_MARKET`）：site_id、state（`hidden` / `needs_scan` / `open` / `closed`）、`new_goods=1`、buy_discount_pct、sell_bonus_pct。都是原值；位置和扫描进度在 kind=black_market 的 `B_SCAN` 行。货物和价格不在概览里（`get black_market` 查）；黑市最早出现的时间在 `B_CLOCK`（剧透） |
| `B_DOOM` | 化身计划：doom（当前/上限）、lose_timer、meter_hidden、accelerating（`AVATAR.accelerating`）、fortress（要塞的进度格数）、facilities（各外星设施合计）、new_facility_weeks、retaliation_weeks、remove_doom_actions（"延缓化身进度"隐秘行动：action_id:status）、`sabotage_card=1`（命令槽里有"破坏行动"卡） |
| `B_DOOM_SRC` | 每个化身进度来源一行：mission_id、source_t、region、doom、can_launch、locked。任务锁着、所在地区还没联络时，另有按规则推算的最便宜联络路径（`est=1`）：path（依次要联络的地区和情报费用）、intel（合计）、contacts_needed（要几点联络容量）、contacts_free。规则（原版 `XComGameState_WorldRegion` 的 `GetContactCostAmount`、`GetLinkCountToOutpost`、`Lock`）：联络费用 = 每个连接的单价 × 该地区到最近中继站（起始地区算）的连接数，没有路径时按 5 个连接算；只能联络和已联络地区相邻的地区。地图提供了费用的地区用原值；其他地区的单价取"地图上的联络费用 ÷ 到中继站的连接数"（多个地区时取最常见的值），所以难度、天选者地盘加价等算不进去的部分会有偏差。正在扫描联络的地区按已联络算，不算一步。不要情报的新联络仍算一步，也占一点联络容量。信号弹生效时（`RES_NETWORK` 有 `free_contact=1`）地图上的联络费用都是 0，但只有第一次联络免费：这个 0 只算路径的第一步，不用来推单价。费用推不出的地区不经过，按其余地区找路径。这样也到不了时 `path=unknown` |
| `B_CHOSEN` | 每个天选者一行。没遇到的只有 chosen_id、`known=0`。已知的：chosen、class、chosen_t、defeated、knowledge（情报条，含本月增长）、level（当前情报条所在的等级：0-24 开始、25-49 破坏者、50-74 哨兵、75-99 收藏家、100 突袭者，依据 `MaxScoreAtKnowledgeLevel`）、next_level（下一级名和门槛）、to_next（还差几点）、month_end（月末已见面的天选者保底 +4 之后的值和等级，跨级时括号里写新等级的效果；`est=1`；没有计入"每月最多升一级"的上限，导出里没有月初等级，也没计入本月行动"报复行动"触发时的 +15）、action、action_t（`CHOSEN.action_t`）、counter（`可挡`：报复行动、破坏行动、复仇者号突袭这类定时行动，宿敌派系的"反击天选者活动"在行动触发前开始即可取消；`挡不了`：训练、黑暗事件；依据原版 `X2StrategyElement_DefaultCovertActions.OnCancelChosenActivityStarted`：只取消用计时器、还没触发的行动（`bActionUsesTimer`）；哪些行动用计时器由配置决定，由读取方自己查）、counter_actions（宿敌派系的"反击天选者活动"：action_id:status；行动可挡却没有时为 `none`）、hunt_stage、hunt_actions（宿敌派系的狩猎隐秘行动：action_id:第几步:status:军衔要求:小时）、stronghold（这个天选者的要塞任务：id、can_launch、locked）、captured（被俘人数）、captured_ids（被俘士兵的 id，`SOLDIER.captor_id`）。另有一行 `kind=rescue`：rescue_actions（营救士兵的隐秘行动）、captured_ids（id:captor_t） |
| `B_DARK` | 准备中和进行中的黑暗事件，一个一行：de_id、list、de、de_t、`secret=1` 和 reveal_cost（秘密事件只有秘密标题和揭示费用）、`chosen=1` |
| `B_ORDERS` | 命令卡槽有空，或手牌里有卡时：empty_slots、hand（手牌的卡名） |
| `B_SCHEM` | 工程部里可以买的一次性图纸（`BUILD` 的 `one_time=1`，item_t 以 `_Schematic` 结尾）：item、item_t、cost、afford、can_build、req。图纸会升级哪些装备不推断，由读取方自己查 |
| `B_GEAR` | 士兵当前装备的汇总，slot 为 `primary`（主武器）、`secondary`（副武器）、`armor`（护甲）各一行：items（`item_t:士兵 id 空格分隔`，按人数从多到少，分号分隔） |
| `B_GTS` | 游击战术学院没买的项目，一项一行：unlock、unlock_t、cost、can_buy、req，限兵种的另有 classes_t 和 soldiers_of_class（兵营里这些兵种的人数）。学院没建时只有一行 `status=no_facility` |
| `B_SQUAD` | 出击人数：max（小队上限；`max_from=gts` 时 = 4 + 已买的小队规模 I/II，否则取任务里最大的 squad_max）、soldiers（兵营人数）、ready / tired / shaken / injured / covert / training / on_mission / other（按 `SOLDIER` 的 hq_status 和 mental_t 分类，先看 hq_status：治疗中算 injured，隐秘行动、训练同理；在待命状态的再按 mental_t 分动摇、疲惫、准备） |
| `B_UNAVAIL` | 不是"准备"的士兵，一人一行，按主力名单的顺序：id、name、rank、class、why（同 `B_SQUAD` 的分类）、status、status_n、status_unit（恢复天数等）、mental、will |
| `B_PROMO` | 能晋升或本军衔还没选技能的士兵：id、name、rank、class、`can_rank_up=1`、`perk_available=1` |
| `B_BOND` | 可以结成或升级羁绊的一对（`S_COHESION` 的 `ready=1`）：id、name、mate_id、mate、next_level。升 2、3 级要在训练中心训练 |
| `B_PSI` | 灵能实验室。没建时只有一行，`kind=lab`、`status=no_facility`。建了时：每个士兵槽一行 `kind=slot`（room_id、slot、state 为 empty / busy / locked、unit_id、unit）；能进槽的人一人一行：`kind=psi_op`（灵能兵：training / training_t / training_h / training_paused 是进行中的训练，`S_PSI_TRAIN`；next 是下一次训练界面会列出的技能，`显示名(模板名,rank 层,天数d)`，取自 `S_PSI_NEXT`，没有时为 `none`）、`kind=rookie`（没晋升过的新兵，只有他们能转灵能） |
| `B_UPGRADE` | 武器配件。`kind=summary`：idle（仓库里闲置的配件总数）、modular_weapons、reuse_upgrades（替换下的配件回仓库）。`kind=idle`：仓库里的每种配件（item、item_t、qty）。`kind=open_slot`：还有空配件槽的武器，士兵身上的（owner_id、owner）和仓库里的非无限武器（owner=仓库、qty）：item、item_t、upg（已装/槽数）。配件属于武器，换人时跟着武器走 |
| `B_PCS` | 神经芯片。`kind=summary`：idle（仓库里闲置的芯片总数）、reuse_pcs（拆下的芯片回仓库）。`kind=idle`：仓库里的每种芯片。`kind=open_slot`：主力（主力名单前 top 名）里芯片槽没装满的人：id、name、rank、pcs（已装/槽数） |
| `B_MISSING` | 导出里没有的数据，一项一行：item、what、need（目前都是 `导出里没有`：这份导出碰巧没有，如没有 `month_end_h`、事件列表里也没有空投补给时的月末；没有 scan_sites 段；没有 `BLACK_MARKET`，black_market 段 `status=missing` 时 what 里注明取不到黑市状态） |

### 注册 MCP 服务器

需要 [uv](https://docs.astral.sh/uv/)。`xse_mcp.py` 开头按 PEP 723 写明了依赖（MCP 官方 Python SDK 2.x，Python 3.11+），`uv run` 会自动准备环境。日志位置同上，可以用 `env` 设 `XSE_LOG_DIR`。

Claude Code：

```
claude mcp add --scope user xse -- uv run <仓库目录>\tools\xse_mcp.py
```

Claude 桌面应用：在 `claude_desktop_config.json` 的 `mcpServers` 里加一项，写完要完全退出再重启。桌面应用不一定继承命令行的 `PATH`，`command` 写 `uv.exe` 的完整路径（在命令行里用 `where.exe uv` 查）：

```json
"xse": { "command": "<uv.exe 的完整路径>", "args": ["run", "<仓库目录>\\tools\\xse_mcp.py"] }
```

## 只读保证

- 不覆盖原版类，不用会改状态的事件监听。不创建、不提交 `XComGameState`。
- 不调用会掷随机数或写缓存的函数。例如影子室数据只在游戏自己缓存过之后才读取。
- 威胁：从不导出秘密黑暗事件背后的模板、未揭示的天选者优缺点、天选者等级。倒计时周数和黑暗事件界面用同一个公式。化身进度计时器（`AVATAR` 的 facility_doom_h、fortress_doom_h）标为剧透：只读游戏存着的到点时间，不调用会掷随机数的 `GetFacilityDoomHours`，也不导出下一次加几格（游戏预先掷好的 `NextFortressDoomToAdd`）。
- 隐秘行动和抵抗命令：不调用 `XComGameState_CovertAction.CanActionBeDisplayed()`，因为它可能调用的工程师、科学家奖励检查会掷随机数。导出器自己重写了这个判断，只调用 7 个已确认只读的原版奖励检查（势力影响力、揭示 / 解锁要塞、取消天选者行动、减少化身进度、寻找势力 ×2）。也不调用 `StrategyCard.CanBeRemoved()`（会建临时游戏状态）。隐秘行动风险只导出界面上显示的等级文字，从不导出预先掷好的结果或具体概率。
- 设施：不调用 `Room.GetLootString`、`Room.GetEstimatedClearHours` 和 `XComHQ.GetFacilityBuildEstimateString`（都会建临时游戏状态）；战利品和时间根据房间里存的数值重新计算。
- 扫描点和黑市：不调用 `Haven.GetScanIntelReward`（掷派系总部扫描给的情报数），也不调用黑市的 `UpdateBuyPrices`、`GetItemPrice`、`UpdateTechRushItems`、`UpdateHuntChosenItems`（掷价格或改货物并提交）。只读黑市存好的货物和价格表，见上文"黑市货物"。
- 从不调用 `XComHQ.GetAvailableTechsForResearch()`：科研树耗尽时它会随机抽一个突破科研并提交游戏状态。导出器复刻了它的筛选逻辑，但去掉了这个分支。

