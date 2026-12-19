# 开发说明

这份文档记录开发这个 mod 时需要知道的事：分支和提交规范、怎么配 SDK、踩过的坑、哪些游戏函数不能调用、导出怎么验证、还有哪些情况没验证过。使用方法见 [README.md](README.md)，输出格式见 [FORMAT.md](FORMAT.md)。

## 开发流程

1. **先查源码**：每个类名、字段和函数都先在 SDK 原版源码（`Development\SrcOrig\XComGame\Classes\*.uc`，宏定义在 `Development\SrcOrig\Core\Globals.uci`）里确认，并读到函数底部，确认没有副作用。名字像 `Get...` 的函数也可能写状态或掷随机数，见下文"不能调用的游戏函数"。
2. **编译**：运行 `build.cmd`，要求 0 错误 0 警告。
   ```powershell
   cmd /c "build.cmd default > build_last.log 2>&1"
   Select-String -Path build_last.log -Pattern 'WOTCStrategyExport\\.*(error|warning)|SUCCESS|FAIL|Crash detected'
   ```
   编译成功后会自动复制到游戏的 Mods 目录。**编译前先退出游戏**：游戏开着时 mod 的 `.u` 文件被占用，复制会一直重试（见下文"工具链的坑"）。脚本只在游戏启动时加载，改完要重启游戏才生效。
3. **运行**：先开 Steam，再运行 `launch_xcom2.cmd`，读档触发一次导出。
4. **查日志**：在 `Launch.log`（`%USERPROFILE%\Documents\my games\XCOM2 War of the Chosen\XComGame\Logs\`）里确认三件事：
   - 有 `Checking DLC installation for ...\Mods\WOTCStrategyExport`，说明 mod 被扫描到了；
   - 有成对的 `XSE|BEGIN` / `XSE|END`；
   - 没有与 XSE 相关的 `Error:` 或 `Accessed None`。
5. **验证**：用 `tools\xse_query.py read` 读出导出，和游戏界面截图逐项对照（见下文"验证方法"）。
6. **更新文档**：导出变了（增删了记录或字段、或字段含义变了）就升 `XSE_Exporter.uc` 里的 `XSE_FORMAT_VERSION`，并更新 FORMAT.md；导出不变、只改 spec 里的标记（如 `uiHidden`、`spoiler`）不升，见下文"分支和提交"。改 FORMAT.md 时必须同步改 `tools/XseExportSpec.json`，这是 `tools/Test-XseExport.ps1` 检查导出用的字段规范；查询工具也用它把子记录归到主记录下（`refs`），并标注界面不显示的字段（各记录的 `uiHidden`，和 FORMAT.md 里标"界面不显示"的字段一致），默认不返回剧透（`spoiler`、`spoilerRecord`，和 FORMAT.md 里标"剧透"的一致；什么算剧透见 CLAUDE.md）。

## 分支和提交

仓库采用 GitHub flow，提交信息采用 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/v1.0.0/)。

- `main` 始终是能编译、验证过的版本，不直接往 `main` 提交。
- 每个改动从 `main` 开一个新分支，分支名用 `<类型>/<简短描述>`，如 `feat/staff-export`、`fix/covert-risk`、`docs/format`。
- 推送分支后开 PR，验证通过再合并回 `main`，合并后删除分支。改了 mod 的要进游戏验证（见下文"验证方法"）；只改 `tools/` 的，用改动前后的工具读同一批已有日志，对比输出，每处差异都在预期内即可，不用进游戏。
- 提交信息格式为 `<类型>(<范围>): <描述>`，范围可省略，描述用中文。PR 标题也按这个格式写。
  - 类型：`feat`（新的导出内容）、`fix`（修正导出错误）、`docs`（只改文档）、`refactor`（不改输出的代码调整）、`build`（构建和启动脚本）、`chore`（其他杂项）。
  - 范围：`exporter`、`listener`、`scripts`、`docs` 等。
  - 输出格式有不兼容的变化（字段改名、删除或含义改变）时，在类型后加 `!`，如 `feat(exporter)!: ...`，并在正文写明变化。
- 什么时候升 `XSE_FORMAT_VERSION`：工具和文档只支持一个格式版本（`XseExportSpec.json` 的 `version`），不做向后兼容。导出的版本和它不一样时，查询工具直接报错，`Test-XseExport.ps1` 报一个错误、不检查内容（见 FORMAT.md 的"格式版本"）。版本号的用处是发现游戏里装的 mod 和仓库里的工具对不上，比如改了格式却忘了重新编译。所以只有 mod 的导出变了，也就是增删了记录或字段、或字段含义变了，才升版本，同一个 PR 里一起改：spec 的 `version`、FORMAT.md、`tools/tests` 里样本的 `v=`（`check-*.txt`；单元测试从 spec 读版本）。FORMAT.md 不写版本变更记录，变化写在 PR 和提交正文里。导出不变、只改 spec 里的标记（如 `uiHidden`、`spoiler`）不升，哪怕查询结果末尾的说明行跟着变了。只把输出改成符合 FORMAT.md 的修复（比如在建设施原来错导成空房）也不升，在 PR 里写明即可。briefing 的输出变了，升 `xse_query.py` 的 `BRIEFING_VERSION`。

### CI

GitHub Actions（`.github/workflows/script-tests.yml`）在 PR 和 `main` 上跑 `tools/tests` 里的测试，Windows 和 Ubuntu 各跑一遍：

```powershell
pwsh -File tools/tests/Invoke-CheckSamples.ps1     # 格式自检脚本和 XseExportSpec.json
python -m unittest discover -s tools/tests -p "test_*.py"   # 查询工具
```

Python 测试只用标准库；没装 `mcp` 包时，MCP 入口的冒烟测试会跳过。CI 里装了 `mcp`，本机要连它一起跑：`uv run --with "mcp>=2,<3" python -m unittest discover -s tools/tests -p "test_*.py"`。

Windows 上如果智能应用控制（Smart App Control）拦下 uv 自带的 Python，会报 `os error 4551` 或 "Application Control policy has blocked this file"。这时改装 python.org 的 Python，并在 uv 的配置文件里设 `python-preference = "only-system"`。

CI 不编译 mod，也不碰游戏：编译要用 War of the Chosen SDK，CI 里没有。所以 CI 通过只说明脚本没问题，改了 UnrealScript 仍要在本机编译、进游戏验证。改了 `tools/` 下的脚本，推送前先在本机跑一遍上面的测试。

## SDK 修复

War of the Chosen SDK 装好后不能直接命令行编译，需要先改三处配置。改之前先备份原文件。

1. SDK 的 `XComGame\Config\DefaultEngine.ini`：删除 `+EditPackages=XCom_DLC_Day0`。
2. SDK 的 `XComGame\Config\XComEngine.ini`：删除 `EditPackages=XCom_DLC_Day0`。
3. SDK 的 `XComGame\Config\XComEditorUserSettings.ini`：`[SourceControl]` 下把 `Disabled=False` 改成 `True`。

网上的修复清单里还有一条"删除 `Development\SrcOrig\DLC_3\Classes` 下带 TLE 的文件"，但较新的 SDK 里已经没有这些文件。**照清单操作前先检查实际状态**，不要假设问题一定存在。

## 工具链的坑

| 问题 | 原因 | 解决办法 |
|---|---|---|
| 编译失败：找不到 `Get-FileHash` | 从 PowerShell 7 启动 Windows PowerShell 5.1 时，继承了 PS7 的 `PSModulePath`，导致 5.1 的模块加载错乱 | `build.cmd` 和 `launch_xcom2.cmd` 开头都写了 `set PSModulePath=`。从 pwsh 调用 powershell.exe 时都要先清掉这个变量 |
| 国服启动器的 mod 列表里没有本地 mod | 它只列出创意工坊订阅的 mod | 不用启动器，直接启动 `XCom2.exe -review -noRedscreens -allowconsole`。游戏目录有 `steam_appid.txt`，只要 Steam 开着就能直接启动 |
| 加进启用列表后 mod 仍没加载 | 国服启动器每次启动都会重写游戏的 `DefaultModOptions.ini`（启用列表）和用户的 `XComEngine.ini`，把 `ModRootDirs` 改成只有创意工坊目录 | 启动脚本每次都检查并补上这两处（改之前先备份）。用过一次国服启动器后，重新运行 `launch_xcom2.cmd` 即可 |
| 改了用户目录的 `XComModOptions.ini` 不生效 | 它末尾的 `[IniVersion]` 记录的是 Default 文件的哈希；Default 一变，游戏就会按 Default 重新生成它 | 改游戏目录下的 `DefaultModOptions.ini` |
| 改配置时游戏还开着 | 游戏退出时可能把内存里的配置写回 | 启动脚本检测到 `XCom2` 进程在运行时直接拒绝执行 |
| 在主菜单崩溃，日志里有 `Failed to find function DLCInfoUpdateWeaponMaterial in PD_XGWeapon` | 当时 Steam 没开（日志里是 `STEAMWORKS initialized 0`）。出问题的类来自其他创意工坊 mod，不是本 mod。是不是 Steam 没开导致的，没有完全证实 | 启动脚本会检查 Steam，没开就拒绝启动 |
| 编译器直接崩溃，日志里只有 `Crash Detected`，没有报错原因 | 见下文"UnrealScript 的坑"中结构体三元表达式一条 | 先看 SDK 的 `XComGame\Logs\*-Crash\*_Logfile.log`，崩溃前最后处理的是哪个文件，再查最近新加的不常见写法 |
| PowerShell 脚本输出多了空行 | `$x = if (...) { @(,$arr) }` 会把数组展开 | 改成按下标循环。涉及嵌套数组的赋值都要小心展开问题 |
| 编译卡在 `Copying built mod to game directory...` 不动 | 游戏开着，`WOTCStrategyExport.u` 被占用。X2ModBuildCommon 用 Robocopy `/R:1000000 /W:30` 复制，每 30 秒重试一次，几乎不会自己停 | 退出游戏，复制会在下一次重试时自动完成；以后编译前先退出游戏 |
| 控制台命令输入后看起来没反应 | 中文输入法可能让输入变成 `XsXSEExport` 这样的乱码；命令本身也不会在屏幕上给提示。用 `~` 打开的大控制台里，输入的字看不见，但命令照常执行 | 先切到英文输入法；结果只在日志里 |

## UnrealScript 的坑

| 问题 | 解决办法 |
|---|---|
| `a && b ? x : y` 报错 `Right type is incompatible with '&&'` | 三元运算符优先级比 `&&` 高。先算出一个 bool 局部变量，再写三元表达式 |
| 三元表达式的两个分支是结构体（如 `StrategyCost`）时，编译器直接崩溃 | 结构体的二选一改用 if/else |
| `State` 不能当变量名 | 它是关键字。类似的还有 `Class`、`Default`、`Self`、`Super`、`Global` |
| `Booleans may not be out parameters` | 不允许 `out bool`，改成 `out int` |
| 局部数组报 `local variable used before assigned a value` | 空数组直接传给函数也会警告，先写 `Arr.Length = 0;` |
| 没用到的局部变量会报警告 | 删掉 |
| 没有 `Trim()`；字符串里 `"\\"` 是一个反斜杠，`"\n"` 不是换行 | 写代码前查 `Core\Classes\Object.uc` 和 `Globals.uci`。日志用 `` `log(msg,,'Tag') ``，枚举转名字用 `GetEnum(Enum'X', v)` |
| `SetTimer` 挂在 `WorldInfo` 上被拒（`SetTimer() called on bStatic Actor`） | WorldInfo 是静态 Actor。计时器挂到 `` `HQPRES `` 或一个正常的 UIScreen 上。注意 HQPRES 不是一直存在的：每次换地图（读档、战术层和战略层之间切换）后它都是新对象，不要保存它的引用 |
| 要跨读档、跨换地图保留的状态（导出序号、load 计数、去重记录） | listener 和其他对象的实例变量能不能跨读档保留，源码里看不出来。状态放在 DLCInfo 类的类默认值上，只在它自己的 static 函数里用 `default.X = ...` 修改。运行时给 `default.X` 赋值只能用于 config 变量（`Engine\Classes\GameInfo.uc` 的注释说非 config 变量会编译报错），所以声明成 `var config`，但绝不调用 `SaveConfig` / `StaticSaveConfig`，也不加 ini 条目。只存 int、string 和它们的数组，不存 Actor、界面或游戏状态的引用。写法还没编译验证，见"还没验证的情况" |
| Launch.log 里中文变成乱码 | Launch.log 只能写 ASCII。所有显示名都转成 `\uXXXX`，由 `xse_query.py` 解码，不要改回直接输出中文 |
| 散兵、圣殿骑士的左手武器显示名是 `Error! WristBladeLeft_MG has no FriendlyName!` | 外观用的副手物品没有本地化名。`CleanItemName()` 把这种名字置空，只保留模板名 |
| 正在建造的房间导成了 `state=empty` | 设施建好之前没有挂到房间上（`Room.GetFacility()` 为空），而是房间的建造项目（`XComGameState_HeadquartersProjectBuildFacility`）的 `ProjectFocus`。照原版 `UIFacilityGrid_FacilityOverlay.GetFacility` 从项目取 |

## 不能调用的游戏函数

本 mod 只读：不创建、不提交 `XComGameState`，不掷随机数，不写缓存。下面这些原版函数看起来只读，实际不是，已改为自己按原版公式计算或跳过。

| 函数 | 问题 | 替代做法 |
|---|---|---|
| `XComHQ.GetAvailableTechsForResearch()` | 可研究列表为空、又没有存着的突破科研时，会用 `SYNC_RAND` 随机选一个突破科研并提交游戏状态。`XComGameState_Tech.GetProjectPoints()` 对突破科研也会间接调用它 | 自己复刻筛选逻辑（`IsTechAvailableForResearch` 本身只读）；会触发那条分支时突破科研的时间输出 `hours=-2` |
| `GetResearchHours`、`GetItemBuildTime` | 用 `CreateChangeState` 建一个临时项目算时间，用完清理但不提交 | 按原版公式自己算。如果其他 mod 改了公式会有偏差，所以验证时要对照界面上的天数 |
| `Room.GetLootString`、`Room.GetEstimatedClearHours`、`XComHQ.GetFacilityBuildEstimateString` | 建临时游戏状态 | 战利品直接读 `Room.Loot.LootToBeCreated` 计数；时间自己算 |
| `Room.GetUpgradeProject` | 会访问可能为 none 的项目字段 | 不调用 |
| `Item.GetMyWeaponUpgradeTemplates()` | 把查到的配件模板缓存在物品对象上（`m_arrWeaponUpgradeTemplates`） | 用 `GetMyWeaponUpgradeTemplateNames()` 取名字，自己用 `FindItemTemplate` 查模板 |
| `CovertAction.CanActionBeDisplayed()` | 对主线和"需要可用"类行动会调用奖励模板的 `IsRewardAvailableFn`；工程师、科学家奖励的这个函数在人员多时会 `Roll()` | 自己重写这个判断，只调用 7 个已确认只读的原版检查；mod 加的奖励检查跳过并标 `availability_unchecked=1` |
| `StrategyCard.CanBeRemoved()` | 建临时游戏状态 | 不导出这一项 |
| Highlander 的 `Unit.RealizeItemSlotsCount()` | 直接改传进来的单位的属性；军械库传的是 history 里的对象。mod 按原版源码编译，本来调不到，这里记下来，防止以后改用 Highlander 编译时误用 | 读 `GetCurrentStat(eStat_UtilityItems)` |
| `UpdateSelectedMissionData`、`CacheSelectedMissionData` | 影子室的敌人信息在玩家打开任务界面时才生成，会掷随机数并提交游戏状态 | 只读游戏已经缓存的数据，没有缓存时输出 `status=not_cached` |
| `Unit.HasSoldierAbility`，以及调用它的 `HasAvailablePerksToAssign`、`HasPurchasedPerkAtRank`、`MeetsAbilityPrerequisites` | native，不是 const，看不到函数体，没法确认没有副作用 | 晋升相关的判断（`perk_available`、`S_PERK`）和灵能训练的可选技能（`S_PSI_NEXT`，原版 `UIChoosePsiAbility.GetAbilities` 用它判断是否已学）改为查 `GetEarnedSoldierAbilities()`。注意 v8 的 `grenade_slot`、`ammo_slot`、`heavy_slot` 用的 `HasGrenadePocket` 等内部仍会调用它 |
| `AlienHQ.GetFacilityDoomHours()` | 用 `SYNC_RAND` 掷下一段外星设施化身计时 | 只读 `FacilityDoomIntervalEndTime` / `FortressDoomIntervalEndTime` |
| `Haven.GetScanIntelReward()` | 用 `SYNC_RAND` 掷派系总部扫描给的情报数 | 不导出这个数 |
| `BlackMarket.UpdateBuyPrices()`、`BlackMarket.GetItemPrice()` | 给还没定价的物品用 `SYNC_RAND` 掷价格，并写进黑市状态 | 只读存好的价格表 `BuyPrices`；没有价格的物品标 `price_pending=1` |
| `BlackMarket.UpdateTechRushItems()`、`BlackMarket.UpdateHuntChosenItems()` | 购买界面打开时调用：改货物列表和价格，再提交游戏状态 | 只读存着的 `ForSaleItems`；已经研究完或不能再加速的加速研究标 `stale=1`（用只读的 `Tech.CanBeRushed`） |
| `UIChosenInfo`、`UIAdventOperations` 的初始化 | 打开界面时会提交一个事件状态（触发剧情语音），黑暗事件卡片在 `bChosenActionEvent` 时也会提交 | 只读数据，不调用界面函数。另外 `AlienHQ.bHasSeenDoomMeter` 由界面自己写，mod 不写 |

打开下面这些界面时 history 序号也会增加。这是游戏自己提交的游戏状态，不是本 mod 造成的，导出发生在提交之后（详见 FORMAT.md 的"触发"）：

- 选择研究：提交 `OpenChooseResearch`；科研树耗尽时 `GetAvailableTechsForResearch` 随机选突破科研并提交。
- 黑市购买：重算加急科研的价格并提交。
- 黑市出售：给还没定价的物品随机定价并提交。
- 抵抗报告：提交月度报告的叙事事件。
- 抵抗命令：每次打开都提交 "Policy Screen Init"。
- 隐秘行动：每次打开都提交叙事事件，其中有随机数。
- 晋升：打开之前游戏先调用 `PromoteSoldier` 完成晋升并提交。

## 验证方法

改了导出代码后进游戏触发一次导出，再截下表中的界面逐项对照。标"自己算的"的数值最容易出偏差，要重点看。

| 内容 | 要截的界面 | 对照重点 |
|---|---|---|
| 士兵、任务 | 编队界面、兵营、各任务详情 | 士兵属性和装备；编队界面里在队士兵的状态统一显示"任务中"，真实状态看 `hq_status` |
| 资源、仓库 | 顶部资源栏、仓库 | 数量和条目一一对应 |
| 科研、工程 | 研究所"选择研究"列表、试验场队列和项目列表、工程部"制造物品"三个标签页 | 条目不多不少；`days`（自己算的）；`cost` 和 `can_start` / `can_build` 是否和界面的红色或可点击状态一致 |
| 设施 | "建造设施"模式下的设施格、未挖掘格子的悬停提示、设施列表、员工面板、升级列表 | 每个格子的 state；挖掘奖励 `loot`（自己数的）；剩余天数和建造天数 |
| 抵抗网络 | 地球仪地区标签、联系和中继弹窗、大陆加成提示、抵抗命令界面、隐秘行动列表和详情 | 联系费用和天数（自己算的）；地区收入；隐秘行动的风险等级、状态，以及哪些行动出现在列表里（列表过滤是自己重写的） |
| 威胁 | 地图顶部化身进度条和设施图标、黑暗事件界面两页、每个天选者的情报界面 | 化身进度格数；倒计时周数（自己算的）；天选者优缺点哪些显示、哪些是"未知" |
| 晋升和能力点 | 兵营士兵头部（战斗智力、AP）、兵营列表的晋升图标、普通兵种的晋升界面、训练中心里的晋升界面（英雄和普通兵种各一个） | `ap` / `ap_hidden`；`can_rank_up`、`perk_available` 和晋升图标；每格的 `ap_cost`（自己算的）和 `can_buy` 是否和图标颜色一致；`S_PERK` 和 `S_PERK_HIDDEN` 的分界是否和界面上能看到的格子一致 |
| 设施格位置 | "建造设施"模式下的设施格 | 四个角（map 3、5、12、14）的 `col` |
| 事件列表 | 地球仪右侧的事件列表 | 条目、顺序、文字和天数 |
| 装备和特质 | 军械库的装备界面、武器改装界面、神经芯片植入界面、技能列表切换到特质、游击战术学院 | 通用物品格数和已用格数；配件槽"剩余/总数"；特质列表；学院每项的费用和能不能买 |
| 士兵属性 | 军械库的士兵面板（穿特殊护甲的、有技能加成的如掷弹兵的护甲衬垫、灵能兵各一个） | 每项"值+加成"和 `<属性>`、`_abil`、`_gear` 是否对得上 |
| 羁绊进度 | 士兵羁绊界面的表头和列表、兵营列表的羁绊图标 | 进度条长度和 cohesion / threshold；契合度文字和 compat_label；"创造羁绊"按钮和 `ready=1` |
| 外星统治者 | 没有战略层界面，对照玩家自己的战术层经历 | 见过、打死的统治者和 `RULER` 一致 |
| 灵能训练（v10） | 灵能实验室里给灵能兵选技能的界面、事件列表里的灵能训练 | 列出的 3 个技能和 `S_PSI_NEXT` 一致；天数（自己算的）；进行中的训练剩余天数和 `S_PSI_TRAIN` |
| 被俘士兵（v10） | 营救士兵的隐秘行动详情、天选者情报界面的俘虏数 | 名字、军衔和 `SOLDIER captured=1`；`rescue_action_id` 指向那个隐秘行动 |
| 新兵池（v10） | 招募界面 | 人数、名字、费用；属性要招募后在兵营对照 |
| 天选者行动、月末、化身（v10） | 天选者情报界面、事件列表的空投补给、地球仪 | `action_t` 和行动名对得上；`month_end_h` 和事件列表天数一致；任务过期后 `accelerating=1` |
| 扫描点（v11） | 地球仪底部的扫描栏、传闻和补给空投点的悬停提示、派系总部的扫描按钮、复仇者号所在位置 | 扫描点不多不少；每个的天数和进度条；传闻的奖励类型；补给空投点剩余的补给和天数（自己按整批算的）；`AVENGER` 的 `at_id` 指向复仇者号停的地方 |
| 黑市（v11） | 黑市的购买和出售界面、扫描栏的黑市图标 | `BLACK_MARKET state`；购买：货物、数量、价格、买不买得起；出售：物品、数量、单价（自己算的：加成和上限）、感兴趣的物品；没进过黑市时是不是 `_HIDDEN` |
| 晋升格子（v11） | 英雄的晋升界面、训练中心里普通兵种的晋升界面 | 界面上看得到的随机格子是 `S_PERK rolled=1`；看不到的随机格子是 `S_PERK_ROLLED`；按配置固定、看不到的是 `S_PERK_HIDDEN` |
| 任务过期和科研树耗尽（v11） | 地球仪任务图标的"即将过期"标记、研究所"选择研究"列表 | `expiring=1` 和标记一致；`tree_exhausted=1` 时打开列表会出现随机抽的突破科研 |

已知的近似：`FAC_BUILD` 的耗电按普通房间算（电力线圈房间里任何设施都不耗电）；建造天数按"没有指派工程师"算；`clear_hours` 按"当前已派人数，至少 1 人"算。

## 还没验证的情况

以下情况的代码已写，但验证用的存档里没有，还没和界面对照过。

- **设施**：
  - 未挖掘的格子：清理费用、挖掘奖励 `loot`、`clear_hours`。需要一个早期存档。
  - 挖掘中格子的剩余时间和 `R_STAFF kind=build` 槽位（建造中的已对照）。
  - 升级建造中的 `R_UPGRADE status=building`。WOTC 的设施升级似乎都是立即完成，可能永远不会出现。
  - 设施格悬停时显示的状态文字，如灵能实验室的训练状态。
- **抵抗网络**：可开始和需要影响力的隐秘行动；正在扫描联系或建中继的地区。
- **威胁**：
  - 隐藏的黑暗事件（`secret=1`）。
  - 未揭示的天选者优缺点（`hidden=1`）。
  - 化身计划完成后的 `lose_timer`，以及进度条出现前的 `meter_hidden=1`。
  - 要塞的化身进度地图上不单独显示，只能从总数推算。
- **科研**：
  - 影子室研究列表。
  - 各科研的天数，只核对过界面上直接显示的两项。
  - 试验场队列 `PG_QUEUE`。
  - research、proving_ground、threats 的 `SECTION` 的 `count`：只在个别条目取不到游戏状态或模板时，才会和按引用个数算的结果不同，验证用的存档里没碰到。
- **任务**：影子室建成前出击过、没打下来、仍在地图上的任务，影子室建成后不打开任务界面就导出：会不会出现 `status=ok`、`shadow_count` 为空而 `count` 有数字。
- **战役和时间线**：
  - 计时器挂在旧的 HQPRES 上时，读档或切换战术层、战略层会怎样：计时器会不会丢、会不会报错。源码里得不出结论（在 native 里）。从编队界面立刻出击、读档、从战术层回来，这几次换地图时都没有挂着的计时器，没丢导出、没有错误，但这种情况本身没触发。
  - 读另一个战役的存档：`campaign_changed=1`，该战役第一次导出 `rewind=0`。
  - 开新战役并跳过教程：首关有 `PHASE`，首关回来是 `new_campaign`，第二次回来是 `from_tactical`。
  - 挑战模式、多人对战开局时，游戏发出开新战役通知带的可能是战略层的开局状态，`load` 会不会因此加 1。
  - 多小队任务：`in_squad` 只看 `XComHQ.Squad`，另外存在 `AllSquads` 里的小队不算，没和界面对照过。
- **触发**：
  - 月末报告里的天选者活动页（`UIResistanceReport_ChosenEvents`）、新命令卡弹窗、教程弹窗：先出 SKIP、关掉后再出 `_focus` 的路径。
  - 晋升界面上弹出确认框时的同一条路径。
  - 影子室资料库（`UIShadowChamberArchives`）：应该没有输出。
- **脚本**："文档"被 OneDrive 重定向时，各脚本的默认日志路径（用 `GetFolderPath('MyDocuments')`）。
- **装备和特质**（v8）：
  - 刚换过护甲、还没打开过军械库的士兵：`util_slots` 是否已经更新。Highlander 的装备界面每次打开前都会重算格数，导出读的是存着的值。
  - 死神学了战术装具（`TacticalRigging`）后是否显示 1 格。
  - `S_TRAIT_PENDING`：存档里有没有士兵带着还没获得的特质。
  - 原版不会出现、但代码已写的：`ammo_slot=1`、`positive=1`、加了 `bExtraWeaponUpgrade` 的配件槽（只有从原版存档转过来的战役可能有）。
- **晋升和能力点**（v8）：
  - "是否已学"按已获得的技能判断，没调用 native 的 `HasSoldierAbility`（它还会查装备等带来的同名技能）：对照英雄晋升界面里已学的格子和晋升图标。
  - 晋升界面打开前游戏先提交晋升，之后导出的 `can_rank_up` 应为 0。出击回来时 `bRankedUp` 什么时候清掉，源码里没追到，结算界面前后的 `can_rank_up` 要实测。
  - 训练中心里普通兵种 branch 2 那一行的显示（原版兵种的 `AbilityTreeTitles` 只有 2 个）；本级还没选技能时，branch 0、1 在训练中心里是否显示 0 AP；英雄上校级 branch 3（XCOM 技能）的价格是 15 还是 25。
  - 在隐秘行动中的士兵训练中心里选不了，`can_buy` 没考虑这一点。
- **设施格位置**：`col` 的左右方向是从手柄导航代码推出来的（真实位置来自关卡里的摆放），要在建造模式下截图确认。
- **事件列表**：员工指令（`CurrentOrders`）在 WOTC 里没找到会产生它的地方，可能永远不出现；`prompt=1` 的三种文字。
- **任务**：买过"额外士兵"情报选项并打完那个任务后，其他任务的 `squad_max` 会不会多 1（取决于 `ExtraSoldier_Intel` 标签什么时候清掉）。
- **士兵属性**（v9）：`_abil`、`_gear` 用的是士兵面板同样的两个函数（`GetUIStatFromAbilities`、`GetUIStatFromInventory`），没有对照过护甲、灵能兵和技能加成的面板。mod 加的装备或技能如果给 UI 加成配了显示条件函数（`ShouldStatDisplayFn`），导出时也会调用它，和打开面板时一样。
- **羁绊进度**（v9）：
  - 羁绊界面的凝聚力是不是只有进度条，有没有数字或提示框。
  - `ready=1` 和 `S_BOND_AVAIL` 是否一致：前者按 `CanHaveBondAtLevel` 现算，后者读游戏记在一方身上的标志（native 的 `HasSoldierBondAvailable`，实现看不到）。
  - 2、3 级羁绊正在康复中心训练时，`ready` 仍是 1（等级要训练完才加）。
  - 有一方被天选者俘虏时，这一对不输出（只输出两人都在士兵列表里的对），`S_BOND` 照常。
- **外星统治者**（v9）：
  - 第一次遇到统治者后，`SeenCharacterTemplates` 里是否真的有它：揭示敌人时游戏每次只记第一个没见过的类型，和其他新敌人一起出现时可能漏记。这时 `seen=0`，打死后仍会因 `defeated=1` 输出。
  - 没装 DLC_2 时不输出、也不报错（本机装了 DLC_2，测不了）。
  - 待办：遭遇次数、逃跑、剩余血量、整合 DLC 下外星设施的"强大外星人"警告都没导出。这些只存在 DLC_2 的 `XComGameState_AlienRulerManager` 里，引用它会让 mod 依赖 DLC_2 脚本包。不引用它的办法都没找到可靠的：UnrealScript 没有按名字读属性的函数（`Core\Classes\Object.uc` 里没有）；`ToString(true)` 是 native、不是 const，输出格式也不确定；统治者的战略层本体 Unit 和战术层留下的同模板 Unit 从源码里分不清；读次数要调 native 非 const 的 `GetUnitValue`。可能的路子是把这部分放进单独依赖 DLC_2 的脚本包，主包按需动态加载，没验证过。
- **v10**：
  - 已对照：`S_PSI_NEXT` 的技能、顺序和天数（训练中按 `after_training=1` 推算的和训练完成后的都对过）、`S_PSI_TRAIN`；天选者俘虏的 `captor*` 和 `rescue_action_id`；`RECRUIT` 的名单、顺序、费用和招募后的属性；`CHOSEN action_t`；`month_end_h`。
  - `S_PSI_NEXT`：暂停训练（`resume=1`）的情况没遇到过；灵能兵军衔到顶后训练会不会仍按升一级算；同层技能的顺序（排序函数照抄界面，没遇到同层的情况）。
  - 被俘士兵：ADVENT 俘虏（不是天选者抓走的）和 `rescue_mission_id` 没遇到过。
  - `facility_doom_h`、`fortress_doom_h`：没有和实际 +1 的时刻对照过；加速开始、结束时游戏会重算到点时间。`accelerating=1` 没遇到过（任务过期后才有）。
- **v11**：
  - 已对照：
    - 扫描点：数量、种类、名字、传闻的奖励类型和天数、派系总部的模式；`AVENGER` 的 `at_id` 在地区和黑市两种情况。
    - 黑市购买界面：货物、顺序、价格、买不买得起（加速研究这次没被重算、挪动）。
    - 黑市出售界面：33 样物品的顺序、数量、单价，包括打开界面时才定价的 11 样（出售界面打开时的导出里已有价格；打开前的导出是 `price_pending=1`）。
    - 晋升格子：散兵下士和榴弹兵上尉（训练中心）。`S_PERK`、`S_PERK rolled=1`、`S_PERK_HIDDEN`、`S_PERK_ROLLED` 和界面上的格子、"???" 一一对应。
  - 派系总部的扫描是循环的（`XComGameState_Haven.Update`），界面上不显示时间；scan_h 是离这一轮扫完的小时数，只有"获得情报"模式每轮给情报。briefing 只在这个模式下列出。没有在游戏里等到一轮扫完对照过。
  - 补给空投点：验证用的存档里没有。剩余补给、scan_days（游戏另算的整批补给天数）还没和悬停提示对过。
  - `expiring=1`：验证用的存档里没有即将过期的任务。
  - 传闻的 `despawn_h` 没有和实际消失的时刻对照过。
  - 天选者情报在找到要塞以后，打开购买界面时会被游戏下架（`UpdateHuntChosenItems`）。导出不标这种情况：判断要调用奖励模板的 `IsRewardAvailableFn`，所以不调。
  - `BM_SELL` 的顺序：界面的 `Sort(SortByInterest)` 不是稳定排序，"其他已定价的"那部分顺序可能和界面不同。这次 33 样完全一致。
  - `BM_BUY` 的 pos 是游戏存的顺序。打开购买界面时游戏会把加速研究挪到列表末尾，所以顺序可能和界面不同（这次加速研究本来就在末尾）。
  - `new_goods=1` 对应的扫描栏提醒标记长什么样，还没截过图。黑市没出现（`hidden`）、要扫描（`needs_scan`）和 `_HIDDEN` 记录都没遇到过。
  - `AVENGER` 的 `at_kind=haven`（不属于派系的据点，如开局地区）和 `mission` 都只从源码推出，没遇到过。
- **其他**：
  - 不在编队里的士兵（疲惫、隐秘行动、羁绊、技能）。
