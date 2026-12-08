---
name: skimmable
description: Add semantic reading emphasis to long-form prose so a reader can skim it — one key sentence per paragraph with a marker-pen wash, key numbers in accent ink, first-mention terms in bold — written into the HTML page or Markdown note itself (Obsidian, GitHub, any renderer), with verbatim-quote anchoring that never changes a word. Use whenever the user says a long page, article, wiki entry or note is a wall of text, hard to skim, needs 重点 / 划重点 / 加粗 / 高亮 / 上颜色 / 增强阅读体验 / 恰到好处的粗体, asks for "smart highlighting" or "semantic highlights", or when finishing a long-form HTML report or feature article (≥10 paragraphs of 180+ characters). Not for UI copy, slides, dashboards, or code.
---

# Skimmable

Long prose reads well but skims badly: without anchors the eye has nowhere to land. AI-highlighter browser extensions solve this when the page is read (see `references/mechanisms.md`); this skill does it once, when the page is written, into the file itself. Nobody needs an API key to read the result, and it looks the same in every browser and in Obsidian.

You choose the spans and `scripts/emph.py` anchors and renders them. The script refuses any quote it cannot find, so a misremembered quote never changes the text.

## What to mark

The test of good emphasis: **someone who reads only the marks, in order, can retell the piece's argument** — its thesis, each section's conclusion, and the figures that prove them. Restraint matters, but a quiet page that drops the thesis has failed. Check this with `emph.py skim` (step 3) before you deliver.

| role | pick | budget | renders as |
|---|---|---|---|
| `kp` | The clause that carries the paragraph's point: its conclusion, judgment or turn. A clause beats a whole sentence, but it must make sense alone — if it only works with its subject ("it", "the city"), widen it to include the subject or pick a clause that names it. | At most 1 per paragraph, usually under 40% of it (the audit fails at 60%; between the two, shorten unless the whole clause is the point). In a list, at most 1 for the whole list unless the items are paragraph-length (120+ visible characters). | Bold plus a marker wash (Markdown: `==highlight==`) |
| `n` | A figure that carries a claim, as the **shortest phrase that still says something on its own** (about 12 CJK characters or 6 words at most; in mixed text count each English word as two characters): `只有约 15% 住在市界里`, `cut from 117 to 41 workers`, `降了大约八成` — not a bare `$24,594` or `117 人`. Include the unit. Spelled-out quantities count. Metric names like `p99` are not numbers. If the figure's subject sits in a table or another sentence, leave it unmarked rather than bare. Avoid figures right next to existing bold; they get `SKIPPED`. | 1–2 per paragraph, 3 at most. Skip numbers already inside the `kp`, and lone figures whose meaning lives elsewhere in the sentence. On a page that already has a lot of bold (12%+), mark numbers only with a distinct `--ink`; plain bold numbers just add to the noise. | Bold in accent ink (Markdown: `**bold**`) |
| `term` | First mention of a name the piece depends on, only if the page hasn't already bolded it. | Sparing | Bold |

Mark the thesis first. It usually sits in the opening paragraph, a summary callout (`> 一句话判断`, `> [!summary]`, TL;DR) or the closing paragraph; it must be on the skim path. Then each section's conclusion, including corrections of a likely misreading ("X did not cause Y; Z did") — skimmers need those most.

Skip a paragraph that has no point of its own: setup, transitions, stage labels, notes about the note, lead-ins to a list or code block, source lists, trivia. A lead-in that is also the section's answer ("汽车业经历了三次迁移加自动化") counts as the conclusion — mark it. For `HAS-BOLD-CLAIM` paragraphs, first read the author's bold: if it already states this paragraph's conclusion, add no `kp`; if it is a label, a name or a side fact, mark the conclusion as usual.

In encyclopedic or reference text, where every paragraph reports a finding, and in essays made of many short paragraphs, mark about every other paragraph — section conclusions first, supporting findings only if there is room. A key sentence in every paragraph turns the page into stripes; the audit warns when more than 80% of a section's paragraphs (4 or more) carry one. Pages without headings (many essays) still have sections: infer them from topic shifts and make sure each one's conclusion is on the skim path.

Target for the whole document: **8–15% of prose characters added**; when the page's own bold is already 8% or more, aim for 5–10%. The audit fails above 18% added. The page's own bold is reported separately and never counts against you.

Leave these alone: the dek or standfirst under the title (not the article's opening paragraphs, which are ordinary prose), captions, credits, tables, headings, footnotes and endnotes, references, link lists, map legends, route directions, and HTML block quotes (usually someone else's words). Markdown block quotes and callouts are offered flagged `QUOTE`: in notes they are usually the author's own summary — mark the thesis there — while quotations of other people stay unmarked. `extract` already skips these by element, class, id and ARIA role, hides footnote markers and link URLs, and also finds paragraphs on old pages that separate them with `<br><br>` instead of `<p>`. It cannot know every page's naming, so treat its output as candidates: to leave a block unmarked, simply leave it out of `spans.json`.

## Workflow

```bash
E="<this skill's directory>/scripts/emph.py"         # Python 3.10+, standard library only
P="/path/to/page.html"                              # or note.md; quote paths (spaces, CJK, dashes)
W="<a scratch dir you are allowed to write>"
python3 "$E" taste                                  # prints the user's taste rules — read them
EXT="${P##*.}"; B="$W/before.$EXT"; cp "$P" "$B"      # the baseline every apply starts from
python3 "$E" extract "$B" > "$W/blocks.txt"
```

1. **Taste.** The rules `taste` prints are the user's own KEEP and SKIP rules, or a bundled example. They override the defaults above.
2. **Choose.** Read every block in `blocks.txt`, because the right sentence depends on the argument of the whole piece. Each line reads `[i] (visible chars) FLAGS text`.
   - `**…**` marks existing bold and `==…==` marks existing highlights. Quotes may include or omit these markers.
   - `ALREADY-BOLD`: half the block or more is emphasised already. Add no `kp` there.
   - `HAS-BOLD-CLAIM`: the block already bolds a phrase of 15 or more characters. Read it: if it states the paragraph's conclusion, add no `kp`; otherwise mark the conclusion.
   - `QUOTE`: a Markdown block quote or callout. Mark it if it is the author's own thesis or summary.
   - Blocks under 40 visible characters are hidden, which is why numbering has gaps. `--min-chars` changes that and `--show-skipped` lists what structure removed.
   - A block that follows a skipped table or code block may start mid-thought; look at the original around it if the point is unclear.
   - If a quote occurs twice in one block, the first occurrence is marked; quote a longer string to pick the other.

   Write `"$W/spans.json"`, copying each quote from the block text:
   ```json
   {"blocks": [{"i": 3, "spans": [{"quote": "…", "role": "kp"}, {"quote": "51,880", "role": "n"}]}]}
   ```
3. **Apply and audit.** Always apply to the original (`$B`), never to a previous output:
   ```bash
   python3 "$E" apply "$B" "$W/spans.json" --out "$W/after.$EXT"      # add colour flags from the page's CSS, see Colours
   python3 "$E" audit "$W/after.$EXT" --baseline "$B"
   ```
   `apply` writes its output even when some quotes fail; it then exits 1, unless you pass `--allow-unmatched`. Its report lines mean:
   - `UNMATCHED`: a quote that is not in the block, or that would cut a link, tag, wikilink, code or math span. Fix it and re-run.
   - `RELOCATED`: a quote filed under the wrong block was found in exactly one other block. Nothing to fix.
   - `SKIPPED`: the text was already emphasised, or a Markdown number touches existing bold — only spaces or punctuation between them, so the two would read as one run. Nothing to fix; pick another number or none.

   **Skim test.** Run `python3 "$E" skim "$W/after.$EXT" --baseline "$B"` and read only what it prints: `▶` key sentences, `#` numbers, `·` terms, and `(existing)` for the page's own bold, since a skimmer sees both. Without looking back at the page, can you state the thesis and each section's conclusion? Fix what fails: add the missing thesis or conclusion, widen a bare number into its claim, drop labels and trivia. `--added-only` shows just your marks.

   The audit prints `added` (your emphasis as a share of the prose), `existing bold` (the page's own), and `unanchored long blocks` (blocks of 180+ visible characters with no emphasis at all — a few are normal). It fails on changed text, more than one key sentence in a block, a key sentence over 60% of its block, or `added` above 18%. When it fails it lists the heaviest blocks; trim those. `--top-always` shows that list even when it passes. It warns about striped sections and pages whose total emphasis is above 30%.
4. **Look at it.**
   - **HTML:** run `node "<skill dir>/scripts/render_check.cjs" "$W/after.$EXT"` (needs Playwright). It opens the page in light, dark and — if the page has its own theme switch — OS-light with the page switched to dark, counts key sentences that really show the wash and numbers coloured apart from text, and screenshots the densest stretch. It fails if no wash renders. Add `--base https://site.example/` for saved pages whose CSS uses site-relative paths (Wikipedia and many CMS pages render unstyled otherwise). Look at the screenshots. A page without its own dark theme looks the same in both; that is expected. If the page has its own theme toggle, also take OS-light with the page switched to dark. Run the project's own HTML QA if it has one. The marker wash is a gradient, so automatic contrast checkers skip it; confirm by eye that it is visible in dark mode and doesn't swamp the text.
   - **Markdown:** render the note with any available renderer (`pandoc`, `npx --yes markdown-it`). Check that the number of highlights matches `kp` and that no literal `**` or `==` is left over. Ask the user to glance at it in their own app.
5. **Deliver.** If you can ask, ask whether to edit in place or keep a copy. If you cannot, deliver the separate file and say where it is. To edit in place, first re-read the target and confirm it still equals the baseline, since someone may have edited it meanwhile. Then copy the output over it.

### Colours (HTML)

| flag | what to pass |
|---|---|
| `--accent` | Marker colour. Use the page's accent variable (`--accent`, `--brand`, `--sage`…). If the page has none, or its CSS is remote, keep the default highlighter amber. |
| `--accent-dark` | The page's dark-mode accent if it has one; otherwise it is derived from `--accent`. |
| `--ink` | Number colour. It must differ from body text, links and existing bold; a heading ink often works. If the page has no such colour, omit it and numbers are just bold. |
| `--ink-dark` | Dark-mode number colour, derived from `--ink` unless given. |

Dark values follow OS dark mode and also page-level switches: `data-theme`, `.dark`, `data-color-mode` (GitHub), `data-bs-theme` (Bootstrap) and `skin-theme-clientpref-*` (Wikipedia). A page forced to light stays light. Key sentences keep the paragraph's text colour even when the page colours `<strong>`. The CSS goes into its own `<style id="skimmable">` in `<head>`. Colours in the taste file apply only when they name the page's style.

## Markdown notes

The commands are the same as for HTML. The colour flags don't apply to Markdown.

- `n` and `term` become `**bold**`.
- `kp` depends on `--kp-style`:
  - `highlight` (default): `==highlight==`, for Obsidian, Typora, HackMD, and markdown-it with the mark plugin.
  - `mark`: `<mark>…</mark>`, for GitHub and most other renderers.
  - `bold`: for anything else.

`extract` skips frontmatter, headings, tag lines, tables, code fences, `$$` blocks, `%%comments%%`, quotation callouts (`[!quote]`, `[!cite]`), footnote and reference definitions, and blocks that are mostly links. Other block quotes and callouts are offered flagged `QUOTE`. List continuation lines stay with their item.

`apply` never writes inside `[[wikilinks]]`, inline code, `$math$`, link URLs or reference labels, or footnote references. It can bold a whole code span or link, nests nothing inside existing bold, and never lets a highlight cross a line break. A quote that cuts a reference-style link `[text][ref]` is refused.

Markdown has no `reset`, and `apply` does not strip earlier highlights. That is why step 3 always applies to `before.md`; keep that file until the user has seen the result. `audit --baseline` fails if anything other than `==`, `**` or `<mark>` was inserted.

## Learning the user's taste

When the user reacts ("this sentence shouldn't be marked", "too much", "numbers are too loud"):

1. Write the reaction as one concrete rule, `KEEP:` or `SKIP:` plus a short example.
2. Save it in `~/.config/skimmable/taste.md`. If that file doesn't exist, create it from `references/taste.example.md`. Never edit the bundled example.
3. Redo steps 2–5.

Merge rules that say the same thing.

## Removing emphasis

`python3 "$E" reset "$P" --out OUT` strips everything this skill added to an HTML page, including the CSS.
