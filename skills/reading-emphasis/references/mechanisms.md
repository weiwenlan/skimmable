# 机制来源：四个“AI 自动标重点”产品是怎么做的（2026-12-07 读源码）

| 产品 | 来源 | 挑句子 | 锚回原文 | 渲染 |
|---|---|---|---|---|
| AI Highlighter 1.0.1（Chrome） | CRX `bdcecngohbbmpfknfdgamhidifaepmjf`，`lib/prompt.js`、`lib/extract.js` | 先在本地把正文切成候选句（40–500 字符，最多 120 句，带编号），模型只回编号 + 类别 + 0–1 分 + ≤8 词理由；至少挑 3 句 | 回的是编号，不可能编造句子 | TreeWalker 找文本节点，`mark.ai-hl` 包裹；按类别上色 |
| bcMarks 1.2.3（Firefox） | AMO XPI，`background/background.js`、`content/content.js` | 三级：core（核心观点）/ support（论据）/ detail（细节），上限 3/5/5，有“精简 / 详细”两档强度；要求“原文句子，不可改写” | 归一化后 indexOf，单个文本节点找不到就拼接相邻节点再找；短于 5 字的不标 | 渐变高亮 + 侧栏大纲 |
| Highlight 2.0.0（Chrome） | CRX `hkldppfkemipnahfagbgbombdhcoogeo`，`content.js` | agent 提供引文 | 精确匹配；找不到的逐条回报“Exact text was not found” | 存储 + 面板 |
| AI Reading Highlights（Obsidian，MIT） | `github.com/joshwong1908/obsidian-ai-reading-highlights`，`src/api.ts`、`src/spans.ts`、`docs/design.md` | 按块编号（带所在章节标题），每块回 `{quote, role}`：kp = 承载本块论点的一两句，term = 要记住的领域词，concept = 命名的模型/方法；每块 ≤8 个、每条 ≤300 字；“块里真有论点才标 kp” | **有效字符匹配**：NFKC + 小写，去掉空白和 Markdown 符号后在“有效字符流”里 indexOf，再映射回原始偏移；找不到就丢弃，所以幻觉不会被渲染 | 重叠按 kp > term > concept 裁掉；荧光笔渐变 + `box-decoration-break`；按背景亮度切深浅配色；实测对比度浅色 ≥7:1、深色 ≥4.5:1 |

## 采纳

1. **按块编号 + 章节上下文**送给模型（ARH）；模型只在块内挑。
2. **原文引用 + 有效字符锚定**（ARH 的 sigMap），跨标签也能对上；**找不到就丢、并逐条回报**（Highlight）。不改任何字。
3. **角色少而硬**：kp / n（关键数字）/ term。用 n 替代 ARH 的 concept：中文纪实长文里“撑论点的数字”比“命名概念”更需要被扫到；概念类的人名机构名，页面通常已有首现加粗。
4. **预算**：每块 kp ≤1（ARH 允许 2，实测中文段落 1 句就够）；全文强调占比 8–15%。bcMarks 的“精简 / 详细”强度档不做成开关，用户要更少或更多时写进 `taste.md`。
8. **跟随页面主题**：深色取值既跟系统 `prefers-color-scheme`，也跟页面自己的 `data-theme="dark"` / `.dark` 切换（2026-12-07 泛化测试发现只跟系统时，页面手动切暗后数字不可见）。
5. **优先级裁重叠**：kp > n > term；数字已在 kp 里就不再单独标。
6. **视觉**：荧光笔渐变只占字高下 42%，深浅主题分别取色；渐变底色让自动对比度检查失效，所以手算或截图确认。
7. **口味记忆**（AI Highlighter 的 keep/reject few-shot + 规则蒸馏）：用户每次说“这句不该标 / 太多了”，写成一条 KEEP/SKIP 规则进 `taste.md`，下次先读。

## 不采纳

- 运行时调 API（扩展的做法）：我们的页面是静态成品，强调在生成时一次写进去，任何浏览器都一样显示，没有 key 和隐私问题。
- ARH v1 的整块底色：作者自己的结论是“几大块颜色不帮助阅读”，v2 改成句子级。
- Bionic Reading 式词首加粗：对中文无效。
- hover 角色标签：静态长文里用处小，先不做。

## 盲测教会了什么（v0.1 → v0.3）

每轮派互不知情的 agent，只给 skill 本身，处理没见过的输入；它们的报告直接决定下一版。

| 轮次 | 输入 | 暴露的问题 | 对应改动 |
|---|---|---|---|
| 0 | 中文纪实长文（自带明暗切换） | 只跟系统深色，页面切暗后数字看不见；页面 `strong{color}` 把核心句染色 | 识别页面级主题开关；核心句 `color: inherit` |
| 1 | 英文解释文、真实 Obsidian 笔记、陌生版式中文页 | Markdown 会写进 wikilink/代码/公式，粗体套粗体；审计把页面原有粗体算进门槛；脚注上标粘在引文里 | Markdown 保护区域与吸附；审计拆分 added/existing；隐藏 `<sup>`、按 role/id 跳过尾注 |
| 3 | 从 GitHub 全新安装跑 paulgraham.com 随笔；盲测 A/B（不用 skill 的 agent 对比） | `<br><br>` 页面荧光底不渲染（选择器要求 `p`），审计看不见；A/B 输在可扫读性：论点在开头 callout 里被跳过，数字光秃，作者粗体一律不标 kp | `skim` 自检、render_check、callout 作为 QUOTE 候选、数字标成短语、`HAS-BOLD-CLAIM` 改为先判断 |
| 2 | 维基百科原始 HTML、第二篇中文笔记、英文 GFM 技术文 | 正则扫描在真实网页上错位（全页被判成目录）；CSS 落进正文里的 `<style>`；`==` 在 GitHub 不渲染；引用式链接被切开；百科文本被标成斑马纹 | 回到 `html.parser` + 隐式闭合；CSS 进 `<head>`；`--kp-style`；识别 `[text][ref]`；斑马段落警告 |
