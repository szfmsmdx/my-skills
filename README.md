# My Skills

收录自维护和从上游同步的 Agent Skills，涵盖技术写作、文稿编辑和架构可视化。

## 当前 Skills

### 自维护

- [concise-tech-docs-zh](concise-tech-docs-zh/SKILL.md)：撰写和精简中文技术文档，保留事实和推理过程，用例子、图表和简洁的列表讲清技术机制。

### 从上游同步

| 类别 | Skill | 用途 |
| --- | --- | --- |
| 文稿编辑 | [humanizer-zh](humanizer-zh/SKILL.md) | 润色中文文章、评论和文档，减少空话和模板化表达，保留事实、确定程度和作者声音。 |
| 文稿编辑 | [shuorenhua](shuorenhua/SKILL.md) | 改写或审阅中英文文稿，去掉套话，保留原意、术语和作者语气。 |
| 架构与变更 | [archify](archify/SKILL.md) | 生成可交互的架构图、时序图、类图和数据流图，也可依据源码分析本地仓库。 |
| 架构与变更 | [archify-pr](archify-pr/SKILL.md) | 用图说明分支、PR 或 MR 改了什么，以及改动影响哪里。 |

## 使用与维护

**使用：** 将完整的 Skill 目录复制到所用工具的技能目录。使用 `archify-pr` 时，同时复制 `archify`。

**维护：** 新增自维护 Skill 时，在仓库根目录建立独立目录，以 `SKILL.md` 为入口，按需添加参考材料、脚本或测试，并更新目录清单。同步上游 Skill 时，保留现有安装目录和许可证，并更新下方的版本记录。

## 来源与许可

| Skill | 同步来源 | 许可证 |
| --- | --- | --- |
| `humanizer-zh` | [op7418/Humanizer-zh `f4518a8`](https://github.com/op7418/Humanizer-zh/commit/f4518a8)；改作沿革见 [来源说明](humanizer-zh/README.md#来源与许可) | [MIT](humanizer-zh/LICENSE) |
| `shuorenhua` | [MrGeDiao/shuorenhua v2.8.0](https://github.com/MrGeDiao/shuorenhua/tree/v2.8.0) | [MIT](shuorenhua/LICENSE) |
| `archify`、`archify-pr` | [tt-a1i/archify v3.3.3](https://github.com/tt-a1i/archify/releases/tag/v3.3.3)，按同一版本同步 | [Apache-2.0](archify/LICENSE)；[第三方许可声明](archify/THIRD_PARTY_NOTICES.md) |
