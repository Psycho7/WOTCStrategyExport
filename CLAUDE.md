# WOTCStrategyExport

XCOM 2: War of the Chosen 的只读 mod，把战略层信息写进 Launch.log，供 Claude 读取并辅助决策。

- 项目介绍和使用方法：`README.md`
- 输出格式：`FORMAT.md`
- 分支和提交规范、SDK 修复、踩过的坑、不能调用的游戏函数、验证方法、还没验证的情况：`DEVELOPMENT.md`

## 项目规则

- 只读，不修改游戏逻辑和存档；不覆盖原版类（不用 ModClassOverrides），只用 UIScreenListener 或事件监听。不创建、不提交 XComGameState；不调用会掷随机数或写缓存的函数。
- 界面上不显示的信息也可以导出，但要在 FORMAT.md 的对应字段旁标"界面不显示"，写明和界面的差别，并在 `tools/XseExportSpec.json` 里标 `uiHidden`。每个条目同时输出中文显示名和内部模板名（`*_t=`）。
- **剧透**只指游戏随机掷出、界面又不显示的具体值：另标"剧透"，并在 spec 里标 `spoiler`（整条记录标 `spoilerRecord`），查询工具默认不返回，读取方可以选择查看。按固定规则能推出来的（过多久发生、满足 A 就发生 B、计数器、配置常量），老玩家或看攻略能知道，不算剧透，只标"界面不显示"。
- 写代码前先查 SDK 源码（`Development\SrcOrig`）确认类名、字段和函数，不凭记忆猜。名字像 `Get...` 的函数也要读到底，确认没有副作用。
- 编译或运行出错时，先读完整的错误输出再改，不要盲目重试。编译要求 0 错误 0 警告。
- **不做向后兼容**：工具和文档只支持当前格式版本。导出的版本和工具的 spec 版本不一样，工具直接报错（提示部署新版 mod 后重新导出），不做任何兼容处理；FORMAT.md 不写版本变更记录。
- mod 的导出变了（记录或字段的增删、含义变化）才升 `XSE_FORMAT_VERSION`，用来发现 mod 和工具对不上；同时改 spec 的 `version`、`FORMAT.md` 和测试样本。导出不变、只改 spec 里的标记（如 `uiHidden`、`spoiler`）不升；只把输出改成符合 FORMAT.md 的修复也不升。briefing 的输出变了升 `xse_query.py` 的 `BRIEFING_VERSION`。见 `DEVELOPMENT.md` 的"分支和提交"一节。

## 仓库规则

- 仓库是公开的。不进仓库：交接或临时文档、导出样本（`exports/`）、本机用户名和用户目录路径、个人邮箱。只留在本机的文件命名为 `*.local.*`（如 `NOTES.local.md`），`.gitignore` 已忽略。
- 文档只写中文，暂时不需要英文。
- 采用 GitHub flow：`main` 有分支保护，不能直接推送。每个改动开 `<类型>/<简短描述>` 分支，推送后开 PR，验证通过再合并：改了 mod 的要进游戏验证；只改 `tools/` 的，对比改动前后的工具在已有日志上的输出，不用进游戏。
- 提交信息和 PR 标题用 Conventional Commits：`<类型>(<范围>): <中文描述>`。类型、范围和不兼容变化的写法见 `DEVELOPMENT.md` 的"分支和提交"一节。
