# reading-emphasis

**English** · [简体中文](README.zh-CN.md)

An [Agent Skill](https://agentskills.io) that makes long-form prose skimmable. Your agent picks **one key sentence per paragraph**, the **numbers that carry the argument**, and **first-mention terms**, then a script writes them into the HTML page or Markdown note as a marker-pen highlight, accent-coloured figures and bold. The script anchors each pick to a verbatim quote, so **no word of the text ever changes**.

Built for dense documentary writing, Chinese and English alike, where browser "AI highlighter" extensions either don't run (Bionic Reading ignores CJK) or only highlight at read time with your API key.

| | Before | After | After (dark) |
|---|---|---|---|
| **English** | ![before](assets/en-before-light.png) | ![after](assets/en-after-light.png) | ![after, dark mode](assets/en-after-dark.png) |
| **中文** | ![改前](assets/before-light.png) | ![改后](assets/after-light.png) | ![改后（深色）](assets/after-dark.png) |

*Both demo texts are fictional and say the same thing: [`examples/port-alder-en/`](examples/port-alder-en/) and [`examples/port-alder/`](examples/port-alder/) each hold `before.html`, `spans.json` and `after.html`.*

In a blind A/B test on a dense Chinese research note, a judge who read only the marks preferred this skill's output over an unaided agent's, **8 vs 6 overall**, with less than a third as much added bold (see [CHANGELOG](CHANGELOG.md)).

## Install

```bash
# any agent that supports the Agent Skills format (Claude Code, Codex, Cursor, Copilot, …)
npx skills add weiwenlan/reading-emphasis

# Claude Code plugin
/plugin marketplace add weiwenlan/reading-emphasis
/plugin install reading-emphasis@reading-emphasis
```

Or copy `skills/reading-emphasis/` into your agent's skills folder. You need Python 3.10 or later; the script uses only the standard library and has no other dependencies.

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
E=skills/reading-emphasis/scripts/emph.py
python3 $E extract page.html                 # numbered candidate blocks; existing bold shown as **…**
python3 $E apply page.html spans.json --out out.html --accent '#6E8D7F' --ink '#001643'
python3 $E audit out.html --baseline page.html   # added vs existing emphasis, text-unchanged check
python3 $E skim out.html                     # only the marks, in order — the self-check
node skills/reading-emphasis/scripts/render_check.cjs out.html   # wash actually renders? (needs Playwright)
python3 $E reset out.html --out clean.html   # remove everything it added (HTML)
python3 $E taste                             # which taste-rules file is active
```

Markdown notes get `**bold**` numbers and key sentences as `==highlight==` (Obsidian, Typora, HackMD), `<mark>` (`--kp-style mark`, for GitHub and most renderers) or `**bold**`. The script never writes inside wikilinks, inline code, math, link URLs, reference labels or footnote refs, never nests bold in bold, and the audit rejects any change other than inserted `==`, `**` or `<mark>`.

### Taste memory

When you tell the agent "this sentence shouldn't be marked" or "too loud", it writes a `KEEP:`/`SKIP:` rule to `~/.config/reading-emphasis/taste.md` (or `$READING_EMPHASIS_TASTE`) and reads it before the next page. Start from [`taste.example.md`](skills/reading-emphasis/references/taste.example.md).

## How it works, and where the ideas come from

The mechanisms were studied from four shipping highlighters — AI Highlighter (Chrome), bcMarks (Firefox), Highlight (Chrome) and [AI Reading Highlights](https://github.com/joshwong1908/obsidian-ai-reading-highlights) (Obsidian, MIT) — and adapted for authoring time instead of reading time. [`references/mechanisms.md`](skills/reading-emphasis/references/mechanisms.md) gives the comparison (in Chinese). In short:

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
python3 skills/reading-emphasis/tests/test_emph.py
```

## License

MIT
