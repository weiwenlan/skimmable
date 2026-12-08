#!/usr/bin/env python3
"""reading-emphasis: semantic emphasis for long-form HTML / Markdown.

  emph.py extract PAGE [--min-chars 80] [--skip-class REGEX] [--json]
  emph.py apply   PAGE SPANS.json --out OUT [--accent HEX] [--ink HEX] [--allow-unmatched]
  emph.py reset   PAGE --out OUT
  emph.py audit   PAGE [--baseline BEFORE]
  emph.py taste                       # print the taste-rules file to read first

SPANS.json: {"blocks": [{"i": 3, "spans": [{"quote": "...", "role": "kp|n|term"}]}]}
Quotes are copied verbatim from the block; matching ignores whitespace, case,
quote style and Markdown syntax, crosses inline tags, and never edits text.
"""
import argparse, html as H, json, os, re, sys, unicodedata
from html.parser import HTMLParser
from pathlib import Path

ROLES = ("kp", "n", "term")
PRIORITY = {"kp": 0, "n": 1, "term": 2}
DEFAULT_SKIP = r"hero|credit|caption|source|footnote|meta|kicker|lede|toc|nav|byline|breadcrumb|legend|route|itinerary|verdict|boundary|related|refs?\b|references"
SKIP_ANCESTORS = {"table", "figcaption", "nav", "footer", "script", "style", "template", "code", "pre", "svg"}
QUOTE_FOLD = str.maketrans({"“": '"', "”": '"', "„": '"', "‟": '"', "″": '"', "「": '"', "」": '"',
                            "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "『": '"', "』": '"'})
MD_NOISE = set("*_`~[]()#>|=")
CSS_START, CSS_END = "/* reading-emphasis:start */", "/* reading-emphasis:end */"
SKILL_DIR = Path(__file__).resolve().parent.parent


# ---------- shared ----------

def fold(ch):
    return unicodedata.normalize("NFKC", ch.translate(QUOTE_FOLD)).lower()


def sig(text, noise=frozenset()):
    """Significant-character stream of plain text: [(char, index_in_text)]."""
    out = []
    for i, ch in enumerate(text):
        if ch.isspace() or ch in noise:
            continue
        for f in fold(ch):
            out.append((f, i))
    return out


def is_md(path):
    return Path(path).suffix.lower() in {".md", ".markdown"}


# ---------- HTML blocks ----------

class Blocks(HTMLParser):
    def __init__(self, src, skip_re):
        super().__init__(convert_charrefs=False)
        self.src, self.skip = src, re.compile(skip_re, re.I) if skip_re else None
        self.lines = [0]
        for m in re.finditer("\n", src):
            self.lines.append(m.end())
        self.stack, self.blocks, self.heading, self.in_h = [], [], "", None

    def off(self):
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self.off()
        text = self.get_starttag_text() or ""
        cls = dict(attrs).get("class") or ""
        self.stack.append((tag, cls, start + len(text)))
        if tag in ("h2", "h3"):
            self.in_h, self.heading = tag, ""

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_data(self, data):
        if self.in_h:
            self.heading += data

    def handle_endtag(self, tag):
        end = self.off()
        if tag == self.in_h:
            self.in_h, self.heading = None, re.sub(r"\s+", " ", H.unescape(self.heading)).strip()
        idx = next((k for k in range(len(self.stack) - 1, -1, -1) if self.stack[k][0] == tag), None)
        if idx is None:
            return
        _, cls, inner_start = self.stack[idx]
        ancestors = self.stack[:idx]
        del self.stack[idx:]
        if tag not in ("p", "li", "blockquote"):
            return
        inner = self.src[inner_start:end]
        if tag != "p" and re.search(r"<p\b", inner):
            return
        if any(t in SKIP_ANCESTORS for t, _, _ in ancestors) or any(t in ("p", "li") for t, _, _ in ancestors):
            return
        skipped = bool(self.skip and any(self.skip.search(c) for c in [cls] + [c for _, c, _ in ancestors]))
        self.blocks.append({"start": inner_start, "end": end, "section": self.heading, "cls": cls, "skipped": skipped})


def html_body_range(src):
    m = re.search(r"<body\b[^>]*>", src, re.I)
    return m.end() if m else 0


def html_blocks(src, skip_re):
    p = Blocks(src, skip_re)
    p.feed(src)
    out = []
    for i, b in enumerate(sorted(p.blocks, key=lambda b: b["start"])):
        inner = src[b["start"]:b["end"]]
        text = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", inner))).strip()
        out.append({**b, "i": i, "text": text})
    return out


def html_textmap(raw):
    """Plain-text chars of an inner-HTML fragment with raw offsets."""
    chars, i = [], 0
    while i < len(raw):
        if raw[i] == "<":
            j = raw.find(">", i)
            i = len(raw) if j < 0 else j + 1
            continue
        if raw[i] == "&":
            j = raw.find(";", i)
            if 0 < j - i < 12:
                for ch in H.unescape(raw[i:j + 1]):
                    chars.append((ch, i, j + 1))
                i = j + 1
                continue
        chars.append((raw[i], i, i + 1))
        i += 1
    return chars


def balanced(seg):
    stack = []
    for m in re.finditer(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)\b[^>]*?(/?)>", seg):
        if m.group(3) or m.group(2).lower() in {"br", "img", "wbr", "hr"}:
            continue
        if m.group(1):
            if not stack or stack[-1] != m.group(2):
                return False
            stack.pop()
        else:
            stack.append(m.group(2))
    return not stack


def absorb_tags(raw, a, b):
    """Grow [a, b) over adjacent whole tags (no text) until the slice is balanced."""
    for _ in range(8):
        if balanced(raw[a:b]):
            return a, b
        close = re.match(r"</[a-zA-Z][a-zA-Z0-9]*\s*>", raw[b:])
        opener = re.search(r"<[a-zA-Z][^<>]*>$", raw[:a])
        if close and raw[a:b + close.end()].count("<") > raw[a:b].count("<") and balanced_gain(raw, a, b, a, b + close.end()):
            b += close.end()
        elif opener and balanced_gain(raw, a, b, opener.start(), b):
            a = opener.start()
        elif close:
            b += close.end()
        else:
            return a, b
    return a, b


def balanced_gain(raw, a, b, na, nb):
    def depth(seg):
        d = 0
        for m in re.finditer(r"<(/?)[a-zA-Z][a-zA-Z0-9]*\b[^>]*?(/?)>", seg):
            if not m.group(2):
                d += -1 if m.group(1) else 1
        return abs(d)
    return depth(raw[na:nb]) < depth(raw[a:b])


# ---------- Markdown blocks ----------

def md_blocks(src):
    out, lines, i, pos = [], src.split("\n"), 0, []
    offs, o = [], 0
    for ln in lines:
        offs.append(o)
        o += len(ln) + 1
    if lines and lines[0].strip() == "---":
        i = next((k for k in range(1, len(lines)) if lines[k].strip() == "---"), 0) + 1
    section, fence = "", False
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("```") or s.startswith("~~~"):
            fence = not fence
            i += 1
            continue
        if fence or not s:
            i += 1
            continue
        if s.startswith("#"):
            section = s.lstrip("#").strip()
            i += 1
            continue
        if s.startswith("|") or s.startswith("> [!") or s.startswith("![") or s.startswith("<") or re.match(r"^[-*_]{3,}$", s):
            i += 1
            continue
        j = i + 1
        is_item = bool(re.match(r"^\s*([-*+]|\d+[.)])\s", ln))
        while j < len(lines) and lines[j].strip() and not is_item and not re.match(r"^\s*([-*+]|\d+[.)])\s|#|\||```", lines[j]):
            j += 1
        start, end = offs[i], offs[j - 1] + len(lines[j - 1])
        raw = src[start:end]
        text = re.sub(r"\s+", " ", raw).strip()
        out.append({"start": start, "end": end, "section": section, "cls": "", "text": text, "skipped": False})
        i = j
    for k, b in enumerate(out):
        b["i"] = k
    return out


def md_textmap(raw):
    return [(ch, k, k + 1) for k, ch in enumerate(raw)]


def md_ok(raw, a, b):
    seg = raw[a:b]
    if seg.count("**") % 2 or seg.count("==") % 2 or seg.count("[") != seg.count("]") or seg.count("(") != seg.count(")"):
        return False
    before = raw[:a]
    if before.rfind("](") > before.rfind(")"):
        return False
    return True


# ---------- commands ----------

def load_blocks(path, skip_re):
    src = Path(path).read_text(encoding="utf-8")
    return src, (md_blocks(src) if is_md(path) else html_blocks(src, skip_re))


def cmd_extract(a):
    _, blocks = load_blocks(a.page, a.skip_class)
    blocks = [b for b in blocks if len(b["text"]) >= a.min_chars and not b["skipped"]]
    if a.json:
        print(json.dumps([{k: b[k] for k in ("i", "section", "text")} for b in blocks], ensure_ascii=False, indent=1))
    else:
        last = None
        for b in blocks:
            if b["section"] != last:
                print(f"\n## {b['section'] or '(no section)'}")
                last = b["section"]
            print(f"[{b['i']}] ({len(b['text'])}) {b['text']}")
    print(f"\n{len(blocks)} blocks >= {a.min_chars} chars", file=sys.stderr)
    return 0


def locate(raw, quote, md):
    cm = md_textmap(raw) if md else html_textmap(raw)
    noise = MD_NOISE if md else frozenset()
    plain = "".join(c for c, _, _ in cm)
    hay = sig(plain, noise)
    needle = "".join(c for c, _ in sig(quote, noise))
    if not needle:
        return None
    stream = "".join(c for c, _ in hay)
    k = stream.find(needle)
    if k < 0:
        return None
    first, last = hay[k][1], hay[k + len(needle) - 1][1]
    return cm[first][1], cm[last][2], first, last


def wrap_html(role):
    return {"kp": ('<strong class="re-kp" data-re="kp">', "</strong>"),
            "n": ('<span class="re-n" data-re="n">', "</span>"),
            "term": ('<strong class="re-term" data-re="term">', "</strong>")}[role]


def wrap_md(role):
    return ("==", "==") if role == "kp" else ("**", "**")


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[k:k + 2], 16) for k in (0, 2, 4))


DARK_SEL = ':root[data-theme="dark"], :root.dark, html.dark, body.dark, :root[data-color-scheme="dark"]'
LIGHT_SEL = ':root:not([data-theme="light"]):not(.light):not([data-color-scheme="light"])'


def css_block(accent, ink, ink_dark):
    r, g, b = hex_rgb(accent)
    lr, lg, lb = (round(c + (255 - c) * 0.3) for c in (r, g, b))
    light = f"--re-wash: rgba({r},{g},{b},.28); --re-num: {ink or 'inherit'};"
    dark = f"--re-wash: rgba({lr},{lg},{lb},.32); --re-num: {(ink_dark or '#d6e4f5') if ink else 'inherit'};"
    # Dark values follow the OS unless the page forces light, and follow a page-level dark switch.
    return f"""{CSS_START}
:root {{ {light} }}
@media (prefers-color-scheme: dark) {{ {LIGHT_SEL} {{ {dark} }} }}
{DARK_SEL} {{ {dark} }}
p strong.re-kp, li strong.re-kp, blockquote strong.re-kp {{ color: inherit; font-family: inherit; font-weight: 600; background: linear-gradient(transparent 58%, var(--re-wash) 58%); -webkit-box-decoration-break: clone; box-decoration-break: clone; }}
.re-n {{ font-weight: 600; color: var(--re-num); font-variant-numeric: lining-nums tabular-nums; }}
p strong.re-term, li strong.re-term {{ color: inherit; font-family: inherit; font-weight: 600; }}
{CSS_END}
"""


def strip_html_emphasis(src):
    """Remove the CSS block and every wrapper this skill added."""
    src = re.sub(re.escape(CSS_START) + r".*?" + re.escape(CSS_END) + r"\n?", "", src, flags=re.S)
    opener = re.compile(r'<(strong|span)\b[^>]*data-re="(?:kp|n|term)"[^>]*>')
    while True:
        m = opener.search(src)
        if not m:
            return src
        tag, depth, k = m.group(1), 1, m.end()
        tok = re.compile(rf"<(/?){tag}\b[^>]*>")
        while depth:
            t = tok.search(src, k)
            if not t:
                raise SystemExit(f"unclosed <{tag}> wrapper at {m.start()}")
            depth += -1 if t.group(1) else 1
            k = t.end()
        close_start = t.start()
        src = src[:m.start()] + src[m.end():close_start] + src[k:]


def cmd_apply(a):
    md = is_md(a.page)
    src = Path(a.page).read_text(encoding="utf-8")
    if not md:
        src = strip_html_emphasis(src)
    blocks = md_blocks(src) if md else html_blocks(src, a.skip_class)
    by_i = {b["i"]: b for b in blocks}
    spec = json.loads(Path(a.spans).read_text(encoding="utf-8"))
    unmatched, relocated, edits, counts, plan = [], [], [], {r: 0 for r in ROLES}, {}
    for item in spec.get("blocks", []):
        b = by_i.get(item.get("i"))
        if b is None:
            unmatched.append(f"[{item.get('i')}] no such block")
            continue
        spans = sorted((s for s in item.get("spans", []) if s.get("role") in ROLES), key=lambda s: PRIORITY[s["role"]])
        for s in spans:
            target = b
            if locate(src[b["start"]:b["end"]], s["quote"], md) is None:
                hits = [x for x in blocks if x is not b and locate(src[x["start"]:x["end"]], s["quote"], md)]
                if len(hits) != 1:
                    unmatched.append(f"[{b['i']}] {s['role']} not found: {s['quote'][:40]}")
                    continue
                target = hits[0]
                relocated.append(f"[{b['i']}→{target['i']}] {s['quote'][:30]}")
            plan.setdefault(target["i"], []).append(s)
    for i, spans in plan.items():
        b = by_i[i]
        raw = src[b["start"]:b["end"]]
        spans = sorted(spans, key=lambda s: PRIORITY[s["role"]])
        taken, wraps = [], []
        for s in spans:
            loc = locate(raw, s["quote"], md)
            ra, rb, ta, tb = loc
            if not md:
                ra, rb = absorb_tags(raw, ra, rb)
            if any(ta <= y and x <= tb for x, y in taken):
                continue  # overlaps a higher-priority span
            if (md and not md_ok(raw, ra, rb)) or (not md and not balanced(raw[ra:rb])):
                unmatched.append(f"[{b['i']}] {s['role']} crosses markup: {s['quote'][:40]}")
                continue
            taken.append((ta, tb))
            wraps.append((ra, rb, s["role"]))
            counts[s["role"]] += 1
        for ra, rb, role in sorted(wraps, reverse=True):
            o, c = (wrap_md if md else wrap_html)(role)
            raw = raw[:ra] + o + raw[ra:rb] + c + raw[rb:]
        edits.append((b["start"], b["end"], raw))
    for start, end, raw in sorted(edits, reverse=True):
        src = src[:start] + raw + src[end:]
    if not md:
        css = css_block(a.accent, a.ink, a.ink_dark)
        if "</style>" in src:
            src = src.replace("</style>", css + "</style>", 1)
        else:
            src = re.sub(r"</head>", f"<style>\n{css}</style>\n</head>", src, count=1, flags=re.I)
    Path(a.out).write_text(src, encoding="utf-8")
    for u in relocated:
        print("RELOCATED", u)
    for u in unmatched:
        print("UNMATCHED", u)
    print(f"applied kp={counts['kp']} n={counts['n']} term={counts['term']} → {a.out}; unmatched {len(unmatched)}")
    return 1 if unmatched and not a.allow_unmatched else 0


def cmd_reset(a):
    if is_md(a.page):
        print("reset only supports HTML; Markdown emphasis is ordinary ==/** syntax", file=sys.stderr)
        return 2
    src = strip_html_emphasis(Path(a.page).read_text(encoding="utf-8"))
    Path(a.out).write_text(src, encoding="utf-8")
    print(f"reset → {a.out}")
    return 0


# ---------- audit ----------

def md_as_html(src):
    blocks = md_blocks(src)
    parts = []
    for b in blocks:
        t = H.escape(src[b["start"]:b["end"]], quote=False)
        t = re.sub(r"==(.+?)==", r'<strong class="re-kp">\1</strong>', t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        parts.append(f"<p>{t}</p>")
    return "<body>" + "\n".join(parts) + "</body>"


def plain(doc, md):
    if md:
        return re.sub(r"\s+", "", doc.replace("==", "").replace("**", ""))
    doc = re.sub(r"<(script|style|template)\b[^>]*>.*?</\1>", "", doc, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", doc))).strip()


def cmd_audit(a):
    md = is_md(a.page)
    doc = Path(a.page).read_text(encoding="utf-8")
    errors, warns = [], []
    if a.baseline:
        x, y = plain(Path(a.baseline).read_text(encoding="utf-8"), md), plain(doc, md)
        if x != y:
            k = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
            errors.append(f"text changed vs baseline at char {k}: …{x[max(0, k - 20):k + 20]}… → …{y[max(0, k - 20):k + 20]}…")
    view = md_as_html(doc) if md else doc
    blocks = [b for b in html_blocks(view, a.skip_class) if not b["skipped"]]
    prose = emph = 0
    long_n = bare = 0
    kp_total = n_total = 0
    for b in blocks:
        inner = view[b["start"]:b["end"]]
        t = b["text"]
        if not t:
            continue
        kps = re.findall(r'<strong\b[^>]*class="re-kp"[^>]*>(.*?)</strong>|<mark\b[^>]*>(.*?)</mark>', inner, re.S)
        kps = [H.unescape(re.sub(r"<[^>]+>", "", x or y)) for x, y in kps]
        nums = re.findall(r'<span\b[^>]*class="re-n"[^>]*>(.*?)</span>', inner, re.S)
        strongs = [H.unescape(re.sub(r"<[^>]+>", "", s)) for s in re.findall(r"<(?:strong|b)\b[^>]*>(.*?)</(?:strong|b)>", inner, re.S)]
        e = sum(len(s) for s in strongs) + sum(len(H.unescape(re.sub(r"<[^>]+>", "", n))) for n in nums)
        prose += len(t)
        emph += min(e, len(t))
        kp_total += len(kps)
        n_total += len(nums)
        if len(kps) > 1:
            errors.append(f"{len(kps)} key sentences in one block: {t[:24]}…")
        for k in kps:
            if len(k) > 0.6 * len(t):
                errors.append(f"key sentence is {len(k)}/{len(t)} chars of its block: {k[:24]}…")
        if len(nums) > 4:
            warns.append(f"{len(nums)} numbers highlighted in one block: {t[:24]}…")
        if len(t) >= 180:
            long_n += 1
            bare += not (kps or nums or strongs)
    share = emph / (prose or 1)
    if prose >= 1500 and share > 0.18:
        errors.append(f"emphasis share {share:.1%} > 18% (everything loud = nothing loud)")
    if prose >= 1500 and share < 0.03 and long_n >= 10:
        warns.append(f"emphasis share {share:.1%} < 3% across {long_n} long blocks (no skim path)")
    if long_n and bare / long_n > 0.5:
        warns.append(f"{bare}/{long_n} long blocks have no anchor")
    for w in warns:
        print("WARN", w)
    for e in errors:
        print("FAIL", e)
    print(f"emphasis: {kp_total} kp, {n_total} numbers, share {share:.1%}, bare long blocks {bare}/{long_n} → {'PASS' if not errors else 'FAIL'}")
    return 0 if not errors else 1


def taste_path():
    for c in (os.environ.get("READING_EMPHASIS_TASTE"), Path.home() / ".config" / "reading-emphasis" / "taste.md"):
        if c and Path(c).expanduser().is_file():
            return Path(c).expanduser()
    return SKILL_DIR / "references" / "taste.example.md"


def cmd_taste(a):
    print(taste_path())
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract"); e.add_argument("page"); e.add_argument("--min-chars", type=int, default=80); e.add_argument("--json", action="store_true")
    ap = sub.add_parser("apply"); ap.add_argument("page"); ap.add_argument("spans"); ap.add_argument("--out", required=True)
    ap.add_argument("--accent", default="#E8B23D", help="marker colour (use the style pack's accent)")
    ap.add_argument("--ink", default="", help="number colour (style pack's heading/navy ink); empty = inherit")
    ap.add_argument("--ink-dark", default="", help="number colour in dark mode (default #d6e4f5 when --ink is set)")
    ap.add_argument("--allow-unmatched", action="store_true")
    r = sub.add_parser("reset"); r.add_argument("page"); r.add_argument("--out", required=True)
    au = sub.add_parser("audit"); au.add_argument("page"); au.add_argument("--baseline")
    sub.add_parser("taste")
    for sp in (e, ap, au):
        sp.add_argument("--skip-class", default=DEFAULT_SKIP, help="regex on block/ancestor class to skip")
    a = p.parse_args()
    return {"extract": cmd_extract, "apply": cmd_apply, "reset": cmd_reset, "audit": cmd_audit, "taste": cmd_taste}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
