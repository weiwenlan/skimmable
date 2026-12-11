# skimmable

**English** · [简体中文](README.zh-CN.md)

[![test](https://github.com/weiwenlan/skimmable/actions/workflows/test.yml/badge.svg)](https://github.com/weiwenlan/skimmable/actions/workflows/test.yml)
[![release](https://img.shields.io/github/v/release/weiwenlan/skimmable?color=6E8D7F)](https://github.com/weiwenlan/skimmable/releases)
[![license](https://img.shields.io/badge/license-MIT-001643)](LICENSE)
[![awesome-copilot](https://img.shields.io/badge/listed%20in-awesome--copilot-8250df)](https://github.com/github/awesome-copilot/blob/main/plugins/external.json)
![agents](https://img.shields.io/badge/works%20with-Claude%20Code%20·%20Codex%20·%20Cursor%20·%20Copilot-555)

**Make any long page skimmable — without changing a word.**

<p align="center"><img src="assets/hero-en.gif" width="680" alt="A long page highlighting its own key sentences and numbers, one by one"></p>

An [Agent Skill](https://agentskills.io) for long-form HTML and Markdown. Your agent reads the whole piece, then marks **one key sentence per paragraph**, the **numbers that carry the argument**, and **first-mention terms** — as a marker-pen wash, accent-coloured figures and bold, written into the file itself. Every mark is anchored to a verbatim quote, so the text is guaranteed unchanged. English and 中文.

**Blind-tested.** Five documents, each emphasised twice — once by an agent with this skill, once by the same kind of agent without it — then scored by a third agent that didn't know which was which and could only read the marks:

| Document | Format | skimmable | No skill |
|---|---|---:|---:|
| Wikipedia, *Rust Belt* | English HTML | **8** | 4 ¹ |
| Paul Graham, *How to Do Great Work* | English HTML, no `<p>` tags | **7.5** | 7 |
| Detroit research note | 中文 Markdown | **8** | 6 |
| Cleveland-Cliffs research note | 中文 Markdown | **8** | 7 |
| Route 66 feature | 中文 HTML, already 19% bold | 7 | **7.5** ² |

**4 of 5 preferred** ([method and notes](evals/blind-2026-12.md)). ¹ The unaided agent also broke two links. ² Plain bold numbers on an already-bold page added noise; 0.5.0 now warns about exactly this.

| | Before | After | After (dark) |
|---|---|---|---|
| **English** | ![before](assets/en-before-light.png) | ![after](assets/en-after-light.png) | ![after, dark mode](assets/en-after-dark.png) |
| **中文** | ![改前](assets/before-light.png) | ![改后](assets/after-light.png) | ![改后（深色）](assets/after-dark.png) |

*Demo texts are fictional: [`examples/port-alder-en/`](examples/port-alder-en/) and [`examples/port-alder/`](examples/port-alder/).*

## Install

```bash
# any agent that supports the Agent Skills format (Claude Code, Codex, Cursor, Copilot, …)
npx skills add weiwenlan/skimmable

# Claude Code plugin
/plugin marketplace add weiwenlan/skimmable
/plugin install skimmable@skimmable

# GitHub Copilot CLI: listed in the default awesome-copilot marketplace
copilot plugin install skimmable@awesome-copilot
```

Or copy `skills/skimmable/` into your agent's skills folder. You need Python 3.10 or later; the script uses only the standard library and has no other dependencies.

## Use

Ask in plain words: *"This page is a wall of text, add tasteful emphasis"*, *"帮这篇长文划重点，粗体和颜色都可以"*. The agent then:

```mermaid
flowchart LR
  A[extract<br>numbered paragraphs + section titles] --> B[agent picks verbatim quotes<br>kp / n / term per paragraph]
  B --> C[apply<br>signature-match anchoring<br>unmatched quotes rejected]
  C --> D[skim test<br>read only the marks:<br>can you retell the argument?]
  D --> E[audit<br>text unchanged, ≤1 kp per paragraph,<br>8–15% added]
  E --> F[render check<br>wash visible in light / dark / page-dark]
```

| role | picks | budget | looks like |
|---|---|---|---|
| `kp` | the clause that carries the paragraph's point | ≤1 per paragraph; about every other paragraph in reference text | bold + marker wash (`==…==` / `<mark>` in Markdown) |
| `n` | numbers that carry the claim, with their unit | 1–2 per paragraph, 3 at most | bold, accent ink |
| `term` | first mention of a name the piece depends on | sparing | bold |

The CLI can also be run by hand:

```bash
E=skills/skimmable/scripts/emph.py
python3 $E extract page.html                 # numbered candidate blocks; existing bold shown as **…**
python3 $E apply page.html spans.json --out out.html --accent '#6E8D7F' --ink '#001643'
python3 $E audit out.html --baseline page.html   # added vs existing emphasis, text-unchanged check
python3 $E skim out.html                     # only the marks, in order — the self-check
node skills/skimmable/scripts/render_check.cjs out.html   # wash actually renders? (needs Playwright)
python3 $E reset out.html --out clean.html   # remove everything it added (HTML)
python3 $E taste                             # which taste-rules file is active
```

Markdown notes get `**bold**` numbers and key sentences as `==highlight==` (Obsidian, Typora, HackMD), `<mark>` (`--kp-style mark`, for GitHub and most renderers) or `**bold**`. The script never writes inside wikilinks, inline code, math, link URLs, reference labels or footnote refs, never nests bold in bold, and the audit rejects any change other than inserted `==`, `**` or `<mark>`.

### Taste memory

When you tell the agent "this sentence shouldn't be marked" or "too loud", it writes a `KEEP:`/`SKIP:` rule to `~/.config/skimmable/taste.md` (or `$SKIMMABLE_TASTE`) and reads it before the next page. Start from [`taste.example.md`](skills/skimmable/references/taste.example.md).

## How it works, and where the ideas come from

The mechanisms were studied from four shipping highlighters — AI Highlighter (Chrome), bcMarks (Firefox), Highlight (Chrome) and [AI Reading Highlights](https://github.com/joshwong1908/obsidian-ai-reading-highlights) (Obsidian, MIT) — and adapted for authoring time instead of reading time. [`references/mechanisms.md`](skills/skimmable/references/mechanisms.md) gives the comparison (in Chinese). In short:

- **Quote-and-anchor.** The agent returns verbatim quotes per numbered block. The script matches them on a whitespace-, case- and quote-style-insensitive character stream, so a match can cross inline tags but never cuts a link or tag in half. Quotes it cannot find are reported and dropped instead of guessed. A quote filed under the wrong block is moved to its real block when it occurs nowhere else.
- **Priority on overlap:** `kp` > `n` > `term`.
- **Structure-aware extraction.** Footnote markers and link URLs are invisible to matching; endnotes, block quotes, callouts, captions, tables and asides are skipped by element, class, id and ARIA role; numbers must match on word boundaries (`46` never lands inside `1946`).
- **The audit separates the page's own bold from what was added**, gates only the added share, lists the heaviest blocks when it fails, and warns when a section is striped (a key sentence in nearly every paragraph).
- **Judged on outcome, not just safety.** A blind A/B judge reads only the marks and tries to retell the argument. That test is built in as `emph.py skim`, and it is why the rules put the thesis (often in a summary callout) and each section's conclusion first, and widen bare numbers into the phrase that gives them meaning.
- **Works on real pages.** Tested blind on a raw Wikipedia article, a table-layout essay with no `<p>` tags, an unfamiliar Chinese long-form page, real Obsidian research notes and an English engineering post; see `CHANGELOG.md` for what each round fixed.
- **Theme-aware colours** follow both the OS (`prefers-color-scheme`) and the page's own toggle (`data-theme="dark"`, `.dark`). Key sentences keep the paragraph's text colour even when the page colours `<strong>`.
- **Idempotent.** Running `apply` again first removes its own previous wrappers and CSS, so you can iterate.

## Tests

```bash
python3 skills/skimmable/tests/test_emph.py
```

## License

MIT
