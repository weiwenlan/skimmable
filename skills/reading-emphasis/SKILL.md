---
name: reading-emphasis
description: Add semantic reading emphasis to long-form prose so a reader can skim it — one key sentence per paragraph with a marker-pen wash, key numbers in accent ink, first-mention terms in bold — written into the HTML page or Obsidian Markdown note itself, with verbatim-quote anchoring that never changes a word. Use whenever the user says a long page or note is a wall of text, hard to skim, needs 重点 / 划重点 / 加粗 / 高亮 / 上颜色 / 增强阅读体验 / 恰到好处的粗体, asks for "smart highlighting" or "semantic highlights", or when finishing a long-form HTML report or feature article (≥10 paragraphs of 180+ characters). Not for UI copy, slides, dashboards, or code.
---

# Reading emphasis

Long documentary prose reads well but skims badly: without anchors the eye has nowhere to land. This skill does what AI-highlighter browser extensions do at read time (see `references/mechanisms.md`), but once, at authoring time, into the file itself — no API key when reading, same result in every browser and in Obsidian.

You choose the spans; `scripts/emph.py` anchors and renders them. It refuses any quote it cannot find, so a misremembered quote can never alter the text.

## Roles and budgets

| role | pick | budget | renders as |
|---|---|---|---|
| `kp` | the clause that carries this paragraph's point — its conclusion, judgment, or turn. Skip paragraphs that have no point (setup, transitions, source lists). | ≤1 per paragraph, usually under 40% of it; a clause beats a whole sentence | bold + marker wash on the lower part of the line |
| `n` | figures that carry the claim: the ratio, the gap, the before/after. Spelled-out quantities count ("one in five", "三分之一", "more than twice"). | 1–2 per paragraph is typical, 3 at most; skip numbers already inside the `kp` | bold, accent ink, tabular figures |
| `term` | first mention of a name the piece depends on, only if the page has not already bolded it | sparing | bold |

Whole-document target: **8–15% of prose characters added**. The audit fails above 18% of added emphasis; the page's own bold is reported separately and does not count against you.

Leave alone: hero, lede, captions, credits, tables, headings, footnotes/endnotes, source lists, map legends, route directions, block quotes and callouts. `extract` already skips these structurally (by element, class, id and ARIA role) and hides footnote markers and link URLs. It cannot know every page's naming, so treat its output as candidates — a block you should not mark is simply left out of `spans.json`.

## Workflow

```bash
E="<this skill's directory>/scripts/emph.py"         # Python 3.10+, standard library only
P="/path/to/page.html"                              # quote paths: real ones have spaces, CJK, dashes
W="<any scratch dir>"                               # e.g. $(mktemp -d), or a folder next to your work
python3 "$E" taste                                  # 1. read the file it prints first
cp "$P" "$W/before.html"
python3 "$E" extract "$P" > "$W/blocks.txt"         # 2. numbered candidate blocks, grouped by section
```

1. **Taste.** Read the file `taste` prints — the user's KEEP/SKIP rules, or the bundled example. They override the defaults above.
2. **Choose.** Read every block in `blocks.txt` (the right sentence depends on the argument of the whole piece). The format is `[i] (chars) FLAGS text`:
   - `**…**` in the text is bold that already exists on the page. Quotes may include or omit the asterisks.
   - `ALREADY-BOLD` means half or more of the block is bold already: add no `kp` there, numbers at most.
   - Blocks under 60 characters are hidden. Chinese judgment lines can be shorter; run `extract --min-chars 30` once if the page has short thesis paragraphs (判断：…, 一句话：…).

   Write `"$W/spans.json"`, copying each quote from the block text:
   ```json
   {"blocks": [{"i": 3, "spans": [{"quote": "…", "role": "kp"}, {"quote": "51,880", "role": "n"}]}]}
   ```
3. **Apply and audit.**
   ```bash
   python3 "$E" apply "$P" "$W/spans.json" --out "$W/after.html" --accent '#6E8D7F' --ink '#001643'
   python3 "$E" audit "$W/after.html" --baseline "$W/before.html"
   ```
   Read the result lines:
   - `UNMATCHED` means a quote that is not in the block, or one that would cut a link, tag, wikilink, code or math span. Fix it and re-run.
   - `RELOCATED` means a quote you filed under the wrong block was found, uniquely, in another block. That is fine.
   - `SKIPPED` means the text was already emphasised.

   `apply` strips its own earlier wrappers first, so iterating is safe. When the audit fails, it lists the blocks contributing most; trim those.
4. **Look at it.** Screenshot one dense section in light and dark mode. If the page has its own theme toggle, also screenshot OS-light with page-dark. Run the project's own HTML QA if it has one. The marker wash is a gradient, so automatic contrast checkers skip it: confirm by eye that it is visible in dark mode and doesn't swamp the text.
5. **Deliver.** Ask whether the user wants the page edited in place or a separate copy. To edit in place, re-read the target first and confirm it still equals `before.html` (someone may have edited it since), then copy `after.html` over it.

### Colours

- `--accent`: the marker colour. Use the page's accent CSS variable (for example `--accent` or `--sage`).
- `--accent-dark`: the page's dark-mode accent, if it has one. Otherwise it is derived from `--accent`.
- `--ink`: the number colour. It must differ from the body text, the link colour and the colour of existing bold; a heading ink often works. If the page has no such colour, leave `--ink` out, and numbers are simply bold.
- `--ink-dark`: derived from `--ink` unless given.

Dark values apply both under OS dark mode and under a page-level switch (`data-theme="dark"`, `.dark`). A page forced to light stays light. Key sentences keep the paragraph's text colour even when the page colours `<strong>`. Colours in the taste file apply only when they name the page's style.

## Markdown (Obsidian) notes

The commands are the same, run on the `.md` file. `kp` becomes `==highlight==`, while `n` and `term` become `**bold**`.

What gets skipped and protected:
- Frontmatter, headings, tag lines, tables, code fences, `$$` blocks, `%%comments%%`, block quotes and callouts, footnote definitions, and blocks that are mostly links are skipped.
- `apply` never writes inside `[[wikilinks]]`, inline code, `$math$`, link URLs or footnote references.
- It never nests `**` inside existing bold; that case reports `SKIPPED … already emphasised`.
- It never lets a highlight cross a line break.

Checks after applying:
- `audit --baseline before.md` fails if anything other than `==` or `**` was inserted.
- Look at the note in Obsidian's reading view before telling the user it is done.
- There is no `reset` for Markdown, so keep `before.md` until the user has seen the result.

## Learning the user's taste

When the user reacts ("this sentence shouldn't be marked", "too much", "numbers are too loud"), turn it into one concrete rule — `KEEP:` or `SKIP:` plus a short example — in `~/.config/reading-emphasis/taste.md`. Create that file from `references/taste.example.md` if it is missing, and never edit the bundled example. Then redo steps 2–5. Merge rules that say the same thing.

## Removing emphasis

`python3 "$E" reset "$P" --out OUT` strips everything this skill added to an HTML page.
