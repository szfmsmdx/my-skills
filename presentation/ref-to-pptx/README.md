# Ref-to-PPTX

给 Codex 等智能体使用的演示文稿 Skill。根据你上传的视觉参考和内容材料设计页面，先做 HTML 预览，再导出并核对可编辑的 PPTX。

[更新公告](CHANGELOG.md)

## 安装

1. [下载 ZIP](https://codeload.github.com/forguse/ref-to-pptx-skill/zip/refs/heads/main)，解压后将目录命名为 `ref-to-pptx`。保留 `SKILL.md` 和同目录下的其他文件。
2. 在 Codex 中，将整个目录放到用户级 `~/.agents/skills/`，或当前项目的 `.agents/skills/`。其他支持 Agent Skills 的客户端可按各自的方式导入整个目录。 [Codex Skill 安装说明](https://developers.openai.com/codex/skills)

3. 确认已安装 **Python 3.12+** 和 **Node.js 20+（含 npm）**，在放好后的 `ref-to-pptx` 目录里运行一键安装。

   ```sh
   python scripts/setup.py
   ```

   Windows 若使用 Python Launcher，把 `python` 换成 `py -3`。macOS 或 Linux 若只有 `python3` 命令，就用 `python3`。

安装脚本会补齐缺少的依赖。预览优先使用本机可启动的 Edge 或 Chrome，也能复用已安装的 Playwright Chromium。找不到可用浏览器时，安装脚本会通过 Playwright 补装 Chromium。补装依赖需要联网。下载失败后，再运行同一条命令即可重试。

已经装过或遇到报错，可以单独跑自检，查看缺少哪项或哪项无法启动。

```sh
python scripts/setup.py --check
```

**PPT Master 支持 6.9.0 及以上版本。** 安装时优先复用已找到的兼容版本，找不到时下载官方 6.9.0。如果已有新版但未被找到，可用 `python scripts/setup.py --check --ppt-master "PPT Master 安装目录"` 检查它。导出时也可以传同样的 `--ppt-master` 参数，或设置 `PPT_MASTER_SKILL_DIR` 供后续命令使用。请指向包含 `SKILL.md` 的完整目录。

如果安装脚本无法从 GitHub 下载 PPT Master，可以用浏览器下载 ZIP，保存到 Skill 目录内的 `vendor/ppt-master-b243a950e9f85998705551fb1b77c6459573ff39.zip`，再运行 `python scripts/setup.py`。 [官方 6.9.0 ZIP](https://codeload.github.com/hugohe3/ppt-master/zip/b243a950e9f85998705551fb1b77c6459573ff39)

## 第一次使用

**开始前请先上传参考稿。** 在对话中上传一份希望参考的 PDF、PPTX 或截图，并附上本次要讲的内容，例如大纲、论文或讲稿。还没提供参考稿时，请先上传后再开始排版。旧版示例中的 `reference.pdf` 是你自备参考稿的示例文件名。

> 用 $ref-to-pptx 把我上传的大纲做成 6 页汇报。版式和字级参考我上传的参考稿，每页按实际内容调整。先给我 HTML 预览，核对后交付可编辑的 PPTX。

<a name="quick-start"></a>

## 命令行流程

完成安装后，在 Skill 目录下运行以下命令。后续的 `python` 请使用自检报告显示的解释器。如果安装创建了 `.venv`，Windows PowerShell 用 `& .\.venv\Scripts\python.exe`，macOS 或 Linux 用 `./.venv/bin/python`，可以直接执行，无需激活。参考稿中的特殊字体按项目所需自行安装。 [中文运行指南](references/runtime.md)

### 1. 生成并检查 HTML 预览

让 Skill 保存视觉规范、逐页大纲和 SVG 源文件。假设制作配置已保存为 `work/authoring/deck.json`，执行以下命令。

```sh
python scripts/build_html.py --spec work/authoring/deck.json --out work/my-deck
node scripts/render_check.cjs --out work/my-deck
```

用浏览器打开 `work/my-deck/preview.html`。检查脚本会在 `work/my-deck/screenshots/` 下保存逐页截图。需要指定浏览器时可加 `--channel msedge`、`--channel chrome` 或 `--channel chromium`。Linux 如果提示缺少浏览器系统库，可按提示补齐，再重新运行自检。 [Linux 浏览器依赖](https://playwright.dev/docs/browsers#install-system-dependencies)

### 2. 导出可编辑 PPTX

查看每一页的 HTML 截图，把本页的具体观察记在 `work/html-observations.json` 中。文件用 UTF-8 编码，键为页码，例如 `{"1":"封面标题与正文左边缘对齐，副标题完整可读。"}`。Skill 也可以根据实际截图完成这一步。

```sh
python scripts/review_gate.py record --out work/my-deck --stage html --file work/html-observations.json
python scripts/export_pptx.py --out work/my-deck --pptx work/my-deck/slides.pptx
```

### 3. 核对导出的文件

打开 `work/my-deck/slides.pptx`，与 HTML 预览对照，检查字体、换行、图像裁切和位置。要保存完整的复核记录，将实际 PPTX 的各页导出为 `01.png`、`02.png` 等编号截图，再按验证流程登记。部分智能体环境也提供可用的 PPTX 渲染器。 [PPTX 验证流程](references/runtime.md#verify-the-actual-pptx)

## 字体样本册

同一份 PPTX 可以有不同用法。「参考这份的版式和字体，按我的材料调整」可以重新排图、调整字级和选字。「必须用学校模板，只替换内容」会保留母版、字体和固定版式。「只保留校徽和页眉」就只固定这两项。指定字体缺失时，会先指出受影响的位置，等你提供字体或确认替代。

理工科科研汇报默认统一标题、正文和图表用字。人文社科的论文汇报、组会和答辩，跟文旅、展览一样可以根据题材和参考稿挑字体。比如历史答辩可以比较正文、史料引文和图注的读法，同时保持全稿严谨、易读。想采用科研汇报风格时可以直接说明。

解压完整目录后，双击打开[字体样本册](skills/font-index/index.html)，可离线浏览字形、查缺字、比较候选。勾选「隐藏字体名和来源」可以先看字形再看作者。允许选字时，Skill 会按参考稿和阅读场景比较候选，再用实际文案试排。样本册只含预览和索引，未附带完整字体。

默认用[单款下载表](skills/font-index/tables/single.csv)，共 561 个字族，其中中文 51 个。选中喜欢的字样，点「下载单款」就能打开官方文件，同时可查看作者、许可和校验信息。无需下载整包。

想看更多字形，可以在样本册里切到[组合包扩展表](skills/font-index/tables/extended.csv)。它包含单款表的全部字族，另加 110 个，共 671 个，其中中文 71 个。新增字体需要自行从[100font 组合包](https://www.100font.com/thread-1.htm)或作者页面查找。表里按样式和字重分行，组合包更新后内容可能不同。Skill 不会自动下载整包。

想用自己的字体作参考，打开「用自己的字体做对照」，选择有权预览的 TTF 或 OTF 即可在本地试写。也可以提供有权分享的字样截图。预览不会安装、上传或加入选字表。只想参考字形时，无须发送字体文件。

使用前请核对实际版本、作者许可和用途。下载渠道不能证明授权。商业展示、嵌入 PPTX 和转发字体文件需分别核对。有疑问的字体不用于成稿。若不想下载任何字体，可沿用已有的获许字体，或为允许做图的短标题独立绘制透明 PNG。图片字无法直接编辑。指定模板、正文和数据保持原有文字要求。

也可以直接说「用字体索引对照我的参考稿选字，先比较几种方向，再用标题和正文实排」。详见[字体索引子 Skill](skills/font-index/SKILL.md)。

## 模板与资料

- [科研 PPT 版式参考](template/research/)提供完整 PDF 和代表页拼图。可先看预览选版式，再下载 PDF 作为视觉参考交给 Skill。
- [页面布局指南](references/page-prototypes.md)是给 Skill 和读者看的文字排版参考，说明一页图文怎么摆、什么时候用、怎么检查。例如科研结果可以用并列图方便比较，文旅封面可以用一张主景承接标题。
- [科研模板引用与鸣谢](TEMPLATE-CREDITS.md)记录所选论文的作者、DOI 和许可。

## 许可证与鸣谢

Skill 的脚本和文档采用 [MIT 许可](LICENSE)。另行发布的模板可附各自的许可说明。

感谢 Hugo He 开发的 PPT Master。Skill 使用它导出可编辑的 PowerPoint，并保留上游许可、署名和相关校验。依赖锁文件记录自动安装的官方 6.9.0 下载来源。 [PPT Master](https://github.com/hugohe3/ppt-master) · [依赖锁文件](references/dependency-lock.json)

社区友链 [LINUX DO](https://linux.do/)
