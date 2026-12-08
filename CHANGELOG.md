# Changelog

## 0.5.1 — 2026-12-08

- Root `plugin.json` (Agent Plugins 1.0.0) so the skill installs as a GitHub Copilot CLI plugin and can be listed in awesome-copilot. Claude Code keeps using `.claude-plugin/`.

## 0.5.0 — 2026-12-07

- **Renamed to `skimmable`** (was `reading-emphasis`). GitHub redirects the old URL. Install with `npx skills add weiwenlan/skimmable`.
- Taste file: `$SKIMMABLE_TASTE`, then `~/.config/skimmable/taste.md`; the old `READING_EMPHASIS_TASTE` and `~/.config/reading-emphasis/` still work.
- CSS block is now `<style id="skimmable">`; `reset` and re-`apply` also remove blocks written by earlier versions.
- **Blind test on five documents** (English/中文, HTML/Markdown, each emphasised by an agent with and without the skill, judged blind from the marks alone): preferred in 4 of 5 — Wikipedia 8 vs 4, Paul Graham 7.5 vs 7, two Chinese notes 8 vs 6 and 8 vs 7; lost the Route 66 page 7 vs 7.5, where plain bold numbers added to a page that was already 19% bold.
- New audit warning for that case: numbers without their own colour on a page with 12%+ bold. SKILL.md: mark numbers there only with a distinct `--ink`.
- `render_check.cjs --base URL` renders saved pages whose CSS uses site-relative paths (Wikipedia); detects `dataset.theme` toggles.
- On `<br><br>` pages, blocks after the first numbered note are treated as notes/credits; very short paragraphs may use a key sentence up to 85% of their length.
- SKILL.md: section conclusions win over "every other paragraph"; essays without headings still need each inferred section's conclusion; key sentences must make sense without their subject; `render_check` is part of step 4.
- README: animated hero (`assets/hero-*.gif`), badges, the five-document table, and a social preview image (`assets/social-preview.png`).

## 0.4.1 — 2026-12-07

- Bilingual: full Chinese README (`README.zh-CN.md`) with a language switch; an English demo (`examples/port-alder-en/`) beside the Chinese one, with screenshots for both; English examples in `taste.example.md`.
- CI round-trips and render-checks both demos.

## 0.4.0 — 2026-12-07

Third round: a fresh-install end-to-end run (paulgraham.com essay) and a blind A/B against an agent with no skill. The no-skill version won on skimmability (8 vs 5): our marks were cleaner but dropped the thesis. This release is about choosing better, not just marking safely.

- **Skim test built in:** `emph.py skim` prints only the marks in reading order (`▶` key sentence, `#` number, `·` term; `--with-existing` adds the page's bold). SKILL.md makes "can you retell the argument from the marks alone?" a required step.
- **Thesis first:** Markdown block quotes and callouts are now candidates flagged `QUOTE` (in notes they are usually the author's own summary); quotations (`[!quote]`, `[!cite]`) stay skipped. `>` markers and callout headers are hidden from matching.
- **Better rules:** numbers are marked as the shortest phrase that carries meaning (`只有约 15% 住在市界里`, not `15%`); `HAS-BOLD-CLAIM` now means "read the author's bold first", not "never mark"; labels, notes-about-the-note and trivia are named as things to skip; lower target when the page already has ≥8% bold.
- **Render bug fixed:** key-sentence CSS no longer requires a `<p>`/`<li>` parent (it silently failed on `<br><br>` pages); selectors use doubled classes to beat page rules.
- **`scripts/render_check.cjs`:** opens the page in light, dark and OS-light + page-dark, counts key sentences that really show the wash and numbers coloured apart from text, screenshots the densest stretch; fails when no wash renders. CI runs it on the demo.
- HTML numbers/terms touching existing bold are skipped (they read as one run); acknowledgement lines are skipped; the audit reports terms; extract explains numbering gaps.
- **Result:** re-running the same blind A/B with 0.4.0 (files renamed and order swapped), the judge preferred the skill version — overall 8 vs 6; skimmability 8 vs 7 (was 5 vs 8), precision 7.5 vs 5, restraint 7 vs 4, fidelity 10 vs 10 — with 8 added bold spans against the baseline's 27.

## 0.3.1 — 2026-12-07

- Old-school pages with no `<p>` (text separated by `<br><br>`, often inside table cells, e.g. paulgraham.com) now yield paragraphs; they are added only where no `<p>`/`<li>` block exists.
- Blocks starting with a bracketed note number (`[12] …`) are skipped as notes.

## 0.3.0 — 2026-12-07

Second blind-evaluation round: raw English Wikipedia HTML, a second real Chinese Obsidian note, an English engineering post in GFM.

- **HTML:** the CSS now goes into its own `<style id="reading-emphasis">` in `<head>` (it used to land in the first `<style>` anywhere, e.g. a template block in the body). Dark-mode switches recognised: GitHub `data-color-mode`, Bootstrap `data-bs-theme`, `data-mode`, `.theme-dark`, Wikipedia `skin-theme-clientpref-night/day`. Link-only blocks (e.g. "External links") are skipped. Existing `<mark>` counts as existing emphasis.
- **Markdown:** reference-style links `[text][ref]` and their definitions are understood and never cut; a whole code span, math span, wikilink or link can be bolded; numbers that would touch existing bold are skipped (they read as one run); `--kp-style highlight|mark|bold` for Obsidian vs GitHub vs plain renderers; existing `==highlights==` and `<mark>` are shown and counted.
- **extract:** `HAS-BOLD-CLAIM` flag (the author already bolded the point), visible-character counts that match the audit, default `--min-chars` 40.
- **audit:** warns about striped sections (key sentence in >80% of a section's paragraphs); clearer metric names.
- **taste** prints the rules, not just the path.
- **SKILL.md:** format-neutral workflow that always re-applies to the baseline; list, unit, reference-text and already-bolded-claim rules; every report line and metric explained; non-interactive delivery; all flags documented.

## 0.2.1 — 2026-12-07

- HTML blocks are found with `html.parser` and HTML's implicit-close rules again (unclosed `<p>`, sibling `<li>`), fixing real-world pages such as Wikipedia where regex scanning desynced.
- Skip-class matching uses word-part boundaries and ignores page-wide `<html>`/`<body>` classes (`vector-toc-available` no longer hides a whole article); adds common non-prose names (infobox, navbox, hatnote, reflist, sidebar, share, cookie…).
- Headings inside skipped regions no longer become section names.
- CI: Python 3.10 and 3.13 (3.9 is gone from current runners); docs say Python 3.10+.

## 0.2.0 — 2026-12-07

Driven by three blind evaluations (English explainer, real Obsidian note, unfamiliar Chinese layout).

- **Markdown safety:** never writes inside `[[wikilinks]]`, inline code, `$math$`, link URLs or footnote refs; never nests `**` in existing bold (reports `SKIPPED`); spans ending on existing bold take its markers; no highlight across line breaks. Dollar amounts are no longer mistaken for math.
- **Markdown blocks:** callouts and block quotes, `%%comments%%`, footnote definitions, `$$` blocks, tag lines and link-only lists are skipped; list continuation lines stay with their item.
- **Audit:** existing bold and added emphasis are measured separately and only the added share is gated; failing audits list the heaviest blocks; Markdown text check is a character diff that allows only inserted `==`/`**`; numbers are counted in Markdown; URLs no longer count as prose.
- **HTML extraction:** footnote `<sup>` markers are hidden from matching and display; endnotes, `blockquote`, `aside`, `figure`, `header` and ARIA `doc-*` roles are skipped; extract shows existing bold as `**…**` and flags `ALREADY-BOLD` blocks; `--show-skipped`; default `--min-chars` 60.
- **Matching:** numbers need word boundaries; `**`/`==` in quotes are ignored.
- **Visuals:** key sentences and numbers use weight 700 (no longer lighter than page bold); stronger dark-mode wash; new `--accent-dark`; `--ink-dark` now derived from `--ink`.
- `--version`.

## 0.1.0 — 2026-12-07

First public release.

- `emph.py extract / apply / audit / reset / taste` for HTML and Markdown.
- Verbatim-quote anchoring on a whitespace-, case- and quote-style-insensitive character stream; crosses inline tags, refuses half tags, drops what it cannot find, relocates a quote filed under the wrong block when it is unique.
- Roles `kp` (key sentence, marker wash), `n` (key number, accent ink), `term` (first-mention bold), priority kp > n > term.
- Colours follow both `prefers-color-scheme` and page-level toggles (`data-theme`, `.dark`).
- Taste memory in `~/.config/reading-emphasis/taste.md`.
