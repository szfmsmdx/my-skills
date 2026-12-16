---
name: ref-to-pptx
description: Create or revise editable PowerPoint presentations from a slide screenshot, PDF, PPTX, or a brief without a visual reference. Adapt layouts to the content, preview in HTML, export editable PPTX with PPT Master, and verify the exported slides.
license: MIT
---

# Ref to PPTX

Build each page around the actual content in a coherent visual language. A supplied reference governs the visual choices the user selected. For first-time setup or dependency errors, run `python scripts/setup.py --check` from the Skill directory and follow the [installation guide](README.md#安装). Use the Python interpreter reported by setup for subsequent Python commands.

## 先分清模板用途和稿件类型

先按用户原话逐份判断模板用途。说「参考这份」「借一下排版」「风格像它」时，按指定方向拆解并适配新内容，可以改版式和用字。说「必须套用」「在原件里只填内容」「学校统一版式不能改」时，在原件副本上走[原生模板填充](references/local-template.md)，保留母版、版式、字体和固定对象。只指定校标、页眉、封面或某种字体时，只锁相应部分。文件是 PPTX、名称带“模板”、出自学校或由用户挑中，都不能单独决定是否锁版。

再看演示任务。本 Skill 的科研类默认指理工科科研汇报。文史哲、考古、艺术史和其他人文社科稿件，包括论文汇报、组会和答辩，默认按题材、读者与参考设计，允许在开放部分筛选字体。用户明确要求科研风格时才按科研稿处理。查过文献、有图表或需要调研都不改变分类。文科答辩可以严谨克制，无需强做海报。文旅、展览、艺术和编辑设计也可主动选字。其他常规稿件沿用既有规范。新稿在大纲里分开记录[模板用途、稿件类型和用字范围](references/font-screening.md#先判断用字范围)。明确指定的要求在所有类型中优先。

## 用户偏好：视觉效果优先

- 海报和展示页以实际渲染效果为首要目标。关键字样和叠放按画面需要选用活字、原生形状或独立字样图层。科研汇报与指定模板填充优先保证证据准确、投影可读，并保留用户要求的可编辑对象。
- 定制字形、跨行笔画或纹理入字对参考效果有影响时，试做独立艺术字层。用户明确指定生图时采用图像生成，逐字对照标准字形，检查关键笔画、边缘、透明度和与实图的叠放，再看整页实渲。用户明确要求逐项可编辑的对象仍按其要求处理。

## Start here

- Use the user's requested work directory. Otherwise [create one work subfolder](references/runtime.md#默认工作目录) under the active project root or current working directory. Keep sources and versioned reviews together and resume from that folder.
- For a **new deck or substantial visual repair**, follow the stage table below. Use the agreed brief, actual references and full delivery scope. Read the current stage and its applicable references, then hand off the saved decisions and exact local evidence.
- For a **local edit**, reuse current SVGs, assets, notes and accepted decisions. Follow [revision and review](references/revision-and-review.md), reopen affected checks, and verify the full-deck overview.
- Use the [native template workflow](references/local-template.md) to fill a required editable template or continue a revised file. For a new deck based on a flexible reference, use the design stages even if the reference is a PPTX. The [page prototype library](references/page-prototypes.md) can supply a missing layout only where redesign is allowed.

## Production stages

仅在上述允许选字的范围内读[字体索引子 Skill](skills/font-index/SKILL.md)。默认使用单款下载表。仅在用户明确选择组合包扩展表后扩大范围，提供 100font 组合包入口与作者许可页，逐款核对来源、版本和本次用途。用户可提供获许的本地字体或字样作参考，不扩大范围、不上传、不据此推定使用权。授权有疑问就排除。用户拒绝全部下载时用已有获许字体，允许图形化的短标题可另绘原创透明 PNG，保留锁定和可编辑要求。在获准范围内按原字特征和文案离线广筛，看不同方向的样张、查缺字，按需取得真实字库。参考包含字体时，用原话排匿名总览交独立评审，再将入围者和落选区最强的对手放回真实页面。评审分别给「原字相似」和「新页美感与主题契合」打分，写明取舍。同类角色可沿用。指定字体和仅借配色或构图的参考按其范围处理。[选字总览与双项评审](references/font-screening.md)

| Stage | Required work and handoff |
| --- | --- |
| [Reference and content](references/stage-handoff.md#一原图与调研) | Inspect the actual selected pages and establish content evidence. For a required visual reference, the independent subagent first sees the brief and original, locates defining visual relationships, and records pass and return conditions. Approve the original study and applicable research before outline or layout decisions. |
| [Page plan](references/stage-handoff.md#二逐页设计) | Pass the outline preflight. Save the visual specification, exact page roles, copy, assets, density and reference links in the full plan. Map each distinct reference treatment to a representative page and obtain independent plan approval. |
| [Single-page trials](references/stage-handoff.md#三单页试排) | Preflight each representative page before creating its artwork, font samples, SVG or preview. Use actual content and inspect both the HTML and the exported slide. The independent reviewer gives a result for each applicable reference criterion. |
| [Expansion and delivery](references/stage-handoff.md#四扩稿与交付) | Obtain the current independent expansion approval where required. Carry tested treatments to their applicable pages. Compare each page at full size and the sequence together, then deliver the actual verified PPTX. |

Run [the stage preflight](references/runtime.md#动手前检查制作阶段) before writing the outline, starting a pilot, or building the remaining pages. Start local generators through `authoring_gate.py run`. Run the applicable check immediately before direct image tool calls. A returned or pending review stays in that stage. Keep [the subagent's complete original report for every round](references/runtime.md#逐轮评审存档和扩稿放行) together with the current source and render evidence.

## Delivery rules

- Protect supplied evidence and retain asset permissions. For [AI treatment of a real subject](references/image-selection.md#现实对象的-ai-处理从实拍底图开始), supply a permitted actual photo of that subject to the editing tool.
- Keep ordinary text and required data, charts and diagrams editable. Preserve custom display lettering as a separate replaceable layer where needed for the requested visual result. Export with official PPT Master 6.9.0 or later and inspect the actual output. Add a lower-right slide number only on explicit user request.
- Deliver the PPTX, outline and readable source record, with the relevant [font-saving reminder](references/runtime.md#font-saving-reminder-at-delivery). For research, citations go in that source record by default. Keep process, evidence provenance and unrequested defensive copy off the slide. [Delivery details](references/stage-handoff.md#四扩稿与交付)
- Keep private references and extracted materials in the local project. For reusable publication, follow [privacy and attribution](references/privacy-and-attribution.md) and audit pixels, metadata and text.
