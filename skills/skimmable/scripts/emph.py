#!/usr/bin/env python3
"""skimmable: semantic reading emphasis for long-form HTML / Markdown.

  emph.py extract PAGE [--min-chars 40] [--show-skipped] [--json]
  emph.py apply   PAGE SPANS.json --out OUT [--accent HEX] [--accent-dark HEX] [--ink HEX] [--ink-dark HEX]
  emph.py audit   PAGE [--baseline BEFORE] [--top 5]
  emph.py reset   PAGE --out OUT
  emph.py skim    PAGE [--baseline BEFORE] [--added-only]   # only the marks, in order
  emph.py taste                       # print the taste-rules file to read first

SPANS.json: {"blocks": [{"i": 3, "spans": [{"quote": "...", "role": "kp|n|term"}]}]}
Quotes are copied from the block text that `extract` prints. Matching ignores
whitespace, case, quote style, Markdown syntax, footnote markers and link URLs;
it may cross inline tags but never cuts one in half, and it never edits text.
"""
import argparse, difflib, html as H, json, os, re, sys, unicodedata
from html.parser import HTMLParser
from pathlib import Path

VERSION = "0.5.0"
ROLES = ("kp", "n", "term")
PRIORITY = {"kp": 0, "n": 1, "term": 2}
# Matched against class/id names on word-part boundaries (so `nav` hits `site-nav`, not `canvas`).
DEFAULT_SKIP = (r"hero|credits?|captions?|sources?|foot-?notes?|end-?notes?|bibliography|colophon|meta(data)?|kicker|lede|"
                r"toc|toccolours|nav|navbox|navbar|byline|breadcrumbs?|legend|route|itinerary|verdict|boundary|related|"
                r"refs?|references|reflist|infobox|sidebar|hatnote|ambox|catlinks|printfooter|noprint|gallery|"
                r"thumbcaption|shortdescription|mw-editsection|share|social|newsletter|cookie|banner|promo|advert|comments?|"
                r"dek|standfirst|subhead|deck")
SKIP_ROLES = {"doc-endnotes", "doc-footnote", "doc-bibliography", "doc-pullquote", "navigation", "contentinfo", "note"}
SKIP_ANCESTORS = {"table", "figure", "figcaption", "nav", "footer", "aside", "blockquote", "script", "style",
                  "template", "code", "pre", "svg", "header"}
VOID = {"br", "img", "wbr", "hr", "input", "meta", "link", "source", "col", "area", "embed"}
QUOTE_FOLD = str.maketrans({"“": '"', "”": '"', "„": '"', "‟": '"', "″": '"', "「": '"', "」": '"',
                            "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "『": '"', "』": '"'})
MD_NOISE = set("*_`~[]()#>|=")
CSS_START, CSS_END = "/* skimmable:start */", "/* skimmable:end */"
LEGACY_CSS = ("/* reading-emphasis:start */", "/* reading-emphasis:end */")  # ≤0.4 output
SKILL_DIR = Path(__file__).resolve().parent.parent
TAG_RE = re.compile(r"<(/?)([a-zA-Z][a-zA-Z0-9-]*)\b([^>]*)>")


def fold(ch):
    return unicodedata.normalize("NFKC", ch.translate(QUOTE_FOLD)).lower()


def is_md(path):
    return Path(path).suffix.lower() in {".md", ".markdown"}


class C:
    """One visible-or-hidden character of a block with its raw offsets and context."""
    __slots__ = ("ch", "a", "b", "hidden", "bold", "role", "syntax", "link")

    def __init__(self, ch, a, b, hidden=False, bold=False, role=None, syntax=False, link=False):
        self.ch, self.a, self.b, self.hidden, self.bold, self.role, self.syntax = ch, a, b, hidden, bold, role, syntax
        self.link = link


# ---------- HTML ----------

def attr(attrs, name):
    m = re.search(rf'\b{name}\s*=\s*"([^"]*)"', attrs) or re.search(rf"\b{name}\s*=\s*'([^']*)'", attrs)
    return m.group(1) if m else ""


def html_chars(raw):
    out, stack, i = [], [], 0
    while i < len(raw):
        if raw.startswith("<!--", i):
            j = raw.find("-->", i)
            i = len(raw) if j < 0 else j + 3
            continue
        if raw[i] == "<":
            m = TAG_RE.match(raw, i)
            if not m:
                out.append(C("<", i, i + 1, hidden=any(t == "sup" for t, _ in stack)))
                i += 1
                continue
            closing, tag, attrs = m.group(1), m.group(2).lower(), m.group(3)
            if closing:
                for k in range(len(stack) - 1, -1, -1):
                    if stack[k][0] == tag:
                        del stack[k:]
                        break
            elif tag not in VOID and not attrs.rstrip().endswith("/"):
                stack.append((tag, attr(attrs, "data-re") or None))
            i = m.end()
            continue
        if raw[i] == "&":
            j = raw.find(";", i)
            if 0 < j - i < 12:
                text, a, b = H.unescape(raw[i:j + 1]), i, j + 1
                i = j + 1
            else:
                text, a, b = "&", i, i + 1
                i += 1
        else:
            text, a, b = raw[i], i, i + 1
            i += 1
        hidden = any(t in ("sup", "script", "style") for t, _ in stack)
        bold = any(t in ("strong", "b", "mark") and r is None for t, r in stack)
        role = next((r for _, r in reversed(stack) if r), None)
        link = any(t == "a" for t, _ in stack)
        for ch in text:
            out.append(C(ch, a, b, hidden=hidden, bold=bold, role=role, link=link))
    return out


BLOCK_LEVEL = {"address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figcaption", "figure",
               "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main", "nav", "ol", "p", "pre",
               "section", "table", "ul"}


class _Scan(HTMLParser):
    """Find <p>/<li> blocks with HTML's implicit-close rules and their ancestor context."""

    def __init__(self, src, skip):
        super().__init__(convert_charrefs=False)
        self.src, self.skip = src, skip
        self.lines = [0] + [m.end() for m in re.finditer("\n", src)]
        self.stack, self.out, self.heading, self.h = [], [], "", None

    def off(self):
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def close_to(self, idx, end):
        while len(self.stack) > idx:
            node = self.stack.pop()
            if node["tag"] in ("p", "li"):
                self.emit(node, end)

    def emit(self, node, end):
        inner = self.src[node["inner"]:end]
        if node["tag"] == "li" and re.search(r"<p\b", inner):
            return
        ancestors = self.stack
        if any(x["tag"] in ("p", "li") for x in ancestors):
            return
        reason = ""
        bad = next((x["tag"] for x in ancestors if x["tag"] in SKIP_ANCESTORS), None)
        if bad:
            reason = f"inside {bad}"
        elif self.skip:
            for x in [node] + [y for y in ancestors[::-1] if y["tag"] not in ("html", "body")]:  # page-wide flags
                hit = self.skip.search(x["cls"]) or self.skip.search(x["id"])
                if hit:
                    reason = f"class/id ~ {hit.group(0).strip('-_ ')}"
                    break
        if not reason:
            r = next((x["role"] for x in [node] + ancestors[::-1] if x["role"] in SKIP_ROLES), "")
            reason = f"role={r}" if r else ""
        self.out.append({"start": node["inner"], "end": end, "section": self.heading, "skip": reason})

    def handle_starttag(self, tag, attrs):
        start = self.off()
        d = dict(attrs)
        if tag in BLOCK_LEVEL or tag == "li":
            for k in range(len(self.stack) - 1, -1, -1):  # implicit </p>, and </li> before a sibling <li>
                t = self.stack[k]["tag"]
                if t == "p" or (tag == "li" and t == "li"):
                    self.close_to(k, start)
                    break
                if t in ("ul", "ol", "table", "div", "section", "article", "blockquote", "td", "th", "body", "main"):
                    break
        if tag in VOID:
            return
        self.stack.append({"tag": tag, "cls": d.get("class") or "", "id": d.get("id") or "",
                           "role": d.get("role") or "", "inner": start + len(self.get_starttag_text() or "")})
        if tag in ("h2", "h3") and not any(
                x["tag"] in SKIP_ANCESTORS - {"header"} or (self.skip and x["tag"] not in ("html", "body") and
                                                        (self.skip.search(x["cls"]) or self.skip.search(x["id"])))
                for x in self.stack[:-1]):
            self.h, self.h_start = tag, self.stack[-1]["inner"]

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        end = self.off()
        if tag == self.h:
            self.heading = re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", self.src[self.h_start:end]))).strip()
            self.h = None
        idx = next((k for k in range(len(self.stack) - 1, -1, -1) if self.stack[k]["tag"] == tag), None)
        if idx is not None:
            self.close_to(idx, end)

    def close(self):
        super().close()
        self.close_to(0, len(self.src))


BR2 = re.compile(r"(?:<br\s*/?>\s*){2,}", re.I)
OPEN_CONTAINER = re.compile(r"<(?:td|th|div|font|body|article|section|main|blockquote|center)\b[^>]*>", re.I)
CLOSE_CONTAINER = re.compile(r"</(?:td|th|div|font|body|article|section|main|blockquote|center)\s*>", re.I)


def br_pieces(src):
    """Paragraphs written as text separated by <br><br> (old-school pages with no <p>)."""
    scan = re.sub(r"(<(script|style|template|textarea)\b[^>]*>)(.*?)(</\2\s*>)",
                  lambda m: m.group(1) + " " * len(m.group(3)) + m.group(4), src, flags=re.S | re.I)
    scan = re.sub(r"<!--.*?-->", lambda m: " " * len(m.group(0)), scan, flags=re.S)
    seps = list(BR2.finditer(scan))
    if len(seps) < 3:
        return []
    out = []
    for k, m in enumerate(seps):
        if k == 0:
            opener = None
            for o in OPEN_CONTAINER.finditer(scan, 0, m.start()):
                opener = o
            start = opener.end() if opener else m.start()
            out.append((start, m.start()))
        end_next = seps[k + 1].start() if k + 1 < len(seps) else None
        if end_next is None:
            close = CLOSE_CONTAINER.search(scan, m.end())
            end_next = close.start() if close else len(scan)
        out.append((m.end(), end_next))
    return [(a, b) for a, b in out if b > a and not re.search(r"<(?:p|ul|ol|table|h[1-6]|div)\b", scan[a:b], re.I)]


def html_blocks(src, skip_re):
    """All <p>/<li> blocks (stable numbering), each flagged skipped or not."""
    alts = skip_re or ""
    skip = re.compile(rf"(?<![a-z0-9])(?:{alts})(?![a-z0-9])", re.I) if alts else None
    sc = _Scan(src, skip)
    sc.feed(src)
    sc.close()
    for a, b in br_pieces(src):
        if not any(x["start"] < b and a < x["end"] for x in sc.out):
            sc.out.append({"start": a, "end": b, "section": "", "skip": "", "origin": "br"})
    out = sorted(sc.out, key=lambda b: b["start"])
    for i, b in enumerate(out):
        b["i"] = i
    return out


def balanced(seg):
    stack = []
    for m in TAG_RE.finditer(seg):
        tag = m.group(2).lower()
        if tag in VOID or m.group(3).rstrip().endswith("/"):
            continue
        if m.group(1):
            if not stack or stack[-1] != tag:
                return False
            stack.pop()
        else:
            stack.append(tag)
    return not stack


def absorb_tags(raw, a, b):
    """Grow [a, b) over adjacent whole tags (no text) until the slice is balanced."""
    for _ in range(8):
        if balanced(raw[a:b]):
            return a, b
        close = re.match(r"</[a-zA-Z][a-zA-Z0-9-]*\s*>", raw[b:])
        opener = re.search(r"<[a-zA-Z][^<>]*>$", raw[:a])
        if close and balanced(raw[a:b + close.end()]):
            b += close.end()
        elif opener and balanced(raw[opener.start():b]):
            a = opener.start()
        elif close:
            b += close.end()
        elif opener:
            a = opener.start()
        else:
            break
    return a, b


# ---------- Markdown ----------

MD_ATOMIC = [  # (kind, regex) regions a span may contain whole but never cut, and never sit inside
    ("code", re.compile(r"(`+)(?:(?!\1).)+?\1")),
    ("math", re.compile(r"(?<![\\$\w])\$(?=[^\s$\d])[^$\n]*?[^\s\\]\$(?![\d$])")),
    ("comment", re.compile(r"%%.*?%%", re.S)),
    ("wikilink", re.compile(r"!?\[\[[^\]\n]+\]\]")),
    ("fnref", re.compile(r"\[\^[^\]\n]+\]")),
    ("url", re.compile(r"(?<=\])(?:\([^)\s]+(?:\s+\"[^\"]*\")?\)|\[[^\]\n]*\])")),  # (url) or [ref] label
    ("autolink", re.compile(r"<https?://[^>\s]+>|(?<![(\[<])https?://[^\s)\]>]+")),
]
MD_NEST = [  # regions a span may contain whole, may sit inside (kp only), never cut
    ("bold", re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")),
    ("highlight", re.compile(r"==(?=\S)(.+?)(?<=\S)==")),
    ("link", re.compile(r"(?<![!\[])\[(?![\^\[])([^\]\n]+)\](?=[(\[])")),
    ("markhtml", re.compile(r"<mark>(.+?)</mark>")),
]


def md_regions(raw):
    regs = []
    for kind, rx in MD_ATOMIC + MD_NEST:
        for m in rx.finditer(raw):
            if kind in ("bold", "code"):
                w = len(m.group(1))
                inner = (m.start() + w, m.end() - w)
            elif kind == "highlight":
                inner = (m.start() + 2, m.end() - 2)
            elif kind == "markhtml":
                inner = (m.start() + 6, m.end() - 7)
            elif kind in ("link", "math"):
                inner = (m.start() + 1, m.end() - 1)
            elif kind == "wikilink":
                body = m.group(0)
                bar = body.find("|")
                inner = (m.start() + (bar + 1 if bar >= 0 else body.index("[[") + 2), m.end() - 2)
            else:
                inner = (m.start(), m.end())
            regs.append({"kind": kind, "a": m.start(), "b": m.end(), "ia": inner[0], "ib": inner[1]})
    return regs


def md_chars(raw):
    regs = md_regions(raw)
    hidden = [False] * len(raw)
    for m in re.finditer(r"(?m)^[ \t]*(?:>[ \t]?)+(?:\[![\w-]+\][+-]?[ \t]*)?", raw):
        for k in range(m.start(), m.end()):
            hidden[k] = True
    bold = [False] * len(raw)
    mark = [False] * len(raw)
    syntax = [False] * len(raw)
    for r in regs:
        if r["kind"] in ("comment", "fnref", "url"):
            for k in range(r["a"], r["b"]):
                hidden[k] = True
        if r["kind"] == "wikilink":  # [[target|alias]]: only the alias is visible
            for k in range(r["a"], r["ia"]):
                hidden[k] = True
            for k in range(r["ib"], r["b"]):
                syntax[k] = True
        if r["kind"] in ("code", "math", "link"):
            for k in list(range(r["a"], r["ia"])) + list(range(r["ib"], r["b"])):
                syntax[k] = True
        if r["kind"] in ("bold", "highlight", "markhtml"):
            arr = bold if r["kind"] == "bold" else mark
            for k in range(r["ia"], r["ib"]):
                arr[k] = True
            for k in list(range(r["a"], r["ia"])) + list(range(r["ib"], r["b"])):
                syntax[k] = True
    return [C(ch, k, k + 1, hidden=hidden[k], bold=bold[k], role="kp" if mark[k] else None, syntax=syntax[k])
            for k, ch in enumerate(raw)], regs


LIST_RE = re.compile(r"^\s*([-*+]|\d+[.)])\s")


def md_blocks(src):
    lines = src.split("\n")
    offs, o = [], 0
    for ln in lines:
        offs.append(o)
        o += len(ln) + 1
    out, i, section = [], 0, ""
    if lines and lines[0].strip() == "---":
        i = next((k for k in range(1, len(lines)) if lines[k].strip() == "---"), 0) + 1
    fence = None

    def add(a, b, reason=""):
        start, end = offs[a], offs[b - 1] + len(lines[b - 1])
        out.append({"start": start, "end": end, "section": section, "skip": reason})

    while i < len(lines):
        ln, s = lines[i], lines[i].strip()
        if fence:
            if s.startswith(fence):
                fence = None
            i += 1
            continue
        if s.startswith("```") or s.startswith("~~~"):
            fence = s[:3]
            i += 1
            continue
        for mark in ("$$", "%%"):
            if s.startswith(mark):
                j = i if s.count(mark) >= 2 else i + 1
                while j > i and j < len(lines) and mark not in lines[j]:
                    j += 1
                i = j + 1
                break
        else:
            mark = None
        if mark:
            continue
        if not s:
            i += 1
            continue
        if re.match(r"^#{1,6}\s", s):
            section = s.lstrip("#").strip()
            i += 1
            continue
        if re.match(r"^#\S", s) or s.startswith("|") or s.startswith("![") or s.startswith("<") or re.match(r"^[-*_]{3,}$", s):
            i += 1
            continue
        if s.startswith(">"):
            j = i
            while j < len(lines) and lines[j].strip().startswith(">"):
                j += 1
            callout = re.match(r">\s*\[!([\w-]+)\]", s)
            kind = callout.group(1).lower() if callout else ""
            add(i, j, "quotation" if kind in ("quote", "cite") else "")
            out[-1]["quote"] = True
            i = j
            continue
        if re.match(r"^\[[^\]^][^\]]*\]:\s*\S", s):  # reference-link definition
            i += 1
            continue
        if re.match(r"^\[\^[^\]]+\]:", s):
            j = i + 1
            while j < len(lines) and lines[j].startswith(("    ", "\t")):
                j += 1
            add(i, j, "footnote definition")
            i = j
            continue
        j = i + 1
        if LIST_RE.match(ln):
            while j < len(lines) and lines[j].strip() and lines[j].startswith((" ", "\t")) and not LIST_RE.match(lines[j]):
                j += 1
        else:
            while j < len(lines) and lines[j].strip() and not LIST_RE.match(lines[j]) and \
                    not re.match(r"^(#{1,6}\s|\||```|~~~|>|\$\$|%%|\[\^[^\]]+\]:)", lines[j].strip()):
                j += 1
        add(i, j)
        i = j
    for k, b in enumerate(out):
        b["i"] = k
        if not b["skip"]:
            chars, regs = md_chars(src[b["start"]:b["end"]])
            vis = [c for c in chars if not c.hidden and not c.syntax and not c.ch.isspace()]
            linked = sum(1 for c in vis if any(r["kind"] in ("link", "wikilink", "autolink") and r["a"] <= c.a < r["b"] for r in regs))
            if vis and linked / len(vis) > 0.6:
                b["skip"] = "mostly links"
    return out


SNAP = ("bold", "highlight", "markhtml", "link", "code", "math", "wikilink", "autolink")


def md_check(raw, regs, a, b, role):
    """Return adjusted (a, b) or a reason string."""
    if "\n" in raw[a:b]:
        return "crosses a line break"
    for r in regs:  # a span covering a region's whole text takes the region's markers with it
        if r["kind"] not in SNAP:
            continue
        if a == r["ia"] and b >= r["ib"]:
            a = r["a"]
        if b == r["ib"] and a <= r["a"]:
            url = next((u for u in regs if u["kind"] == "url" and u["a"] == r["b"]), None) if r["kind"] == "link" else None
            b = url["b"] if url else r["b"]
    for r in regs:
        inside = r["a"] <= a and b <= r["b"]
        exact = a == r["a"] and b == r["b"]
        a_in, b_in = r["a"] < a < r["b"], r["a"] < b < r["b"]
        if inside and r["kind"] in ("comment", "fnref", "url"):
            return f"inside {r['kind']}"
        if inside and not exact and r["kind"] in ("code", "math", "wikilink", "autolink"):
            return f"inside {r['kind']}"
        if inside and r["kind"] in ("bold", "highlight", "markhtml") and (role != "kp" or r["kind"] != "bold"):
            return "already emphasised"
        if inside and r["kind"] == "link" and not (r["ia"] <= a and b <= r["ib"]) and a != r["a"]:
            return "cuts link"
        if a_in != b_in:
            return f"cuts {r['kind']}"
    if role in ("n", "term"):  # plain bold next to existing bold reads as one run
        for r in regs:
            if r["kind"] != "bold":
                continue
            gap = raw[r["b"]:a] if r["b"] <= a else raw[b:r["a"]] if b <= r["a"] else None
            if gap is not None and len(gap) <= 3 and not re.search(r"\w", gap):
                return "touches existing bold"
    return a, b


# ---------- shared ----------

def chars_of(raw, md):
    return md_chars(raw) if md else (html_chars(raw), None)


def visible_text(chars, show_bold=True):
    out, prev = [], None
    for c in chars:
        if c.hidden or c.syntax:
            continue
        cur = None
        if show_bold:
            cur = "==" if c.role == "kp" else "**" if c.bold and c.role is None else None
        if cur != prev:
            if prev:
                out.append(prev)
            if cur:
                out.append(cur)
            prev = cur
        out.append(c.ch)
    if prev:
        out.append(prev)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def load(path, skip_re):
    src = Path(path).read_text(encoding="utf-8")
    md = is_md(path)
    blocks = md_blocks(src) if md else html_blocks(src, skip_re)
    for b in blocks:
        chars, _ = chars_of(src[b["start"]:b["end"]], md)
        b["chars"] = chars
        b["text"] = visible_text(chars, show_bold=False)
        b["display"] = visible_text(chars, show_bold=True)
        vis = [c for c in chars if not c.hidden and not c.syntax and not c.ch.isspace()]
        b["len"] = len(vis)
        emph = [c.bold or c.role == "kp" for c in vis]
        b["bold_share"] = (sum(emph) / len(vis)) if vis else 0
        run = best = 0
        for e in emph:
            run = run + 1 if e else 0
            best = max(best, run)
        b["bold_claim"] = best >= 15
        if not md and not b["skip"] and vis and sum(1 for c in vis if c.link) / len(vis) > 0.6:
            b["skip"] = "mostly links"
        if not b["skip"] and re.match(r"^\[\d{1,3}\]\s", b["text"]):
            b["skip"] = "numbered note"
        if not b["skip"] and re.match(r"^(thanks to|thank you to|acknowledg|致谢|鸣谢|感谢)", b["text"], re.I):
            b["skip"] = "acknowledgements"
    seen_note = False  # on <br><br> pages, everything after the first numbered note is notes/credits
    for b in blocks:
        if b["skip"] == "numbered note":
            seen_note = True
        elif seen_note and b.get("origin") == "br" and not b["skip"]:
            b["skip"] = "after notes"
    return src, md, blocks


def cmd_extract(a):
    _, _, blocks = load(a.page, a.skip_class)
    shown = [b for b in blocks if b["len"] >= a.min_chars and (a.show_skipped or not b["skip"])]
    if a.json:
        print(json.dumps([{"i": b["i"], "section": b["section"], "text": b["display"], "chars": b["len"],
                           "bold_share": round(b["bold_share"], 2), "bold_claim": b["bold_claim"], "quote": bool(b.get("quote")),
                           **({"skipped": b["skip"]} if b["skip"] else {})} for b in shown], ensure_ascii=False, indent=1))
    else:
        last = None
        for b in shown:
            if b["section"] != last:
                print(f"\n## {b['section'] or '(no section)'}")
                last = b["section"]
            flags = (" QUOTE" if b.get("quote") else "") + \
                (" ALREADY-BOLD" if b["bold_share"] >= 0.5 else " HAS-BOLD-CLAIM" if b["bold_claim"] else "") + \
                (f" SKIPPED({b['skip']})" if b["skip"] else "")
            print(f"[{b['i']}] ({b['len']}){flags} {b['display']}")
    hidden = sum(1 for b in blocks if b["skip"])
    print(f"\n{len(shown)} blocks shown (>= {a.min_chars} visible chars); {hidden} skipped by structure "
          f"(--show-skipped lists them); gaps in [i] are hidden short or skipped blocks; "
          f"existing bold shown as **…**, existing highlights as ==…==", file=sys.stderr)
    return 0


def find(chars, quote, role):
    """Locate quote in a block's chars; returns (first_char_idx, last_char_idx) or None."""
    sig = [(fold(c.ch), k) for k, c in enumerate(chars) if not c.hidden and not c.syntax and not c.ch.isspace()]
    hay = "".join(f for f, _ in sig)
    flat = [k for f, k in sig for _ in f]
    quote = quote.replace("**", "").replace("==", "")  # extract shows existing bold/highlights as **…** / ==…==
    needle = "".join(fold(ch) for ch in quote if not ch.isspace())
    if not needle:
        return None
    start = 0
    while True:
        p = hay.find(needle, start)
        if p < 0:
            return None
        first, last = flat[p], flat[p + len(needle) - 1]
        if role == "n":
            vis = [k for k, c in enumerate(chars) if not c.hidden and not c.syntax]
            pos = {k: n for n, k in enumerate(vis)}
            before = chars[vis[pos[first] - 1]].ch if pos[first] > 0 else ""
            after = chars[vis[pos[last] + 1]].ch if pos[last] + 1 < len(vis) else ""
            edge = lambda x: x.isascii() and x.isalnum()
            if (edge(chars[first].ch) and edge(before)) or (edge(chars[last].ch) and edge(after)):
                start = p + 1
                continue
        return first, last


def touches_bold(chars, first, last):
    """True when only spaces/punctuation separate the span from existing bold (they would read as one run)."""
    for step, k in ((-1, first - 1), (1, last + 1)):
        gap = 0
        while 0 <= k < len(chars) and gap <= 3:
            c = chars[k]
            if c.hidden:
                k += step
                continue
            if c.bold and c.role is None:
                return True
            if c.ch.isalnum():
                break
            gap += 1
            k += step
    return False


def wrap(md, role, kp_style="highlight"):
    if md:
        if role == "kp":
            return {"highlight": ("==", "=="), "mark": ("<mark>", "</mark>"), "bold": ("**", "**")}[kp_style]
        return ("**", "**")
    return {"kp": ('<strong class="re-kp" data-re="kp">', "</strong>"),
            "n": ('<span class="re-n" data-re="n">', "</span>"),
            "term": ('<strong class="re-term" data-re="term">', "</strong>")}[role]


def hex_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[k:k + 2], 16) for k in (0, 2, 4))


def mix(rgb, toward, t):
    return tuple(round(c + (w - c) * t) for c, w in zip(rgb, toward))


def to_hex(rgb):
    return "#" + "".join(f"{c:02x}" for c in rgb)


# Page-level theme switches seen in the wild: generic data-theme/.dark, GitHub (data-color-mode),
# Bootstrap (data-bs-theme), Tailwind/daisyUI (.dark, data-theme), Wikipedia (skin-theme-clientpref-night/day).
DARK_SEL = (':root[data-theme="dark"], :root.dark, html.dark, body.dark, :root[data-color-scheme="dark"], '
            ':root[data-color-mode="dark"], :root[data-bs-theme="dark"], :root[data-mode="dark"], html.theme-dark, '
            'body.theme-dark, html.skin-theme-clientpref-night')
LIGHT_SEL = (':root:not([data-theme="light"]):not(.light):not([data-color-scheme="light"]):not([data-color-mode="light"])'
             ':not([data-bs-theme="light"]):not([data-mode="light"]):not(.theme-light):not(.skin-theme-clientpref-day)')


def css_block(accent, accent_dark, ink, ink_dark):
    r, g, b = hex_rgb(accent)
    dr, dg, db = hex_rgb(accent_dark) if accent_dark else mix((r, g, b), (255, 255, 255), 0.4)
    num_dark = ink_dark or (to_hex(mix(hex_rgb(ink), (255, 255, 255), 0.75)) if ink else "")
    light = f"--re-wash: rgba({r},{g},{b},.30); --re-num: {ink or 'inherit'};"
    dark = f"--re-wash: rgba({dr},{dg},{db},.40); --re-num: {num_dark or 'inherit'};"
    return f"""{CSS_START}
:root {{ {light} }}
@media (prefers-color-scheme: dark) {{ {LIGHT_SEL} {{ {dark} }} }}
{DARK_SEL} {{ {dark} }}
strong.re-kp.re-kp {{ color: inherit; font-family: inherit; font-weight: 700; background: linear-gradient(transparent 58%, var(--re-wash) 58%); -webkit-box-decoration-break: clone; box-decoration-break: clone; }}
span.re-n.re-n {{ font-weight: 700; color: var(--re-num); font-variant-numeric: lining-nums tabular-nums; }}
strong.re-term.re-term {{ color: inherit; font-family: inherit; font-weight: 700; }}
{CSS_END}
"""


def strip_html_emphasis(src):
    """Remove the CSS block and every wrapper this skill added."""
    src = re.sub(r'<style id="(?:skimmable|reading-emphasis)">.*?</style>\n?', "", src, flags=re.S)
    for start, end in ((CSS_START, CSS_END), LEGACY_CSS):  # blocks placed inside another <style> by ≤0.2
        src = re.sub(re.escape(start) + r".*?" + re.escape(end) + r"\n?", "", src, flags=re.S)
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
        src = src[:m.start()] + src[m.end():t.start()] + src[k:]


def cmd_apply(a):
    md = is_md(a.page)
    src = Path(a.page).read_text(encoding="utf-8")
    if not md:
        src = strip_html_emphasis(src)
    blocks = md_blocks(src) if md else html_blocks(src, a.skip_class)
    by_i = {b["i"]: b for b in blocks}
    cache = {}

    def cs(b):
        if b["i"] not in cache:
            cache[b["i"]] = chars_of(src[b["start"]:b["end"]], md)
        return cache[b["i"]]

    spec = json.loads(Path(a.spans).read_text(encoding="utf-8"))
    problems, notes, edits, counts, plan = [], [], [], {r: 0 for r in ROLES}, {}
    for item in spec.get("blocks", []):
        b = by_i.get(item.get("i"))
        if b is None:
            problems.append(f"[{item.get('i')}] no such block")
            continue
        for s in item.get("spans", []):
            if s.get("role") not in ROLES or not s.get("quote"):
                problems.append(f"[{b['i']}] bad span {s}")
                continue
            target = b
            if find(cs(b)[0], s["quote"], s["role"]) is None:
                hits = [x for x in blocks if x is not b and find(cs(x)[0], s["quote"], s["role"])]
                if len(hits) != 1:
                    problems.append(f"[{b['i']}] {s['role']} not found{' (ambiguous elsewhere)' if hits else ''}: {s['quote'][:40]}")
                    continue
                target = hits[0]
                notes.append(f"RELOCATED [{b['i']}→{target['i']}] {s['quote'][:30]}")
            plan.setdefault(target["i"], []).append(s)
    for i, spans in sorted(plan.items()):
        b = by_i[i]
        raw = src[b["start"]:b["end"]]
        chars, regs = cs(b)
        taken, wraps = [], []
        for s in sorted(spans, key=lambda s: PRIORITY[s["role"]]):
            first, last = find(chars, s["quote"], s["role"])
            if any(first <= y and x <= last for x, y in taken):
                continue
            ra, rb = chars[first].a, chars[last].b
            if md:
                res = md_check(raw, regs, ra, rb, s["role"])
                if isinstance(res, str):
                    soft = res in ("already emphasised", "touches existing bold")
                    (notes if soft else problems).append(f"{'SKIPPED ' if soft else ''}[{i}] {s['role']} {res}: {s['quote'][:40]}")
                    continue
                ra, rb = res
            else:
                ra, rb = absorb_tags(raw, ra, rb)
                if not balanced(raw[ra:rb]):
                    problems.append(f"[{i}] {s['role']} cuts a tag: {s['quote'][:40]}")
                    continue
                if s["role"] in ("n", "term") and not chars[first].bold and touches_bold(chars, first, last):
                    notes.append(f"SKIPPED [{i}] {s['role']} touches existing bold: {s['quote'][:40]}")
                    continue
            taken.append((first, last))
            wraps.append((ra, rb, s["role"]))
            counts[s["role"]] += 1
        for ra, rb, role in sorted(wraps, reverse=True):
            o, c = wrap(md, role, a.kp_style)
            raw = raw[:ra] + o + raw[ra:rb] + c + raw[rb:]
        edits.append((b["start"], b["end"], raw))
    for start, end, raw in sorted(edits, reverse=True):
        src = src[:start] + raw + src[end:]
    if not md:
        css = css_block(a.accent, a.accent_dark, a.ink, a.ink_dark)
        tag = f'<style id="skimmable">\n{css}</style>\n'
        m = re.search(r"</head\s*>", src, re.I)
        if m:
            src = src[:m.start()] + tag + src[m.start():]
        else:
            m = re.search(r"<body\b[^>]*>", src, re.I)
            at = m.end() if m else 0
            src = src[:at] + tag + src[at:]
    Path(a.out).write_text(src, encoding="utf-8")
    for n in notes:
        print(n if n.startswith(("RELOCATED", "SKIPPED")) else "NOTE " + n)
    for p in problems:
        print("UNMATCHED", p)
    print(f"applied kp={counts['kp']} n={counts['n']} term={counts['term']} → {a.out}; unmatched {len(problems)}")
    return 1 if problems and not a.allow_unmatched else 0


def cmd_reset(a):
    if is_md(a.page):
        print("reset only supports HTML; restore Markdown from your before.md", file=sys.stderr)
        return 2
    Path(a.out).write_text(strip_html_emphasis(Path(a.page).read_text(encoding="utf-8")), encoding="utf-8")
    print(f"reset → {a.out}")
    return 0


# ---------- audit ----------

def plain_html(doc):
    doc = re.sub(r"<(script|style|template)\b[^>]*>.*?</\1>", "", doc, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", doc))).strip()


def md_only_markers_added(before, after):
    sm = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        if op == "insert" and re.fullmatch(r"(?:[=*]|</?mark>)+", after[j1:j2]):
            continue
        line = before.count("\n", 0, i1) + 1
        return f"line {line}: {op} {before[i1:i2][:30]!r} → {after[j1:j2][:30]!r}"
    return None


def runs(chars, role):
    n, prev = 0, False
    for c in chars:
        cur = c.role == role
        if cur and not prev:
            n += 1
        prev = cur
    return n


def cmd_audit(a):
    md = is_md(a.page)
    doc = Path(a.page).read_text(encoding="utf-8")
    errors, warns = [], []
    base_blocks = None
    if a.baseline:
        before = Path(a.baseline).read_text(encoding="utf-8")
        if md:
            bad = md_only_markers_added(before, doc)
            if bad:
                errors.append(f"text changed vs baseline (only == and ** may be inserted): {bad}")
            _, _, base_blocks = load(a.baseline, a.skip_class)
        elif plain_html(before) != plain_html(doc):
            x, y = plain_html(before), plain_html(doc)
            k = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
            errors.append(f"text changed vs baseline at char {k}: …{x[max(0, k - 20):k + 20]}… → …{y[max(0, k - 20):k + 20]}…")
    _, _, blocks = load(a.page, a.skip_class)
    blocks = [b for b in blocks if not b["skip"]]
    base_by_start = {}
    if md and base_blocks is not None:
        base_list = [b for b in base_blocks if not b["skip"]]
        if len(base_list) == len(blocks):
            base_by_start = {id(b): bb for b, bb in zip(blocks, base_list)}
    prose = existing = added = kp_total = n_total = term_total = long_n = bare = 0
    rows, sections = [], {}
    for b in blocks:
        vis = [c for c in b["chars"] if not c.hidden and not c.syntax and not c.ch.isspace()]
        if not vis:
            continue
        L = len(vis)
        if md:
            hi = sum(1 for c in vis if c.role == "kp")
            bo = sum(1 for c in vis if c.bold and c.role is None)
            kp_n, bold_runs = runs(vis, "kp"), sum(1 for k, c in enumerate(vis) if c.bold and (k == 0 or not vis[k - 1].bold))
            bb = base_by_start.get(id(b))
            if bb is not None:
                bvis = [c for c in bb["chars"] if not c.hidden and not c.syntax and not c.ch.isspace()]
                bbo = sum(1 for c in bvis if c.bold)
                bhi = sum(1 for c in bvis if c.role == "kp")
                b_runs = sum(1 for k, c in enumerate(bvis) if c.bold and (k == 0 or not bvis[k - 1].bold))
                ex, ad = bbo + bhi, max(0, (bo + hi) - (bbo + bhi))
                kp_n -= runs(bvis, "kp")
                n_n = max(0, bold_runs - b_runs)
            else:
                ex, ad, n_n = bo, hi, 0
            kp_chars = hi
        else:
            ex = sum(1 for c in vis if c.bold and not c.role)
            ad = sum(1 for c in vis if c.role)
            kp_chars = sum(1 for c in vis if c.role == "kp")
            kp_n, n_n = runs(vis, "kp"), runs(vis, "n")
            term_total += runs(vis, "term")
        prose += L
        existing += min(ex, L)
        added += min(ad, L)
        kp_total += kp_n
        n_total += n_n
        rows.append((ad / L, b["i"], b["text"][:28], ad, L))
        if L >= 60:
            sec = sections.setdefault(b["section"], [0, 0])
            sec[0] += 1
            sec[1] += kp_n > 0
        if kp_n > 1:
            errors.append(f"[{b['i']}] {kp_n} key sentences in one block: {b['text'][:24]}…")
        if kp_chars > (0.6 if L >= 80 else 0.85) * L:  # very short paragraphs leave no room for a shorter clause
            errors.append(f"[{b['i']}] key sentence is {kp_chars}/{L} chars of its block: {b['text'][:24]}…")
        if n_n > 3:
            warns.append(f"[{b['i']}] {n_n} numbers highlighted in one block (aim for 1–2)")
        if L >= 180:
            long_n += 1
            bare += (ad == 0 and ex == 0)
    share, base_share = added / (prose or 1), existing / (prose or 1)
    if prose >= 1500 and share > 0.18:
        errors.append(f"added emphasis {share:.1%} > 18% — trim the blocks listed below")
    if prose >= 1500 and share < 0.03 and long_n >= 10 and (md is False or a.baseline):
        warns.append(f"added emphasis {share:.1%} < 3% across {long_n} long blocks (no skim path)")
    if prose >= 1500 and share + base_share > 0.30:
        warns.append(f"page total {share + base_share:.1%} (existing bold {base_share:.1%} + added {share:.1%}) is loud — prefer numbers-only in already-bold blocks")
    if long_n and bare / long_n > 0.5:
        warns.append(f"{bare}/{long_n} long blocks have no anchor at all")
    if not md and n_total and base_share >= 0.12 and re.search(r"--re-num:\s*inherit", doc):
        warns.append(f"page already has {base_share:.0%} bold and numbers carry no colour of their own — they read as more of "
                     f"the same bold; pass --ink with a distinct colour or drop the numbers")
    for name, (total, with_kp) in sections.items():
        if total >= 4 and with_kp / total > 0.8:
            warns.append(f"section “{name or '(no section)'}” has a key sentence in {with_kp}/{total} paragraphs — "
                         f"striped; keep about every other one")
    for w in warns:
        print("WARN", w)
    for e in errors:
        print("FAIL", e)
    top = sorted(rows, reverse=True)[:a.top]
    if top and (errors or a.top_always):
        print("top blocks by added emphasis:")
        for s, i, t, ad, L in top:
            print(f"  [{i}] {s:.0%} ({ad}/{L}) {t}…")
    md_note = "" if not md or a.baseline else " (Markdown without --baseline: highlights only)"
    print(f"emphasis: {kp_total} kp, {n_total} numbers{f', {term_total} terms' if term_total else ''}, added {share:.1%}, existing bold {base_share:.1%}, "
          f"unanchored long blocks {bare}/{long_n}{md_note} → {'PASS' if not errors else 'FAIL'}")
    return 0 if not errors else 1


def mark_runs(chars):
    """Consecutive runs of emphasised visible text: (kind, text) with kind kp / n / term / bold."""
    out, cur, buf = [], None, []
    for c in chars:
        if c.hidden or c.syntax:
            continue
        kind = c.role if c.role else ("bold" if c.bold else None)
        if kind != cur:
            if cur and "".join(buf).strip():
                out.append((cur, re.sub(r"\s+", " ", "".join(buf)).strip()))
            cur, buf = kind, []
        if kind:
            buf.append(c.ch)
    if cur and "".join(buf).strip():
        out.append((cur, re.sub(r"\s+", " ", "".join(buf)).strip()))
    return out


def cmd_skim(a):
    """Print only what a skimmer sees, in reading order — the self-check before delivering."""
    _, md, blocks = load(a.page, a.skip_class)
    base = None
    if a.baseline:
        _, _, bb = load(a.baseline, a.skip_class)
        base = {b["i"]: b for b in bb} if len(bb) == len(blocks) else None
    last = None
    label = {"kp": "▶", "n": "#", "term": "·", "bold": "(existing)"}
    for b in blocks:
        runs = mark_runs(b["chars"])
        if md:  # Markdown has no role markers for bold: added bold = bold runs not in the baseline block
            prev = [t for _, t in mark_runs(base[b["i"]]["chars"])] if base and b["i"] in base else []
            runs = [(("n" if k == "bold" else k) if t not in prev else ("bold" if k == "bold" else k), t) for k, t in runs]
            if base and b["i"] in base:
                prev_kp = [t for k, t in mark_runs(base[b["i"]]["chars"]) if k == "kp"]
                runs = [(k if not (k == "kp" and t in prev_kp) else "bold", t) for k, t in runs]
        if a.added_only:
            runs = [(k, t) for k, t in runs if k != "bold"]
        if not runs:
            continue
        if b["section"] != last:
            print(f"\n## {b['section'] or '(no section)'}")
            last = b["section"]
        print(f"[{b['i']}] " + "  ".join(f"{label[k]} {t}" for k, t in runs))
    return 0


def taste_path():
    for c in (os.environ.get("SKIMMABLE_TASTE"), os.environ.get("READING_EMPHASIS_TASTE"),
              Path.home() / ".config" / "skimmable" / "taste.md", Path.home() / ".config" / "reading-emphasis" / "taste.md"):
        if c and Path(c).expanduser().is_file():
            return Path(c).expanduser()
    return SKILL_DIR / "references" / "taste.example.md"


def cmd_taste(a):
    path = taste_path()
    print(f"# taste file: {path}\n")
    print(path.read_text(encoding="utf-8"))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"skimmable {VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract"); e.add_argument("page"); e.add_argument("--min-chars", type=int, default=40)
    e.add_argument("--show-skipped", action="store_true"); e.add_argument("--json", action="store_true")
    ap = sub.add_parser("apply"); ap.add_argument("page"); ap.add_argument("spans"); ap.add_argument("--out", required=True)
    ap.add_argument("--accent", default="#E8B23D", help="marker colour (the page's accent)")
    ap.add_argument("--accent-dark", default="", help="marker colour in dark mode (default: --accent lightened)")
    ap.add_argument("--ink", default="", help="number colour (distinct from body text, links and existing bold); empty = inherit")
    ap.add_argument("--ink-dark", default="", help="number colour in dark mode (default: --ink lightened)")
    ap.add_argument("--kp-style", choices=["highlight", "mark", "bold"], default="highlight",
                    help="Markdown only: key sentences as ==highlight== (Obsidian, Typora), <mark> (GitHub, most renderers) or **bold**")
    ap.add_argument("--allow-unmatched", action="store_true", help="exit 0 even if some quotes did not match (output is written either way)")
    r = sub.add_parser("reset"); r.add_argument("page"); r.add_argument("--out", required=True)
    au = sub.add_parser("audit"); au.add_argument("page"); au.add_argument("--baseline")
    au.add_argument("--top", type=int, default=5); au.add_argument("--top-always", action="store_true")
    sub.add_parser("taste")
    sk = sub.add_parser("skim", help="print only the marks, in order — read it as a skimmer would")
    sk.add_argument("page"); sk.add_argument("--baseline", help="Markdown: tell added bold from existing")
    sk.add_argument("--added-only", action="store_true", help="hide the page's own bold (shown by default as (existing))")
    for sp in (e, ap, au, sk):
        sp.add_argument("--skip-class", default=DEFAULT_SKIP, help="regex on block/ancestor class or id to skip")
    a = p.parse_args()
    return {"extract": cmd_extract, "apply": cmd_apply, "reset": cmd_reset, "audit": cmd_audit, "taste": cmd_taste, "skim": cmd_skim}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
