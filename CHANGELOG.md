# Changelog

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
