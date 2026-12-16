# Skill 维护规则

本仓库按用途归类：`presentation/`（汇报）、`tech-explain/`（技术问答与讲解）、`writing/`（写作、润色与审稿）、`ui-design/`（界面设计）、`code-reading/`（源码与变更解读）。每个 Skill 保留独立目录，以 `SKILL.md` 为入口。增删或更新来源时，同步更新 README 的目录表。

| Skill | 维护方式 | 更新规则 |
| --- | --- | --- |
| `tech-explain/concise-tech-docs-zh` | 自维护 | 以本仓库为准，直接修改目录内的内容。 |
| `writing/engineering-thesis-writing-zh` | 从上游同步 | 从 `LiuZeyu1119/chinese-thesis-writing-skills` 取同名技能子目录，连同根目录的 `LICENSE` 和 `NOTICE.md` 一起保留。 |
| `writing/thesis-style-learner` | 跟随上游，保留本地补丁 | 从 `SinanHammer/thesis-style-learner` 更新，保留许可证和本地 PDF 读取适配，避免依赖固定挂载路径。 |
| `writing/shuorenhua` | 跟随上游，保留本地补丁 | 当前基线为 `MrGeDiao/shuorenhua` 的 `v3.0.0`。更新前先区分基线、本地改动和新版上游，合并时保留本地规则与例子；不要整目录覆盖。 |
| `writing/humanizer-zh` | 从上游同步 | 从 `op7418/Humanizer-zh` 选定版本同步，保留 `LICENSE` 和目录内 README 的改作来源。 |
| `code-reading/archify`、`code-reading/archify-pr` | 从上游成对同步 | 从 `tt-a1i/archify` 同一个发布版本更新两者，保留许可证和第三方声明；安装 `archify-pr` 时也要有同版本的 `archify`。 |
| `presentation/paper2ppt` | 从上游同步 | 采用 `wp-a/paper2ppt` 的 `plugins/paper2ppt/skills/paper2ppt/` 及仓库根目录的 `LICENSE`，不复制其整个仓库或插件外壳。 |
| `presentation/sci-slides` | 从上游同步，仅本地使用 | 采用 `aeghnnsw/cc-toolkit` 的 `creator-skills/codex-skills/sci-slides/`。当前上游未找到明确许可证，此目录由 Git 忽略，不提交源码。新工作区缺少它时，按 README 记录的提交取完整子目录。 |
| `ui-design/stylekit` | 从上游按发行版同步 | 从 `AnxForever/stylekit-skill` 同步 Skill、参考资料、脚本和 MIT 许可证，不引入 `AnxForever/stylekit` 的网站源码或 MCP 服务。保留 `.stylekit-updates-disabled`，让项目和全局副本按 README 记录的发行版一起更新，而不是各自追踪上游 `main`。 |

上游更新先在临时目录取得完整的 Skill，检查版本、许可证和本地变更，再替换对应目录并更新 README。不要在分类目录内保留嵌套的 Git 仓库。

全局安装是独立操作。用户授权后，复制完整 Skill 目录到 `~/.codex/skills/<skill-name>/`，不把分类目录一同复制。已有全局副本时，先确认其中是否有独立维护的改动，再决定是否覆盖。
