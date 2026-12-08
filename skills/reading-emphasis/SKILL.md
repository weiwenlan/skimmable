---
name: reading-emphasis
description: Add semantic reading emphasis to long-form prose so a reader can skim it — one key sentence per paragraph with a marker-pen wash, key numbers in accent ink, first-mention terms in bold — written into the HTML page or Obsidian Markdown note itself, with verbatim-quote anchoring that never changes a word. Use whenever the user says a long page or note is a wall of text, hard to skim, needs 重点 / 划重点 / 加粗 / 高亮 / 上颜色 / 增强阅读体验 / 恰到好处的粗体, asks for "smart highlighting" or "semantic highlights", or when finishing a long-form HTML report or NatGeo-style feature (≥10 paragraphs of 180+ characters). Not for UI copy, slides, dashboards, or code.
---

# Reading emphasis

Long documentary prose reads well but skims badly: without anchors the eye has nowhere to land. This skill does what AI-highlighter browser extensions do at runtime (AI Highlighter, bcMarks, AI Reading Highlights — see `references/mechanisms.md`), but once, at authoring time, into the file itself. No API key at read time, same result in every browser and in Obsidian.

You are the model that chooses the spans. The script only anchors and renders them, and refuses anything it cannot find verbatim — so a misremembered quote can never alter the text.

## Roles

| role | what to pick | budget | renders as |
|---|---|---|---|
| `kp` | The sentence or clause that carries this paragraph's point — its conclusion, judgment, or turn. Skip the paragraph if it has no point (pure setup, a list of sources, transitions). | ≤1 per paragraph, ≤60% of its length; short clauses beat whole sentences | 600 weight + marker wash on the lower 42% of the line |
| `n` | Numbers that carry the argument: the ratio, the gap, the before/after, the record. Not every year or count. | ≤4 per paragraph; skip if already inside the `kp` | 600 weight, accent ink, tabular figures |
| `term` | First mention of a name or term the rest of the piece depends on — only if the page has not already bolded it. | sparing | 600 weight |

Whole-document target: 8–15% of prose characters emphasised. Above 18% emphasis stops working; below 3% there is no skim path.

Leave alone: hero, lede, verdict/summary boxes, captions, credits, tables, headings, source lists, map legends, route or day-by-day directions, block quotes that are already styled. The extractor skips common class names (`hero|credit|caption|source|lede|legend|route|verdict|…`) and blocks under 80 characters, which is why block numbers have gaps. It cannot know every page's class names, so treat `blocks.txt` as candidates: a block you should not mark is simply left out of `spans.json`.

## Workflow

```bash
E="<this skill's directory>/scripts/emph.py"          # Python 3.9+, standard library only
P="/path/to/page.html"                                # quote it: real paths have spaces, CJK, dashes
W="$(mktemp -d)"                                      # scratch dir; keep baselines out of the page's folder
cp "$P" "$W/before.html"
python3 $E extract "$P" > "$W/blocks.txt"       # [i] (chars) text, grouped by section
```

1. Run `python3 $E taste` and read the file it prints — the user's accumulated KEEP/SKIP rules (or the bundled example). They override the defaults above.
2. Read every block in `blocks.txt` (all of them; picking the right sentence needs the argument of the whole piece). For each block decide kp / n / term and copy the quote **verbatim** from the block text. Write `"$W/spans.json"`:
   ```json
   {"blocks": [{"i": 3, "spans": [{"quote": "…", "role": "kp"}, {"quote": "51,880", "role": "n"}]}]}
   ```
3. Apply and audit:
   ```bash
   python3 $E apply "$P" "$W/spans.json" --out "$W/after.html" --accent '#6E8D7F' --ink '#001643'
   python3 $E audit "$W/after.html" --baseline "$W/before.html"
   ```
   `--accent` is the marker colour, `--ink` the number colour, `--ink-dark` its dark-mode twin (default `#d6e4f5`). Take them from the page's own `:root` CSS variables (an accent such as `--sage`/`--accent`, and the heading ink such as `--ink-navy`), or from its style pack `DESIGN.md`. Defaults: amber marker, inherited number colour. Dark values apply under OS dark mode and under a page-level switch (`data-theme="dark"`, `.dark`); a page forced to light stays light. Key sentences keep the paragraph's text colour even if the page colours `strong`.
   Audit: `share` is emphasised characters / prose characters of the audited blocks (fails above 18% once the page has ≥1,500 prose characters); `bare long blocks` counts blocks of 180+ characters with no kp, number, or bold — a few is normal (source notes, route text).
   Every `UNMATCHED` line is a quote you did not copy exactly, or one that starts or ends halfway through a link; fix the quote and re-run. `apply` on an already-emphasised page first strips its own previous wrappers, so iterating is safe.
4. Look at it. Screenshot one dense section in light and dark; if the page has its own light/dark toggle, also screenshot OS-light + page-dark. If the project has its own HTML QA, run it as well. The marker wash sits on a gradient, so automatic contrast checks skip it: confirm by eye that it is visible in dark mode and does not swamp the text.
5. Write back: re-read the target, confirm it still equals `before.html` (another session may have edited it), then copy `after.html` over it.

**Markdown (Obsidian) mode** is the same commands on a `.md` file: `kp` becomes `==highlight==`, `n` and `term` become `**bold**`. Markdown has no reset, so only run it on a note without earlier `==` highlights from this skill, and keep `before.md` in the scratch dir until the user has looked.

## Learning the user's taste

When the user reacts ("this sentence shouldn't be marked", "too much", "numbers are too loud"), turn it into one concrete rule — `KEEP:` or `SKIP:` plus a short example — in `~/.config/reading-emphasis/taste.md` (create it from `references/taste.example.md` if missing; never edit the bundled example), then re-run steps 2–5. Rules about the visual treatment go under "Visual". Keep the file short: merge rules that say the same thing.

## Removing emphasis

`python3 $E reset "$P" --out OUT` strips everything this skill added to an HTML page.
