import json
import re
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
sys.path.insert(0, str(HERE))

import registry_neo4j as graph
import registry_view as view

LIVE = os.environ.get("HARNESS_NEO4J_TEST") == "1"


def layout_step_source():
    page = view.PAGE
    start = page.index("function step() {")
    end = page.index("function size()")
    return page[start:end]


CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
FRAMES = "<script>window.requestAnimationFrame = f => setTimeout(() => f(performance.now()), 16);</script>"


def judge_page(rows, picks=(), syncs=()):
    data = {"nodes": [], "links": [], "shape": [], "ran": [], "reviewed": [], "prefers": [], "hidden": view.HIDDEN,
            "judge": {"rows": rows, "days": [["2026-11-28", {"outside": len(rows), "local": 0}]], "total": len(rows),
                      "picks": list(picks), "syncs": list(syncs)},
            "rule": "", "server": {"up": True, "nodes": 10, "links": 20, "files": 3, "url": "http://127.0.0.1:7474", "user": "neo4j",
                       "password_from": "keychain item harness-neo4j", "host": "mac", "version": "neo4j 5"}, "types": view.TYPES["ko"],
            "limits": {"t": 0.5, "l": 3, "ms": 5, "mr": 70, "n": 3}, "at": "2026-11-28 12:00"}
    page = (view.PAGE.replace("__LANG__", "ko").replace("__WORDS__", view.script_json(view.WORDS["ko"]))
            .replace("__DATA__", view.script_json(data)))
    return page.replace("open(tabs.includes(saved.tab) ? saved.tab : 'graph');", "open('judge');")


class LogTableTests(unittest.TestCase):
    def test_the_log_table_has_fixed_columns_that_wrap(self):
        self.assertIn("table.log{table-layout:fixed;min-width:720px}", view.PAGE)
        self.assertIn('<div class="scroll"><table class="log">', view.PAGE)
        self.assertIn('<table class="log"><colgroup>', view.PAGE)
        self.assertIn("table.log td{overflow-wrap:anywhere", view.PAGE)

    @unittest.skipUnless(CHROME.is_file(), "Google Chrome is not installed")
    def test_long_ids_do_not_squeeze_the_other_columns_in_a_real_browser(self):
        import subprocess
        long_id = "record:prehistoric-survival/" + "very-long-record-name-" * 6
        rows = [{"at": "2026-11-28T12:00:00", "judge": "outside", "seconds": 1.5, "judge_seconds": 0.4, "offered": 13,
                 "top": long_id, "top_score": 23.9, "chosen": [long_id, long_id + "-2", "skill:device-build-test"]}]
        probe = ("<script>addEventListener('load',()=>{const w=[...document.querySelectorAll('table.log th')]"
                 ".map(t=>Math.round(t.getBoundingClientRect().width));const s=[...document.querySelectorAll('.fstep')]"
                 ".map(e=>Math.round(e.getBoundingClientRect().height));document.title='W'+JSON.stringify({w,s});});</script>")
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "judge.html"
            page.write_text(judge_page(rows, picks=[[long_id, 4]]).replace("</body>", probe + "</body>"), encoding="utf-8")
            measured = {}
            for width in (1280, 390):
                result = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", f"--window-size={width},1200",
                                         "--virtual-time-budget=3000", "--dump-dom", page.as_uri()],
                                        capture_output=True, text=True, timeout=120)
                found = re.search(r"<title>W(\{.*?\})</title>", result.stdout)
                self.assertIsNotNone(found, result.stderr[-500:])
                measured[width] = json.loads(found.group(1))
        for width, sizes in measured.items():
            self.assertEqual(len(sizes["w"]), 4)
            self.assertGreaterEqual(min(sizes["w"]), 140, (width, sizes))
            self.assertEqual(len(sizes["s"]), 4)
        self.assertLess(max(measured[1280]["s"]), 500, measured)


class OverviewTests(unittest.TestCase):
    @unittest.skipUnless(CHROME.is_file(), "Google Chrome is not installed")
    def test_both_tabs_draw_the_overview_with_live_numbers_and_their_own_arrows(self):
        import subprocess
        rows = [{"at": "2026-11-28T12:00:00", "judge": "outside", "seconds": 1.5, "judge_seconds": 0.4, "offered": 12,
                 "chosen": ["skill:a"]},
                {"at": "2026-11-28T12:01:00", "judge": "outside", "seconds": 1.5, "judge_seconds": 0.4, "offered": 14,
                 "chosen": []},
                {"at": "2026-11-28T12:02:00", "judge": "local", "seconds": 1.5, "offered": 13, "chosen": ["skill:b"]}]
        page = judge_page(rows)
        data = json.loads(page.split("const D = ", 1)[1].split(", W = ", 1)[0])
        data["nodes"] = [{"id": f"talk:a/{i}", "type": "talk", "name": "t", "degree": 1} for i in range(4)] + [
            {"id": "record:a/r", "type": "record", "name": "r", "degree": 1},
            {"id": "skill:s", "type": "skill", "name": "s", "degree": 1}, {"id": "rule:u", "type": "rule", "name": "u", "degree": 1}]
        data["ran"] = [{"model": "claude-opus-5-5", "c": 3}]
        page = page.split("const D = ", 1)[0] + "const D = " + view.script_json(data) + ", W = " + page.split(", W = ", 1)[1]
        probe = ("<script>addEventListener('load',()=>{const o=[...document.querySelectorAll('svg[role=img]')].map(s=>({"
                 "t:s.textContent,ids:[...s.querySelectorAll('marker')].map(m=>m.id),"
                 "refs:[...new Set([...s.querySelectorAll('[marker-end]')].map(e=>e.getAttribute('marker-end')))],"
                 "ends:[...s.querySelectorAll('[marker-end]')].map(e=>e.getAttribute('d').split('M').length-1),"
                 "w:Math.round(s.getBoundingClientRect().width)}));"
                 "document.title='W'+JSON.stringify(o);});</script>")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "judge.html"
            path.write_text(page.replace("</body>", probe + "</body>"), encoding="utf-8")
            result = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--window-size=390,1200",
                                     "--virtual-time-budget=3000", "--dump-dom", path.as_uri()],
                                    capture_output=True, text=True, timeout=120)
        found = re.search(r"<title>W(\[.*?\])</title>", result.stdout)
        self.assertIsNotNone(found, result.stderr[-500:])
        svgs = json.loads(found.group(1))
        self.assertEqual(len(svgs), 2)
        self.assertEqual([s["ids"] for s in svgs], [["ah-judge"], ["ah-models"]])
        self.assertEqual([s["refs"] for s in svgs], [["url(#ah-judge)"], ["url(#ah-models)"]])
        for label in ("대화 메모4", "작업 기록1", "스킬 · 규칙2", "프롬프트3", "그래프 DB10", "단어로 후보 13개", "Jev 판단0.40s",
                      "붙인 비율67%", "claude-opus-5-5"):
            self.assertIn(label, re.sub(r"\n+", "", svgs[0]["t"]))
        self.assertGreaterEqual(svgs[0]["w"], 760)
        self.assertEqual(sorted(svgs[0]["ends"]), [1] * 6 + [4])


    def test_counts_read_unknown_when_the_graph_server_is_down(self):
        source = view.PAGE[view.PAGE.index("function overview(tag)"):view.PAGE.index("function judgeTab()")]
        self.assertIn("count = t => up ?", source)
        self.assertIn("up ? count('skill') + count('rule') : '-'", source)


class LayoutTests(unittest.TestCase):
    def test_the_graph_layout_stays_bounded_on_a_dense_graph(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        script = ("let heat = 1, drag = null;\n"
                  "const nodes = [];\n"
                  "for (let i = 0; i < 300; i++) nodes.push({id: 'n' + i, x: Math.random() * 900 - 450, y: Math.random() * 600 - 300, vx: 0, vy: 0, r: 4, i});\n"
                  "const byId = {}; nodes.forEach(n => byId[n.id] = n);\n"
                  "const links = []; for (let i = 1; i < 300; i++) links.push({a: nodes[0], b: nodes[i], k: 'x'});\n"
                  "for (let i = 0; i < 600; i++) links.push({a: nodes[i % 300], b: nodes[(i * 7 + 3) % 300], k: 'x'});\n"
                  + layout_step_source() +
                  "for (let i = 0; i < 600; i++) step();\n"
                  "const worst = Math.max(...nodes.map(n => Math.max(Math.abs(n.x), Math.abs(n.y))));\n"
                  "console.log(nodes.every(n => isFinite(n.x) && isFinite(n.y)) ? worst : 'nonfinite');\n")
        result = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(result.stdout.strip(), "nonfinite")
        self.assertLess(float(result.stdout.strip()), 5000)


class LoadTests(unittest.TestCase):
    @unittest.skipUnless(CHROME.is_file(), "Google Chrome is not installed")
    def test_a_large_graph_shows_at_once_and_keeps_its_layout_for_the_next_load(self):
        import subprocess
        page = judge_page([]).replace("open('judge');", "open('graph');")
        data = json.loads(page.split("const D = ", 1)[1].split(", W = ", 1)[0])
        data["nodes"] = [{"id": f"task:t{i}", "type": "task", "name": f"t{i}", "degree": 2} for i in range(4000)]
        data["links"] = [{"s": f"task:t{i}", "t": f"task:t{(i * 7 + 1) % 4000}", "k": "x"} for i in range(8000)]
        page = page.split("const D = ", 1)[0] + "const D = " + view.script_json(data) + ", W = " + page.split(", W = ", 1)[1]
        probe = ("<script>const T=performance.now();addEventListener('load',()=>setTimeout(()=>{let k=0;try{k=Object.keys(JSON.parse("
                 "localStorage.getItem('registry-layout')||'{}')).length}catch(e){}document.title='W'+JSON.stringify({t:Math.round(T),k});},15000));</script>")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "graph.html"
            path.write_text(page.replace("<script>\n(() => {", FRAMES + "<script>\n(() => {", 1).replace("</body>", probe + "</body>"), encoding="utf-8")
            result = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", f"--user-data-dir={folder}/profile",
                                     "--window-size=1280,900", "--virtual-time-budget=30000", "--dump-dom", path.as_uri()],
                                    capture_output=True, text=True, timeout=180)
        found = re.search(r"<title>W(\{.*?\})</title>", result.stdout)
        self.assertIsNotNone(found, result.stderr[-500:])
        got = json.loads(found.group(1))
        self.assertLess(got["t"], 1000, got)
        self.assertEqual(got["k"], 4000, got)

    @unittest.skipUnless(CHROME.is_file(), "Google Chrome is not installed")
    def test_new_nodes_start_next_to_a_linked_node_and_a_broken_saved_layout_is_ignored(self):
        import subprocess
        page = judge_page([]).replace("open('judge');", "open('graph');")
        data = json.loads(page.split("const D = ", 1)[1].split(", W = ", 1)[0])
        data["nodes"] = [{"id": f"task:t{i}", "type": "task", "name": f"t{i}", "degree": 1} for i in range(400)]
        data["links"] = [{"s": f"task:t{i}", "t": f"task:t{i + 200}", "k": "x"} for i in range(200)]
        page = page.split("const D = ", 1)[0] + "const D = " + view.script_json(data) + ", W = " + page.split(", W = ", 1)[1]
        seed = {f"task:t{i}": {"x": 3000 + (i % 20) * 40, "y": 3000 + (i // 20) * 40} for i in range(390)}
        probe = ("<script>addEventListener('load',()=>setTimeout(()=>{const L=JSON.parse(localStorage.getItem('registry-layout')||'{}');"
                 "const far=[];for(let i=390;i<400;i++){const a=L['task:t'+i],b=L['task:t'+(i-200)];far.push(a&&b?Math.round(Math.hypot(a.x-b.x,a.y-b.y)):-1);}"
                 "document.title='W'+JSON.stringify({far,k:Object.keys(L).length});},15000));</script>")
        got = {}
        for name, stored in (("seeded", json.dumps(seed)), ("broken", "null")):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "graph.html"
                pre = FRAMES + f"<script>localStorage.setItem('registry-layout', {json.dumps(stored)});</script>"
                path.write_text(page.replace("<script>\n(() => {", pre + "<script>\n(() => {", 1).replace("</body>", probe + "</body>"),
                                encoding="utf-8")
                result = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", f"--user-data-dir={folder}/profile",
                                         "--window-size=1280,900", "--virtual-time-budget=30000", "--dump-dom", path.as_uri()],
                                        capture_output=True, text=True, timeout=180)
            found = re.search(r"<title>W(\{.*?\})</title>", result.stdout)
            self.assertIsNotNone(found, (name, result.stderr[-500:]))
            got[name] = json.loads(found.group(1))
        self.assertEqual(got["seeded"]["k"], 400, got)
        self.assertTrue(all(0 <= d < 400 for d in got["seeded"]["far"]), got)
        self.assertEqual(got["broken"]["k"], 400, got)

    @unittest.skipUnless(CHROME.is_file(), "Google Chrome is not installed")
    def test_a_graph_with_a_saved_layout_does_no_layout_work_and_stops_its_frame_loop(self):
        import subprocess
        page = judge_page([]).replace("open('judge');", "open('graph');")
        data = json.loads(page.split("const D = ", 1)[1].split(", W = ", 1)[0])
        data["nodes"] = [{"id": f"task:t{i}", "type": "task", "name": f"t{i}", "degree": 1} for i in range(400)]
        data["links"] = [{"s": f"task:t{i}", "t": f"task:t{i + 200}", "k": "x"} for i in range(200)]
        page = page.split("const D = ", 1)[0] + "const D = " + view.script_json(data) + ", W = " + page.split(", W = ", 1)[1]
        seed = {f"task:t{i}": {"x": (i % 20) * 40 - 400, "y": (i // 20) * 40 - 400} for i in range(400)}
        frames = "<script>window.frameCount = 0; window.requestAnimationFrame = f => { window.frameCount++; return setTimeout(() => f(performance.now()), 16); };</script>"
        probe = ("<script>addEventListener('load',()=>setTimeout(()=>{const before=window.frameCount;"
                 "dispatchEvent(new Event('pagehide'));const L=JSON.parse(localStorage.getItem('registry-layout')||'{}');"
                 "document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true}));"
                 "setTimeout(()=>{document.title='W'+JSON.stringify({frames:before,woke:window.frameCount-before,"
                 "same:Object.keys(L).length===400&&L['task:t399'].x===360&&L['task:t399'].y===360,"
                 "ink:document.getElementById('cv').getContext('2d').getImageData(0,0,2560,1800).data.some(v=>v>0)});},500);},15000));</script>")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "graph.html"
            pre = frames + f"<script>localStorage.setItem('registry-layout', {json.dumps(json.dumps(seed))});</script>"
            path.write_text(page.replace("<script>\n(() => {", pre + "<script>\n(() => {", 1).replace("</body>", probe + "</body>"), encoding="utf-8")
            result = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", f"--user-data-dir={folder}/profile",
                                     "--window-size=1280,900", "--virtual-time-budget=30000", "--dump-dom", path.as_uri()],
                                    capture_output=True, text=True, timeout=180)
        found = re.search(r"<title>W(\{.*?\})</title>", result.stdout)
        self.assertIsNotNone(found, result.stderr[-500:])
        got = json.loads(found.group(1))
        self.assertLess(got["frames"], 10, got)
        self.assertTrue(got["same"], got)
        self.assertTrue(got["ink"], got)
        self.assertGreaterEqual(got["woke"], 1, got)
        self.assertLess(got["woke"], 5, got)

    def test_the_search_match_is_worked_out_once_per_change_and_labels_are_capped(self):
        source = view.PAGE[view.PAGE.index("function draw()"):view.PAGE.index("function loop()")]
        self.assertNotIn("toLowerCase().includes(query)", source)
        self.assertIn("labels.length = LABELS", source)
        self.assertIn("const m = n.r * 2.4 + 100 / view.k; if (n.x < x0 - m || n.x > x1 + m || n.y < y0 - m || n.y > y1 + m) continue;", source)
        self.assertIn("query = e.target.value.trim().toLowerCase(); seek(); }", view.PAGE)

    def test_a_resize_redraws_the_canvas(self):
        source = view.PAGE[view.PAGE.index("function size()"):view.PAGE.index("function draw()")]
        self.assertIn("last = ''", source)

    @unittest.skipUnless(CHROME.is_file(), "Google Chrome is not installed")
    def test_the_tokens_link_shows_only_when_the_page_exists(self):
        import functools
        import http.server
        import subprocess
        import threading
        seen = []
        for present in (False, True):
            with tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "registry.html").write_text(judge_page([]), encoding="utf-8")
                if present:
                    (Path(folder) / "tokens.html").write_text("<p>t</p>", encoding="utf-8")
                quiet = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *args: None})
                handler = functools.partial(quiet, directory=folder)
                server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    result = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", f"--user-data-dir={folder}/profile",
                                             "--virtual-time-budget=5000", "--dump-dom",
                                             f"http://127.0.0.1:{server.server_address[1]}/registry.html"],
                                            capture_output=True, text=True, timeout=120)
                finally:
                    server.shutdown()
                    server.server_close()
            found = re.search(r'<a href="tokens.html" id="tokens"( hidden="")?>', result.stdout)
            self.assertIsNotNone(found, result.stderr[-300:])
            seen.append(found.group(1) is None)
        self.assertEqual(seen, [False, True])

    def test_the_page_reloads_only_when_the_file_changed(self):
        self.assertIn("changed().then(c => { if (c) { keep(); location.reload(); } })", view.PAGE)
        self.assertNotIn("!query) location.reload()", view.PAGE)


class OfflineTests(unittest.TestCase):
    def test_decisions_keep_ids_and_times_only_and_tolerate_junk(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = [{"at": "2026-11-19T10:00:00", "judge": "outside", "seconds": 1.2, "judge_seconds": 0.8,
                     "offered": 4, "chosen": ["skill:a"], "prompt": "SECRET PROMPT"},
                    {"at": "2026-11-19T10:01:00", "judge": "local after judge failure", "seconds": "x", "offered": "y",
                     "chosen": "z"}, "junk", [1]]
            (Path(folder) / "hook.jsonl").write_text("\n".join(json.dumps(row) for row in rows) + "\n{\n", encoding="utf-8")
            data = view.decisions(folder)
        self.assertEqual(data["total"], 2)
        self.assertNotIn("SECRET", json.dumps(data))
        self.assertEqual(data["rows"][1]["judge_seconds"], 0.8)
        self.assertEqual((data["rows"][0]["seconds"], data["rows"][0]["offered"], data["rows"][0]["chosen"]), (None, 0, []))
        self.assertEqual(data["days"], [("2026-11-19", {"outside": 1, "local": 1})])
        self.assertEqual(view.decisions(None)["total"], 0)

    def test_decisions_carry_the_top_candidate_and_the_sync_log(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "hook.jsonl").write_text(json.dumps({"at": "2026-11-28T10:00:00", "judge": "outside", "offered": 9,
                                                                 "top": "talk:game/x", "top_score": 30.5,
                                                                 "chosen": ["skill:a", "skill:a"]}) + "\n", encoding="utf-8")
            (Path(folder) / "sync.jsonl").write_text(
                json.dumps({"at": "2026-11-28T10:00:01", "seconds": 2.1, "changed": 5, "removed": 0, "held": 0,
                            "skipped": 0}) + "\njunk\n" + json.dumps({"at": "2026-11-28T10:05:00", "changed": "x"}) + "\n",
                encoding="utf-8")
            data = view.decisions(folder)
        self.assertEqual((data["rows"][0]["top"], data["rows"][0]["top_score"]), ("talk:game/x", 30.5))
        self.assertEqual(data["picks"], [("skill:a", 2)])
        self.assertEqual([(s["at"], s["changed"]) for s in data["syncs"]],
                         [("2026-11-28T10:05:00", 0), ("2026-11-28T10:00:01", 5)])

    def test_rule_text_comes_from_the_model_selection_section(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "CLAUDE.md").write_text("# x\n\n## Model selection\n\nUse the lightest.\n\n## Other\n\nno\n")
            self.assertEqual(view.rule_text({"user": folder}), "Use the lightest.")
            (Path(folder) / "CLAUDE.md").write_text("## Model selection\nUse the lightest.\n# Credentials\napi_key=SECRET\n")
            self.assertEqual(view.rule_text({"user": folder}), "Use the lightest.")
            self.assertEqual(view.rule_text({"user": str(Path(folder) / "missing")}), "")
        self.assertEqual(view.rule_text({}), "")

    def test_a_server_that_does_not_answer_is_reported_without_a_password(self):
        store = mock.Mock()
        store.run.side_effect = graph.StoreError("down")
        with mock.patch.dict(os.environ, {"HARNESS_NEO4J_PASSWORD": "hunter2"}):
            info = view.server(store)
        self.assertFalse(info["up"])
        self.assertNotIn("hunter2", json.dumps(info))
        self.assertEqual(info["password_from"], "HARNESS_NEO4J_PASSWORD")

    def test_embedded_json_cannot_end_or_bend_the_script(self):
        text = view.script_json({"x": "</script><!--<script>&\u2028", "rank": "<img src=x onerror=alert(1)>"})
        self.assertNotIn("<", text)
        self.assertNotIn(">", text)
        self.assertNotIn("&", text)
        self.assertEqual(json.loads(text)["x"], "</script><!--<script>&\u2028")
        self.assertIn("esc(W.fallback) + ' ' + esc(p.rank)", view.PAGE)


@unittest.skipUnless(LIVE, "set HARNESS_NEO4J_TEST=1 with a local graph server to run")
class LiveTests(unittest.TestCase):
    def test_page_is_written_with_every_tab_and_no_password(self):
        import test_registry_scan as fixtures
        import registry
        fixture = fixtures.ScanTests("test_glossary")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        config = Path(fixture.tmp.name) / "registry.json"
        fixtures.write(config, fixture.config)
        store = graph.connect("Ztest")
        graph.drop(store)
        self.addCleanup(graph.drop, store)
        registry.refresh(store, str(config))
        with tempfile.TemporaryDirectory() as out, mock.patch.dict(os.environ, {"HARNESS_NEO4J_PASSWORD": graph.password()}):
            page = view.build(str(config), None, "ko", "Ztest")
            path = view.write(page, out)
            text = path.read_text(encoding="utf-8")
        self.assertNotIn(graph.password(), text)
        data = json.loads(text.split("const D = ", 1)[1].split(", W = ", 1)[0])
        self.assertTrue(data["server"]["up"])
        self.assertIn("skill:store-release", [node["id"] for node in data["nodes"]])
        self.assertEqual(data["hidden"], ["commit", "asset", "source", "license"])


if __name__ == "__main__":
    unittest.main()
