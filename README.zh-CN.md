# reading-emphasis

[English](README.md) · **简体中文**

一个给长文“划重点”的 [Agent Skill](https://agentskills.io)。agent 先通读全文，再挑出三类内容，由脚本直接写进 HTML 页面或 Markdown 笔记：

- **每段一句核心句**，加荧光笔底色；
- **撑起论点的数字**，用主题色加粗；
- **首次出现的关键术语**，加粗。

每一处标注都按原文引用锚定，**原文一个字都不会改**。

市面上的“AI 高亮”浏览器扩展管不到这种场景：Bionic Reading 不处理中文，其余扩展都是在阅读时调用你的 API key 临时标注。这个 skill 在写作时一次标好，之后在任何浏览器、在 Obsidian 里看到的都一样。中文和英文都适用。

| | 改前 | 改后 | 改后（深色） |
|---|---|---|---|
| **中文** | ![改前](assets/before-light.png) | ![改后](assets/after-light.png) | ![改后（深色）](assets/after-dark.png) |
| **English** | ![before](assets/en-before-light.png) | ![after](assets/en-after-light.png) | ![after, dark mode](assets/en-after-dark.png) |

*两篇演示文字都是虚构的，内容相同：[`examples/port-alder/`](examples/port-alder/) 和 [`examples/port-alder-en/`](examples/port-alder-en/) 里各有 `before.html`、`spans.json`、`after.html`。*

我们用一篇很密的中文研究笔记做了盲测对比：评审只看标出来的部分，判断哪一版更容易读懂全文。结果用这个 skill 的版本**以总分 8 比 6 胜过**没用 skill 的 agent，而新增的粗体不到对方的三分之一（见 [CHANGELOG](CHANGELOG.md)）。

## 安装

```bash
# 任何支持 Agent Skills 格式的 agent（Claude Code、Codex、Cursor、Copilot……）
npx skills add weiwenlan/reading-emphasis

# Claude Code 插件
/plugin marketplace add weiwenlan/reading-emphasis
/plugin install reading-emphasis@reading-emphasis
```

也可以直接把 `skills/reading-emphasis/` 拷进你 agent 的 skills 目录。需要 Python 3.10 以上，只用标准库，没有其他依赖。

## 用法

直接说就行：*“这篇长文读起来累，帮我划重点，粗体和颜色都可以”*、*“This page is a wall of text, add tasteful emphasis”*。agent 会按下面的流程走：

```mermaid
flowchart LR
  A[extract<br>按段编号，带章节标题] --> B[agent 逐段挑原文引文<br>kp / n / term]
  B --> C[apply<br>按有效字符锚定<br>找不到的直接拒绝]
  C --> D[扫读测试<br>只读标记，<br>能不能复述论证？]
  D --> E[audit<br>原文未改、每段至多一句、<br>新增 8–15%]
  E --> F[渲染检查<br>浅色 / 深色 / 页面深色<br>都看得到]
```

| 角色 | 挑什么 | 预算 | 显示效果 |
|---|---|---|---|
| `kp` | 承载这段论点的那一句（或半句） | 每段至多 1 句；百科类文本大约隔段一句 | 粗体 + 荧光笔底色（Markdown 中为 `==…==` 或 `<mark>`） |
| `n` | 能单独说明问题的最短数字短语，比如“只有约 15% 住在市界里”，而不是光秃秃的“15%” | 每段 1–2 个，最多 3 个 | 粗体 + 主题色 |
| `term` | 全文依赖的名字或术语，第一次出现时 | 少用 | 粗体 |

判断好坏的标准只有一条：**只读标出来的部分，按顺序读下来，能讲出全文的论点、每节的结论，以及支撑它们的数字。** 所以全文论点（常在开头段落或开头的总结 callout 里）永远最先标。

命令行也可以手动跑：

```bash
E=skills/reading-emphasis/scripts/emph.py
python3 $E taste                             # 打印你的口味规则（先读）
python3 $E extract page.html                 # 带编号的候选段落；原有粗体显示为 **…**
python3 $E apply page.html spans.json --out out.html --accent '#6E8D7F' --ink '#001643'
python3 $E skim out.html                     # 只输出标记，按阅读顺序，用来自检
python3 $E audit out.html --baseline page.html   # 新增 / 原有强调分开统计，检查原文是否被改
node skills/reading-emphasis/scripts/render_check.cjs out.html   # 荧光底是否真的显示出来（需 Playwright）
python3 $E reset out.html --out clean.html   # 撤掉所有添加的标记（HTML）
```

### Markdown / Obsidian

- **标记方式：** 数字用 `**粗体**`；核心句可选 `==高亮==`（Obsidian、Typora、HackMD）、`<mark>`（`--kp-style mark`，适用于 GitHub 和多数渲染器）或 `**粗体**`。
- **不碰的地方：** 脚本不会改动 `[[wikilink]]`、行内代码、公式、链接地址、引用式链接的标签和脚注引用，也不会在已有粗体里再套粗体。
- **校验：** audit 逐字比对改前改后，只允许插入 `==`、`**` 和 `<mark>`，多出任何别的改动都会报错。

### 口味记忆

你说“这句不该标”或者“太多了”，agent 会把它写成一条 `KEEP:` 或 `SKIP:` 规则，存进 `~/.config/reading-emphasis/taste.md`（也可以用 `$READING_EMPHASIS_TASTE` 指定），下次处理前先读。可以从 [`taste.example.md`](skills/reading-emphasis/references/taste.example.md) 开始改。

## 原理，以及这些做法从哪里学来

这些机制来自四个已经上线的高亮工具，都读过它们的源码：AI Highlighter（Chrome）、bcMarks（Firefox）、Highlight（Chrome）和 [AI Reading Highlights](https://github.com/joshwong1908/obsidian-ai-reading-highlights)（Obsidian，MIT 协议）。我们把“阅读时临时标注”改成了“写作时一次写入”。详细对比见 [`references/mechanisms.md`](skills/reading-emphasis/references/mechanisms.md)。要点：

- **按引文锚定。** agent 按段落编号返回原文引文，脚本在一个忽略空白、大小写和引号样式的字符流里匹配。匹配可以跨过行内标签，但绝不把链接或标签切成两半。找不到的引文会报告并丢弃，不会去猜。引文挂错了段落、但在别处只出现一次时，会自动挪到正确的段落。
- **识别页面结构。** 脚注上标和链接地址不参与匹配。尾注、引用块、图注、表格、侧栏按元素、class、id 和 ARIA role 跳过。没有 `<p>`、只用 `<br><br>` 分段的老式网页也能识别。数字必须在词边界上匹配（`46` 不会落进 `1946`）。
- **审计把页面原有粗体和新增强调分开算。** 只对新增部分设上限；不通过时列出最重的段落；某一节几乎每段都标了核心句（斑马纹）会给出警告。
- **看结果，不只看安全。** 盲测评审只读标记，再试着复述论证。这一测法内置为 `emph.py skim`，也是规则要求“先标论点、每节结论，把光秃数字扩成短语”的原因。
- **真实页面上测过。** 测试材料包括：维基百科原始页面、表格排版且没有 `<p>` 的随笔、版式陌生的中文长文、真实的 Obsidian 研究笔记、英文技术博客。每轮修了什么见 `CHANGELOG.md`。
- **配色跟随主题。** 深浅色既跟系统设置，也跟页面自己的切换开关（`data-theme`、`.dark`、GitHub、Bootstrap、维基百科）。页面给 `<strong>` 上了色时，核心句仍保持段落原本的文字颜色。
- **可以反复跑。** 对 HTML 再次 apply 时，会先清掉自己上一次加的标记和 CSS。

## 测试

```bash
python3 skills/reading-emphasis/tests/test_emph.py
```

## 许可

MIT
