# Taste rules

Personal KEEP/SKIP rules that override the defaults in SKILL.md. `emph.py taste` prints which file is active:
`$READING_EMPHASIS_TASTE`, then `~/.config/reading-emphasis/taste.md`, then this example.
Copy this file to `~/.config/reading-emphasis/taste.md` and edit it; the agent appends rules there when you correct its picks.

## Selection

- KEEP kp: the paragraph's conclusion or judgment — e.g. 「港口留住了贸易，留不住工厂」.
- KEEP kp: the causal turn that explains a mechanism — e.g. 「运费一降，工厂就不必再挨着矿山」.
- KEEP kp: an honest limit of the evidence when that is the paragraph's point — e.g. 「搬迁户数至今没有任何统计」.
- KEEP n: numbers that are compared or that carry the claim (ratios, gaps, before/after); one or two per paragraph is typical.
- SKIP: scene-setting, background, transitions, source attributions.
- SKIP: hero, lede, captions, image credits, route or walking directions, closing source notes.

## Visual

- Example: an editorial page with a sage accent and navy headings → `--accent '#6E8D7F' --ink '#001643'`.
- No italics for emphasis; no whole sentences in coloured text.
