# 开发说明

这份文档记录开发这个 mod 需要了解的内容：分支和提交规范、怎么配 SDK、踩过的坑、哪些游戏函数不能调用、导出怎么验证，以及还有哪些情况没验证过。使用方法见 [README.md](README.md)，输出格式见 [FORMAT.md](FORMAT.md)。

## 开发流程

1. **先查源码**：写代码前，先在 SDK 原版源码里确认每个类名、字段和函数。类源码在 `Development\SrcOrig\XComGame\Classes\*.uc`，宏定义在 `Development\SrcOrig\Core\Globals.uci`。函数必须读到底，确认没有副作用。名字像 `Get...` 的函数也可能写状态或掷随机数，见下文"不能调用的游戏函数"。
2. **编译**：运行 `build.cmd`，要求 0 错误 0 警告。
   ```powershell
   cmd /c "build.cmd default > build_last.log 2>&1"
   Select-String -Path build_last.log -Pattern 'WOTCStrategyExport\\.*(error|warning)|SUCCESS|FAIL|Crash detected'
   ```
   编译成功后，会自动复制到游戏的 Mods 目录。**编译前先退出游戏**。游戏开着时，mod 的 `.u` 文件被占用，复制会一直重试，详见下文"工具链的坑"。脚本只在游戏启动时加载，改完要重启游戏才生效。
3. **运行**：先开 Steam，再运行 `launch_xcom2.cmd`，读档触发一次导出。
4. **查日志**：打开 `Launch.log`，路径在 `%USERPROFILE%\Documents\my games\XCOM2 War of the Chosen\XComGame\Logs\`。确认以下三件事：
   - 有 `Checking DLC installation for ...\Mods\WOTCStrategyExport`，说明 mod 被扫描到了；
   - 有成对的 `XSE|BEGIN` / `XSE|END`；
   - 没有与 XSE 相关的 `Error:` 或 `Accessed None`。
5. **验证**：用 `tools\xse_query.py read` 读出导出内容，与游戏界面截图逐项对照，详见下文"验证方法"。
6. **更新文档**：
   - 导出有变化时，升级 `XSE_Exporter.uc` 里的 `XSE_FORMAT_VERSION`，并更新 FORMAT.md。变化指增删记录或字段，或字段含义改变。
   - 导出不变、只改 spec 里的标记时，不升这个版本号，详见下文"分支和提交"。这类标记例如 `uiHidden`、`spoiler`。
   - 改 FORMAT.md 时，必须同步改字段规范 spec，即 `tools/XseExportSpec.json`。`tools/xse_format.py` 用它检查导出格式。
   - 查询工具也用这份规范做三件事：
     - 用 `refs` 把挂在主记录下面的子记录归到主记录下；
     - 按各记录的 `uiHidden` 标注界面不显示的字段，与 FORMAT.md 里的"界面不显示"保持一致；
     - 按 `spoiler` 和 `spoilerRecord` 默认不返回剧透，与 FORMAT.md 里的"剧透"保持一致。什么算剧透见 CLAUDE.md。

## 分支和提交

仓库采用 GitHub flow，提交信息采用 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/v1.0.0/)。

- `main` 始终保持能编译、验证过的状态，不直接往 `main` 提交。
- 每个改动从 `main` 开新分支，命名为 `<类型>/<简短描述>`，例如 `feat/staff-export`、`fix/covert-risk`、`docs/format`。
- 推送分支后开 PR，验证通过再合并回 `main`，合并后删除分支。
  - 改了 mod 的要进游戏验证，详见下文"验证方法"。
  - 只改 `tools/` 的不用进游戏。用改动前后的工具读同一批已有日志并对比输出，每处差异都在预期内即可。
- 提交信息和 PR 标题格式为 `<类型>(<范围>): <描述>`。范围可省略，描述用中文。
  - 类型：`feat`（新的导出内容）、`fix`（修正导出错误）、`docs`（只改文档）、`refactor`（不改输出的代码调整）、`build`（构建和启动脚本）、`chore`（其他杂项）。
  - 范围：`exporter`、`listener`、`scripts`、`docs` 等。
  - 输出格式有不兼容变化时，在类型后加 `!`，例如 `feat(exporter)!: ...`，并在正文写明变化。不兼容变化包括字段改名、删除或含义改变。
- **什么时候升 `XSE_FORMAT_VERSION`**
  - 工具和文档只支持当前这一个版本，即 `XseExportSpec.json` 里的 `version`，不做向后兼容。
  - 导出的版本和它不一致时，查询工具直接报错；`xse_format.py` 只报一个错误，不再检查内容，见 FORMAT.md 的"格式版本"。
  - 版本号用来发现游戏里装的 mod 和仓库里的工具对不上，例如改了格式却忘了重新编译。
  - 只有 mod 的导出变了才升版本，包括增删记录或字段，以及字段含义变化。升级要在同一个 PR 里同步改三处：spec 的 `version`、FORMAT.md，以及 `tools/tests` 里样本的 `v=`。样本指 `check-*.txt`；单元测试会自动从 spec 读版本。
  - FORMAT.md 不写版本变更记录，变化写在 PR 和提交正文里。
  - 导出不变、只改 spec 里的标记时，不升版本，哪怕查询结果末尾的说明行跟着变了。这类标记例如 `uiHidden`、`spoiler`。
  - 只把输出修成符合 FORMAT.md 的改动也不升版本，例如在建设施原来错导成空房，在 PR 里写明即可。
  - 报告工具的输出变了，升 `tools/xse_<工具名>.py` 里的 `VERSION`。

### CI

GitHub Actions 在 PR 和 `main` 上跑 `tools/tests` 里的测试，配置文件是 `.github/workflows/script-tests.yml`。测试会在 Windows 和 Ubuntu 上各跑一遍：

```powershell
python -m unittest discover -s tools/tests -p "test_*.py"   # 查询工具，格式自检脚本和 XseExportSpec.json
```

Python 测试只用标准库。没装 `mcp` 包时，MCP 入口的冒烟测试会跳过。CI 里装了 `mcp`，本机要连它一起跑，命令是 `uv run --with "mcp>=2,<3" python -m unittest discover -s tools/tests -p "test_*.py"`。

Windows 上如果智能应用控制（Smart App Control）拦下 uv 自带的 Python，会报 `os error 4551` 或 "Application Control policy has blocked this file"。这时改装 python.org 的 Python，并在 uv 的配置文件里设 `python-preference = "only-system"`。

CI 不编译 mod，也不碰游戏。因为编译要用 War of the Chosen SDK，CI 里没有。CI 通过只说明脚本没问题，改了 UnrealScript 仍要在本机编译并进游戏验证。改了 `tools/` 下的脚本，推送前先在本机跑一遍上面的测试。

## SDK 修复

War of the Chosen SDK 装好后，还不能直接用命令行编译。先备份原文件，再改下面三处配置。

1. SDK 的 `XComGame\Config\DefaultEngine.ini`：删除 `+EditPackages=XCom_DLC_Day0`。
2. SDK 的 `XComGame\Config\XComEngine.ini`：删除 `EditPackages=XCom_DLC_Day0`。
3. SDK 的 `XComGame\Config\XComEditorUserSettings.ini`：`[SourceControl]` 下把 `Disabled=False` 改成 `True`。

网上的修复清单里还有一条"删除 `Development\SrcOrig\DLC_3\Classes` 下带 TLE 的文件"，但较新的 SDK 里已经没有这些文件。**照清单操作前先检查实际状态**，不要假设问题一定存在。

## 工具链的坑

| 问题 | 原因 | 解决办法 |
|---|---|---|
| 编译失败：找不到 `Get-FileHash` | 从 PowerShell 7 启动 Windows PowerShell 5.1 时，会继承 PS7 的 `PSModulePath`，导致 5.1 加载模块错乱 | `build.cmd` 和 `launch_xcom2.cmd` 开头都写了 `set PSModulePath=`。从 pwsh 调用 powershell.exe 时都要先清掉这个变量 |
| 国服启动器的 mod 列表里没有本地 mod | 它只列出创意工坊订阅的 mod | 不用启动器，直接启动 `XCom2.exe -review -noRedscreens -allowconsole`。游戏目录有 `steam_appid.txt`，只要 Steam 开着就能直接启动 |
| 加进启用列表后 mod 仍没加载 | 国服启动器每次启动都会重写两份配置：游戏启用列表 `DefaultModOptions.ini` 和用户 `XComEngine.ini`，把 `ModRootDirs` 改成只剩创意工坊目录 | 启动脚本每次都检查这两处，缺了就补上，改之前会先备份。用过一次国服启动器后，重新运行 `launch_xcom2.cmd` 即可 |
| 改了用户目录的 `XComModOptions.ini` 不生效 | 它末尾的 `[IniVersion]` 存的是 Default 文件的哈希。Default 一变，游戏就会按 Default 重新生成它 | 改游戏目录下的 `DefaultModOptions.ini` |
| 改配置时游戏还开着 | 游戏退出时可能把内存里的配置写回 | 启动脚本检测到 `XCom2` 进程在运行时，直接拒绝执行 |
| 在主菜单崩溃，日志里有 `Failed to find function DLCInfoUpdateWeaponMaterial in PD_XGWeapon` | 当时 Steam 没开，日志里显示 `STEAMWORKS initialized 0`。出问题的类来自其他创意工坊 mod，不是本 mod。是不是 Steam 没开导致的，没有完全证实 | 启动脚本会先检查 Steam，没开就拒绝启动 |
| 编译器直接崩溃，日志里只有 `Crash Detected`，没有报错原因 | 见下文"UnrealScript 的坑"中结构体三元表达式一条 | 先看 SDK 的 `XComGame\Logs\*-Crash\*_Logfile.log`，找崩溃前最后处理的文件，再查最近新加的不常见写法 |
| PowerShell 脚本输出多了空行 | `$x = if (...) { @(,$arr) }` 会把数组展开 | 改成按下标循环。凡是嵌套数组赋值，都要小心展开问题 |
| 编译卡在 `Copying built mod to game directory...` 不动 | 游戏开着，`WOTCStrategyExport.u` 被占用。X2ModBuildCommon 用 Robocopy `/R:1000000 /W:30` 复制，每 30 秒重试一次，几乎不会自己停 | 退出游戏，复制会在下一次重试时自动完成。以后编译前先退出游戏 |
| 控制台命令输入后看起来没反应 | 中文输入法可能让输入变成 `XsXSEExport` 这样的乱码。命令本身也不会在屏幕上给提示。用 `~` 打开的大控制台里看不见输入的字，但命令照常执行 | 先切到英文输入法，结果只在日志里 |

## UnrealScript 的坑

| 问题 | 解决办法 |
|---|---|
| `a && b ? x : y` 报错 `Right type is incompatible with '&&'` | 三元运算符优先级比 `&&` 高。先算出一个 bool 局部变量，再写三元表达式 |
| 三元表达式的两个分支是结构体时，编译器直接崩溃，例如 `StrategyCost` | 结构体的二选一改用 if/else |
| `State` 不能当变量名 | 它是关键字。类似的还有 `Class`、`Default`、`Self`、`Super`、`Global` |
| `Booleans may not be out parameters` | 不允许 `out bool`，改成 `out int` |
| 局部数组报 `local variable used before assigned a value` | 空数组直接传给函数也会警告，先写 `Arr.Length = 0;` |
| 没用到的局部变量会报警告 | 删掉 |
| 没有 `Trim()`；字符串里 `"\\"` 是一个反斜杠，`"\n"` 不是换行 | 写代码前查 `Core\Classes\Object.uc` 和 `Globals.uci`。日志用 `` `log(msg,,'Tag') ``，枚举转名字用 `GetEnum(Enum'X', v)` |
| `SetTimer` 挂在 `WorldInfo` 上被拒，报错 `SetTimer() called on bStatic Actor` | WorldInfo 是静态 Actor。计时器挂到 `` `HQPRES `` 或正常的 UIScreen 上。注意 HQPRES 不是一直存在的：每次换地图后它都是新对象，例如读档、在战术层和战略层之间切换，不要保存它的引用 |
| 需要跨读档、跨换地图保留的状态，例如导出序号、load 计数和去重记录 | 源码里看不出 listener 和其他对象的实例变量能不能跨读档保留。做法是把状态放在 DLCInfo 类的类默认值上，只在它自己的 static 函数里用 `default.X = ...` 修改。`Engine\Classes\GameInfo.uc` 的注释说，运行时给 `default.X` 赋值只能用于 config 变量，非 config 变量会编译报错。因此声明成 `var config`，但绝不调用 `SaveConfig` / `StaticSaveConfig`，也不加 ini 条目。只存 int、string 和它们的数组，不存 Actor、界面或游戏状态的引用。这种写法已编译通过，v7 起在游戏里验证过：读档和换地图后 seq、load 接着增加；退出游戏后，用户目录的 XComGame.ini 里没有这个类的节 |
| Launch.log 里中文变成乱码 | Launch.log 只能写 ASCII。所有显示名都转成 `\uXXXX`，由 `xse_query.py` 解码。不要改回直接输出中文 |
| 散兵和圣殿骑士的左手武器显示名是 `Error! WristBladeLeft_MG has no FriendlyName!` | 外观用的副手物品没有本地化名。`CleanItemName()` 会把这种名字置空，只保留模板名 |
| 正在建造的房间导成了 `state=empty` | 设施建好前没有挂到房间上，`Room.GetFacility()` 为空。它是房间建造项目 `XComGameState_HeadquartersProjectBuildFacility` 的 `ProjectFocus`。照原版 `UIFacilityGrid_FacilityOverlay.GetFacility` 从项目里取 |

## 不能调用的游戏函数

本 mod 严格只读：不创建也不提交 `XComGameState`，不掷随机数，不写缓存。下面这些原版函数看似只读，实际有副作用，已改为按原版公式自行计算或跳过。

| 函数 | 问题 | 替代做法 |
|---|---|---|
| `XComHQ.GetAvailableTechsForResearch()` | 可研究列表为空、又没有存着的突破科研时，会用 `SYNC_RAND` 随机选一个突破科研并提交游戏状态。`XComGameState_Tech.GetProjectPoints()` 对突破科研也会间接调用它 | 自己复刻筛选逻辑，`IsTechAvailableForResearch` 本身只读。会触发这条分支时，突破科研的时间输出 `hours=-2` |
| `GetResearchHours`、`GetItemBuildTime` | 用 `CreateChangeState` 建一个临时项目算时间，用完清理但不提交 | 按原版公式自己算。如果其他 mod 改了公式会有偏差，验证时要对照界面上的天数 |
| `Room.GetLootString`、`Room.GetEstimatedClearHours`、`XComHQ.GetFacilityBuildEstimateString` | 建临时游戏状态 | 战利品直接读 `Room.Loot.LootToBeCreated` 计数；时间自己算 |
| `Room.GetUpgradeProject` | 会访问可能为 none 的项目字段 | 不调用 |
| `Item.GetMyWeaponUpgradeTemplates()` | 把查到的配件模板缓存在物品对象的 `m_arrWeaponUpgradeTemplates` 上 | 用 `GetMyWeaponUpgradeTemplateNames()` 取名字，再自己用 `FindItemTemplate` 查模板 |
| `CovertAction.CanActionBeDisplayed()` | 对主线和"需要可用"类行动，会调用奖励模板的 `IsRewardAvailableFn`。工程师和科学家奖励的这个函数在人员多时会 `Roll()` | 自己重写这个判断，只调用 7 个已确认只读的原版检查。其他 mod 加的奖励检查跳过，并标 `availability_unchecked=1` |
| `StrategyCard.CanBeRemoved()` | 建临时游戏状态 | 不导出这一项 |
| Highlander 的 `Unit.RealizeItemSlotsCount()` | 直接改传进来单位的属性，而军械库传的是 history 里的对象。mod 按原版源码编译，本来调不到它，这里记下来防止以后改用 Highlander 编译时误用 | 读 `GetCurrentStat(eStat_UtilityItems)` |
| `UpdateSelectedMissionData`、`CacheSelectedMissionData` | 暗影舱的敌人信息在玩家打开任务界面时才生成，会掷随机数并提交游戏状态 | 只读游戏已经缓存的数据。没有缓存时输出 `status=not_cached` |
| `Unit.HasSoldierAbility`，以及调用它的 `HasAvailablePerksToAssign`、`HasPurchasedPerkAtRank`、`MeetsAbilityPrerequisites` | native 且不是 const，看不到函数体，没法确认有没有副作用 | 晋升判断和灵能训练可选技能改为查 `GetEarnedSoldierAbilities()`。晋升判断包括 `perk_available` 和 `S_PERK`；灵能可选技能即 `S_PSI_NEXT`。原版 `UIChoosePsiAbility.GetAbilities` 用 HasSoldierAbility 判断是否已学。注意 v8 的 `grenade_slot`、`ammo_slot`、`heavy_slot` 用的 `HasGrenadePocket` 等内部仍会调用它 |
| `AlienHQ.GetFacilityDoomHours()` | 用 `SYNC_RAND` 掷下一段外星设施化身计时 | 只读 `FacilityDoomIntervalEndTime` / `FortressDoomIntervalEndTime` |
| `Haven.GetScanIntelReward()` | 用 `SYNC_RAND` 掷派系总部扫描给的情报数 | 不导出这个数 |
| `BlackMarket.UpdateBuyPrices()`、`BlackMarket.GetItemPrice()` | 给还没定价的物品用 `SYNC_RAND` 掷价格，并写进黑市状态 | 只读存好的价格表 `BuyPrices`。没有价格的物品标 `price_pending=1` |
| `BlackMarket.UpdateTechRushItems()`、`BlackMarket.UpdateHuntChosenItems()` | 购买界面打开时调用，会改货物列表和价格，再提交游戏状态 | 只读存着的 `ForSaleItems`。用只读的 `Tech.CanBeRushed` 判断，已研究完或不能再加速的加速研究标 `stale=1` |
| `UIChosenInfo`、`UIAdventOperations` 的初始化 | 打开界面时会提交事件状态来触发剧情语音。黑暗事件卡片在 `bChosenActionEvent` 时也会提交 | 只读数据，不调用界面函数。另外 `AlienHQ.bHasSeenDoomMeter` 由界面自己写，mod 不写 |

打开下面这些界面时，history 序号也会增加。这是游戏自己提交的游戏状态，不是本 mod 造成的：

| 界面 | 游戏提交了什么 |
|---|---|
| 选择研究 | 每次打开都提交 `OpenChooseResearch`。没有可研究的科研、也没有存着的突破科研时，还会随机选一个突破科研并提交 |
| 黑市购买 | 每次打开都提交一次：重算加速研究的价格，并下架用不上的天选者情报 |
| 黑市出售 | 有物品还没定价时随机定价并提交 |
| 抵抗报告 | 化身尸检完成之前，打开时提交议会发言的事件 |
| 抵抗命令 | 打开前提交 `OnViewStrategyPolicies`；打开时提交 "Policy Screen Init"，记下当前的命令卡槽。有新命令卡或第一次打开时，还会弹窗并提交 |
| 隐秘行动 | 每次打开都提交叙事事件，其中有随机数。打开时弹了教程的，等教程关掉、界面第一次重新获得焦点时才提交 |
| 晋升（三种） | 打开之前游戏先调用 `PromoteSoldier` 完成晋升并提交，包括随机分配兵种、技能 |

导出一般在提交之后。抵抗命令和隐秘行动在界面自己的 OnInit 里提交，要等界面加载完。月初报告这类流程里，地球仪先重新获得焦点，游戏才推入这两个界面，加载超过 0.75 秒时会先导出一次提交前的 `_focus`，再导出一次提交后的 `_open`。

## 验证方法

改完导出代码后，进游戏触发一次导出，再截下表中的界面逐项对照。标了"自己算的"的数值最容易出偏差，要重点看。

| 内容 | 要截的界面 | 对照重点 |
|---|---|---|
| 士兵、任务 | 编队界面、兵营、各任务详情 | 士兵属性和装备。编队界面里在队士兵的状态统一显示"任务中"，真实状态看 `hq_status` |
| 资源、仓库 | 顶部资源栏、仓库 | 数量和条目一一对应 |
| 科研、工程 | 研究所"选择研究"列表、试验场队列和项目列表、工程部"制造物品"三个标签页 | 条目不多不少；自己算的 `days`；`cost` 和 `can_start` / `can_build` 是否和界面的红色或可点击状态一致 |
| 设施 | "建造设施"模式下的设施格、未挖掘格子的悬停提示、设施列表、员工面板、升级列表 | 每个格子的 state；自己数的挖掘奖励 `loot`；剩余天数和建造天数 |
| 抵抗网络 | 地球仪地区标签、联系和中继弹窗、大陆加成提示、抵抗命令界面、隐秘行动列表和详情 | 自己算的联系费用和天数；地区收入；隐秘行动的风险等级、状态，以及哪些行动出现在列表里，因为列表过滤是自己重写的 |
| 威胁 | 地图顶部化身进度条和设施图标、黑暗事件界面两页、每个天选者的情报界面 | 化身进度格数；自己算的倒计时周数；天选者优缺点哪些显示、哪些是"未知" |
| 晋升和能力点 | 兵营士兵头部看战斗智力和 AP、兵营列表的晋升图标、普通兵种的晋升界面、训练中心里英雄和普通兵种各一个晋升界面 | `ap` / `ap_hidden`；`can_rank_up`、`perk_available` 和晋升图标；每格自己算的 `ap_cost` 和 `can_buy` 是否和图标颜色一致；`S_PERK` 和 `S_PERK_HIDDEN` 的分界是否和界面能看到的格子一致 |
| 设施格位置 | "建造设施"模式下的设施格 | 四个角的 `col`，即 map 3、5、12、14 |
| 事件列表 | 地球仪右侧的事件列表 | 条目、顺序、文字和天数 |
| 装备和特质 | 军械库的装备界面、武器改装界面、神经芯片植入界面、技能列表切换到特质、游击战术学校 | 通用物品格数和已用格数；配件槽"剩余/总数"；特质列表；学院每项的费用和能不能买 |
| 士兵属性 | 军械库的士兵面板。穿特殊护甲的、有技能加成的和灵能兵各一个，技能加成例如掷弹兵的护甲衬垫 | 每项"值+加成"是否和 `<属性>`、`_abil`、`_gear` 对得上 |
| 羁绊进度 | 士兵羁绊界面的表头和列表、兵营列表的羁绊图标 | 进度条长度和 cohesion / threshold；契合度文字和 compat_label；"创造羁绊"按钮和 `ready=1` |
| 外星统治者 | 没有战略层界面，对照玩家自己的战术层经历 | 见过、打死的统治者和 `RULER` 一致 |
| 灵能训练（v10） | 灵能实验室里给灵能兵选技能的界面、事件列表里的灵能训练 | 列出的 3 个技能和 `S_PSI_NEXT` 一致；自己算的天数；进行中的训练剩余天数和 `S_PSI_TRAIN` |
| 被俘士兵（v10） | 营救士兵的隐秘行动详情、天选者情报界面的俘虏数 | 名字、军衔和 `SOLDIER captured=1`；`rescue_action_id` 指向那个隐秘行动 |
| 新兵池（v10） | 招募界面 | 人数、名字、费用；属性要招募后在兵营对照 |
| 天选者行动、月末、化身（v10） | 天选者情报界面、事件列表的空投补给、地球仪 | `action_t` 和行动名对得上；`month_end_h` 和事件列表天数一致；任务过期后 `accelerating=1` |
| 扫描点（v11） | 地球仪底部的扫描栏、传闻和补给空投点的悬停提示、派系总部的扫描按钮、复仇者号所在位置 | 扫描点不多不少；每个的天数和进度条；传闻的奖励类型；自己按整批算的补给空投点剩余补给和天数；`AVENGER` 的 `at_id` 指向复仇者号停的地方 |
| 黑市（v11） | 黑市的购买和出售界面、扫描栏的黑市图标 | `BLACK_MARKET state`。购买页看货物、数量、价格和买不买得起。出售页看物品、数量、自己算的含加成和上限单价，以及感兴趣的物品。没进过黑市时确认是否为 `_HIDDEN` |
| 晋升格子（v11） | 英雄的晋升界面、训练中心里普通兵种的晋升界面 | 界面上看得到的随机格子是 `S_PERK rolled=1`；看不到的随机格子是 `S_PERK_ROLLED`；按配置固定且看不到的是 `S_PERK_HIDDEN` |
| 任务过期和科研树耗尽（v11） | 地球仪任务图标的"即将过期"标记、研究所"选择研究"列表 | `expiring=1` 和标记一致；`tree_exhausted=1` 时打开列表会出现随机抽的突破科研 |

已知的近似：`FAC_BUILD` 的耗电按普通房间算，而电力线圈房间里任何设施都不耗电。建造天数按"没有指派工程师"算。`clear_hours` 按"当前已派人数，至少 1 人"算。

## 还没验证的情况

以下情况的代码已写，但验证用的存档里没有，还没和界面对照过。

- **设施**：
  - 未挖掘的格子：清理费用、挖掘奖励 `loot` 和 `clear_hours`，需要一个早期存档。
  - 挖掘中格子的剩余时间和 `R_STAFF kind=build` 槽位。建造中的已对照过。
  - 升级建造中的 `R_UPGRADE status=building`。WOTC 的设施升级似乎都是立即完成，可能永远不会出现。
  - 设施格悬停时显示的状态文字，例如灵能实验室的训练状态。
- **抵抗网络**：可开始和需要影响力的隐秘行动，以及正在扫描联系或建中继的地区。
- **威胁**：
  - 隐藏的黑暗事件，即 `secret=1`。
  - 未揭示的天选者优缺点，即 `hidden=1`。
  - 化身计划完成后的 `lose_timer`，以及进度条出现前的 `meter_hidden=1`。
  - 要塞的化身进度在地图上不单独显示，只能从总数推算。
- **科研**：
  - 暗影舱研究列表。
  - 各科研的天数，目前只核对过界面上直接显示的两项。
  - 试验场队列 `PG_QUEUE`。
  - research、proving_ground、threats 的 `SECTION` 的 `count`。只有个别条目取不到游戏状态或模板时，它才会和按引用个数算的结果不同，验证用的存档里没碰到。
- **任务**：任务在暗影舱建成前出击过、没打下来且仍在地图上。暗影舱建成后，如果不打开任务界面就导出，没验证会不会出现 `status=ok`、`shadow_count` 为空但 `count` 有数字。
- **战役和时间线**：
  - 计时器挂在旧的 HQPRES 上时，读档或切换战术层与战略层会怎样。源码里得不出结论，因为实现在 native 里，不知道计时器会不会丢或报错。从编队界面立刻出击、读档、从战术层回来这几次换地图时，都没有挂着的计时器，没丢导出也没报错，但这种情况本身还没触发。
  - 读另一个战役的存档：预期 `campaign_changed=1`，该战役第一次导出 `rewind=0`。
  - 开新战役并跳过教程：预期首关有 `PHASE`，首关回来是 `new_campaign`，第二次回来是 `from_tactical`。
  - 挑战模式和多人对战开局时，游戏发出的开新战役通知可能带的是战略层开局状态，`load` 会不会因此加 1。
  - 多小队任务：`in_squad` 只看 `XComHQ.Squad`，另存在 `AllSquads` 里的小队不算，没和界面对照过。
- **触发**：
  - 月末报告里的天选者活动页 `UIResistanceReport_ChosenEvents`、新命令卡弹窗、教程弹窗：先出 SKIP、关掉后再出 `_focus` 的路径。
  - 晋升界面弹出确认框时的同一条路径。
  - 暗影舱资料库 `UIShadowChamberArchives`：应该没有输出。
- **脚本**："文档"被 OneDrive 重定向时，`xse_query.py` 和 `xse_format.py` 用 `SHGetFolderPathW` 取默认日志路径的情况。
- **装备和特质**（v8）：
  - 刚换过护甲、还没打开过军械库的士兵：`util_slots` 是否已更新。Highlander 的装备界面每次打开前都会重算格数，而导出读的是存着的值。
  - 死神学了战术装具 `TacticalRigging` 后，是否显示 1 格。
  - `S_TRAIT_PENDING`：存档里有没有士兵带着还没获得的特质。
  - 原版不会出现、但代码已写的情况：`ammo_slot=1`、`positive=1`，以及加了 `bExtraWeaponUpgrade` 的配件槽。这种配件槽只有从原版存档转过来的战役才可能有。
- **晋升和能力点**（v8）：
  - "是否已学"按已获得的技能判断，没调 native 的 `HasSoldierAbility`，后者还会查装备等带来的同名技能。需要对照英雄晋升界面里的已学格子和晋升图标。
  - 晋升界面打开前游戏先提交晋升，之后导出的 `can_rank_up` 应为 0。源码里没追到出击回来时 `bRankedUp` 什么时候清掉，结算界面前后的 `can_rank_up` 要实测。
  - 训练中心里普通兵种 branch 2 那一行的显示，原版兵种的 `AbilityTreeTitles` 只有 2 个。本级还没选技能时，branch 0、1 在训练中心里是否显示 0 AP。英雄上校级 branch 3 的 XCOM 技能价格是 15 还是 25。
  - 在隐秘行动中的士兵在训练中心里选不了，`can_buy` 没考虑这一点。
- **设施格位置**：`col` 的左右方向是从手柄导航代码推出来的，真实位置来自关卡里的摆放，要在建造模式下截图确认。
- **事件列表**：在 WOTC 里没找到会产生员工指令 `CurrentOrders` 的地方，可能永远不出现。`prompt=1` 的三种文字也未对照。
- **任务**：买过"额外士兵"情报选项并打完那个任务后，其他任务的 `squad_max` 会不会多 1。这取决于 `ExtraSoldier_Intel` 标签什么时候清掉。
- **士兵属性**（v9）：`_abil` 和 `_gear` 用的是士兵面板同样的两个函数，即 `GetUIStatFromAbilities` 和 `GetUIStatFromInventory`。目前没对照过护甲、灵能兵和技能加成的面板。其他 mod 加的装备或技能，如果给 UI 加成配了显示条件函数 `ShouldStatDisplayFn`，导出时也会调用它，和打开面板时一样。
- **羁绊进度**（v9）：
  - 羁绊界面的凝聚力是不是只有进度条，有没有数字或提示框。
  - `ready=1` 和 `S_BOND_AVAIL` 是否一致。前者按 `CanHaveBondAtLevel` 现算，后者通过 native 的 `HasSoldierBondAvailable` 读游戏记在一方身上的标志，实现看不到。
  - 2、3 级羁绊在训练中心训练时，`ready` 仍是 1，因为等级要训练完才加。
  - 有一方被天选者俘虏时，这一对不输出，只输出两人都在士兵列表里的对。`S_BOND` 照常。
- **外星统治者**（v9）：
  - 第一次遇到统治者后，`SeenCharacterTemplates` 里是否真的有它。揭示敌人时，游戏每次只记第一个没见过的类型；和其他新敌人一起出现时可能漏记。漏记时 `seen=0`，但打死后仍会因 `defeated=1` 输出。
  - 没装 DLC_2 时应不输出也不报错。本机装了 DLC_2，测不了。
  - 待办：遭遇次数、逃跑、剩余血量，以及整合 DLC 下外星设施的"强大外星人"警告都没导出。这些只存在 DLC_2 的 `XComGameState_AlienRulerManager` 里，直接引用会让 mod 依赖 DLC_2 脚本包。不引用它的办法目前都没找到可靠的：
    - UnrealScript 没有按名字读属性的函数，`Core\Classes\Object.uc` 里没有；
    - `ToString(true)` 是 native 且不是 const，输出格式也不确定；
    - 统治者的战略层本体 Unit 和战术层留下的同模板 Unit，从源码里分不清；
    - 读次数要调 native 非 const 的 `GetUnitValue`。

    可能的路子是把这部分放进单独依赖 DLC_2 的脚本包，主包按需动态加载，还没验证过。
- **v10**：
  - 已对照：`S_PSI_NEXT` 的技能、顺序和天数，包括训练中按 `after_training=1` 推算的和训练完成后的；`S_PSI_TRAIN`；天选者俘虏的 `captor*` 和 `rescue_action_id`；`RECRUIT` 的名单、顺序、费用和招募后的属性；`CHOSEN action_t`；`month_end_h`。
  - `S_PSI_NEXT`：暂停训练 `resume=1` 没遇到过。灵能兵军衔到顶后，训练会不会仍按升一级算也未测。同层技能的顺序还没验证：排序函数照抄界面，没遇到过同层的情况。
  - 被俘士兵：不是天选者抓走的 ADVENT 俘虏和 `rescue_mission_id` 没遇到过。
  - `facility_doom_h`、`fortress_doom_h`：没和实际 +1 的时刻对照过；加速结束时，游戏会重算到点时间。`accelerating=1` 遇到过：理事会任务过期后出现，两个字段都减半，任务所在地区同时失去联络和中继站，新设施倒计时缩短。
- **v11**：
  - 已对照：
    - 扫描点：数量、种类、名字、传闻的奖励类型和天数、派系总部的模式；`AVENGER` 的 `at_id` 在地区和黑市两种情况。
    - 黑市购买界面：货物、顺序、价格、买不买得起。这次加速研究没被重算或挪动。
    - 黑市出售界面：33 样物品的顺序、数量和单价，包括打开界面时才定价的 11 样。出售界面打开时的导出里已有价格，打开前的导出是 `price_pending=1`。
    - 晋升格子：散兵下士和训练中心里的榴弹兵上尉。`S_PERK`、`S_PERK rolled=1`、`S_PERK_HIDDEN`、`S_PERK_ROLLED` 与界面上的格子和"???"一一对应。
  - 派系总部的扫描是循环的，逻辑在 `XComGameState_Haven.Update`。界面不显示时间，scan_h 是离这一轮扫完的小时数。只有"获得情报"模式每轮给情报，timeline 也只在这个模式下列出。还没在游戏里等到一轮扫完对照过。
  - 补给空投点：剩余补给和 scan_days 和地球仪上的标签一致（一次都没扫时）。scan_days 是游戏另算的整批补给天数，扫到一半时还没对过。
  - `expiring=1`：验证存档里没有即将过期的任务。
  - 传闻的 `despawn_h` 没和实际消失的时刻对照过。
  - 找到要塞以后，打开购买界面时游戏会用 `UpdateHuntChosenItems` 下架天选者情报。导出不标这种情况，因为判断要调奖励模板的 `IsRewardAvailableFn`，所以不调。
  - `BM_SELL` 的顺序：界面的 `Sort(SortByInterest)` 不是稳定排序，"其他已定价的"那部分顺序可能和界面不同。这次 33 样完全一致。
  - `BM_BUY` 的 pos 是游戏存的顺序。打开购买界面时，游戏会把加速研究挪到列表末尾，顺序可能和界面不同。这次加速研究本来就在末尾。
  - `new_goods=1` 对应的扫描栏提醒标记长什么样，还没截过图。黑市没出现 `hidden`、要扫描 `needs_scan` 和 `_HIDDEN` 记录也都还没遇到过。
  - `AVENGER` 的 `at_kind=haven` 和 `mission` 都只从源码推出，没遇到过。前者指不属于派系的据点，例如开局地区。
- **v12**：
  - 已对照（编队界面和员工槽下拉列表）：
    - `can_deploy`：换人列表列出所有士兵，能选的为 1。灵能训练中的、受伤但在编队里的 SPARK 为 1，隐秘行动中的为 0。
    - `candidates`：防御矩阵工程师槽列出全部 8 名普通工程师（含在别的槽里忙的，不含沈）；游击战术学校士兵槽只有唯一的新兵；没有可训练的羁绊时羁绊槽为空。
  - `can_deploy`：疲惫和强化恢复的士兵还没遇到过。CHL 在 `CanGoOnMission` 里另外排除了隐秘行动中的士兵，原版靠 `IsActive` 排除，结果一样。
  - `candidates`：羁绊槽里有一对可选时的 `id+id`，以及工作间的无人机 `ghosts`，还没遇到过。
  - `movable=0`：要找到撤走后电力或联络数不够的员工，在界面上点"移走"确认被拒。
  - `upg_slots`：手枪、电弧剑、小精灵上的槽数已消失。仓库里主武器模板的数是否等于装上后改装界面的数，还没对照。
  - `tle_lock`：没打过天梯的档案里 6 件 TLE 武器都标 1，和装备界面的灰色一致。打过天梯 1 铜牌后应消失；TLE 护甲还没遇到过。
  - 天选者要塞的 `M_CHOSEN`：导出和 timeline 的 `sh` 里已出现所属天选者，还没和要塞任务界面对照。
  - 失败倒计时期间的 `AVATAR`：应没有 `facility_doom_h` 和 `fortress_doom_h`，只有 `lose_timer`。需要化身计划满格的存档。
- **v13**：
  - 已在真实导出上核对（读档后各界面导出 11 次，格式检查 0 错误；和已对照过界面的记录交叉核对，没有截图）：
    - `projects`：`visible=1` 的条目和 `R_AVAIL`、`PG_AVAIL`、`BUILD`、`FAC_BUILD` 一一对应（研究 4、暗影舱 1、试验场 11、制造 25、设施 4）。`special_fn` 输出为函数名，如 `IsMechanizedWarfareAvailable`。
    - `RULES`：各项和本机配置一致，`rank_names` 为国服军衔名。
    - `CA_STAFF` 的 `candidates`：少校+ 槽正好是 11 名军衔 ≥6、不在隐秘行动中的人，不含 SPARK；散兵槽因唯一的散兵在隐秘行动中而为空；科学家槽是全部 8 名科学家。
    - `appear_pct`：这个存档里术士 missions_since=7 但 appear_pct=0。按源码是全 XCOM 共用的"距上次天选者出场"计数小于 `RULES.chosen_gap`，因此补了 `AVATAR.chosen_missions_since`。重新导出后它等于 1，小于 3，报告里 `appear` 为 0，括号里说明原因。
  - 还没对照：
  - `projects`：`unmet` 是否对；解剖项目没有尸体时应为 `visible=0`、`unmet=item`。
  - `RULES`：`fac_build_d` 的月份取法；`kn_scalar` 的小数写法要启用"诱饵与欺诈"后看。
  - `RULES` 的 `fac_start_doom`、`doom_grace_h`、`month_h`、`sabotage_doom`、`hunt_steps`：只对过本机配置。`doom_grace_h` 要等失败倒计时解除后看计时器恢复的时刻；`month_h` 要和下一次空投补给的天数对照。
  - `CHOSEN` 的 `kn_score`、`kn_delta`：月中有俘虏或天选者行动后，kn_delta 应为本月增长；看过月末报告的天选者活动页后应为 0（`ClearMonthActivities` 把它并进分数）。
  - `CHOSEN` 的 `appear_pct`、`kn_level` 和 `M_CHOSEN` 的 `spawns`：需要天选者出场前后各导出一次。突袭复仇者号任务的 `M_CHOSEN` 应为进攻的天选者。
  - `COVERT` 的 `risk_up` 和 `level_stale`：后者要有天选者升到哨兵之前就生成的行动。`req_influence` 在另一个行动进行中时也应出现。
  - `CA_STAFF` 的 `candidates`：和选人界面里没置灰的人对照（数据上已核对，界面还没截图）。
  - `RES_NETWORK` 的 `ambush_safe_h`：需要打过天选者伏击任务的存档。
  - `M_REWARD` 的 `rank` / `class`：和任务界面的奖励文字对照。
  - `INV` 的 `classes`：和装备界面里某兵种能不能选这把武器对照。
  - `SOLDIER` 的 `will_rec_h`：和兵营里疲惫、动摇士兵的恢复天数对照（没受伤的）。
  - `FACTION` 的 `hero_class`、`M_DARKEVENT` 的 `de_id`、`S_PERK` 的 `NOT_` 前置（只有 mod 技能会用到）。
- **v14**：
  - 已对照：
    - `kills`：出击前一名士兵的面板，以及战后结算界面的 6 人。
    - `loadout_leave`、`armory_leave`：在军械库换武器后关掉界面各导出一次，`screen` 为停在的界面。从编队界面进军械库再返回，记为 `squad_select_focus`。
    - 飞行途中不导出（`SKIP reason=in_flight`）：
      - 确认联络某地区后，复仇者号起飞，只写一行 `SKIP`，落地后自动补一次导出，剩余时间和位置正确。
      - 飞去执行任务时同样只写一行，到达后编队界面照常导出。
      - 天际游侠号出发后选"返回复仇者号"，去程和返程各写一行，降落后自动补一次导出。
      - 点扫描点直接飞过去时，途中没有界面切换，起飞和落地都不触发，所以既没有 `SKIP` 也没有新导出。下次切换界面前，最新导出里还是起飞前的位置。
  - 飞行途中不导出，还没验证的情况：
    - 出击时 `PHASE` 后面不应再多一行 `SKIP`。源码里看不出进战术层后旧计时器还会不会触发，触发了也不写日志。
    - 化身进度动画、派系揭示等镜头移动也用地图的飞行模式，但不暂停项目，应照常导出。
  - `_leave` 触发：
    - 在晋升界面买技能、改武器配件或战斗芯片后关掉界面，应导出一次。
    - 什么都没改就关掉，history 没变时应为 `SKIP reason=unchanged`。
    - 在军械库里读档或回主菜单，不应报错。
  - `rank_kills`、`rank_kills_next`：士兵快晋升时看 `rank_kills` 达到 `rank_kills_next` 后是否出现 `can_rank_up`。
  - `crew_t`：和暗影舱面板的敌人列表逐项对照，面板显示"未知敌人"的应为 `Unknown`。
  - `DARK_EVENT` 的 `dur_d`、`until_supply_drop`、`infinite`：和模板配置对照。`end_h` 要和黑暗事件实际生效、结束的时刻对照。"冷酷地平线"没启用过。
- **`changes` 工具**：
  - 已对照：默认基准；一次任务后疲惫的士兵和结算界面一致；资源、物品和化身进度与日志里的原始记录一致。
  - 受伤、晋升、新羁绊、研究完成、`rewind` 后拒绝比较：只用旧日志离线核对过，没在游戏里和界面对照。
  - 没有真实例子的：士兵被俘或离队、新的负面特质、天选者被击败或追猎推进、试验场项目和设施完工、`lose_timer`、换战役后的拒绝比较。只有模拟日志的测试。
  - 任务刚结束时的导出可能早于战利品界面，回到复仇者号主界面后的导出才确定包含战利品，还没专门对照过。
- **其他**：
  - 不在编队里的士兵，包括疲惫、隐秘行动、羁绊和技能。
