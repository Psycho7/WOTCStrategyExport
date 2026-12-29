# 输出格式和查询工具

这份文档写 mod 导出什么，以及查询工具输出什么。编译和使用方法见 [README.md](README.md)。

## 触发

进入下表中的界面会自动导出。界面打开（`open`）或重新获得焦点（`focus`）时，mod 会启动 0.75 秒计时器。计时期间再次触发就重新计时，到点后导出一次。匹配按表内顺序进行：子类按父类算，表里单独列出的子类优先匹配。

| 界面 | 短名 | 触发的事件 |
|---|---|---|
| 复仇者号主界面（`UIFacilityGrid`） | `avenger` | open、focus |
| 地球仪（`UIStrategyMap`） | `geoscape` | open、focus |
| 任务界面（`UIMission` 及其子类） | `mission_screen` | open、focus |
| 编队界面（`UISquadSelect`） | `squad_select` | open、focus |
| 选择研究（`UIChooseResearch`），不含研究档案、暗影舱档案、图纸档案这三个子类 | `choose_research` | open，focus 见下文 |
| 选择试验场项目（`UIChooseProject`） | `choose_project` | 同上 |
| 抵抗报告（`UIResistanceReport`） | `resistance_report` | 同上 |
| 抵抗命令（`UIStrategyPolicy`） | `resistance_orders` | 同上 |
| 隐秘行动（`UICovertActions`） | `covert_actions` | 同上 |
| 英雄晋升（`UIArmory_PromotionHero`），含派系英雄和训练中心打开的晋升界面 | `promotion_hero` | 同上 |
| 灵能兵晋升（`UIArmory_PromotionPsiOp`） | `promotion_psi` | 同上 |
| 晋升（`UIArmory_Promotion`），不含上面两种 | `promotion` | 同上 |
| 黑市购买（`UIBlackMarket_Buy`） | `black_market_buy` | 同上 |
| 黑市出售（`UIBlackMarket_Sell`） | `black_market_sell` | 同上 |
| 游击战术学校（`UIOfficerTrainingSchool`） | `gts` | 同上 |

在控制台输入 `XSEExport` 总是立即导出，此时 `trigger=console`。该命令需要启动参数 `-allowconsole`。

### 离开军械库界面

下表的界面被关掉时也会启动同一个 0.75 秒计时器，`trigger` 为 `<短名>_leave`。到点时不看最上层是什么界面，按下文的规则去重，不跳过就导出。

| 界面 | 短名 |
|---|---|
| 英雄晋升（`UIArmory_PromotionHero`） | `promotion_hero` |
| 灵能兵晋升（`UIArmory_PromotionPsiOp`） | `promotion_psi` |
| 晋升（`UIArmory_Promotion`），不含上面两种 | `promotion` |
| 装备（`UIArmory_Loadout`） | `loadout` |
| 武器改装（`UIArmory_WeaponUpgrade`） | `weapon_upgrade` |
| 芯片（`UIArmory_Implants`） | `implants` |
| 军械库主菜单（`UIArmory_MainMenu`） | `armory` |

原因是在晋升界面买技能、在军械库换装备或改武器后，关掉界面常停在军械库主菜单或设施界面。这些界面不在上表里，要等下次进入上表的界面才会导出。

`_leave` 的 `trigger` 是被关掉的界面；玩家停在哪个界面看 `BEGIN` 的 `screen`。

游戏先发出被关界面的移除事件，再让下面的界面重新获得焦点。如果下面是上表里会在 focus 时触发的界面，例如编队界面，计时器会改记为它的 `_focus`，按上一节的规则导出。

### 计时器到点时

只用于 `_open` 和 `_focus`：到点时看最上层是哪个界面。

- 不在上表里（例如弹窗、研究报告）：不导出，输出 `SKIP|reason=not_on_trigger_screen`。弹窗关掉后，下面的界面重新获得焦点时会再触发。
- 在上表里：`trigger` 取这个界面的短名，加上最后一次启动计时器的事件 `_open` 或 `_focus`。所以 `trigger` 说明导出时玩家停在哪个界面，不一定是发出事件的界面。

### 决策界面的 focus

上表从选择研究开始的 11 个界面只在打开时触发。例外是上一次计时器到点的结果为 `not_on_trigger_screen`：这时它们重新获得焦点也会触发，`trigger` 为 `<短名>_focus`。这样，打开时被弹窗盖住的界面，关掉弹窗后仍会导出。

### 去重

如果 `load` 和游戏状态的 history 序号都与上一次自动导出相同，就跳过。控制台命令不做这个判断，且不影响这个去重判断。

### SKIP

没有导出时输出一行 `SKIP`。它不在 `BEGIN` / `END` 块里，有四种：

- `SKIP|trigger=<t>|reason=not_on_trigger_screen|screen=<类名>`：计时器到点时最上层界面不在上表里，见上文。取不到 `screen` 时为空。
- `SKIP|trigger=<t>|reason=unchanged|load=<n>|history=<h>`：自动导出时，`load` 和 history 序号都与上一次自动导出相同。
- `SKIP|trigger=<t>|reason=not_in_strategy`：导出时不在战略层，即取不到 `HQPRES` 或 XCOM 总部。自动导出和控制台导出都可能输出这一种。
- `SKIP|trigger=<t>|reason=in_flight`：复仇者号或运输机正在飞行，且有项目因此暂停。这时游戏把项目的完成时间设成 9999 年，算出的剩余时间都不对，所以不导出。自动导出每次飞行只写一行，落地后再按"计时器到点时"的规则处理一次；飞去执行任务、直接进战术层时不补。控制台导出也会跳过，但不会自己补。

### 界面打开时的重复导出

有些界面打开时，游戏自己会改动游戏状态，history 序号随之增加，见 `DEVELOPMENT.md` 的"不能调用的游戏函数"。导出一般在改动之后。抵抗命令和隐秘行动加载慢时，可能改动前后各导出一次，查询工具读后一份。

进入战术地图时只输出一行 `PHASE`，见下文"战役和时间线"。

## 输出格式

Launch.log 中每行形如 `[时间] XSE: XSE|<记录类型>|key=value|key=value...`。

显示名会转义：非 ASCII 字符、其他控制字符和 DEL 写成 `\uXXXX`，`\` 写成 `\\`，`|` 写成 `\u007C`，`=` 写成 `\u003D`，换行写成 `\n`。HTML 和颜色标签会去掉。模板名 `*_t=` 从不转义。

标"界面不显示"的字段指游戏界面上看不到、或可能比界面多的信息。其中游戏随机掷出、界面又不显示的具体值另标"剧透"，例如新兵的意志。查询工具默认不返回剧透，见"查询工具"的 visibility。按固定规则能推出来的内容不算剧透，例如计数器和配置常量。

下表写每种记录里有什么、没有什么，以及容易读错的地方。写成 `x=1` 的标记只在为 1 时出现；多条记录共用的字段和空值的写法见下文"共用字段"。

| 记录 | 含义 |
|---|---|
| `BEGIN` | 导出的开头：v 为格式版本；seq 为本进程内的序号；trigger 为触发来源，见上文"触发"；screen 为导出时最上层界面的类名；date 为游戏内日期时间（`YYYY-MM-DDTHH:MM`），是 GMT 时间，和界面上的当地时间差一个随位置而定的时差；history 为 history 序号；realtime 为本次加载地图后经过的真实秒数；load、load_kind、rewind、campaign_changed、selected_mission 见下文"战役和时间线" |
| `CAMPAIGN` | 战役的开局设置，字段见下文"战役和时间线"。取不到时只有空的 `campaign=` 和 `status=missing` |
| `ENCTEST` | 编码自检，读取方不用管：raw 是故意不转义的原文，显示为乱码属正常；esc 是同一文字转义后的结果 |
| `SECTION` | 一段的开头：name 为段名；count 为计入的行数，见下文"段和计数"；没有数据的原因写在 status |
| `RESOURCES` | 资源和总部状态：supplies；monthly_supplies（月收入）；intel；alloys；elerium；elerium_cores；ability_points（共享能力点）；scientists；engineers；contacts 为当前/上限，研究反抗军通讯后才有；power 为已用/产出；power_state。以下取 0/1：modular_weapons 表示能改装武器；reuse_upgrades 表示换下的武器配件回仓库，不销毁，界面不显示；reuse_pcs 表示拆下的芯片回仓库，不销毁，界面不显示；can_cure_traits 表示负面特质可以靠完美任务痊愈，界面不显示 |
| `INV` | 仓库物品，范围和仓库界面相同，另加无限物品：item、item_t；qty 为数量，没改装过的无限物品为 `inf`；cat；weapon_cat 武器才有；tier；`infinite=1` 为无限物品，界面不显示；`modified=1` 为改装过的，装了配件的另有 upgrades、upgrades_t；tle_lock 为战术遗产包物品装不上时还要完成的天梯编号；upg_slots 和 upg_used 为主武器的配件槽数和已装配件数，界面不显示，副武器没有；classes 和 classes_t 为兵营现有兵种里能装备这把主、副武器的，界面不显示，没人能用时为空，不是主、副武器时没有 |
| `SOLDIER` | 士兵，被俘的排在最后。**身份**：id、name、nick、rank / rank_n、class / class_t、char_t。**状态**：status / status_n / status_unit 为界面上的状态文字、时长和单位；hq_status 为内部状态名；can_deploy 为 1 表示能出击，由游戏判断，疲惫的、灵能训练中的和受伤的 SPARK 也能出击，保卫复仇者号和最终任务允许伤员出击，不看这一项；mental / mental_t 为心理状态；will_rec_h 为意志回满还要几小时，界面不显示，界面只有天数；in_squad 见下文"SOLDIER 的 in_squad"。**属性**：will、hp 为当前/上限，另有 aim、mob、dodge、hack、psi、armor；def 界面不显示；这些值不含加成，技能和装备的加成分别写在 `<属性>_abil` 和 `<属性>_gear`，非 0 才有，def 没有。**格子**：util_slots 和 util_used 为通用物品格数和已占格数；`grenade_slot=1`、`ammo_slot=1`、`heavy_slot=1` 表示有手雷、弹药、重武器槽；pcs_slots 为芯片格数。**成长**：comint / comint_t 为战斗智力，ap 为个人能力点，SPARK 没有这三项；训练中心建成前，普通兵种的 ap 换成 ap_hidden，界面不显示；`can_rank_up=1` 表示能升军衔，界面不显示，界面只有一个晋升图标；`perk_available=1` 表示本级技能还没选，界面不显示，也只有那个图标；kills 为击杀数；rank_kills 为晋升用的击杀数，含助攻等折算，界面不显示；rank_kills_next 为升下一级要达到的 rank_kills，界面不显示，最高军衔时没有；达到了也要看 can_rank_up，因为出击一次最多升一级。**被俘**：`captured=1` 界面不显示，兵营不列被俘士兵，其他字段停在被俘前，没有 can_deploy；captor / captor_t 为抓走他的天选者，被 ADVENT 俘虏时为空和 `None`；captor_id 对应 `CHOSEN`；rescue_action_id 和 rescue_mission_id 为能救回他的 `COVERT` 和 `MISSION` |
| `S_BOND` | 当前羁绊：id、mate、mate_id、level |
| `S_BOND_AVAIL` | 游戏记着的可结羁绊：id、mate、mate_id、next_level。通常只记在一方身上。要找所有能结成或升级的对，看 `S_COHESION` 的 ready |
| `S_COHESION` | 羁绊进度，每对一行：id、mate_id、mate；level 为当前等级，0 为未结；cohesion 为凝聚力，界面不显示，界面只有进度条；threshold 为下一级门槛，界面不显示，满级时没有；compat 为契合度原始值，界面不显示，界面只有一位小数；compat_label 为界面上的契合度文字；`ready=1` 表示可以结成或升级。只有已结羁绊的对，和两人都没羁绊、且有凝聚力或能结成的对；被俘士兵不参与。涨分规则见下文"羁绊进度" |
| `S_ABIL` | 已获得的技能：id、abil、abil_t |
| `S_TRAIT` | 性格特质：id、trait、trait_t、desc；`positive=1` 为正面特质，原版不会给；perfect_missions 为负面特质经历过的完美任务数，用于痊愈，界面不显示，没参加任务的士兵也会加 |
| `S_TRAIT_PENDING` | 整条是剧透：任务里满足了条件、还没获得的特质，任务后获得负面特质时先从这里抽。字段同 `S_TRAIT`，没有 perfect_missions |
| `S_PERK` | 晋升树里没学、且晋升界面或训练中心看得到的技能，不含灵能兵：id；rank_n 为所在军衔；branch 为第几行，从 0 开始；abil、abil_t；ap_cost 为价格，界面不显示，普通兵种只在训练中心看得到；can_buy 表示军衔、能力点和前置技能都够，没建训练中心时普通兵种只有本级的免费技能算能选，士兵在执行隐秘行动时这一项不变，但训练中心里选不了；prereq、prereq_t 为缺的前置技能；`rolled=1` 为随机掷出的技能，界面不显示，界面不区分是否随机 |
| `S_PERK_HIDDEN` | 整条界面不显示：晋升树里界面写"???"、按兵种固定的技能，主要是军衔还没到的，不算剧透。字段同 `S_PERK` |
| `S_PERK_ROLLED` | 整条是剧透：晋升树里界面看不到、随机掷出的技能，包括英雄的 XCOM 技能行和普通兵种的训练中心技能。字段同 `S_PERK` |
| `S_PSI_TRAIN` | 灵能实验室里进行中或暂停的训练，含新兵转灵能兵：id；abil、abil_t，新兵转职时为空和 `None`；rank_n、branch；时间字段；`paused=1` |
| `S_PSI_NEXT` | 灵能兵下次训练时界面会列出的技能，最多 3 个：id；pos 为界面顺序；abil、abil_t、rank_n、branch；时间字段按灵能实验室当前速度算，其中 hours 界面不显示，界面只有天数；`after_training=1` 表示正在训练，按这次练完后推算，界面不显示；`resume=1` 为暂停的训练，这时只能选它，时间为剩余时间 |
| `S_PSI_HIDDEN` | 整条是剧透：排在前 3 个之后的灵能技能，按抽取顺序。字段同 `S_PSI_NEXT`，pos 接着数。以后实际列出哪些还取决于玩家的选择 |
| `S_ITEM` | 已装备的物品：id、slot、item、item_t；upgrades、upgrades_t 为已装配件；upg_slots 和 upg_used 为主武器的配件槽数和已装配件数，其他槽的武器没有。也含军械库里看不到的物品，例如人人自带、不占格的骇客手环 `XPad` |
| `STAFF` | 工程师和科学家：id、name、type、char_t、skill；status 为 `available` 或 `busy`，status_text 为界面文字；assignable 表示能不能放进员工槽；`movable=0` 表示现在的槽不让挪走；location、slot_t、room_id 为所在的员工槽；`injured=1`；`head=1` 为沈和泰根，不能指派，忽略其 status |
| `MISSION` | 地球仪上可见的任务：id、source、source_t、mission、mission_t、op（行动代号）、region、region_t、difficulty、reward；can_launch 表示能出击；`locked=1` 为"任务已锁定"；launch_block 为不能出击的原因；rank_limit 为军衔限制；max_soldiers 为限定人数；squad_max 为出击人数上限，界面不显示，进编队界面才看得到；`expiring=1` 为"即将过期"标记，原版为剩不到 24 小时；expires_h 为还有几小时过期，剧透，界面只有上面的标记 |
| `M_REWARD` | 任务奖励：id、reward、reward_t；奖励是人员时有 unit_id，是士兵时另有 rank、class、class_t。奖励人员的属性不输出 |
| `M_SITREP` | 任务情境：id、sitrep、sitrep_t、negative、desc。任务隐藏情境时只有 `hidden=1`，界面不显示，任务界面看不出有没有情境 |
| `M_DARKEVENT` | 任务能反制的黑暗事件：id；de、de_t；de_id 对应 `DARK_EVENT`；pre 为任务界面上的文字；summary；hidden 为 1 时是秘密事件，de 为秘密标题，`de_t=HIDDEN`，没有 summary |
| `M_CHOSEN` | 可能在任务里出现的天选者，即控制该地区的、要塞的主人或突袭复仇者号的：id、chosen（名字）、class（称号）、chosen_t；appear_pct 为按规则算的出现概率，界面不显示，任务来源不许天选者出现时为 0，保证出现时为 100，其余同 `CHOSEN` 的 appear_pct；spawns 为游戏是否已把它放进这个任务，剧透，任务生成时就定了，以它为准 |
| `M_ENEMIES` | 暗影舱的敌人信息：id；status 为 `ok`、`no_shadow_chamber`（没建）或 `not_cached`（要先打开该任务界面），只有 `ok` 时有下面各项。**面板上的**：shadow_count 为敌人数量；shadow_crew 为敌人类型，没见过的写"未知"；crew_t 为逐项对应的模板名，未知的写 `Unknown`。**按现在算的**：count 为敌人数量，剧透；types、types_t 为 XCOM 已见过的类型，剧透；unknown_types 为没见过的类型数，剧透；它们可能和面板不同，见下文"暗影舱数据"。**敌人强度**：cached_fl 为生成时的原力等级，界面不显示；cached_al 为生成时的内部难度，界面不显示，不等于 `MISSION` 的 difficulty |
| `RESEARCH` | science 为科研值，界面不显示，界面只有据此算出的天数；shadow_chamber 表示有没有暗影舱；`tree_exhausted=1` 表示下次打开研究列表时游戏会随机抽一个突破科研，界面不显示 |
| `R_PROJECT` | 进行中或暂停的研究：list 为 `labs` 或 `shadow`；tech、tech_t；paused；时间字段；pct；科研标记 |
| `R_AVAIL` | 研究列表里的一项：list 为 `labs` 或 `shadow`；tech、tech_t；时间字段；费用字段；can_start；meets_req 和 req 为要求；paused；priority；tier；科研标记；summary。暂停的项目没有费用和要求，`can_start=1` |
| `R_DONE` | 已完成的研究：tech、tech_t；times 为可重复研究的次数，大于 1 才有 |
| `PG` | 试验场：rate 为工作速率，界面不显示，界面只有天数；discount_pct 为折扣 |
| `PG_QUEUE` | 试验场队列：pos；tech、tech_t；时间字段是从现在起累计的；pct 只有第一项有 |
| `PG_AVAIL` | 试验场项目列表里的一项。字段同 `R_AVAIL`，`list=proving_ground` |
| `ENGINEERING` | engineering 为工程值，界面不显示；`tutorial_lock=1` 表示工程部教程目标还没完成 |
| `BUILD_QUEUE` | 正在制造的物品，WOTC 里很少见：item、item_t；时间字段 |
| `BUILD` | 工程部制造界面里的一项：tab 为 weapon、armor 或 misc；item、item_t、cat、tier；owned 为仓库加已装备的数量；时间字段；费用字段；eng_discount_pct 为工程折扣；can_build、req；`priority=1`、`one_time=1`（一次性，例如图纸） |
| `AVENGER` | 复仇者号：construction_rate 为施工速率，界面不显示，界面只有天数；power 为已用/产出；`instant_excavation=1` 表示下次挖掘瞬间完成；at_id 和 at_kind 为停在哪里或正在扫描哪里，at_kind 取值同 `SCAN_SITE` 的 kind，另有 `region`、`mission`、`haven`（不属于派系的据点，at_id 不对应任何记录） |
| `ROOM` | 复仇者号的房间：room_id、map（房间序号）；row 从上往下、col 从左往右，都从 0 开始；state 取 `core`、`facility`、`under_construction`、`clearing`、`locked`、`feature`、`empty`、`tutorial_locked`；facility、facility_t；power 为设施产出，负数为消耗；upkeep 为维护费；queue 为设施格上的状态文字；`power_coil=1` 为电力线圈；feature、feature_t 为外星残骸等；建造或挖掘中的有时间字段和 `paused=1`。能挖掘的（`state=feature`）另有：clear 为按钮文字；费用字段；meets_req、req；loot、loot_t 为战利品，满足条件才显示；build_slots；clear_hours、clear_days 为按当前人数估算的时间，至少按 1 人算 |
| `R_STAFF` | 房间的员工槽：room_id；kind 为 `facility`（设施）或 `build`（挖掘、建造）；slot、slot_t；type 为 engineer、scientist、soldier 或 other；`locked=1`、`empty=1`，或 unit 和 unit_id；candidates 为能放进空槽的人员 id，由游戏判断，羁绊槽一对写作 `id+id`；ghosts 为能放进来的工作间小精灵个数；`ghost=1` 表示槽里是小精灵；skill；bonus 为界面文字；`ui_hidden=1` 为界面不显示的槽 |
| `R_UPGRADE` | 设施升级：room_id；upgrade、upgrade_t；status 为 `installed`、`building` 或 `available`；时间字段、`paused=1`；可建的另有费用字段、power、has_power（电力够不够）、upkeep、`already_installed=1`、can_build、req、summary |
| `FAC_BUILD` | 能建的设施：facility、facility_t；费用字段；power、has_power（按普通房间算，建在电力线圈上不耗电）；upkeep；staff_req 和 has_staffing 为人员要求和是否满足；can_build、req；时间字段按没有工程师算；priority、unique；summary |
| `GTS_UNLOCK` | 游击战术学校的项目：unlock、unlock_t；`purchased=1`；没买的有费用字段、can_buy、req；classes、classes_t 为限定的兵种；summary。抵抗命令给的同类效果不在这里 |
| `RES_NETWORK` | 抵抗网络：contacts 为已用/上限，正在联系的算已用；contact_researched 和 outpost_researched 表示能联络地区、能建中继站；`instant_contacts=1`；`free_contact=1` 表示下次联络不要情报；month_end_h 为离月末结算几小时，界面不显示，界面只有天数；covert_started_this_month 为本月是否开始过隐秘行动，界面不显示，没建反抗军议事厅时每月只能开始一个；ambush_safe_h 为伏击保护期还剩几小时，界面不显示，期间隐秘行动不会遭伏击，`COVERT` 的 risks 也不列伏击 |
| `CONTINENT` | 大陆：continent_id、continent、continent_t；res_level 和 relays 为抵抗等级和中继站数（x/上限）；bonus、bonus_t、bonus_summary 为大陆加成；bonus_active。地图还不显示大陆信息时只有 `hidden=1`，另有 hidden_bonus，剧透；hidden_bonus_t，剧透；hidden_bonus_summary，剧透 |
| `REGION` | 地区：region_id、region、region_t、continent_id；level 为 `locked`、`unlocked`、`contact` 或 `outpost`；`res_hq=1` 为开局地区；linked 为相邻地区的 region_id。unlocked 及以上另有：supply 为月收入；chosen、chosen_t 为控制这里的天选者，地图显示时才有；scan 为正在进行的 `contact` 或 `outpost` 扫描，scan_days 为剩余天数；scan_hours 为剩余小时，界面不显示；next 为下一步能做的 `contact` 或 `outpost`，带费用字段、next_days（天数范围，0 为瞬间）和 supply_after（做完后的月收入）；has_capacity 表示联络容量够不够 |
| `FACTION` | 派系：faction_id；known；faction、faction_t、faction_name；influence、influence_level（0-2）；order_slots 为命令槽数；`next_slot_locked=1` 表示提升影响力还能解锁新槽；hero_class、hero_class_t 为英雄兵种。没遇到的只有 `known=0` |
| `R_ORDER` | 抵抗命令槽：column 为 `wild`（通用槽）或派系模板名；slot；card、card_t；card_faction_t 为卡所属的派系；summary；`empty=1` |
| `R_HAND` | 手牌里的抵抗命令：card、card_t、card_faction_t、summary；取不到卡时 `empty=1` |
| `COVERT` | 隐秘行动：action_id；status 为 `in_progress`、`available`、`blocked`（另一个正在进行）或 `influence_required`；req_influence 为影响力不够时要的等级，`blocked` 的也可能有，表示轮到它时仍不能开始；faction、faction_t；objective 为列表文字；action、action_t；`new=1`；days 为天数，进行中的是剩余，没开始的是总时长；hours 同上，界面不显示；location；reward、reward_details；`bond_bonus=1` 表示有羁绊加成；费用字段通常为空；can_begin；risks 为 `名称: 等级`，risks_t 为 `模板:等级`；`ambush=1` 表示可能遭伏击；`availability_unchecked=1` 表示奖励来自其他 mod，没检查它现在给不给。没开始的另有：risk_up 为被抬高的风险和原因（天选者知识或黑暗事件），界面不显示；risk_up_t 为同样内容的模板名写法，界面不显示；`level_stale=1` 表示界面上的风险等级比实际低，界面不显示 |
| `CA_STAFF` | 隐秘行动的人员槽：action_id、slot、slot_t、type；`required=1` 或 `optional=1`；`famous=1`；unit、unit_id，或 `empty=1`；label 为界面上的要求文字；min_rank 为最低军衔；req_class_t 为要求的兵种；reward、reward_t 为槽位自带的奖励；candidates 为能放进空槽的人员 id，由游戏判断，没人时为空 |
| `CA_COST` | 隐秘行动的可选费用槽：action_id、slot；费用字段；`purchased=1`；reward、reward_t |
| `AVATAR` | 化身计划：doom 为当前/上限；`meter_hidden=1` 表示进度条还没出现；lose_timer 为失败倒计时，格式 `NdNhNm`，进度满后才有；new_facility_weeks 和 retaliation_weeks 为新设施和报复行动的倒计时周数，0 为"即将"；`accelerating=1` 表示有任务过期、化身计时加快，直到下次完成战术任务，界面不显示，只弹窗告知一次；facility_doom_h 为外星设施离下一格进度几小时，剧透，所有设施共用；fortress_doom_h 为要塞离下一格进度几小时，剧透；chosen_missions_since 为距任何天选者上次出场的任务数，界面不显示，小于 `RULES` 的 chosen_gap 时新任务上不会出现天选者，除非保证出场 |
| `DOOM_SOURCE` | 带化身进度的任务：mission_id 对应 `MISSION`；source_t、region；doom 为格数 |
| `DARK_EVENT` | 黑暗事件：de_id；list 为 `pending`（准备中）或 `active`（进行中）；de、de_t、summary；`chosen=1` 为天选者打出的；`secret=1` 为秘密事件，de 为秘密标题，没有 de_t 和 summary，费用字段为揭示费用。生效后持续多久，三选一，一次性事件都没有：dur_d 为天数范围，界面不显示；`until_supply_drop=1` 为到下次补给空投，界面不显示；`infinite=1` 为永久，界面不显示。end_h 为还有几小时生效（准备中）或结束（进行中），剧透 |
| `CHOSEN` | 天选者：chosen_id；known；没遇到的只有 `known=0`。chosen（名字）、nickname、class（称号）、chosen_t；`defeated=1`；encounters、extracts、captured 为遭遇、提取知识和俘虏士兵的次数；action、action_t 为本月行动；rival_faction、rival_faction_t 为敌对派系；hunt_stage 为 0-2 时是敌对派系的影响力等级，为 3 时要塞可以进攻。**出场**：appear_pct 为在下一个不保证出场的新任务上出现的概率，界面不显示；missions_since 为距它上次出场的任务数，界面不显示。**知识**：knowledge_pct 为情报条的百分比，可能超过 100；kn_level 为知识等级 0-4，依次是开始、破坏者、哨兵、收藏家、突袭者，界面不显示，只在月末结算时变；kn_score 为原始分数，含本月增长，界面不显示；kn_delta 为本月增长，界面不显示；kn_scalar 为命令卡改变的知识增长倍率，界面不显示，没有时不输出 |
| `CHOSEN_TRAIT` | 天选者的优缺点：chosen_id；kind 为 `strength` 或 `weakness`；slot；trait、trait_t、desc；没揭示的只有 `hidden=1` |
| `RULER` | 整条界面不显示：外星统治者（DLC），只有 XCOM 见过或击杀过的：ruler、ruler_t；seen；`defeated=1`。遭遇次数、剩余血量和位置都不导出 |
| `RULES` | 整条界面不显示：游戏用的规则常量，不是剧透，范围含两端。**天选者知识**，都没算倍率：kn_month 为每月保底增长；kn_capture 为每俘虏一名士兵；kn_extract 为每次提取知识；kn_retaliation 为报复行动；kn_levels 为各等级的最高分数。**天选者出场**：chosen_gap 为两次出场之间至少隔几个任务；hunt_steps 为追猎的总步数。**化身进度**：fac_doom_h、fortress_doom_h 为外星设施和要塞每隔几小时涨一次；fac_doom_add、fortress_doom_add、fac_start_doom 为设施每次、要塞每次、新设施起始的格数，写成 `格数:配置百分比`，第一项的实际概率比配置多 1%；de_doom 为突破类黑暗事件加的格数，写成 `模板名:格数`；doom_accel 为任务过期后的时间倍率，加速中为当前值；sabotage_doom 为"破坏行动"每月减的格数；lose_h 为失败倒计时的小时数；doom_grace_h 为倒计时解除后的宽限小时数。**外星设施**：fac_max 为数量上限；fac_build_first_d、fac_build_d 为第一座和现在下一座的建造天数；de_fac_cut_d 为"新建设"缩短的天数；fac_destroy_h 为摧毁一座后各计时推迟的小时数。**其他**：month_h 为两次月末之间的小时数；rank_names 为普通兵种军衔 0 起的显示名 |
| `EVENT` | 地球仪右侧的事件列表：pos；text；kind 为 `staff`、`science`、`engineer`、`construction`、`psi`、`resistance` 或 `other`；days；hours 界面不显示，界面只有天数；`paused=1` 为暂停；`prompt=1` 为"没有进行中的隐秘行动"的提示；进行中的隐秘行动另有 action_id、action_t。其他项没有模板名，看对应的记录 |
| `RECRUIT` | 可招募的新兵：id、name；country、country_t 为国籍；费用字段。属性招募后才看得到：hp、aim、mob、def、dodge、hack、psi 是固定的初始值，界面不显示；will、comint、comint_t 为随机掷出的意志和战斗智力，剧透 |
| `SCAN_SITE` | 地球仪扫描栏里的地点，不含地区（见 `REGION`）：site_id；kind 为 `poi`（传闻）、`supply_drop`（补给空投）、`black_market`、`faction_hq`（派系总部）或 `other`（mod 加的，另有 class）；name；continent、continent_id；scan_days；scan_h 为剩余小时，界面不显示；pct 为扫描进度。**传闻**：poi_t；reward、reward_t 为奖励类型；reward_amount 为具体数量或人员，剧透；despawn_h 为复仇者号不在这里时几小时后消失，剧透，每次开始扫描都会重掷。**补给空投**：supplies 为剩余补给；next_supplies 为下次扫描给的补给，界面不显示；scans_done 为已扫次数，界面不显示；scans_total 为总次数，界面不显示；scan_days 是扫完整批的天数，scan_h 只是这一次的。**黑市**：`open=1` 时没有扫描字段。**派系总部**：faction_id、faction_t；mode、mode_t 为扫描模式，只有"获得情报"模式扫满一轮会给东西，其他模式停在这里就生效；没遇到的只有 `known=0` |
| `BLACK_MARKET` | 黑市：site_id；state 为 `hidden`（没出现）、`needs_scan`（要先扫描）、`open` 或 `closed`（被黑暗事件关掉）；`new_goods=1` 为有没看过的新货；buy_discount_pct 为购买折扣，界面不显示，价格里已经算了；sell_bonus_pct 为卖价加成，界面不显示，价格里已经算了；appear_h 为最早还有几小时出现，剧透。位置和扫描进度在 `SCAN_SITE` |
| `BM_BUY` | 整条界面不显示，到黑市才看得到：黑市出售的货物：pos、name；kind 为 `item`、`tech_rush`（加速研究）、`personnel`、`supplies`、`chosen_info`（天选者情报）、`mission` 或 `other`；reward_t；target_t 为物品、科技或人员的模板名；qty 物品才有；费用字段；desc；`stale=1` 为已经用不上、打开购买界面就会下架的加速研究；找到要塞后用不上的天选者情报也会下架，但不标。加速研究的价格和位置在打开界面时会变 |
| `BM_BUY_HIDDEN` | 整条是剧透：玩家还没见过的黑市货物。字段同 `BM_BUY`，见下文"黑市货物" |
| `BM_SELL` | 整条界面不显示，到黑市才看得到：能卖的物品：item、item_t；qty 为库存；price 为单价；batch 为几个一卖，大于 1 才有，实得补给 = price × 数量 ÷ batch；`interest=1` 为黑市感兴趣、价格加倍；`price_pending=1` 为还没定价，打开出售界面时才掷价格，没有 price |
| `BM_SELL_HIDDEN` | 整条是剧透：玩家还没见过的收购价格。字段同 `BM_SELL` |
| `PJ` | 还没做的一次性项目，不含进行中、排队、突破科研、被封锁和过时的：kind 为 `lab`、`shadow`、`pg`、`schematic`（图纸）、`facility` 或 `upgrade`；pj、pj_t；visible 为现在是否在游戏列表里，界面不显示；cost_t、cost_n 为费用和材料的显示名；meets_req 为要求是否满足；unmet 为没满足的要求类别，界面不显示；`autopsy=1`、`inspired=1`；升级另有 fac、fac_t 为所属设施，fac_built 为设施建了没有。**具体要求**，都是逗号分隔的显示名和对应的模板名：req_tech、req_tech_t 科研；req_item、req_item_t 物品；req_item_alt、req_item_alt_t 任一物品；req_qty、req_qty_t 物品数量，写成 `名:数量`；req_equip、req_equip_t 要装备的物品，任一即可时 `equip_any=1`；req_fac、req_fac_t 设施；req_upg、req_upg_t 设施升级；req_obj、req_obj_t 目标，玩家看不到的内部目标没有显示名；req_class、req_class_t 兵种；req_sci、req_eng 科研值和工程值；req_rank 军衔数字；`special=1` 为代码写的特殊要求，界面不显示；special_fn 为它的函数名，界面不显示 |
| `PJ_ALT` | `PJ` 的替代要求组，满足任一组即可：pj_t；i 为第几组；req_tech、req_tech_t、req_item、req_item_t；meets 为是否满足，界面不显示 |
| `PJ_REPEAT` | 可重复或按件制造的项目：kind 为 `pg`、`lab`、`shadow`、`item`、`facility` 或 `upgrade`；pj、pj_t；cost_t、cost_n 为单价；meets_req；visible 界面不显示，同 `PJ` |
| `END` | 导出的结尾：seq 同 `BEGIN`；lines 为总行数，含首尾 |
| `SKIP` | 没有导出的原因，在导出块之外，见上文"触发" |
| `PHASE` | 进入战术地图，在导出块之外，见下文"战役和时间线" |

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
| gts | `GTS_UNLOCK` | | 游击战术学校没建：`no_facility` |
| resistance | `CONTINENT` + `REGION` + `FACTION` | `RES_NETWORK`、`R_ORDER`、`R_HAND` | |
| covert_actions | `COVERT` | `CA_STAFF`、`CA_COST` | |
| threats | `DARK_EVENT` + `CHOSEN` + `RULER` + `RULES` | `AVATAR`、`DOOM_SOURCE`、`CHOSEN_TRAIT` | 取不到外星总部：`no_alien_hq` |
| events | `EVENT` | | |
| recruits | `RECRUIT` | | |
| scan_sites | `SCAN_SITE` | | |
| black_market | `BM_BUY` + `BM_SELL` | `BLACK_MARKET`、`BM_BUY_HIDDEN`、`BM_SELL_HIDDEN` | 取不到黑市：`missing` |
| projects | `PJ` + `PJ_REPEAT` | `PJ_ALT` | |

## 共用字段

- 时间字段：hours，0 为瞬间完成并标 `instant=1`，-1 为无法推进，-2 为未知；days 向上取整，与界面一致；time 为界面文字。按原版公式算，其他 mod 改过公式时以界面为准。
- 费用字段：cost 为界面文字；cost_t 为 `模板名:数量,...`，已计入倍率和折扣；afford 表示买不买得起。
- 科研标记：`instant=1`（瞬间完成）、`breakthrough=1`（突破）、`inspired=1`（灵感）、`repeatable=1`（可重复）、`autopsy=1`（解剖）。
- 空值：显示名取不到时为空，模板名 `*_t` 取不到时为 `None`。`Reward_None` 表示没有奖励，对应的 reward 为空。

## 暗影舱数据

`M_ENEMIES` 只读游戏已经生成的数据，自己从不生成。

- 面板上的 shadow_count、shadow_crew 是游戏生成时写下的文字，之后不一定更新。count、types、unknown_types 在导出时按同一份数据现算，所以两边可能不同，例如生成之后才见过的敌人。要知道面板显示什么，看 shadow_crew。
- shadow_count 为空而 count 有数字：任务没在界面上打开过，是出击时才生成的。
- 类型列表不含平民和外星统治者；count 不含平民，含外星统治者。
- crew_t 和 shadow_crew 的项数对不上时不输出 crew_t。

## 羁绊进度

`S_COHESION` 的 cohesion 是累计值，升级后不清零。原版在任务结算时涨分：

- 每次任务掷一次 M = 5–10。有抵抗命令"战争纽带"（`ResCard_BondsOfWar`）时 M 乘 1.25 再四舍五入。
- 活着回来的士兵两两配对，每对加 Round(M × compat²)。已有羁绊的士兵只和同去的搭档涨分。
- 最多涨到 threshold。结成 1 级羁绊时，两人和其他人的凝聚力清零。
- 隐秘行动的羁绊奖励直接补到下一级门槛。

还要几次任务：(threshold − cohesion) ÷ Round(M × compat²)，M 取 5 和 10 得到范围。

## 黑市货物

黑市的货物和收购价格每个月末刷新，黑市没出现或关着时也一样。

- 黑市开着，或这批货物在关门前看过：输出 `BM_BUY` 和 `BM_SELL`。
- 其他情况下这批货物玩家还没见过：输出 `BM_BUY_HIDDEN` 和 `BM_SELL_HIDDEN`，是剧透，不计入 count。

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
python tools/xse_query.py sortie [--mission <id>] [--who <士兵>]... # 报告工具，一个工具回答一个决策，见下文"报告工具"
python tools/xse_query.py timeline [--facility <任务 id>]
python tools/xse_query.py covert
python tools/xse_query.py guerrilla [--top 20]
python tools/xse_query.py planning [--kind <类别>]    # 报告工具都可以加 --visibility all
python tools/xse_query.py changes [--base <seq@游戏日期>] # 两份导出之间的变化
python tools/xse_query.py explain <名字>...           # 本文对记录（SOLDIER）、字段（M_ENEMIES.cached_fl 或字段名）、小节标题的说明
uv run tools/xse_mcp.py                               # MCP 服务器（stdio），uv 第一次运行时自动安装依赖
```

### status

```
source=Launch.log old_process=0
export: v=14 seq=53 load=3 load_kind=from_tactical date=2035-08-12T05:11 screen=UIFacilityGrid trigger=avenger_focus rewind=0 history=107589
real_time: exported=2026-12-16 18:49:04 (14 min ago) log_written=2026-12-16 18:49:04 (14 min ago) now=2026-12-16 19:03
campaign=2026.12.08-19.26.09
after_export: none
# nothing was logged after this export; this does not mean the game state is unchanged
```

- `old_process=1`：读的是备份日志 `Launch-backup-*.log`，自动改读和 `--log-path` 指定的都算。只有自动改读时，第一行才是上一节的 `#` 说明行。
- `export`：最新导出的 `BEGIN` 字段，`campaign` 取自 `CAMPAIGN`。
- `selected_mission`：`BEGIN` 带 `selected_mission` 时（停在任务界面或编队界面），下一行给出该任务的 id、mission、op、source_t、region、difficulty，取自同一份导出的 `MISSION`。
- `real_time`：本机时间。`exported` 是导出写入日志的时间，用日志首行 `Log file open` 的时间加上 `BEGIN` 行开头的秒数算出，可能差一两秒；日志缺这两项时不输出。`log_written` 是日志文件的最后写入时间。
- `after_export`：这次导出之后，日志里最后一条已解码的 `SKIP` 或 `PHASE`。读备份日志时，如果当前 `Launch.log` 里有更晚的记录，优先取它的。下一行 `#` 解释状态：`PHASE` 表示已进战术层、导出过时；`not_on_trigger_screen` 表示玩家停在不导出的界面、可能改了东西；`unchanged` 表示那一刻 history 序号没变；`in_flight` 表示正在飞行，落地后会再导出。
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
| `ROSTER_MAIN` | 主力一人一行：id、name、nick、rank、rank_n、class、class_t、status、status_n、status_unit（恢复天数等，同 `SOLDIER`）；can_deploy（同 `SOLDIER`）；mental；will（当前/上限）；comint；ap，或界面不显示的 ap_hidden；kills、rank_kills、rank_kills_next（同 `SOLDIER`）；pcs_slots；pcs / pcs_t 为已装芯片，来自 `S_ITEM` 的 `slot=eInvSlot_CombatSim`，逗号分隔，没装时没有；weapon / weapon_t 为主武器；upg 为主武器配件已装/槽数，即 `S_ITEM` 的 upg_used/upg_slots；armor_item / armor_item_t 为护甲物品，与 `SOLDIER` 的 armor 属性不同；bond_id / bond / bond_level 为当前羁绊，来自 `S_BOND` |
| `ROSTER_REST` | 主力以外的士兵：id、name、nick、rank、rank_n、class、class_t、comint、will、status、status_n、status_unit、can_deploy、mental、kills、rank_kills、rank_kills_next |

### 战略概览

`briefing`（MCP 工具 `briefing`）读最新一份导出，把战略层事实整理成一组 `B_` 开头的记录，一次调用就能回答大多数全局战略问题。

- 只给事实和按游戏规则算出的值，不给建议、不排优先级、不设阈值、也不截断。名单全部列出，"急不急""值不值"由读取方判断。按规则推算、导出里没有原值的行标 `est=1`，依据见下表各记录。
- `top`（默认 20）同"主力名单"，用来划定主力，只影响 `B_PCS` 的空芯片槽。
- `visibility` 只有 `player`（默认）和 `all`。`player` 时先去掉剧透字段和剧透记录再计算，结果不含间接剧透；`all` 时在完整数据上计算，用到剧透的行加 `spoiler=1`，末尾照常列出剧透字段。和 get 不同，末尾不列界面不显示的字段。
- 首行是 `# briefing v=5 | export seq=… v=… date=… screen=… | exported … (N min ago) | after: … | top=… visibility=…`，标明导出编号、写入距今多久，以及之后日志最后一条是 `PHASE`（已进战术层）还是 `SKIP`。如果导出已过时或写到一半，下面另有一行 `#` 提示。
- 导出里缺的数据绝不猜测，末尾各输出一行 `B_MISSING`。被俘士兵（`SOLDIER` 的 `captured=1`）不计入任何士兵统计。
- 字段值里的列表用英文逗号分隔，列表项内部子字段用冒号分隔，例如 `70208:blocked`。

| 记录 | 含义 |
|---|---|
| `B_RES` | 资源一行，均取自 `RESOURCES` 等记录原值：supplies；monthly（月收入）；intel；alloys；elerium；cores（超铀核心）；ap（共享能力点）；contacts（已用/上限）；power（已用/产出）；power_state；science 为 `RESEARCH` 科研值；engineering 为 `ENGINEERING` 工程值；scientists；engineers |
| `B_CLOCK` | 时间线，按小时从小到大排列，一项一行，没有 h 的排在最后：h 为还有几小时；days；kind；what 为说明文字；以及 action_id / mission_id / site_id / region_id。来源如下：一是地球仪事件列表 `EVENT` 的每一项，kind 同 `EVENT`，进行中隐秘行动为 `covert`，暂停的标 `paused=1` 且没有 h。二是会过期的任务 `kind=mission_expires`：剩余小时 `MISSION.expires_h` 是剧透，故 `visibility=player` 只列 `expiring=1`（地图"即将过期"标记）的任务且没有 h；`all` 列出所有会过期任务，h 取 expires_h，即将过期的另带 `expiring=1`。三是月末 `kind=month_end`：h 取 `RES_NETWORK.month_end_h`，缺该字段时取事件列表"空投补给"一项并标 `est=1`；rules 写月末结算会发生的事，依据原版 `XComGameState_HeadquartersResistance.OnEndOfMonth` 及其调用函数；命令卡在月末报告后的抵抗命令界面换，由 `UIAdventOperations.CloseScreen` 打开 `UIStrategyPolicy`。四是新外星设施和报复行动，weeks 取自 `AVATAR` 的两个倒计时。五是复仇者号所在地的扫描 `kind=scan`（`est=1`）：扫描只在复仇者号停着且玩家推进时间时才走，h 是停在这里扫完还需的小时数，未开始扫描时也输出开始后所需小时数。位置看 `AVENGER` 的 at_id：停在扫描点时，h 取该 `SCAN_SITE` 的 scan_h，带 site_id 和 site_kind（同 `SCAN_SITE` 的 kind），days 由 h 换算；补给空投点不用它的 scan_days（那是整批补给天数），h 是本次扫描的，what 写本次给多少补给；停在派系总部时，只有"获得情报"模式才列，what 写下次扫描给情报（扫描循环见 `SCAN_SITE`），其他模式扫满一轮不给东西，不列；停在地区（at_kind=region）时，h 取该 `REGION` 正在扫描联络或中继站的 scan_hours，带 region_id 和 `site_kind=region`。`visibility=all` 时另含三类剧透：下一格化身进度 `kind=facility_doom` / `fortress_doom`，取 `AVATAR.facility_doom_h` / `fortress_doom_h`（外星设施共用一个计时器）；传闻消失 `kind=poi_despawn`，取 `SCAN_SITE.despawn_h`，复仇者号停着的传闻不列（停着不会消失）；黑市最早出现 `kind=black_market_appears`，取 `BLACK_MARKET.appear_h` |
| `B_IDLE` | 闲置项，一项一行，科学家空闲不单列（科研值按全部科学家算，不管在不在槽里）。kind 取值：`research` 表示没有进行中的实验室研究，can_start 为可开始研究数，暗影舱项目进行时另有 shadow_project；`proving_ground` 表示试验场已建但无队列，带 cores 和 can_start；`covert` 表示没有进行中的隐秘行动，带 can_begin；`engineer` 为 `STAFF` 里 status=available 且 assignable=1 的工程师（不含沈和受伤的），带 unit_id 和 unit；`slot` 为未上锁且界面不隐藏的空员工槽，按房间和槽类型合并，字段有 room_id、place（设施或房间特征名）、state（挖掘槽才有，即房间 state）、slot_t、type、empty（空槽数）和 effect，以及 candidates（同类槽第一个的 `R_STAFF.candidates`，没人可放时为 `none`）和 ghosts；effect 为放人后的效果，来自查询工具内置对照表，依据原版各员工槽模板的 FillFn（`X2StrategyElement_DefaultStaffSlots`、`X2StrategyElement_XpackStaffSlots`、`X2StrategyElement_DLC_Day90StaffSlots`），具体数值在游戏配置文件里，由读取方自己查 |
| `B_MISSION` | 地球仪上每个可见任务一行：mission_id、mission、source_t、region、difficulty；expires_h 为剧透，`visibility=all` 时才有；expiring `=1` 表示地图图标标了"即将过期"；can_launch、locked、launch_block、rank_limit、squad_max、reward；doom 为 `DOOM_SOURCE` 进度格数；chosen / chosen_t 来自 `M_CHOSEN`；de / de_t 为游击任务可挡的黑暗事件，来自 `M_DARKEVENT`，秘密事件 de_t 为 `HIDDEN`；`selected=1` 对应 `BEGIN` 的 selected_mission |
| `B_COVERT` | 第一行 `kind=slot`：busy_action_id / busy / h 为进行中的隐秘行动和剩余小时，没有时为 `busy=none`；month_end_h；free_before_month_end_h 为行动结束到月末刷新间还剩几小时，这段时间现有行动还能选，标 `est=1`。之后每个列出的隐秘行动一行：action_id、action、action_t、faction、status、h、days、can_begin；min_rank 为 `CA_STAFF` 必需人员槽的最高军衔要求；reward、risks。status 为 `blocked`（另一个行动进行中）的行动不逐个列出，合成一行 `status=blocked`：cnt 为个数，actions 为 `名#action_id`，详情见 covert |
| `B_NET` | 联络信息：contacts；free 为剩余联络容量；intel；supplies；contact 为可联络地区，含名字、费用、情报不够时标"不够"、没容量时标"无容量"以及扫描天数；outpost 为可建中继站的地区；scanning 为正在扫描的地区和剩余小时；capacity_sources 为现有加容量的途径，含反抗军通讯没建、通讯工程师槽空着、额外通讯站没装、手牌里的义军崛起和"信号强化"隐秘行动 |
| `B_SCAN` | 地球仪扫描栏每个地点一行，来自 `SCAN_SITE` 且顺序同导出：site_id、kind、name、continent；各类专属字段包括传闻的 poi_t、reward、reward_t 及 `visibility=all` 时的剧透 reward_amount，补给空投点的 supplies、next_supplies、scans_done、scans_total，黑市的 `open=1`，派系总部的 faction_id、faction_t、mode、mode_t（未遇派系只有 faction_id 和 `known=0`），以及 mod 扫描点的 class；扫描进度 scan_h、scan_days、pct，均取 `SCAN_SITE` 原值，含义见那里；复仇者号停在这里时标 `here=1`，由 `AVENGER` 的 at_id 得出。扫描完成和传闻消失时间见 `B_CLOCK` |
| `B_BM` | 黑市一行，字段均为 `BLACK_MARKET` 原值：site_id；state 取 `hidden` / `needs_scan` / `open` / `closed`；`new_goods=1`；buy_discount_pct；sell_bonus_pct。位置和扫描进度见 kind=black_market 的 `B_SCAN` 行。货物和价格不在概览里，用 `get black_market` 查；黑市最早出现时间见 `B_CLOCK`（剧透） |
| `B_DOOM` | 化身计划：doom（当前/上限）；lose_timer；meter_hidden；accelerating 取自 `AVATAR.accelerating`；fortress 为要塞进度格数；facilities 为各外星设施合计；new_facility_weeks；retaliation_weeks；remove_doom_actions 为"延缓化身进度"隐秘行动，格式 action_id:status；命令槽有"破坏行动"卡时标 `sabotage_card=1` |
| `B_DOOM_SRC` | 每个化身进度来源一行：mission_id、source_t、region、doom、can_launch、locked。任务锁着且所在地区未联络时，另按规则推算最便宜联络路径并标 `est=1`：path 为依次要联络的地区和情报费用；intel 为合计费用；contacts_needed 为所需联络容量；contacts_free 为剩余容量。推算规则依据原版 `XComGameState_WorldRegion` 的 `GetContactCostAmount`、`GetLinkCountToOutpost`、`Lock`：联络费用 = 单连接价 × 该地区到最近中继站（起始地区算中继站）的连接数，无路径按 5 个连接算，且只能联络与已联络地区相邻的地区。地图给了费用的地区直接用原值；其他地区的单价取"地图联络费用 ÷ 到中继站连接数"的众数（多地区时取最常见值），因此难度和天选者地盘加价等无法算入的部分会有偏差。正在扫描联络的地区按已联络算，不算一步；不要情报的新联络仍算一步并占一点容量；信号弹生效时，即 `RES_NETWORK` 有 `free_contact=1` 时，地图上的联络费用都是 0，但只有第一次联络免费，所以这个 0 只算路径第一步，不用来推单价；推不出费用的地区绕开，按其余地区找路；仍到不了时输出 `path=unknown` |
| `B_CHOSEN` | 每个天选者一行。没遇到的只有 chosen_id 和 `known=0`。已知天选者输出：chosen、class、chosen_t、defeated；knowledge 为含本月增长的情报条；level 为情报条等级，依据 `MaxScoreAtKnowledgeLevel` 分为 0-24 开始、25-49 破坏者、50-74 哨兵、75-99 收藏家、100 突袭者；next_level 为下一级名和门槛；to_next 为还差几点；month_end 为月末已见面天选者保底 +4 后的值和等级，跨级时括号里写新等级效果，标 `est=1`，未计入"每月最多升一级"上限（导出无月初等级），也未计入本月"报复行动"触发的 +15；action 取自 `CHOSEN.action`，action_t 取自 `CHOSEN.action_t`；counter 标 `可挡`（报复行动、破坏行动、复仇者号突袭等定时行动，宿敌派系"反击天选者活动"在触发前开始即可取消）或 `挡不了`（训练、黑暗事件），依据原版 `X2StrategyElement_DefaultCovertActions.OnCancelChosenActivityStarted` 只取消用计时器 `bActionUsesTimer` 且未触发的行动，具体哪些用计时器看配置，由读取方自查；counter_actions 为宿敌派系"反击天选者活动"列表（action_id:status），行动可挡却没有时为 `none`；hunt_stage；hunt_actions 为宿敌派系狩猎行动（action_id:第几步:status:军衔要求:小时）；stronghold 为要塞任务的 id、can_launch、locked；captured 为被俘人数；captured_ids 为被俘士兵 id，取自 `SOLDIER.captor_id`。另有一行 `kind=rescue`：rescue_actions 为营救隐秘行动，captured_ids 格式 id:captor_t |
| `B_DARK` | 准备中和进行中的黑暗事件，一个一行：de_id、list、de、de_t；秘密事件标 `secret=1` 并带 reveal_cost，只有秘密标题和揭示费用；天选者打出的标 `chosen=1`；dur_d、until_supply_drop、infinite 为生效后持续多久，界面不显示；end_h 为剧透，只在 `visibility=all` 时有；这五项同 `DARK_EVENT` |
| `B_ORDERS` | 命令卡槽有空或手牌有卡时输出：empty_slots；hand 为手牌卡名 |
| `B_SCHEM` | 工程部可买的一次性图纸，即 `BUILD` 里 `one_time=1` 且 item_t 以 `_Schematic` 结尾的项：item、item_t、cost、afford、can_build、req。买不起的（afford=0）不逐个列出，合成一行 `afford=0`：cnt 为个数，items 为图纸名，详情见 planning kind=schematic。图纸升级哪些装备不推断，由读取方自查 |
| `B_GEAR` | 士兵当前装备汇总，slot 为 `primary`（主武器）、`secondary`（副武器）、`armor`（护甲）各一行：items 格式 `item_t:士兵 id 空格分隔`，按人数从多到少，分号分隔 |
| `B_GTS` | 游击战术学校没买的项目，一项一行：unlock、unlock_t、cost、can_buy、req；限兵种的另有 classes_t 和 soldiers_of_class（兵营里这些兵种的人数）。学校没建时只有一行 `status=no_facility` |
| `B_SQUAD` | 出击人数：max 为小队上限，`max_from=gts` 时等于 4 加已买的小队规模 I/II，其他情况取任务里最大的 squad_max；soldiers 为兵营人数；ready 为 `SOLDIER` 里 can_deploy=1 的人数（疲惫、受伤的 SPARK、灵能训练中的都算在内，隐患看主力名单）；can_deploy=0 的人按 hq_status 和 mental_t 分为 shaken / injured / covert / training / on_mission / other，先看 hq_status（治疗中算 injured，隐秘行动和训练同理），待命状态里动摇的算 shaken，其余算 other |
| `B_UNAVAIL` | can_deploy=0 的士兵，一人一行，按主力名单顺序：id、name、rank、class；why 同 `B_SQUAD` 分类；status、status_n、status_unit（恢复天数等）；mental、will |
| `B_PROMO` | 能晋升或本军衔还没选技能的士兵：id、name、rank、class、`can_rank_up=1`、`perk_available=1` |
| `B_BOND` | 可结成或升级羁绊的一对，来自 `S_COHESION` 的 `ready=1`：id、name、mate_id、mate、next_level。升 2、3 级要在训练中心训练 |
| `B_PSI` | 灵能实验室。没建时只有一行 `kind=lab` 和 `status=no_facility`。已建时：每个士兵槽一行 `kind=slot`，含 room_id、slot、state（empty / busy / locked）、unit_id、unit；能进槽的人一人一行：`kind=psi_op` 为灵能兵，training / training_t / training_h / training_paused 为进行中训练（来自 `S_PSI_TRAIN`），next 为下次训练界面列出的技能，格式 `显示名(模板名,rank 层,天数d)`，取自 `S_PSI_NEXT`，没有时为 `none`；`kind=rookie` 为没晋升过的新兵，只有他们能转灵能 |
| `B_UPGRADE` | 武器配件，配件属于武器，换人时跟着武器走。一行：idle 为仓库闲置配件总数；open_slot 为还有空配件槽的士兵武器把数，仓库武器不能改装所以不算；modular_weapons；reuse_upgrades（替换下的配件回仓库）。哪些配件、哪把武器有空槽见 sortie 的 SF_GEAR、SF_INV，或 get |
| `B_PCS` | 神经芯片，一行：idle 为仓库闲置芯片总数；open_slot 为主力（主力名单前 top 名）里芯片槽没满的人数；reuse_pcs（拆下的芯片回仓库）。哪些芯片、谁有空槽见 sortie 的 SF_GEAR、SF_INV，或 roster |
| `B_MISSING` | 导出里没有的数据，一项一行：item、what、need。need 目前都是 `导出里没有`，表示这份导出碰巧缺项，例如没有 `month_end_h` 且事件列表也没空投补给时的月末、缺 scan_sites 段，或缺 `BLACK_MARKET`（black_market 段 `status=missing` 时 what 会注明取不到黑市状态） |

### 报告工具

`sortie`、`timeline`、`covert`、`guerrilla`、`planning`、`changes` 六个报告工具（MCP 工具同名）各回答一个问题：读最新一份完整导出（`changes` 另读一份较早的作对比），只给这个决策要用的事实和按游戏规则算出的值，不给建议、不排优先级，"选哪个""值不值"由读取方判断。各工具的代码在 `tools/xse_<工具名>.py`，下面这些共用规则在 `tools/xse_report.py`。

- `visibility` 只有 `player`（默认）和 `all`。`player` 时先去掉剧透再计算，结果不含间接剧透。
- 首行 `# <工具名> v=<输出版本> | export … | exported <本机时间> (N min ago) | visibility=…` 说明用的是哪一份导出。第二行 `# after:` 是这份导出之后日志里的最后一条记录，含义同 status 的 after_export。
- `est=1`：这一行有按游戏规则推算的值。`spoiler=1`：这一行用到了剧透。末尾的 `#` 行列出用到的剧透字段；界面不显示的字段不列。
- 每行写成 `记录|键=值|…`，记录名的前缀分别是 SF_、TL_、CV_、GU_、PL_、CH_。键是六个工具共用的短键，同一个意思用同一个键。`explain <键>` 返回提到这个键的说明，`explain <记录>` 返回整行。
- 最常见的键：id 为这一行主对象的 id，其他 id 用 `*_id`；n 为显示名；t 为模板名，只在主对象上给；cnt 为数量；h 为小时；d 为天数，向上取整；reg 为地区；rw 为奖励。
- 列表用英文逗号分隔，显示名里的英文逗号改成全角。一项里还有小列表时用顿号，效果文字之间用英文分号。
- 士兵在列表里写成 `名#id`，名取名字的第一个词。费用写成 `150 补给,10 外星合金`。
- 没有值的字段不输出，标记只在有意义时出现，例如 `can_launch=0`。
- 隐秘行动超过 3000 字符时会截断，规则见该节；其他工具不截断。

#### 出击准备

`sortie`（MCP 工具 `sortie`）在编队界面用，回答这次任务带谁、带什么。一次出击常调用两三次：选人、查装备、改完再查。

- `mission`：任务 id。默认取玩家正在看的任务（`BEGIN` 的 selected_mission），没有时列出能出击的任务 id 和名字。
- `who`：要看完整信息的士兵，可以是 id、名字、绰号或名字的一部分，能传多个。默认取小队名单，即 `in_squad=1` 的人，含义见"SOLDIER 的 in_squad"。
- 其他能出击的士兵一人一行 SF_SUM。被俘士兵不列。

| 记录 | 含义 |
|---|---|
| `SF_MIS` | 任务一行：id；n、t；source_t 为任务来源；reg 为地区；diff 为难度；max 为出击人数上限，界面不显示；rank_limit 为军衔限制；`exp=1` 为"即将过期"；exp_h 为还有几小时过期，剧透；rw 为奖励；sitrep 为负面情境，写成 `名:效果`，任务隐藏情境时写"隐藏"，界面不显示；不能出击时有 `can_launch=0` 和 launch_block |
| `SF_ENEMY` | 暗影舱的敌人信息：id 为任务 id；cnt 和 types 为敌人数量和类型，类型写成 `显示名/模板名`，没见过的写"未知"。`visibility=player` 时是面板上的内容；`all` 时按导出时的数据算，另有 unknown 为没见过的类型数，都是剧透。没有数据时只有 cache，说明原因（`no_shadow_chamber`、`not_cached`） |
| `SF_CHOSEN` | 可能出现在任务里的天选者：id；n 为称号；t；know 为知识，写成 `百分比(等级)`，等级界面不显示，只在月末结算时变；str 和 weak 为优点和弱点，写成 `名:效果`，不会出现时只写名字，没揭示的写"未揭示"；appear 为出现概率，界面不显示，离上次有天选者出场太近时写成 `0(距上次天选者出场N个任务，满M个后才可能出场)`；spawns 为游戏是否已把它放进这个任务，剧透 |
| `SF` | 完整信息的士兵，第一行：id；n、r（军衔）、c（兵种）；ci 为战斗智力；`can_deploy=0`；status 为状态加时长，如 `轻伤5d`；hp 不满时才有；will 为当前/上限；m 为"疲惫"或"动摇"；aim 为瞄准，有装备加成时写成 `基础+装备`；psi 只有灵能兵有；kills 为击杀数，`(晋升a/b)` 为晋升用的击杀数和升下一级要的数，界面不显示；ap 为个人能力点，`(可买N,最低M)` 为只用它能买的技能；bond 为羁绊对象和等级，`(可升N)` 表示能升级；bond_ready 为没有羁绊时能和谁结成；trait 为负面特质；abil 为已学技能 |
| `SF_GEAR` | 完整信息的士兵，第二行：id；pri、sec 为主、副武器，写成 `名[配件、… 已装/槽数]`；armor、heavy、gren、ammo 为护甲、重武器、手雷槽和弹药槽；util 为通用物品，写成 `物品,… 已用/格数`；pcs 为芯片，写法同 util |
| `SF_SUM` | 其他能出击的士兵，一人一行：id、n、r、c、ci、status、will、m、kills、bond，含义同 `SF`；bond_ready 只列完整信息里的人 |
| `SF_HOLD` | 其他士兵手上的重要武器，包括不能出击的士兵，不含被俘的：kind 为 `chosen`（天选者武器）或 `upg`（装了配件的武器）；items 写成 `武器(N配件):名#id` |
| `SF_INV` | 仓库里配装用得上的物品，按类各一行：kind 为 ammo、grenade、util、heavy、upg（武器配件）、pcs（芯片）、weapon 或 armor；items 写成 `名x数量`。无限物品和装不上的战术遗产包物品不列。weapon 只列改装过的，或比某个能出击的士兵手上同类武器更好的，`(c=…)` 为兵营里能用它的兵种，界面不显示 |

#### 时间线

`timeline`（MCP 工具 `timeline`）回到复仇者号时用，回答现在什么闲着、到月末刷新会发生什么、化身计划有多急，以及现在适合不适合打某个天选者。

- `facility`：外星设施任务的 id，给了才有 `TL_HIT`。
- 时间都从导出时刻算起。伤愈和训练只有天数，因为导出里没有小时数。
- 用到的游戏常量只取 `RULES`，缺了就写 `不可算(缺RULES)`。

| 记录 | 含义 |
|---|---|
| `TL_RES` | 资源：supplies、intel、alloys、elerium、elerium_cores；monthly 为月收入；deploy 为现在能出击的人数，写成 `8(疲惫1)` |
| `TL_IDLE` | 闲着的能力：`lab=空`、`pg=空`、`covert=空` 分别为实验室、试验场、隐秘行动没有进行中的项目；eng 为空闲工程师数；slots 为现在有人能放的空员工槽，写成 `设施名:个数` |
| `TL_EV` | 到月末结算为止的事件，按时间排：h 或 d；kind 为 `研究`、`暗影舱`、`试验场`、`隐秘行动`、`伤愈`、`训练`、`意志`（疲惫或动摇的士兵恢复）或 `月末`；id、n 为项目；`free=1` 表示完成后试验场空闲；back 为这时恢复的士兵；deploy 为这之后能出击的人数，写法同 `TL_RES`。一名士兵要等几件事时只归到最晚的那件，看不出结束时间的不列；伤愈和训练实际可能早最多 23 小时 |
| `TL_DOOM` | 化身计划：doom 为当前/上限；`meter_hidden=1`；fort 为要塞上的格数；fac_n 为外星设施数；new_fac_w、ret_w 为新设施和报复行动的周数；`accel=1` 为计时加速中，界面不显示；`sabotage=1` 为"破坏行动"生效；fac_h、fort_h 为设施和要塞离下一格几小时，剧透；de_doom 为待生效的、会加快满格的黑暗事件；full_min 为最早几天满格，规则见下；失败倒计时期间只有 lose_timer，没有后两项。不给最晚时间，因为它取决于导出里没有的历史 |
| `TL_SRC` | 每个带化身进度的任务：id；reg；doom 为格数；`n=要塞`；`can_launch=0`；`locked=1`。锁着且地区没联络时：path 为最便宜的联络路线，cost 为一路的情报合计；推算不出时 `path=unknown` |
| `TL_HIT` | 现在去摧毁 facility 指定的设施会怎样：id、reg；rm 为去掉的格数；full_min 为之后最早几天满格。失败倒计时期间另有 stops_timer 表示倒计时会不会停，resume_h 为停下后暂停的计时最早几小时后到点 |
| `TL_CHOSEN` | 每个天选者：id；没遇到的只有 `known=0`；已击败的只在还关着我方士兵时列出，`defeated=1`；n 为称号；know 同 `SF_CHOSEN`；me 为月末结算后的知识，cap1 为再被俘一名士兵后的知识，等级会变时后接新等级；scalar 为知识增长倍率，界面不显示；appear 同 `SF_CHOSEN`，界面不显示；act 为本月行动；counter 为能不能用隐秘行动挡下，`可挡` 后面是现有的 action_id，否则 `挡不了`；hunt 为追猎进度；hunt_next 为下一步的隐秘行动，写成 `action_id:天数:最低军衔`；sh 为要塞任务和状态（`可打`、`锁`、`不可打`）；hero_ok 为能出击的敌对派系英雄；hero_out 为不能出击的和原因；`hero=未招募`；captured 为被它俘虏的士兵 |

**full_min** 是满格时间的下限，天数向下取整，实际只会更晚：

- 所有计时都按最早到点、每次加最多的格数算；秘密事件按最坏的算；`visibility=all` 时改用真实的计时。
- 加速中假设一直加速。"破坏行动"每月减的格数已经算进去。
- 后面的括号写满格由哪些部分组成，如 `0天(7+秘密≤2+设施≤2+要塞≤1)`：7 为起算的格数，其余为各来源加的格数。带 `≤` 的是假设的最大值，不带的是已经定了的；`-破坏` 为"破坏行动"减的格数。
- `TL_HIT` 的 full_min 从摧毁后的格数算起，并计入摧毁设施带来的推迟，以及打完任务后加速停止。

**me 和 cap1** 按原始分数和等级上限算，已计入知识增长倍率。月中被俘最多涨到下一级的上限；月末结算可能连升两级，也可能超过 100。

算法细节和原版依据见 `tools/xse_timeline.py`。

#### 隐秘行动

`covert`（MCP 工具 `covert`）回答：月末刷新前开哪些隐秘行动、按什么顺序、派谁去。

- 原版规则：同时只能进行一个隐秘行动。月末结算时，没开始的行动会全部换掉，主线行动（狩猎天选者、寻找派系）除外。没建反抗军议事厅时每月只能开始一个。
- 只列能开始的行动和开不了的原因，不列组合，不替玩家挑。不读剧透字段。
- 超过 3000 字符时先去掉 `CV` 行的 t，再从最后一个行动起整组去掉。开头的 `#` 行会列出去掉的行动 id，用 get 按 id 查。

| 记录 | 含义 |
|---|---|
| `CV_WIN` | 时间窗口：now 为游戏日期；month_end_h 为离月末结算几小时，界面只有天数；busy_id、busy、busy_h 为进行中的行动，没有时 `busy=none`；can_start 为现在能不能开始新行动；free_h 为进行中的行动结束后到月末还剩几小时；starts_left 为月末前最多还能开始几个；`ring=未建` 为没有反抗军议事厅；started_this_month 为本月是否已开始过，界面不显示；ambush_safe_h 为伏击保护期还剩几小时，界面不显示，期间不会遭伏击 |
| `CV_POOL` | 人员槽能放谁，由游戏判断：req 为槽的要求，人选相同的几种要求合成一行，同一要求在不同行动里人选不同时写作 `<req>#2`；ok 为人数；ids 为人选，结对槽写作 `名#id+名#id`；incl 为被这一行完全包含的另一行，这时 ids 只列多出来的人 |
| `CV` | 进行中的行动结束后就能开始的行动：id；n、t；faction；d 为天数；rw；risk 为风险，写成 `受伤:中`；raised_by 为风险被抬高的原因，界面不显示；`risk_ui=偏低` 表示界面上的风险等级比实际低，界面不显示；`stays=1` 为月末不会被换掉的主线行动。一个隐秘行动都没有时只有 `cnt=0` |
| `CV_COST` | 所属 `CV` 的可选费用槽：id；cost；removes 为买下后去掉的风险，或给的奖励；`afford=0` 为买不起 |
| `CV_SLOT` | 所属 `CV` 的空人员槽：id；req 为要求，能放谁看 `CV_POOL`；removes 为放人后去掉的风险；personal 为放进去的人得到的奖励；`opt=1` 为可选槽；`ok=0` 为没人能放 |
| `CV_BLOCK` | 开不了的行动：id、n；why 为原因：`影响力:等级`、`军衔:…`、`兵种:…` 或 `人员:…`；`ok=0` 为没人能放 |
| `CV_RES` | 能开始的行动里所有费用槽合计：supplies、intel、alloys、elerium、elerium_cores 为相关资源的库存；cost_all 为合计；short 为差额 |
| `CV_LEVER` | 现在就能用的手段。`kind=ring`：反抗军议事厅的工程师槽空着，ok 和 ids 为能放的人，effect 为效果，d_after 为放人后各行动的天数。`kind=card`："重重护卫"在手牌里，而且有会遭伏击的行动，n、t 为卡，at 为卡在哪，when 为什么时候能用，month_end_h 为离那时几小时，effect 为效果，ids 为会遭伏击的行动 |

#### 游击选择

`guerrilla`（MCP 工具 `guerrilla`）回答地图上的游击任务选哪个。

- 原版规则：同时出现的游击任务只能做一个，其他的消失，它们的黑暗事件照常生效。
- `top`（默认 20）同主力名单，只影响 GU_CTX 的 out 和 tired。

| 记录 | 含义 |
|---|---|
| `GU_CTX` | 局势：supplies、intel；doom、meter_hidden、new_fac_w、lose_timer 同 `TL_DOOM`；deploy 为能出击的人数，写成 `8(疲惫1)`；out 为主力里不能出击的人，写成 `名#id(原因)`；tired 为主力里能出击但疲惫的人，写成 `名#id(恢复时长)` |
| `GU` | 每个游击任务：id；n、t；reg；diff 为难度；rw；same_class 为奖励士兵的兵种和兵营里现有几个；de 为能挡下的黑暗事件，写成 `名:效果(持续时间)`，持续时间界面不显示，秘密事件写成 `秘密标题(揭示费用)`；sitrep 同 `SF_MIS`；chosen 为天选者称号；appear 同 `SF_CHOSEN`，界面不显示；spawns 同 `SF_CHOSEN`，剧透；`can_launch=0` 和 launch_block；rank_limit。没有游击任务时只有 `cnt=0` |

#### 规划/需求

`planning`（MCP 工具 `planning`）在选科研、选建造或去黑市卖东西之前用，回答剩下的一次性项目还要多少材料、和库存比够不够、多出来的能卖多少，以及每个项目卡在哪。

- 算进需求的：projects 段的一次性项目（`PJ`），加上游击战术学校没买的项目。可重复的项目只列单价，不算进需求。
- 补给和情报还有很多别的用处，不算差额。
- `kind` 不传时输出汇总（PL_SUM、PL_NEED、PL_SELL、PL_BLOCK）；传 lab、shadow、pg、schematic、facility、upgrade 或 gts 时列出这一类的每个项目；传 repeat 列出可重复的项目；传 sell 列出全部能卖的东西。没有项目时为 `cnt=0`。
- 不读剧透字段。导出里找不到显示名时写 `(无显示名)`。

| 记录 | 含义 |
|---|---|
| `PL_SUM` | 剩下的一次性项目：cnt 为总数；by 为各类个数；repeat_cnt 为可重复的项目数 |
| `PL_NEED` | 项目要用的每种材料，最缺的在前，不含补给和情报：t、n；need 为合计需求；have 为库存；left 为差额，负数表示不够；by 为各类的需求；price 为黑市收购单价，界面不显示；rep 为也用这种材料的可重复项目 |
| `PL_SELL` | 黑市能卖的东西，界面不显示。扣掉需求还有剩的材料每种一行：t、n；sell 为能卖的数量；`basis=已列项目` 表示只扣了已列项目的需求，没算以后才出现的项目；price 为单价；batch 为几个一卖；rep 同 `PL_NEED`；req_by 为要求持有它的项目。`kind=sum`：val 为这些材料全卖能得的补给，cnt 为材料种数。`kind=other`：材料以外的物品，items 写成 `名x数量(单价 补给)`，`(要求)` 表示有项目要求持有。`kind=unpriced`：还没定价的物品。没有能卖的货物信息时只有 bm，为黑市状态。汇总只列和项目有关的，其余折叠成 cnt 和 val，`kind=sell` 列出全部 |
| `PL_BLOCK` | 卡住的项目，按没满足的要求各一行：why 为 tech、item、equip、facility、upgrade、objective、science、engineering、rank、class 或 special，界面不显示；cnt 为项目数；req 为具体缺什么和各挡住几个项目；why=tech 时改为 next（现在能开始的前置科研）和 wait（正在进行的前置科研）；projects 为 special 卡住的项目名。why=cost 为只差材料的项目，by 为每种材料不够的项目数 |
| `PL_PJ` | 指定 kind 时这一类的每个项目，满足要求的在前：t、n；cost；short 为差额；unmet 为没满足的要求类别，界面不显示；`meets_req=0`；req、next、wait 同 `PL_BLOCK`；steps 为前面还要完成几个科研；facility 为升级所属的设施，`facility_built=0` 为没建；`autopsy=1`、`inspired=1`；`visible=0` 为现在不在游戏列表里，界面不显示；c 为 gts 项目限定的兵种 |
| `PL_ALT` | 所属 `PL_PJ` 的替代要求组，满足任一组即可：t；i 为第几组；tech、item 为要求；meets 为是否满足，界面不显示 |
| `PL_REPEAT` | 可重复的项目：kind；t、n；cost 为单价；short 为差额；`meets_req=0`；`visible=0` 同 `PL_PJ` |

#### 两份导出的变化

`changes`（MCP 工具 `changes`）在出完任务或过了几天之后用，回答和之前相比变了什么。只列有变化的内容，只写事实，不推断原因。例如士兵不在名单里了，可能是阵亡也可能是被解雇；任务消失了，可能是打完也可能是过期。士兵的意志和击杀数变化不列。

- 默认和最近一次进战术层之前的最后一份导出比较。`base` 指定别的基准，写成 `seq@游戏日期`，例如 `415@2035-11-17T19:41`，两个值都在各报告的首行里。
- 只能比较同一个日志里的两份导出，不能跨游戏重启。基准之后换了战役或回了档时不比较，输出 `CH_REFUSED`；读过档但没有回档时照常比较，并输出一行 `# warning`。
- 任务刚结束时弹出的界面上，导出可能还没包含战利品，回到复仇者号主界面后再查。
- 变化写成 `之前→现在`，数量另带差额，如 `308→559(+251)`。

| 记录 | 含义 |
|---|---|
| `CH_REFUSED` | 没有比较，不表示没有变化：why 为原因；base_ok 为最早能用的基准 |
| `CH_NONE` | 比较过，下面各项都没有变化 |
| `CH_RES` | 有变化的资源：supplies、intel、alloys、elerium、elerium_cores；team_ap 为共享技能点；scientists、engineers 为人数；monthly 为每月补给；contacts、power 写成 `已用/上限` |
| `CH_DOOM` | 化身计划：doom 为总进度；rest 为各来源解释不了的变化；lose_timer 为失败倒计时 `出现` 或 `消失`。进度条还没出现时不输出 |
| `CH_DOOM_SRC` | 进度有变化的任务：id；source_t；reg；doom；chg 为任务本身 `出现` 或 `消失` |
| `CH_SOLDIER` | 有变化的士兵：id、n、c、r；chg 为 `新加入`、`不在名单里了` 或 `回到兵营`（之前被俘）；captor 为新被俘时抓走他的人；status 和 hp 为新受伤或伤势加重；m 为新的疲惫或动摇；trait 为新的负面特质。好转不列 |
| `CH_BOND` | 新变成可以结成或升级羁绊的一对：ids 为两人；bond_to 为结成或升到的等级，如 `L2` |
| `CH_MIS` | 地图上 `出现` 或 `消失`（chg）的任务：id；n；reg；source_t；出现的另有 rw 为奖励 |
| `CH_DONE` | 完成的事项：kind 为 lab（科研）、pg（试验场的一次性项目）、facility（设施）或 covert（隐秘行动，不含结果）；items 为名字。可重复的试验场项目分不清做完还是取消，不列 |
| `CH_DARK` | 黑暗事件：id；n；t；chg 写成 `准备中→进行中`、`准备中→无` 等，`已揭示` 为秘密事件被揭示。一次性事件生效和被挡下都是 `准备中→无` |
| `CH_CHOSEN` | 天选者：id；n 为称号；`chg=首次遇到`；`defeated=1` 表示新被击败；know 为知识等级变化（`CHOSEN.kn_level`，界面不显示）；hunt 为追猎阶段变化 |
| `CH_ITEM` | 物品数量变化：kind 为 weapon、armor、upg（武器配件）、pcs（芯片）、item（其他）或 corpse（尸体和残骸）；items 写成 `名 +N` 或 `名 -N`。数量含士兵身上的，所以换装备不算变化。无限物品不比较 |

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

- 不覆盖原版类，不创建也不提交 `XComGameState`，不调用会掷随机数或写缓存的函数。避开了哪些函数见 `DEVELOPMENT.md` 的"不能调用的游戏函数"。
- 从不导出：秘密黑暗事件背后是哪个事件、没揭示的天选者优缺点、隐秘行动风险预先掷好的结果和具体概率、游戏预先掷好的下次要塞加格数。
