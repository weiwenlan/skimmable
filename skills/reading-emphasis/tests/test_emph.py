import json, subprocess, sys, tempfile, unittest
from pathlib import Path

EMPH = Path(__file__).resolve().parent.parent / "scripts" / "emph.py"

PAGE = """<!doctype html><html><head><style>body{}</style></head><body>
<header class="hero"><p>Hero 段落不应被处理，这里有足够长的文字来超过阈值，再多写一些字凑够八十个字符的长度要求吧。</p></header>
<h2>第一章</h2>
<p>港口和工厂的差别在运费账本上最清楚。一吨矿石的运价约 <strong>3 美元</strong>，两头相差一个数量级；“被挤走”至今是一场没有数据的争论。</p>
<p>河口小镇有 <a href="https://x.org/a">12% 的码头工人</a>，和新港区之间隔着一整条铁路线。</p>
</body></html>"""


def run(*args):
    return subprocess.run([sys.executable, str(EMPH), *args], capture_output=True, text=True)


class EmphTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.page = self.d / "p.html"
        self.page.write_text(PAGE, encoding="utf-8")

    def apply(self, blocks, src=None, extra=()):
        spans = self.d / "s.json"
        spans.write_text(json.dumps({"blocks": blocks}, ensure_ascii=False), encoding="utf-8")
        out = self.d / "o.html"
        r = run("apply", str(src or self.page), str(spans), "--out", str(out), *extra)
        return r, out.read_text(encoding="utf-8") if out.exists() else ""

    def test_extract_skips_hero_and_numbers_blocks(self):
        r = run("extract", str(self.page), "--json", "--min-chars", "10")
        blocks = json.loads(r.stdout)
        self.assertEqual([b["i"] for b in blocks], [1, 2])  # hero is block 0 but hidden
        self.assertEqual(blocks[0]["section"], "第一章")

    def test_fuzzy_quote_whitespace_and_quote_style(self):
        r, out = self.apply([{"i": 1, "spans": [{"quote": '"被挤走" 至今是一场 没有数据的争论', "role": "kp"}]}])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('<strong class="re-kp" data-re="kp">“被挤走”至今是一场没有数据的争论</strong>', out)

    def test_span_may_cross_balanced_tags_but_not_half_a_tag(self):
        r, out = self.apply([{"i": 1, "spans": [{"quote": "一吨矿石的运价约 3 美元，两头相差", "role": "kp"}]},
                             {"i": 2, "spans": [{"quote": "的码头工人，和新港区", "role": "kp"}]}])
        self.assertEqual(r.returncode, 1)
        self.assertIn("cuts a tag", r.stdout)
        self.assertIn('<strong class="re-kp" data-re="kp">一吨矿石的运价约 <strong>3 美元</strong>，两头相差</strong>', out)

    def test_overlap_keeps_higher_priority(self):
        r, out = self.apply([{"i": 1, "spans": [{"quote": "3 美元", "role": "n"},
                                                {"quote": "一吨矿石的运价约 3 美元", "role": "kp"}]}])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn('data-re="n"', out)
        self.assertIn("applied kp=1 n=0", r.stdout)

    def test_unmatched_quote_fails_and_text_never_changes(self):
        r, out = self.apply([{"i": 1, "spans": [{"quote": "五个数量级", "role": "kp"}]}])
        self.assertEqual(r.returncode, 1)
        self.assertIn("not found", r.stdout)
        a = run("audit", str(self.d / "o.html"), "--baseline", str(self.page))
        self.assertEqual(a.returncode, 0, a.stdout)

    def test_reapply_after_reset_is_idempotent(self):
        blocks = [{"i": 1, "spans": [{"quote": "两头相差一个数量级", "role": "kp"}]}]
        _, first = self.apply(blocks)
        once = self.d / "once.html"
        once.write_text(first, encoding="utf-8")
        _, second = self.apply(blocks, src=once)
        self.assertEqual(first, second)
        self.assertEqual(second.count("reading-emphasis:start"), 1)

    def test_wrong_block_index_relocates_unique_quote(self):
        r, out = self.apply([{"i": 2, "spans": [{"quote": "两头相差一个数量级", "role": "kp"}]}])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("RELOCATED [2→1]", r.stdout)
        self.assertIn('data-re="kp">两头相差一个数量级', out)

    def test_markdown_mode(self):
        md = self.d / "n.md"
        md.write_text("---\ntitle: t\n---\n# 章\n\n这座港城靠过境 2.5% 的关税，它留住了贸易，留不住工厂。\n\n| a | b |\n|---|---|\n", encoding="utf-8")
        spans = self.d / "m.json"
        spans.write_text(json.dumps({"blocks": [{"i": 0, "spans": [{"quote": "它留住了贸易，留不住工厂", "role": "kp"},
                                                                   {"quote": "2.5%", "role": "n"}]}]}, ensure_ascii=False), encoding="utf-8")
        out = self.d / "n2.md"
        r = run("apply", str(md), str(spans), "--out", str(out))
        self.assertEqual(r.returncode, 0, r.stdout)
        text = out.read_text(encoding="utf-8")
        self.assertIn("过境 **2.5%** 的关税，==它留住了贸易，留不住工厂==。", text)
        self.assertIn("| a | b |", text)
        self.assertEqual(run("audit", str(out), "--baseline", str(md)).returncode, 0)


MD_NOTE = """---
title: t
tags: [x]
---
#history #port
# 章

港城的码头工人在 1946 年达到顶峰，见 [[港城档案|港城]] 与 `port_v2` 的记录，**一吨矿石的运价约 3 美元**；工厂随后外迁，城市只剩下贸易。
第二行写的是运费一降，工厂就不必再挨着港口。[^1]

> [!note] 编者按
> 这一段是 callout 正文，不应该被当成正文候选块来处理，哪怕它写得足够长足够长。

%% 这是注释，不该被标 %%

[^1]: 这是脚注定义，也不该被标，哪怕它写得足够长足够长足够长足够长足够长。
"""


class MarkdownSafety(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.md = self.d / "n.md"
        self.md.write_text(MD_NOTE, encoding="utf-8")

    def apply(self, spans):
        sp = self.d / "s.json"
        sp.write_text(json.dumps({"blocks": [{"i": 0, "spans": spans}]}, ensure_ascii=False), encoding="utf-8")
        out = self.d / "o.md"
        r = run("apply", str(self.md), str(sp), "--out", str(out))
        return r, out.read_text(encoding="utf-8")

    def test_only_prose_paragraph_is_a_candidate(self):
        blocks = json.loads(run("extract", str(self.md), "--json", "--min-chars", "1").stdout)
        self.assertEqual(len(blocks), 2)
        self.assertTrue(blocks[1]["quote"])  # the author's own callout is a candidate, flagged
        self.assertNotIn("[!note]", blocks[1]["text"])
        self.assertNotIn(">", blocks[1]["text"])
        self.assertNotIn("port_v2`", blocks[0]["text"].replace("`port_v2`", ""))
        self.assertIn("**一吨矿石的运价约 3 美元**", blocks[0]["text"])

    def test_never_writes_inside_wikilink_code_or_existing_bold(self):
        r, out = self.apply([{"quote": "港城", "role": "term"}, {"quote": "port_v2", "role": "term"},
                             {"quote": "3 美元", "role": "n"}])
        self.assertIn("[[港城档案|港城]]", out)
        self.assertIn("`port_v2`", out)
        self.assertNotIn("****", out)
        self.assertIn("SKIPPED", r.stdout)

    def test_number_needs_a_boundary(self):
        r, out = self.apply([{"quote": "946", "role": "n"}])
        self.assertIn("not found", r.stdout)
        self.assertNotIn("1**946**", out)

    def test_kp_ending_on_bold_takes_the_markers_and_no_line_break(self):
        r, out = self.apply([{"quote": "的记录，一吨矿石的运价约 3 美元", "role": "kp"}])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("==的记录，**一吨矿石的运价约 3 美元**==", out)
        r, _ = self.apply([{"quote": "只剩下贸易。第二行写的是", "role": "kp"}])
        self.assertIn("line break", r.stdout)

    def test_audit_catches_edits_hidden_inside_markup(self):
        bad = self.d / "bad.md"
        bad.write_text(MD_NOTE.replace("`port_v2`", "`port_**v2**`").replace("见 [[", "看 [["), encoding="utf-8")
        a = run("audit", str(bad), "--baseline", str(self.md))
        self.assertEqual(a.returncode, 1)
        self.assertIn("text changed", a.stdout)


class HtmlStructure(unittest.TestCase):
    def test_footnote_markers_endnotes_quotes_and_existing_bold(self):
        d = Path(tempfile.mkdtemp())
        page = d / "p.html"
        page.write_text("""<html><head><style></style></head><body>
<p>The line closed after twelve years.<sup><a href="#fn1">1</a></sup> Then the town voted, and in 1946 about 46 percent agreed.</p>
<blockquote><p>A quoted passage that is long enough to be a candidate but belongs to someone else entirely.</p></blockquote>
<section class="endnotes"><ol><li id="fn1">A footnote that is long enough to look like prose but must never be offered.</li></ol></section>
<p><strong>Already bold sentence that the page itself emphasises heavily, long enough to count.</strong> Tail.</p>
</body></html>""", encoding="utf-8")
        blocks = json.loads(run("extract", str(page), "--json", "--min-chars", "1").stdout)
        self.assertEqual(len(blocks), 2)
        self.assertNotIn("years.1", blocks[0]["text"])
        self.assertGreater(blocks[1]["bold_share"], 0.5)
        sp = d / "s.json"
        sp.write_text(json.dumps({"blocks": [{"i": 0, "spans": [{"quote": "twelve years. Then the town voted", "role": "kp"},
                                                                {"quote": "46 percent", "role": "n"}]}]}), encoding="utf-8")
        out = d / "o.html"
        r = run("apply", str(page), str(sp), "--out", str(out))
        self.assertEqual(r.returncode, 0, r.stdout)
        html = out.read_text(encoding="utf-8")
        self.assertIn('1946 about <span class="re-n" data-re="n">46 percent</span>', html)
        a = run("audit", str(out), "--baseline", str(page))
        self.assertIn("existing bold", a.stdout)


class RealWorldHtml(unittest.TestCase):
    def test_unclosed_paragraphs_and_page_wide_body_classes(self):
        d = Path(tempfile.mkdtemp())
        page = d / "w.html"
        page.write_text("""<html class="toc-available"><body class="references-enabled">
<nav class="toc"><h2>Contents</h2><ul><li>Background and a long table-of-contents entry that is not prose at all</li></ul></nav>
<div class="content"><h2>Background</h2>
<p>The first paragraph is never closed and runs on long enough to be a real candidate block here.
<p>The second paragraph starts right away, which closes the first one implicitly in HTML parsing rules.
<div class="navbox"><p>Navigation box text that is long enough to look like prose but is just links.</p></div>
</div></body></html>""", encoding="utf-8")
        blocks = json.loads(run("extract", str(page), "--json", "--min-chars", "1").stdout)
        self.assertEqual([b["text"][:10] for b in blocks], ["The first ", "The second"])
        self.assertTrue(all(b["section"] == "Background" for b in blocks))


class V03(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())

    def spans(self, blocks):
        sp = self.d / "s.json"
        sp.write_text(json.dumps({"blocks": blocks}, ensure_ascii=False), encoding="utf-8")
        return str(sp)

    def test_css_goes_into_head_and_follows_wikipedia_theme(self):
        page = self.d / "p.html"
        page.write_text('<html><head><title>t</title></head><body><style>.tmpl{}</style>'
                        '<p>The paragraph says that the line closed after twelve years of losses.</p></body></html>', encoding="utf-8")
        out = self.d / "o.html"
        run("apply", str(page), self.spans([{"i": 0, "spans": [{"quote": "twelve years", "role": "n"}]}]), "--out", str(out), "--ink", "#123456")
        html = out.read_text(encoding="utf-8")
        self.assertLess(html.index('<style id="reading-emphasis">'), html.index("</head>"))
        self.assertIn(".tmpl{}</style>", html)
        self.assertIn("skin-theme-clientpref-night", html)
        self.assertIn(":not(.skin-theme-clientpref-day)", html)
        reset = self.d / "r.html"
        run("reset", str(out), "--out", str(reset))
        self.assertEqual(reset.read_text(encoding="utf-8"), page.read_text(encoding="utf-8"))

    def test_markdown_reference_links_code_spans_and_mark_style(self):
        md = self.d / "n.md"
        md.write_text("Read [the SRE book][sre] before tuning `max_connections=400` again, because the pool starved.\n\n[sre]: https://x.org\n", encoding="utf-8")
        out = self.d / "o.md"
        r = run("apply", str(md), self.spans([{"i": 0, "spans": [{"quote": "Read the SRE", "role": "kp"}]}]), "--out", str(out))
        self.assertIn("cuts link", r.stdout)
        r = run("apply", str(md), self.spans([{"i": 0, "spans": [{"quote": "the pool starved", "role": "kp"},
                                                                 {"quote": "max_connections=400", "role": "n"},
                                                                 {"quote": "the SRE book", "role": "term"}]}]),
                "--out", str(out), "--kp-style", "mark")
        self.assertEqual(r.returncode, 0, r.stdout)
        text = out.read_text(encoding="utf-8")
        self.assertIn("<mark>the pool starved</mark>", text)
        self.assertIn("**`max_connections=400`**", text)
        self.assertIn("**[the SRE book][sre]**", text)
        self.assertEqual(run("audit", str(out), "--baseline", str(md)).returncode, 0)

    def test_numbers_touching_existing_bold_are_skipped_and_claims_flagged(self):
        md = self.d / "n.md"
        md.write_text("下降到 9.9%，**用户的实际感受并没有因此变好，这才是关键的地方**，原因还要往下看一层才清楚。\n", encoding="utf-8")
        out = self.d / "o.md"
        r = run("apply", str(md), self.spans([{"i": 0, "spans": [{"quote": "9.9%", "role": "n"}]}]), "--out", str(out))
        self.assertIn("touches existing bold", r.stdout)
        blocks = json.loads(run("extract", str(md), "--json", "--min-chars", "1").stdout)
        self.assertTrue(blocks[0]["bold_claim"])

    def test_br_separated_paragraphs_on_old_school_pages(self):
        page = self.d / "pg.html"
        page.write_text('<html><body><table><tr><td><font size="2">The first paragraph of an old essay that never uses p tags at all.'
                        '<br><br>The second paragraph says the main point, which is that the habit compounds over decades.'
                        '<br><br>A third paragraph keeps going with enough words to count as a real block of prose.'
                        '<br><br>And a fourth closes the essay, still long enough to be offered as a candidate.</font></td></tr></table></body></html>',
                        encoding="utf-8")
        blocks = json.loads(run("extract", str(page), "--json").stdout)
        self.assertEqual(len(blocks), 4)
        out = self.d / "o.html"
        r = run("apply", str(page), self.spans([{"i": 1, "spans": [{"quote": "the habit compounds over decades", "role": "kp"}]}]), "--out", str(out))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(run("audit", str(out), "--baseline", str(page)).returncode, 0)

    def test_skim_shows_only_the_marks_in_order(self):
        md = self.d / "n.md"
        md.write_text("> [!summary] 一句话\n> 局部复兴不等于整座城恢复，财富还在都会区里。\n\n城市人口从 185 万降到约 65 万，税基随之流失到郊区，**这是关键**。\n", encoding="utf-8")
        out = self.d / "o.md"
        r = run("apply", str(md), self.spans([{"i": 0, "spans": [{"quote": "局部复兴不等于整座城恢复", "role": "kp"}]},
                                              {"i": 1, "spans": [{"quote": "从 185 万降到约 65 万", "role": "n"}]}]), "--out", str(out))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("> ==局部复兴不等于整座城恢复==", out.read_text(encoding="utf-8"))
        sk = run("skim", str(out), "--baseline", str(md)).stdout
        self.assertIn("▶ 局部复兴不等于整座城恢复", sk)
        self.assertIn("# 从 185 万降到约 65 万", sk)
        self.assertIn("(existing) 这是关键", sk)
        self.assertNotIn("这是关键", run("skim", str(out), "--baseline", str(md), "--added-only").stdout)

    def test_taste_prints_the_rules(self):
        r = run("taste")
        self.assertIn("# taste file:", r.stdout)
        self.assertIn("KEEP", r.stdout)


if __name__ == "__main__":
    unittest.main()
