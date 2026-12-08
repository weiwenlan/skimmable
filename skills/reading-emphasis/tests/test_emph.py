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
        self.assertIn("crosses markup", r.stdout)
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


if __name__ == "__main__":
    unittest.main()
