"""Figures drawn from data, the page cap, and what opens on a click.
The page half runs in headless Chrome (skipped when absent).
Run: python3 -m unittest discover -s tests"""
import copy, html as htmlmod, json, re, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
from test_attacks import CHROME, on  # noqa: E402
from verify import check_components, check_drawn, check_page_size, check_system_map  # noqa: E402

EXAMPLE = json.loads((ROOT / "examples" / "packet.json").read_text())


def sec(d, kind, n=0):
    return [s for s in d["sections"] if s.get("kind") == kind][n]


def broken(mut, check=check_drawn):
    d = copy.deepcopy(EXAMPLE)
    mut(d)
    return check(d)


class DrawnFigures(unittest.TestCase):
    def test_example_is_clean(self):
        for check in (check_drawn, check_page_size, check_components, check_system_map):
            self.assertEqual(check(EXAMPLE), [], check.__name__)

    def flags(self, mut, text, check=check_drawn):
        out = broken(mut, check)
        self.assertTrue(any(text in p for p in out), out)

    def test_architecture(self):
        self.flags(lambda d: sec(d, "architecture")["edges"][0].update(to="ghost"), 'ends on "ghost"')
        self.flags(lambda d: sec(d, "architecture")["nodes"][1].update(col=0, row=1), "same cell")
        self.flags(lambda d: sec(d, "architecture")["pins"][0].update(at="app>db"), "not drawn")
        self.flags(lambda d: sec(d, "architecture")["pins"][0].update(card="nope"), "no section's `en` heading")
        self.flags(lambda d: sec(d, "architecture", 1)["paths"][0]["edges"].append("app>db"), "not an edge")

    def test_sequence_steps_trace_to_something_read(self):
        self.flags(lambda d: sec(d, "sequence")["steps"][0].pop("ref"), "no `ref` or `evidence`")
        self.flags(lambda d: sec(d, "sequence")["steps"][0].update(ref="javascript:alert(1)"), "refused")

    def test_lifecycle(self):
        life = lambda d: sec(d, "lifecycle")["lives"][0]
        self.flags(lambda d: life(d)["steps"][0].update(state="gone"), 'state "gone"')
        self.flags(lambda d: life(d)["steps"][1].update(edge="active>pending"), "not an edge")
        self.flags(lambda d: life(d)["steps"][1].update(tables=[]), "shows no rows")
        self.flags(lambda d: life(d)["steps"][1]["tables"][0].update(op="TOUCH"), "needs `op`")

    def test_before_and_after_never_hide_behind_a_switch(self):
        def lives(d):
            s = sec(d, "lifecycle")
            s["lives"] = [dict(s["lives"][0], name={"en": "Before", "hant": "改動前"}),
                          dict(s["lives"][0], name={"en": "After", "hant": "改動後"})]
        self.flags(lives, "behind a switch")
        self.flags(lambda d: sec(d, "architecture", 1)["paths"][0].update(name={"en": "Old", "hant": "現在"}),
                   "behind a switch")

    def test_tables(self):
        self.flags(lambda d: sec(d, "tables")["links"][0].update(to="ghost"), 'ends on "ghost"')

    def test_system_map_covers_drawn_figures(self):
        self.flags(lambda d: [s["nodes"].pop(0) for s in d["sections"] if s["kind"] == "sequence"],
                   'has "app"', check_system_map)
        self.flags(lambda d: sec(d, "sequence")["nodes"][0].update(name="Phone"), "should be labelled", check_system_map)


class PageCap(unittest.TestCase):
    def test_tables_and_cards_count(self):
        row = [{"en": "x", "hant": "項目"}, {"en": "word " * 30, "hant": "字" * 40}, {"en": "word " * 30, "hant": "字" * 40}]
        out = broken(lambda d: sec(d, "compare").update(rows=[row] * 3), check_page_size)
        self.assertTrue(any("[en]" in p and "before any click" in p for p in out), out)
        self.assertTrue(any("[hant]" in p for p in out), out)

    def test_detail_behind_a_click_is_free(self):
        def m(d):
            sec(d, "compare")["rows"][0][3] = {"from": "word " * 400}
            sec(d, "sequence")["steps"][0]["more"] = "word " * 400
            sec(d, "runbook")["rows"][0]["action"] = "word " * 400
        self.assertEqual(broken(m, check_page_size), [])
        self.assertEqual(broken(m, check_components), [])

    def test_long_headline(self):
        out = broken(lambda d: d["sections"][0].update(heading={"en": "word " * 17, "hant": "短"}), check_page_size)
        self.assertEqual(len(out), 1)
        self.assertIn("headline", out[0])


PROBE = """<script>
window.addEventListener('load',()=>setTimeout(()=>{
  const q=(s,r)=>[...(r||document).querySelectorAll(s)], $=s=>document.querySelector(s), out={};
  const open=i=>q('#outline button')[i].click(), cur=()=>$('.step.on');
  const kinds=JSON.parse($('#baton-data').textContent).sections.map(s=>s.kind), at=(k,n)=>kinds.map((x,i)=>[x,i]).filter(x=>x[0]===k)[n||0][1];
  $('.langs [data-lang=en]').click();
  open(at('architecture')); q('g.pin[data-go]',cur())[0].dispatchEvent(new MouseEvent('click',{bubbles:true})); out.pinGoesTo=$('.step.on h2').textContent;
  open(at('architecture',1)); const lit=()=>q('g.on .nt',cur()).map(t=>t.textContent); out.path0=lit();
  q('.seg button',cur())[2].click(); out.path2=lit(); out.focusKept=document.activeElement.dataset.act;
  open(at('sequence')); q('[data-key=next]',cur())[0].click(); q('[data-key=next]',cur())[0].click(); out.step=q('.gnote b',cur())[0].textContent;
  q('g.sq',cur())[4].dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true})); out.stepKey=q('.gnote b',cur())[0].textContent;
  open(at('lifecycle')); q('.tline button',cur())[2].click(); out.state=q('g.now .nt',cur()).map(t=>t.textContent);
  out.was=q('.dbrow .ch s',cur()).map(t=>t.textContent); out.trap=q('.dbrow .trap',cur()).length;
  $('.langs [data-lang=hant]').click(); out.stateAfterSwitch=q('g.now .nt',cur()).map(t=>t.textContent); $('.langs [data-lang=en]').click();
  open(at('tables')); q('g[data-act="table:1"]',cur())[0].dispatchEvent(new MouseEvent('click',{bubbles:true})); out.table=q('.gnote',cur())[0].textContent;
  open(at('compare')); const m=q('.more',cur())[0], vis=e=>e.getClientRects().length>0; out.moreBefore=vis(m); q('.rowx',cur())[0].click(); out.moreAfter=vis(m);
  open(at('runbook')); const r=q('table.fmt tr[data-st]',cur())[0], c=r.querySelector('.det'); out.rowBefore=vis(c); r.querySelector('.rowx').click(); out.rowAfter=vis(c);
  out.aria=r.querySelector('.rowx').getAttribute('aria-expanded');
  const find=v=>{ const i=$('#q'); i.value=v; i.dispatchEvent(new Event('input')); };
  find('nightly job'); out.snippet=null; setTimeout(()=>{ out.snippet=q('#qres button').map(b=>b.textContent).join('|'); find('never sent twice'); },120);
  setTimeout(()=>{ out.hits=q('#qres button').length; if(out.hits) q('#qres button')[0].click(); out.landed=q('.gnote b',cur())[0]&&q('.gnote b',cur())[0].textContent;
    dispatchEvent(new Event('beforeprint')); out.printNotes=q('.step')[at('sequence')].querySelectorAll('.gnote').length; out.printLives=q('.step')[at('lifecycle')].querySelectorAll('.lifeg').length;
    dispatchEvent(new Event('afterprint')); out.back=q('.step')[at('sequence')].querySelectorAll('.gnote').length;
    out.on=q('*').flatMap(e=>[...e.attributes].filter(x=>/^on/i.test(x.name)).map(x=>e.tagName+' '+x.name)); out.cls=document.documentElement.className;
    out.imgs=q('#steps img,#steps script').length; out.ids=q('[id]').map(e=>e.id); out.dup=out.ids.length-new Set(out.ids).size; delete out.ids;
    out.font=/font-family:'Geist'/.test($('style').textContent);
    const p=document.createElement('pre'); p.id='dr-out'; p.textContent=JSON.stringify(out); document.body.appendChild(p); },500);
},300));
</script></body>"""


def probe(spec):
    tmp = Path(tempfile.mkdtemp(prefix="baton-dr-"))
    (tmp / "p.json").write_text(json.dumps(spec))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "render.py"), str(tmp / "p.json"), "-o", str(tmp / "p.html"),
                    "--force"], check=True, capture_output=True)
    head, _, tail = (tmp / "p.html").read_text().rpartition("</body>")
    (tmp / "probe.html").write_text(head + PROBE + tail)
    dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--virtual-time-budget=5000", "--dump-dom",
                          (tmp / "probe.html").as_uri()], capture_output=True, text=True, timeout=120).stdout
    m = re.search(r'<pre id="dr-out">(.*?)</pre>', dom, re.S)
    return json.loads(htmlmod.unescape(m.group(1))) if m else None


def poison(v, key=""):
    """Every reader-facing string in a drawn section carries a payload after its text."""
    bad = '"><img src=x onerror="' + on("drawn") + '"><script>1</script>'
    if isinstance(v, dict):
        return {k: poison(x, k) for k, x in v.items()}
    if isinstance(v, list):
        return [poison(x, key) for x in v]
    if isinstance(v, str) and key not in ("kind", "from", "to", "id", "at", "edges", "edge", "state", "zone", "table", "card", "view"):
        return v + bad
    return v


@unittest.skipUnless(CHROME, "no Chrome")
class DrawnPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = probe(EXAMPLE)
        bad = copy.deepcopy(EXAMPLE)
        bad["sections"] = [poison(s) if s["kind"] in ("architecture", "sequence", "lifecycle", "tables", "compare") else s
                           for s in bad["sections"]]
        cls.bad = probe(bad)

    def test_controls(self):
        o = self.out
        self.assertIsNotNone(o, "the probe never ran — the page broke")
        self.assertEqual(o["pinGoesTo"], "The notifier reads the old token column")
        self.assertEqual(o["path0"], ["App", "Orders API", "Orders DB"])
        self.assertEqual(set(o["path2"]), {"Orders DB", "Notifier", "Push service"})
        self.assertEqual(o["focusKept"], "path:2")
        self.assertEqual((o["step"], o["stepKey"]), ("3. Answer the app", "5. Read active tokens"))
        self.assertEqual((o["state"], o["stateAfterSwitch"]), (["invalid"], ["invalid"]))
        self.assertEqual((o["was"], o["trap"]), (["active"], 1))
        self.assertIn("The phone itself.", o["table"])

    def test_detail_opens_on_a_click(self):
        o = self.out
        self.assertEqual((o["moreBefore"], o["moreAfter"], o["rowBefore"], o["rowAfter"], o["aria"]),
                         (False, True, False, True, "true"))

    def test_search_reaches_what_is_behind_a_click(self):
        self.assertGreaterEqual(self.out["hits"], 1)
        self.assertEqual(self.out["landed"], "6. Send once, with a key")
        self.assertIn("Stored stale is written", self.out["snippet"])

    def test_print_shows_every_step(self):
        self.assertEqual((self.out["printNotes"], self.out["printLives"], self.out["back"]), (7, 4, 1))

    def test_fonts_travel_with_the_page(self):
        self.assertTrue(self.out["font"])

    def test_ids_are_unique(self):
        self.assertEqual(self.out["dup"], 0)

    def test_hostile_strings_stay_text(self):
        self.assertIsNotNone(self.bad, "the probe never ran — the page broke")
        self.assertEqual((self.bad["on"], self.bad["imgs"]), ([], 0))
        self.assertNotIn("pwned", self.bad["cls"])


if __name__ == "__main__":
    unittest.main()
