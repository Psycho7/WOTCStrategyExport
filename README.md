# WOTCStrategyExport

这是 XCOM 2: War of the Chosen 的只读 mod。它把战略层信息整理成结构化文本，写进游戏日志。Claude 可以一次读到全局状态，帮助选任务、配队、排研究和建设顺序。

## 为什么做

战略层信息分散在十几个界面里，包括资源、士兵、任务、科研、设施、抵抗网络和天选者。要让 AI 帮忙决策，就得让它看到这些信息，但截图转述又慢又容易漏。这个 mod 会在进入相关界面时，自动导出一份完整快照。

## 导出什么

一次导出约 800 行，分 18 段，每条同时带中文显示名和内部模板名：

| 类别 | 内容 |
| --- | --- |
| 资源与仓库 | 补给、情报、合金、超铀等，仓库物品 |
| 士兵 | 军衔、兵种、状态、属性和装备加成、羁绊和凝聚力进度、技能、性格特质、装备和装备槽、武器配件槽、灵能训练的可选技能，以及被俘的士兵 |
| 工程师与科学家 | 技能、是否忙碌、分配位置 |
| 任务 | 地球仪上可见的任务、奖励、情境、反制的黑暗事件、暗影舱敌人 |
| 科研 / 试验场 / 制造 | 可选项目、费用、预计天数、进行中的项目 |
| 复仇者号设施 | 设施格、升级、电力、员工、可建设施 |
| 游击战术学校 | 各项解锁、费用、是否已买 |
| 抵抗网络 | 大陆加成、地区联系和中继、三大势力、抵抗命令 |
| 隐秘行动 | 可选行动、奖励、风险、人员和费用槽 |
| 威胁 | 化身计划进度、黑暗事件、天选者情报、见过或击杀过的外星统治者 |
| 新兵池 | 可招募的新兵和费用、属性；意志和战斗智力是剧透 |
| 扫描点 | 传闻、补给空投点、派系总部、黑市的扫描进度，复仇者号停在哪 |
| 黑市 | 是否开放、出售的货物和价格、收购价格 |
| 规划 | 还没做的一次性项目及其费用和前置要求，可重复制造的单价 |
| 规则常量 | 天选者知识增长、化身计时和外星设施建造用的配置值 |

字段格式见 [FORMAT.md](FORMAT.md)。

## 原则

- **只读**。不改游戏逻辑和存档，不创建或提交游戏状态，也不掷随机数。不覆盖原版类，只用 `UIScreenListener` 监听界面。很多看似只读的原版函数其实有副作用，已改为按原版公式自行计算。
- **界面不显示的信息也能导出**。界面看不到或可能比界面多的字段，在 FORMAT.md 里标"界面不显示"，并写明和界面的差别。其中游戏随机掷出、界面又不显示的具体值标"剧透"。查询工具默认不返回剧透，需要时可以选择查看。按固定规则能推出来的不算剧透。
- **对照界面验证**。每项导出都在游戏里触发，并与界面截图逐项对照。

## 使用

需要：XCOM 2: War of the Chosen、War of the Chosen SDK、Steam、Python 3.9 或更新版本。

1. **编译**：运行 `build.cmd`。
   - 先按自己的安装位置修改 `build.cmd` 里的 SDK 和游戏路径。
   - 第一次使用 SDK 前要先改几处配置，见 [DEVELOPMENT.md](DEVELOPMENT.md#sdk-修复)。
   - 编译成功后，自动部署到游戏的 `XComGame\Mods` 目录。
2. **启动**：先开 Steam，再运行 `launch_xcom2.cmd`。
   - 它会把 mod 加入启用列表并直接启动游戏，具体改动见下一节。
   - 游戏路径和备份目录写在 `tools\Launch-WithExport.ps1` 里。
   - 不要用国服启动器启动，它会把 mod 列表冲掉。
3. **触发**：进入关键界面会自动导出，也可以在控制台输入 `XSEExport` 手动触发。
   - 自动触发包括复仇者号主界面、地球仪、任务界面、编队界面，选择研究、晋升等决策界面，以及离开晋升、装备等军械库界面时，详见 [FORMAT.md](FORMAT.md#触发)。
   - 进入战术地图时不做完整导出，只在块外输出一行 `PHASE`。
4. **读取**：运行 `python tools\xse_query.py read`。
   - 它会从 `Launch.log` 取出最新一次导出，并解码中文。
   - 重启游戏后，如果 `Launch.log` 里还没有导出，会改读最近一个有导出的 `Launch-backup-*.log`，并在第一行写明读的是哪个文件，见 [FORMAT.md](FORMAT.md#读取导出)。
   - 工具只认当前格式版本。导出如果是旧版 mod 写的会直接报错，要部署新版 mod 再导出，见 [FORMAT.md](FORMAT.md#格式版本)。
   - 只想看其中几段时，用查询命令 `status`、`get`、`soldier`。也可以注册成本地 MCP 服务器给 agent 用，见 [FORMAT.md](FORMAT.md#查询工具)。
   - 做具体决定时用报告工具，每个只给那个决定要的事实和按规则算出的值：`sortie`（出击带谁、带什么）、`timeline`（什么空着、到月末发生什么、化身计划、天选者）、`covert`（月末刷新前做哪些隐秘行动）、`guerrilla`（游击任务选哪个）、`planning`（剩余项目的材料需求、库存和能卖的东西）、`changes`（出一次任务或过几天之后，和之前相比变了什么）。

## 对游戏的改动和卸载

mod 本身只读，但编译和启动脚本会改动下面这些项目外的文件。启动脚本改文件前会先备份。

| 文件 | 改动 | 恢复方法 |
|---|---|---|
| 游戏目录 `XComGame\Config\DefaultModOptions.ini` | 追加 `ActiveMods="WOTCStrategyExport"` | 删掉这一行；或用国服启动器启动一次，它会自动重写 |
| 用户目录 `Documents\my games\XCOM2 War of the Chosen\XComGame\Config\XComEngine.ini` | `[Engine.DownloadableContentEnumerator]` 下追加 `ModRootDirs=<游戏目录>\XComGame\Mods\` | 删掉这一行；或用备份恢复；或用国服启动器启动一次 |
| 游戏目录 `XComGame\Mods\WOTCStrategyExport\` | 编译后部署的 mod | 删除整个文件夹即卸载 |
| SDK 的 `Development\Src`、`XComGame\Script\*.u` 等 | X2ModBuildCommon 编译时的正常产物 | 不需要处理 |
| SDK 的三个配置文件 | 首次配置 SDK 时手动修改，见 [DEVELOPMENT.md](DEVELOPMENT.md#sdk-修复) | 用自己的备份覆盖回去 |

## 状态

上面列出的内容都已实现，并在游戏里和界面截图逐项对照过。化身计时器在界面不显示，没法对照。当前输出格式为 `v=14`。还没验证过的情况见 [DEVELOPMENT.md](DEVELOPMENT.md#还没验证的情况)。

## 目录

```
README.md                  本文件
FORMAT.md                  输出格式说明
DEVELOPMENT.md             开发说明：SDK 修复、踩过的坑、验证方法
build.cmd                  命令行编译并部署
launch_xcom2.cmd           启用 mod 并启动游戏
tools/                     启动、读取、查询和自检脚本，测试在 tools/tests/
.scripts/                  构建脚本（含 X2ModBuildCommon commit 14e97e1，MIT 许可）
.github/workflows/         CI：在 PR 上跑 tools/tests 的脚本测试，见 DEVELOPMENT.md
WOTCStrategyExport/        mod 本体：x2proj、Config、Src
```

mod 本体放在和 mod 同名的子目录里。这是构建脚本的要求：它会按 mod 名查找这个目录，并把里面的全部文件部署到游戏的 Mods 目录。
