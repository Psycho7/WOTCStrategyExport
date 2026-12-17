# WOTCStrategyExport

XCOM 2: War of the Chosen 的只读 mod：把战略层信息整理成结构化文本，写进游戏日志，让 Claude 一次读到全局状态，帮助选任务、配队、排研究和建设顺序。

## 为什么做

战略层的信息分散在十几个界面里：资源、士兵、任务、科研、设施、抵抗网络、天选者。要让 AI 帮忙做决策，就得让它看到这些信息，而截图转述又慢又容易漏。这个 mod 在进入相关界面时自动导出一份完整快照。

## 导出什么

一次导出约 700 行，分 17 段，每条同时带中文显示名和内部模板名：

| 类别 | 内容 |
| --- | --- |
| 资源与仓库 | 补给、情报、合金、超铀等，仓库物品 |
| 士兵 | 军衔、兵种、状态、属性和装备加成、羁绊和凝聚力进度、技能、性格特质、装备和装备槽、武器配件槽、灵能训练的可选技能，以及被俘的士兵 |
| 工程师与科学家 | 技能、是否忙碌、分配位置 |
| 任务 | 地球仪上可见的任务、奖励、情境、反制的黑暗事件、影子室敌人 |
| 科研 / 试验场 / 制造 | 可选项目、费用、预计天数、进行中的项目 |
| 复仇者号设施 | 设施格、升级、电力、员工、可建设施 |
| 游击战术学院 | 各项解锁、费用、是否已买 |
| 抵抗网络 | 大陆加成、地区联系和中继、三大势力、抵抗命令 |
| 隐秘行动 | 可选行动、奖励、风险、人员和费用槽 |
| 威胁 | 化身计划进度、黑暗事件、天选者情报、见过或击杀过的外星统治者 |
| 新兵池 | 可招募的新兵和费用、属性；意志和战斗智力是剧透 |
| 扫描点 | 传闻、补给空投点、派系总部、黑市的扫描进度，复仇者号停在哪 |
| 黑市 | 是否开放、出售的货物和价格、收购价格 |

字段格式见 [FORMAT.md](FORMAT.md)。

## 原则

- **只读**：不改游戏逻辑和存档，不覆盖原版类（只用 `UIScreenListener`），不创建或提交游戏状态，不掷随机数。很多看似只读的原版函数其实有副作用，这些都改成按原版公式自己计算。
- **界面不显示的信息也能导出**：界面上看不到、或者可能比界面多的字段，在 FORMAT.md 里标"界面不显示"，并写明和界面的差别。其中游戏随机掷出、界面又不显示的具体值标"剧透"，查询工具默认不返回，要看时可以选择；按固定规则能推出来的不算剧透。
- **对照界面验证**：每项导出都在游戏里触发，和界面截图逐项对照。

## 使用

需要：XCOM 2: War of the Chosen、War of the Chosen SDK、Steam、PowerShell 7（`pwsh`）。

1. **编译**：`build.cmd`。SDK 和游戏路径写在 `build.cmd` 里，按自己的安装位置修改。SDK 第一次使用前要先改几处配置，见 [DEVELOPMENT.md](DEVELOPMENT.md#sdk-修复)。编译成功后自动部署到游戏的 `XComGame\Mods` 目录。
2. **启动**：先开 Steam，再运行 `launch_xcom2.cmd`。它会把 mod 加入启用列表并直接启动游戏，具体改动见下一节。游戏路径和备份目录写在 `tools\Launch-WithExport.ps1` 里。不要用国服启动器启动，它会把 mod 列表冲掉。
3. **触发**：进入复仇者号主界面、地球仪、任务界面或编队界面时自动导出，选择研究、晋升等决策界面打开时也会导出，详见 [FORMAT.md](FORMAT.md#触发)。也可以在控制台输入 `XSEExport`。进入战术地图时不做完整导出，只在块外输出一行 `PHASE`。
4. **读取**：`python tools\xse_query.py read`（或 `pwsh -File tools\Read-XseExport.ps1`，输出相同），从 `Launch.log` 取出最新一次导出并解码中文。工具只认当前的格式版本，导出是旧版 mod 写的就报错，要部署新版 mod 再导出，见 [FORMAT.md](FORMAT.md#格式版本)。只想看其中几段时用查询命令 `status`、`get`、`soldier`，也可以注册成本地 MCP 服务器给 agent 用，见 [FORMAT.md](FORMAT.md#查询工具)。重启游戏后，`Launch.log` 里还没有导出时，改读最近一个有导出的 `Launch-backup-*.log`，并在第一行写明读的是哪个文件，见 [FORMAT.md](FORMAT.md#读取导出)。
5. **归档**（可选）：游戏开着时另开一个窗口运行 `pwsh -File tools\Watch-XseExport.ps1`。每次导出解码后按战役存成单独的文件，重启游戏也不会丢；另外记下当前在战略层还是战术层。

### 归档脚本

`Watch-XseExport.ps1` 每 2 秒读一次日志，读完就关闭文件，不影响游戏启动时轮换日志。启动时先处理已有的 `Launch-backup-*.log`，再跟踪 `Launch.log`；游戏重启、`Launch.log` 被改名成备份后，备份里还没读到的导出也会补上。按 Ctrl+C 退出。

| 参数 | 默认值 | 说明 |
|---|---|---|
| `-LogDir` | 当前用户"文档"文件夹下的 `my games\XCOM2 War of the Chosen\XComGame\Logs` | 日志目录，"文档"被 OneDrive 重定向时也能找到 |
| `-ArchiveDir` | `%LOCALAPPDATA%\XseArchive` | 归档目录，放在仓库外 |
| `-Once` | | 只处理一遍现有日志就退出 |

归档目录的内容（导出文件都已解码，一次导出一个文件）：

| 路径 | 内容 |
|---|---|
| `<战役>/<游戏日期>_h<history>_l<load>_<哈希>.txt` | 一次导出。战役目录名取 `CAMPAIGN` 行的 `campaign`（战役开始时间，已解码），Windows 文件名里不能用的字符和空格换成 `-`，再接 `-` 和这个值 UTF-8 编码的 SHA1 前 8 位，如 `12-01-2026-10-00-00-39107d3d` |
| `<战役>/latest.txt` | 这个战役最近一次导出的内容 |
| `unknown-campaign/` | `CAMPAIGN` 行的 `campaign` 为空（`status=missing`）或没有 `CAMPAIGN` 行的导出，文件名和 `latest.txt` 同上 |
| `latest.txt` | 所有战役中最近一次导出的内容 |
| `phase.txt` | 当前在战略层还是战术层，见下文 |
| `timeline.jsonl` | 每次导出一行 JSON，见下文 |
| `.watch/seen.txt` | 已经处理过的导出和 `PHASE` 行，重跑脚本不会重复记录 |

`timeline.jsonl` 的字段：`campaign` 取自 `CAMPAIGN` 行（已解码，没有这一行时为空字符串）；`load`、`load_kind`、`seq`、`date`、`history`、`trigger`、`screen`、`rewind`、`campaign_changed` 取自 `BEGIN`，数字字段是 JSON 数字；`file` 是归档文件相对归档目录的路径。`BEGIN` 里没有的字段写 `null`。归档脚本不看格式版本，什么版本的导出都归档。

去重：哈希算的是除 `BEGIN` 和 `END` 以外的所有行。内容和已有文件相同的导出（比如回档到同一个状态）不另存文件，`timeline.jsonl` 里照样记一行，`file` 为 `null`，`dup_of` 指向已有文件。

`phase.txt` 有两行：

```
phase=tactical
PHASE|phase=tactical|seq=4|campaign=...|date=...|mission=...|mission_id=...
```

第二行是最近一条 `PHASE` 行，已解码，原样保留。第一行是脚本的判断：处理完一条 `PHASE` 行后，取这一行的 `phase`；之后再处理到任何导出，就改成 `phase=strategy`，因为只有在战略层才会导出。先后顺序按脚本处理的顺序判断：备份日志按文件名（也就是时间）排在前，`Launch.log` 排在后，同一个文件内按行的顺序。`seq` 在游戏重启后会从 1 重新计数，所以不用它判断先后。还没见过 `PHASE` 行时只有第一行。这个文件只反映日志里最后发生的事，游戏退出到主菜单或关掉后不会变。

测试：`pwsh -File tools/tests/Test-WatchXseExport.ps1`，用 `tools/tests/watch-*.txt` 里的合成日志，只在系统临时目录里读写。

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

上面列出的内容都已实现，并在游戏里和界面截图逐项对照过（化身计时器界面不显示，没法对照）。当前输出格式 `v=11`。还没验证过的情况见 [DEVELOPMENT.md](DEVELOPMENT.md#还没验证的情况)。

## 目录

```
README.md                  本文件
FORMAT.md                  输出格式说明
DEVELOPMENT.md             开发说明：SDK 修复、踩过的坑、验证方法
build.cmd                  命令行编译并部署
launch_xcom2.cmd           启用 mod 并启动游戏
tools/                     启动、读取、查询、自检和归档脚本，测试在 tools/tests/
.scripts/                  构建脚本（含 X2ModBuildCommon，MIT 许可）
.github/workflows/         CI：在 PR 上跑 tools/tests 的脚本测试，见 DEVELOPMENT.md
WOTCStrategyExport/        mod 本体：x2proj、Config、Src
```

mod 本体放在和 mod 同名的子目录里，这是构建脚本的要求：它按 mod 名找这个目录，并把目录里的全部文件部署到游戏的 Mods 目录。
