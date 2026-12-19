# WOTCStrategyExport

这是 XCOM 2: War of the Chosen 的只读 mod。它把战略层信息写进 Launch.log，供 Claude 读取并辅助决策。

- 项目介绍和使用方法：`README.md`
- 输出格式：`FORMAT.md`
- 分支和提交规范、SDK 修复、踩过的坑、不能调用的游戏函数、验证方法和还没验证的情况：`DEVELOPMENT.md`

## 项目规则

- **只读，不修改游戏逻辑和存档。**
  - 不覆盖原版类，不用 ModClassOverrides，只用 UIScreenListener 或事件监听。
  - 不创建也不提交 XComGameState。
  - 不调用会掷随机数或写缓存的函数。
- **界面不显示的信息也能导出。**
  - 在 FORMAT.md 的对应字段旁标"界面不显示"，并写明和界面的差别。
  - 在字段规范 `tools/XseExportSpec.json`（简称 spec）里标 `uiHidden`。
  - 每个条目同时输出中文显示名和内部模板名，即 `*_t=`。
- **剧透**只指游戏随机掷出、且界面不显示的具体值。
  - 这类字段另标"剧透"。在 spec 里，单个字段标 `spoiler`，整条记录标 `spoilerRecord`。
  - 查询工具默认不返回剧透，读取方可以选择查看。
  - 按固定规则能推出来的内容不算剧透，只标"界面不显示"。例如过多久发生、满足 A 就发生 B、计数器和配置常量，老玩家或看攻略就能知道。
- 写代码前先查 SDK 源码，路径在 `Development\SrcOrig`。确认类名、字段和函数，不要凭记忆猜。名字像 `Get...` 的函数也要读到底，确认没有副作用。
- 编译或运行出错时，先读完整的错误输出再改，不要盲目重试。编译要求 0 错误 0 警告。
- **不做向后兼容**。工具和文档只支持当前格式版本。导出的版本和工具的 spec 版本不同时，工具直接报错，提示部署新版 mod 后重新导出。工具不做任何兼容处理，FORMAT.md 也不写版本变更记录。
- **版本升级规则**，详见 `DEVELOPMENT.md` 的"分支和提交"一节。
  - mod 导出有变化时才升 `XSE_FORMAT_VERSION`，用来发现 mod 和工具对不上。变化指记录或字段的增删，以及含义变化。升级时同步更新 spec 的 `version`、`FORMAT.md` 和测试样本。
  - 导出不变、只改 spec 里的标记时不升，例如 `uiHidden`、`spoiler`。
  - 只把输出修成符合 FORMAT.md 的改动也不升。
  - briefing 简报的输出变了，升 `xse_query.py` 的 `BRIEFING_VERSION`。

## 仓库规则

- **仓库是公开的。** 不要把这些内容提交进仓库：交接或临时文档、`exports/` 下的导出样本、本机用户名和用户目录路径、个人邮箱。只留在本机的文件命名为 `*.local.*`，例如 `NOTES.local.md`，`.gitignore` 已忽略它们。
- 文档只写中文，暂时不需要英文。
- **采用 GitHub flow。** `main` 有分支保护，不能直接推送。
  - 每个改动开 `<类型>/<简短描述>` 分支，推送后开 PR，验证通过再合并。
  - 改了 mod 的要进游戏验证。
  - 只改 `tools/` 的不用进游戏，对比改动前后工具在已有日志上的输出即可。
- 提交信息和 PR 标题用 Conventional Commits，格式为 `<类型>(<范围>): <中文描述>`。类型、范围和不兼容变化的写法见 `DEVELOPMENT.md` 的"分支和提交"一节。
