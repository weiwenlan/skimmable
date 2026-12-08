# reading-emphasis

An [Agent Skill](https://agentskills.io) that makes long-form prose skimmable. Your agent picks **one key sentence per paragraph**, the **numbers that carry the argument**, and **first-mention terms**, then a script writes them into the HTML page or Markdown note as a marker-pen highlight, accent-coloured figures and bold. The script anchors each pick to a verbatim quote, so **no word of the text ever changes**.

Built for dense documentary writing, Chinese and English alike, where browser "AI highlighter" extensions either don't run (Bionic Reading ignores CJK) or only highlight at read time with your API key.

| Before | After | After (dark) |
|---|---|---|
| ![before](assets/before-light.png) | ![after](assets/after-light.png) | ![after, dark mode](assets/after-dark.png) |

*Demo text is fictional: [`examples/port-alder/`](examples/port-alder/) has `before.html`, `spans.json` and `after.html`.*

## Install

```bash
# any agent that supports the Agent Skills format (Claude Code, Codex, Cursor, Copilot, …)
npx skills add weiwenlan/reading-emphasis

# Claude Code plugin
/plugin marketplace add weiwenlan/reading-emphasis
/plugin install reading-emphasis@reading-emphasis
```

Or copy `skills/reading-emphasis/` into your agent's skills folder. You need Python 3.9 or later; the script uses only the standard library and has no other dependencies.

## Use

Ask in plain words: *"This page is a wall of text, add tasteful emphasis"*, *"帮这篇长文划重点，粗体和颜色都可以"*. The agent then:

```mermaid
flowchart LR
  A[extract<br>numbered paragraphs + section titles] --> B[agent picks verbatim quotes<br>kp / n / term per paragraph]
  B --> C[apply<br>signature-match anchoring<br>unmatched quotes rejected]
  C --> D[audit<br>text unchanged, ≤1 kp per paragraph,<br>8–15% emphasis]
  D --> E[screenshot light + dark]
```

| role | picks | budget | looks like |
|---|---|---|---|
| `kp` | the sentence that carries the paragraph's point | ≤1 per paragraph | 600 weight + marker wash |
| `n` | numbers that carry the claim | ≤4 per paragraph | 600 weight, accent ink |
| `term` | first mention of a name the piece depends on | sparing | 600 weight |

The CLI can also be run by hand:

```bash
E=skills/reading-emphasis/scripts/emph.py
python3 $E extract page.html                 # numbered candidate paragraphs
python3 $E apply page.html spans.json --out out.html --accent '#6E8D7F' --ink '#001643'
python3 $E audit out.html --baseline page.html
python3 $E reset out.html --out clean.html   # remove everything it added
python3 $E taste                             # which taste-rules file is active
```

Markdown notes get `==highlight==` and `**bold**`, so they render natively in Obsidian.

### Taste memory

When you tell the agent "this sentence shouldn't be marked" or "too loud", it writes a `KEEP:`/`SKIP:` rule to `~/.config/reading-emphasis/taste.md` (or `$READING_EMPHASIS_TASTE`) and reads it before the next page. Start from [`taste.example.md`](skills/reading-emphasis/references/taste.example.md).

## How it works, and where the ideas come from

The mechanisms were studied from four shipping highlighters — AI Highlighter (Chrome), bcMarks (Firefox), Highlight (Chrome) and [AI Reading Highlights](https://github.com/joshwong1908/obsidian-ai-reading-highlights) (Obsidian, MIT) — and adapted for authoring time instead of reading time. [`references/mechanisms.md`](skills/reading-emphasis/references/mechanisms.md) gives the comparison (in Chinese). In short:

- **Quote-and-anchor.** The agent returns verbatim quotes per numbered block. The script matches them on a whitespace-, case- and quote-style-insensitive character stream, so a match can cross inline tags but never cuts a link or tag in half. Quotes it cannot find are reported and dropped instead of guessed. A quote filed under the wrong block is moved to its real block when it occurs nowhere else.
- **Priority on overlap:** `kp` > `n` > `term`.
- **Theme-aware colours** follow both the OS (`prefers-color-scheme`) and the page's own toggle (`data-theme="dark"`, `.dark`). Key sentences keep the paragraph's text colour even when the page colours `<strong>`.
- **Idempotent.** Running `apply` again first removes its own previous wrappers and CSS, so you can iterate.

## 中文说明

给长篇纪实写作用的“划重点” skill。agent 读完全文，每段挑一句撑起论点的话，加上关键数字和首次出现的术语，用荧光笔底色、主题色数字和粗体写进 HTML 或 Obsidian 笔记。每处都按原文引用锚定，找不到的直接丢弃，不改任何一个字；审计脚本会核对改前改后纯文本完全一致，并检查强调占比（8–15%）。机制参考了 Chrome、Firefox 和 Obsidian 上四个 AI 高亮工具的源码，区别是在写作时一次标好，不在阅读时调 API。

## Tests

```bash
python3 skills/reading-emphasis/tests/test_emph.py
```

## License

MIT
