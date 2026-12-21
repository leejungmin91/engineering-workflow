import importlib.util
import json
import os
import shutil
import time
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/board.py"
SPEC = importlib.util.spec_from_file_location("board", SCRIPT)
board = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(board)


def task(id, status="todo", after=None, title=None, owner=None):
    item = {"id": id, "title": title or f"task {id}", "status": status, "after": after or []}
    if owner:
        item["owner"] = owner
    return item


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve() / "app"
        self.home = Path(self.tmp.name).resolve() / "boards"
        (self.root / ".harness").mkdir(parents=True)
        self.path = self.root / ".harness" / "board.json"
        patch = mock.patch.dict(os.environ, {"HARNESS_BOARD_HOME": str(self.home), "HARNESS_BOARD_OPEN": "0",
                                             "CLAUDE_PROJECT_DIR": str(self.root)})
        patch.start()
        self.addCleanup(patch.stop)
        budget = mock.patch.object(board, "_history", [])
        budget.start()
        self.addCleanup(budget.stop)
        self.addCleanup(self.tmp.cleanup)

    def save(self, tasks, **extra):
        self.path.write_text(json.dumps({"title": "Demo", "tasks": tasks, **extra}), encoding="utf-8")

    def page(self):
        return board.publish(self.path).read_text(encoding="utf-8")


class BoardTests(Case):
    def test_progress_counts_done_tasks(self):
        self.save([task("a", "done"), task("b", "doing"), task("c"), task("d", "done")])
        content = self.page()
        self.assertIn(">50%<", content)
        self.assertIn("2 of 4 tasks done", content)
        self.assertIn('aria-valuenow="50"', content)

    def test_progress_reaches_100_only_when_everything_is_done(self):
        self.save([task(f"t{n}", "done") for n in range(199)] + [task("last")])
        self.assertIn(">99%<", self.page())

    def test_every_text_field_is_escaped_on_both_pages(self):
        mark = "<script>alert(1)</script>"
        self.root = self.root.parent / "a&b"
        (self.root / ".harness").mkdir(parents=True)
        self.path = self.root / ".harness" / "board.json"
        self.path.write_text(json.dumps({
            "title": f"title {mark}",
            "tasks": [{"id": "a", "title": f"t {mark}", "status": "todo", "owner": f"o {mark}", "note": f"n {mark}"},
                      {"id": "b", "title": "plain", "after": ["a"]}],
            "decisions": [{"ask": f"ask {mark}", "look": f"look {mark}", "default": f"default {mark}"}]}),
            encoding="utf-8")
        content = self.page()
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        for output in (content, listing):
            self.assertNotIn(mark, output)
            self.assertNotIn("a&b", output)
            self.assertIn("a&amp;b", output)
        for field in ("title", "t", "o", "n", "ask", "look", "default"):
            self.assertIn(f"{field} &lt;script&gt;alert(1)&lt;/script&gt;", content)
        self.assertIn("title &lt;script&gt;", listing)

    def test_decisions_come_from_the_board_and_working_file(self):
        self.save([task("a")], decisions=[{"ask": "Pick a store", "look": "docs/a.md", "default": "none"}])
        (self.root / "WORKING.md").write_text(
            "# Who\n\n## Waiting for the user (parked)\n\n- Approve the icon\n- None\n(none)\n```\n- in a fence\n```\n"
            "\n## Sessions\n\n- not this\n", encoding="utf-8")
        content = self.page()
        self.assertIn("Pick a store", content)
        self.assertIn("Approve the icon", content)
        self.assertNotIn("not this", content)
        self.assertNotIn("in a fence", content)
        self.assertEqual(content.count('class="decision"'), 2)

    def test_working_file_bullets_keep_their_wrapped_lines_and_can_be_left_out(self):
        (self.root / "WORKING.md").write_text(
            "## Waiting for the user\n\n- Pick the ground sample:\n  all, some, or none.\n  ```text\n  example only\n  ~~~\n  ```\n"
            "- Second\n", encoding="utf-8")
        self.save([task("a")])
        content = self.page()
        self.assertIn("Pick the ground sample: all, some, or none.</", content)
        self.assertNotIn("example only", content)
        self.assertEqual(content.count('class="decision"'), 2)
        self.save([task("a")], working_decisions=False)
        self.assertEqual(self.page().count('class="decision"'), 0)
        self.save([task("a")], working_decisions="no")
        with self.assertRaises(ValueError):
            board.load(self.root / ".harness" / "board.json")

    def test_a_task_in_progress_spins_and_a_dead_runner_is_shown_as_stalled(self):
        self.save([task("a", "doing"), task("b", "todo")])
        content = self.page()
        self.assertIn('<span class="spin" aria-hidden="true"></span>', content)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        marker = self.root / ".git" / "run_queue.doing"
        marker.write_text(json.dumps({"task": "a", "pid": 999999, "board": str(self.path.resolve())}), encoding="utf-8")
        if os.name != "nt":
            content = self.page()
            self.assertNotIn('<span class="spin" aria-hidden="true"></span>', content)
            self.assertIn('class="chip bad"', content)
        other = self.root / ".harness" / "other.json"
        other.write_text(self.path.read_text(encoding="utf-8"), encoding="utf-8")
        marker.write_text(json.dumps({"task": "a", "pid": 999999, "board": str(self.path.resolve())}), encoding="utf-8")
        if os.name != "nt":
            self.assertIn('<span class="spin" aria-hidden="true"></span>', board.publish(other).read_text(encoding="utf-8"))
        marker.write_text(json.dumps({"task": "a", "pid": 999999, "board": "/elsewhere/board.json"}), encoding="utf-8")
        if os.name != "nt":
            self.assertIn('<span class="spin" aria-hidden="true"></span>', self.page())
        marker.write_text(json.dumps({"task": "a", "pid": os.getpid(), "board": str(self.path.resolve())}), encoding="utf-8")
        self.assertIn('<span class="spin" aria-hidden="true"></span>', self.page())

    def test_drafts_put_the_chosen_folder_first_and_keep_outside_folders_out(self):
        self.save([task("a")])
        final = self.root / "docs" / "art" / "zz_final"
        old = self.root / "docs" / "art" / "aa_old"
        final.mkdir(parents=True)
        old.mkdir(parents=True)
        (final / "g2.png").write_bytes(b"\x89PNG final")
        (old / "old.png").write_bytes(b"\x89PNG old")
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "leak.png").write_bytes(b"\x89PNG leak")
        (self.path.parent / "drafts.json").write_text(
            json.dumps({"folders": ["docs/art", "../outside"], "chosen": ["docs/art/zz_final"]}), encoding="utf-8")
        board.publish(self.path)
        name = board.slug(self.root.resolve())
        drafts = (self.home / f"{name}-drafts.html").read_text(encoding="utf-8")
        archived = board.LABELS["en"]["archived"]
        self.assertLess(drafts.index("docs/art/zz_final"), drafts.index(archived))
        self.assertGreater(drafts.index("docs/art/aa_old"), drafts.index(archived))
        self.assertIn("drafts-assets/", drafts)
        self.assertNotIn("leak.png", drafts)
        self.assertNotIn("../outside", drafts)
        self.assertIn(f"{name}-drafts.html", (self.home / "index.html").read_text(encoding="utf-8"))
        other_root = self.root.parent / "second"
        (other_root / ".harness").mkdir(parents=True)
        (other_root / ".harness" / "board.json").write_text(json.dumps({"title": "Second", "tasks": [task("b")]}), encoding="utf-8")
        os.utime(self.path, (time.time() + 60, time.time() + 60))
        board.publish(other_root / ".harness" / "board.json")
        self.assertIn(f"{name}-drafts.html", (self.home / "index.html").read_text(encoding="utf-8"))

    def test_a_board_gets_its_drafts_page_when_another_board_refreshes_it(self):
        self.save([task("a")])
        board.publish(self.path)
        name = board.slug(self.root.resolve())
        folder = self.root / "docs" / "art" / "zz_final"
        folder.mkdir(parents=True)
        (folder / "g2.png").write_bytes(b"\x89PNG final")
        (self.path.parent / "drafts.json").write_text(
            json.dumps({"folders": ["docs/art"], "chosen": ["docs/art/zz_final"]}), encoding="utf-8")
        other_root = self.root.parent / "second"
        (other_root / ".harness").mkdir(parents=True)
        (other_root / ".harness" / "board.json").write_text(json.dumps({"title": "Second", "tasks": [task("b")]}), encoding="utf-8")
        os.utime(self.path, (time.time() + 60, time.time() + 60))
        board.publish(other_root / ".harness" / "board.json")
        self.assertTrue((self.home / f"{name}-drafts.html").is_file())
        self.assertIn(f"{name}-drafts.html", (self.home / "index.html").read_text(encoding="utf-8"))

    def test_drafts_paths_are_normalised_and_a_broken_drafts_file_stays_on_its_board(self):
        self.save([task("a")])
        final = self.root / "docs" / "art" / "final"
        final.mkdir(parents=True)
        (final / "g2.png").write_bytes(b"\x89PNG final")
        (self.path.parent / "drafts.json").write_text(
            json.dumps({"folders": ["docs/art"], "chosen": ["./docs/art/final/"]}), encoding="utf-8")
        board.publish(self.path)
        name = board.slug(self.root.resolve())
        drafts = (self.home / f"{name}-drafts.html").read_text(encoding="utf-8")
        self.assertLess(drafts.index("docs/art/final"), drafts.index(board.LABELS["en"]["archived"]))
        (self.path.parent / "drafts.json").write_text("{", encoding="utf-8")
        other_root = self.root.parent / "second"
        (other_root / ".harness").mkdir(parents=True)
        (other_root / ".harness" / "board.json").write_text(json.dumps({"title": "Second", "tasks": [task("b")]}), encoding="utf-8")
        os.utime(self.path, (time.time() + 60, time.time() + 60))
        board.publish(other_root / ".harness" / "board.json")
        index = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertNotIn(board.LABELS["en"]["broken"], index)
        self.assertIn(f"{name}-drafts.html", index)

    def test_changing_only_the_drafts_file_refreshes_the_other_board_too(self):
        self.save([task("a")])
        first = self.root / "docs" / "art" / "first"
        final = self.root / "docs" / "art" / "final"
        first.mkdir(parents=True)
        final.mkdir(parents=True)
        (first / "a.png").write_bytes(b"\x89PNG a")
        (final / "b.png").write_bytes(b"\x89PNG b")
        (self.path.parent / "drafts.json").write_text(json.dumps({"folders": ["docs/art"], "chosen": ["docs/art/first"]}), encoding="utf-8")
        board.publish(self.path)
        name = board.slug(self.root.resolve())
        (self.path.parent / "drafts.json").write_text(json.dumps({"folders": ["docs/art"], "chosen": ["docs/art/../art/final"]}), encoding="utf-8")
        other_root = self.root.parent / "second"
        (other_root / ".harness").mkdir(parents=True)
        (other_root / ".harness" / "board.json").write_text(json.dumps({"title": "Second", "tasks": [task("b")]}), encoding="utf-8")
        os.utime(self.path.parent / "drafts.json", (time.time() + 60, time.time() + 60))
        board.publish(other_root / ".harness" / "board.json")
        drafts = (self.home / f"{name}-drafts.html").read_text(encoding="utf-8")
        self.assertLess(drafts.index("docs/art/final"), drafts.index(board.LABELS["en"]["archived"]))

    def test_removing_the_drafts_file_removes_the_link_on_the_next_refresh(self):
        self.save([task("a")])
        final = self.root / "docs" / "art" / "final"
        final.mkdir(parents=True)
        (final / "b.png").write_bytes(b"\x89PNG b")
        (self.path.parent / "drafts.json").write_text(json.dumps({"folders": ["docs/art/../art"], "chosen": ["docs/art/final"]}), encoding="utf-8")
        board.publish(self.path)
        name = board.slug(self.root.resolve())
        drafts = (self.home / f"{name}-drafts.html").read_text(encoding="utf-8")
        self.assertLess(drafts.index("docs/art/final"), drafts.index(board.LABELS["en"]["archived"]))
        (self.root / "docs" / "alias").symlink_to(final, target_is_directory=True)
        (self.path.parent / "drafts.json").write_text(json.dumps({"folders": ["docs/art/../art", "docs/alias"], "chosen": ["docs/alias"]}), encoding="utf-8")
        board.publish(self.path)
        drafts = (self.home / f"{name}-drafts.html").read_text(encoding="utf-8")
        self.assertLess(drafts.index("docs/art/final"), drafts.index(board.LABELS["en"]["archived"]))
        (self.path.parent / "drafts.json").unlink()
        other_root = self.root.parent / "second"
        (other_root / ".harness").mkdir(parents=True)
        (other_root / ".harness" / "board.json").write_text(json.dumps({"title": "Second", "tasks": [task("b")]}), encoding="utf-8")
        board.publish(other_root / ".harness" / "board.json")
        self.assertNotIn(f"{name}-drafts.html", (self.home / "index.html").read_text(encoding="utf-8"))

    def test_a_symlink_loop_or_a_linked_chosen_folder_never_breaks_the_board(self):
        self.save([task("a")])
        vault = self.root / "docs" / "vault" / "final"
        vault.mkdir(parents=True)
        (vault / "b.png").write_bytes(b"\x89PNG b")
        (self.root / "docs" / "art").mkdir(parents=True)
        (self.root / "docs" / "art" / "loop").symlink_to(self.root / "docs" / "art" / "loop")
        (self.root / "docs" / "linked").symlink_to(vault, target_is_directory=True)
        (self.path.parent / "drafts.json").write_text(
            json.dumps({"folders": ["docs/art", "docs/art/loop"], "chosen": ["docs/linked"]}), encoding="utf-8")
        board.publish(self.path)
        name = board.slug(self.root.resolve())
        drafts = (self.home / f"{name}-drafts.html").read_text(encoding="utf-8")
        self.assertLess(drafts.index("docs/vault/final"), drafts.index(board.LABELS["en"]["archived"]))
        self.assertIn(f"{name}-drafts.html", (self.home / "index.html").read_text(encoding="utf-8"))

    def test_a_folder_listed_twice_is_shown_once(self):
        self.save([task("a")])
        old = self.root / "docs" / "art" / "old"
        old.mkdir(parents=True)
        (old / "c.png").write_bytes(b"\x89PNG c")
        (self.path.parent / "drafts.json").write_text(
            json.dumps({"folders": ["docs/art", "docs/art/old"], "chosen": []}), encoding="utf-8")
        board.publish(self.path)
        name = board.slug(self.root.resolve())
        drafts = (self.home / f"{name}-drafts.html").read_text(encoding="utf-8")
        self.assertEqual(drafts.count("<summary>docs/art/old"), 1)

    def test_decided_and_marked_resolved_asks_are_not_shown_as_waiting(self):
        self.save([task("a")])
        (self.root / "WORKING.md").write_text(
            "## Waiting for the user (parked decisions)\n\n"
            "- **Decided 2026-11-21 (the user: ok):** the bridge is settled.\n"
            "- The storage size is open: 40 or 60 places. Default: 40.\n"
            "- ~~The old look question~~ answered.\n"
            "- The shelter's roof is open [resolved] nothing to do.\n"
            "- The bag's row count is open. Default: as built.\n", encoding="utf-8")
        asks = [item["ask"] for item in board.working_decisions(self.root)]
        self.assertEqual(asks, ["The storage size is open: 40 or 60 places. Default: 40.",
                                "The bag's row count is open. Default: as built."])

    def test_board_decisions_marked_resolved_are_left_out(self):
        self.save([task("a")], decisions=[
            {"ask": "Settled already", "resolved": True},
            {"ask": "[resolved] Also settled"},
            {"ask": "  ~~Struck question~~"},
            {"ask": "Still open"}])
        content = self.page()
        self.assertIn("Still open", content)
        self.assertNotIn("Settled already", content)
        self.assertNotIn("Also settled", content)
        self.assertNotIn("Struck question", content)

    def test_the_dashboard_waiting_list_ignores_headings_and_items_inside_fences(self):
        self.save([task("a")])
        (self.root / "WORKING.md").write_text(
            "## Waiting for the user (parked decisions)\n\n"
            "```md\n## Example\n- An example inside the fence\n```python\n- Still inside\n```\n\n"
            "- The real open question\n  continues here.\n\n## Notes\n\n- Not waiting\n", encoding="utf-8")
        asks = [item["ask"] for item in board.working_decisions(self.root)]
        self.assertEqual(asks, ["The real open question continues here."])

    def test_a_decision_title_leads_and_codes_and_paths_sit_in_the_details(self):
        self.save([task("a")], lang="ko", decisions=[{
            "title": "가마 모습, 이대로 써도 될까요?", "ask": "고르신 돌 화덕을 가마로 넣었어요.",
            "default": "지금 모습 그대로 둬요.", "look": "docs/gallery/91_kiln/", "detail": "R2-06c"}])
        card = self.page().split('class="decision"')[1]
        words = board.LABELS["ko"]
        self.assertLess(card.index("가마 모습, 이대로 써도 될까요?"), card.index("고르신 돌 화덕을"))
        self.assertLess(card.index(words["default"]), card.index('class="detail"'))
        details = card[card.index('class="detail"'):]
        self.assertIn("R2-06c", details)
        self.assertIn("docs/gallery/91_kiln/", details)
        self.assertNotIn("R2-06c", card[:card.index('class="detail"')])

    def test_an_older_installed_copy_hands_over_to_the_newest_one(self):
        cache = Path(self.tmp.name) / "cache" / "market" / "engineering-workflow"
        rel = Path("skills") / "engineering-workflow" / "scripts" / "board.py"
        old = cache / "0.6.9" / rel
        new = cache / "0.6.40" / rel
        old.parent.mkdir(parents=True)
        new.parent.mkdir(parents=True)
        old.write_text(Path(board.__file__).read_text(encoding="utf-8"), encoding="utf-8")
        new.write_text("import sys\nprint('newest', *sys.argv[1:])\n", encoding="utf-8")
        env = {key: value for key, value in os.environ.items() if key != "HARNESS_BOARD_NEWEST"}
        result = subprocess.run([sys.executable, str(old), "render", "x"], capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(result.stdout.strip(), "newest render x")

    def test_the_overview_names_two_tasks_in_progress_and_counts_the_rest(self):
        self.save([dict(task(name), status="doing") for name in "abcd"], lang="ko")
        loaded = board.load(self.path)
        entry = board.summary(loaded, self.root, self.path, "x", "", 0)
        self.assertEqual(entry["focus"].count(board.MARKS["doing"]), 2)
        self.assertIn("외 2개", entry["focus"])

    def test_tasks_are_grouped_by_state_with_what_is_next(self):
        self.save([task("a", "done"), task("b", "doing"), task("c", after=["b"]), task("d", after=["a"]),
                   task("e", "blocked"), task("f", after=["e"])])
        content = self.page()
        now = content[content.index("<div class=\"top\">"):content.index("id=\"decisions\"")]
        self.assertIn("task b", now.split("<h2>Next</h2>")[0])
        self.assertIn("task d", now.split("<h2>Next</h2>")[1])
        self.assertNotIn("task c", now)
        groups = content[content.index("<h2>Tasks</h2>"):]
        self.assertLess(groups.index("task b"), groups.index("task e"))
        self.assertLess(groups.index("task e"), groups.index("task c"))
        self.assertIn('<details class="fold" id="done">', groups)
        self.assertIn('b after</span>', groups)
        self.assertIn('class="chip bad"', content)
        self.save([task("a", "done"), task("c", after=["b"]), task("b", after=["a"]), task("z", after=["c"])])
        top = self.page().split("<h2>Next</h2>")[1].split("</div>")[0]
        self.assertIn("task b", top)
        self.save([task("c", "todo", after=["b"]), task("b", "doing")])
        top = self.page().split("<h2>Next</h2>")[1].split("</div>")[0]
        self.assertIn("task c", top)
        self.assertIn("b after", top)

    def test_owner_filter_appears_only_with_two_owners_and_records_are_listed(self):
        self.save([task("a", owner="build"), task("b", owner="build")])
        self.assertNotIn('class="filters"', self.page())
        self.save([task("a", owner="build"), task("b", owner="planner"), task("c", "done", owner="old")])
        content = self.page()
        self.assertIn('data-owner="planner"', content)
        self.assertNotIn('<button data-owner="old"', content)
        self.assertIn(".row[hidden]{display:none}", content)
        self.assertIn('.filters button[data-owner="${CSS.escape(saved.owner)}"]', content)
        noted = dict(task("a", owner="build"), note="first note")
        self.save([noted, task("b", owner="planner")])
        self.assertIn('<details id="note-a">', self.page())
        self.save([dict(task("x"), note="x note"), noted, task("b", owner="planner")])
        content = self.page()
        self.assertIn('<details id="note-a"><summary>first note', content)
        self.assertIn('<details id="note-x"><summary>x note', content)
        records = self.root / ".harness" / "records"
        records.mkdir(parents=True)
        for day in range(1, 8):
            (records / f"2026-11-0{day}-r.md").write_text(f"---\nid: x\ntitle: \"Record {day}\"\n---\nbody\n", encoding="utf-8")
        for number, name in enumerate(("z-oldest", "y", "x", "w", "v", "a-newest")):
            path = records / f"2026-11-09-{name}.md"
            path.write_text(f"---\nid: x\ntitle: \"Same day {name}\"\n---\nbody\n", encoding="utf-8")
            os.utime(path, (1_800_000_000 + number, 1_800_000_000 + number))
        (records / "2026-11-08-broken.md").write_bytes(b"\xff\xfe")
        content = self.page()
        self.assertIn("Same day a-newest", content)
        self.assertNotIn("Same day z-oldest", content)
        self.assertNotIn("Record 7", content)

    def test_overview_puts_boards_that_need_the_user_first_and_redraws_stale_ones(self):
        self.save([task("a", "done"), task("b")], title="Calm")
        self.page()
        other = self.root.parent / "other"
        (other / ".harness").mkdir(parents=True)
        (other / ".harness" / "board.json").write_text(json.dumps({"title": "Zoo", "tasks": [task("x", "blocked")]}),
                                                      encoding="utf-8")
        board.publish(other / ".harness" / "board.json")
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertLess(listing.index("Zoo"), listing.index("Calm"))
        self.assertIn('class="chip bad"', listing)
        self.assertIn("data-at=", listing)
        summary = next(path for path in self.home.glob("other-*.json"))
        time.sleep(0.05)
        (other / ".harness" / "board.json").write_text(json.dumps({"title": "Zoo now", "tasks": [task("x", "done")]}),
                                                      encoding="utf-8")
        os.utime(other / ".harness" / "board.json", (time.time() + 5, time.time() + 5))
        self.page()
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn("Zoo now", listing)
        self.assertIn("Zoo now", next(self.home.glob("other-*.html")).read_text(encoding="utf-8"))
        data = json.loads(summary.read_text(encoding="utf-8"))
        legacy = {key: data[key] for key in ("title", "root", "board", "page", "percent", "done", "total", "doing",
                                              "decisions", "stamp")}
        legacy["title"] = "Legacy"
        summary.write_text(json.dumps(legacy), encoding="utf-8")
        os.utime(summary, (time.time() + 60, time.time() + 60))
        self.page()
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn("Zoo now", listing)
        self.assertNotIn("Legacy", listing)
        data = json.loads(summary.read_text(encoding="utf-8"))
        data["tally"] = {"done": "1;background:url(x)"}
        summary.write_text(json.dumps(data), encoding="utf-8")
        os.utime(summary, (time.time() + 60, time.time() + 60))
        self.page()
        self.assertNotIn("Zoo now", (self.home / "index.html").read_text(encoding="utf-8"))

    def test_decision_pictures_open_in_a_viewer_and_stay_inside_the_project(self):
        pictures = self.root / "docs"
        pictures.mkdir(parents=True)
        (pictures / "a.png").write_bytes(b"png-a")
        (pictures / "b.jpg").write_bytes(b"jpg-b")
        (pictures / "big.png").write_bytes(b"x" * 50)
        (pictures / "my mockup.png").write_bytes(b"spaced")
        (self.root / "mockup.png").write_bytes(b"wrong")
        (pictures / "link.png").symlink_to(self.root.parent / "outside.png")
        (self.root.parent / "outside.png").write_bytes(b"secret")
        self.save([task("a")], decisions=[
            {"ask": "Pick", "look": "docs/a.png or `docs/missing.png`, ../outside.png, docs/big.png, `docs/my mockup.png`, docs/link.png",
             "default": "a",
             "images": ["docs/b.jpg", str(self.root.parent / "outside.png"), "docs/a.png"]},
            {"ask": "No pictures", "look": "docs/notes.md"}])
        with mock.patch.object(board, "PICTURE_BYTES", 10):
            content = self.page()
        assets = sorted(path.read_bytes() for path in (self.home / "assets").iterdir())
        self.assertEqual(assets, [b"jpg-b", b"png-a", b"spaced"])
        self.assertEqual(content.count('class="thumb"'), 3)
        self.assertIn('data-name="docs/b.jpg"', content)
        self.assertIn('<dialog class="viewer"', content)
        self.assertIn("if (document.querySelector('dialog[open]')) return;", content)
        self.assertNotIn("secret", content)
        self.save([task("a")], decisions=[{"ask": "Plain"}])
        self.assertNotIn("<dialog", self.page())
        self.save([task("a")], decisions=[{"ask": "Bad", "images": "docs/a.png"}])
        with self.assertRaises(ValueError):
            board.load(self.path)

    def test_an_older_copy_does_not_overwrite_an_overview_from_a_newer_format(self):
        self.save([task("a")])
        self.page()
        index = self.home / "index.html"
        self.assertIn(f'<meta name="harness-overview" content="{board.OVERVIEW_FORMAT}">', index.read_text(encoding="utf-8"))
        newer = f'<!doctype html><html><head><meta charset="utf-8"><meta name="harness-overview" content="{board.OVERVIEW_FORMAT + 1}"></head></html>'
        index.write_text(newer, encoding="utf-8")
        self.page()
        self.assertEqual(index.read_text(encoding="utf-8"), newer)
        index.write_text(newer.replace(str(board.OVERVIEW_FORMAT + 1), "1"), encoding="utf-8")
        self.page()
        self.assertIn(f'content="{board.OVERVIEW_FORMAT}"', index.read_text(encoding="utf-8"))
        self.assertNotEqual(index.read_text(encoding="utf-8"), newer.replace(str(board.OVERVIEW_FORMAT + 1), "1"))

    def test_the_same_picture_in_two_places_is_stored_once_and_not_read_again(self):
        pictures = self.root / "docs"
        pictures.mkdir(parents=True)
        (pictures / "a.png").write_bytes(b"same picture")
        (pictures / "copy of a.png").write_bytes(b"same picture")
        (pictures / "b.png").write_bytes(b"other picture")
        self.save([task("a")], decisions=[{"ask": "Pick", "default": "a",
                                           "images": ["docs/a.png", "docs/copy of a.png", "docs/b.png"]}])
        content = self.page()
        stored = sorted(path.read_bytes() for path in (self.home / "assets").iterdir())
        self.assertEqual(stored, [b"other picture", b"same picture"])
        self.assertEqual(content.count('class="thumb"'), 3)
        self.assertNotIn(str(self.root), (self.home / ".assets-names.json").read_text(encoding="utf-8"))
        board._names.clear()
        day_ago = time.time() - 2 * 86400
        for path in (self.home / "assets").iterdir():
            os.utime(path, (day_ago, day_ago))
        with mock.patch.object(board, "copy_inside", side_effect=AssertionError("read again")):
            self.assertEqual(self.page().count('class="thumb"'), 3)
        self.assertTrue(all(time.time() - path.stat().st_mtime < 3600 for path in (self.home / "assets").iterdir()))

    def test_old_copies_no_page_uses_are_removed_once_a_day(self):
        pictures = self.root / "docs"
        pictures.mkdir(parents=True)
        (pictures / "a.png").write_bytes(b"kept")
        self.save([task("a")], decisions=[{"ask": "Pick", "default": "a", "images": ["docs/a.png"]}])
        self.page()
        place = self.home / "assets"
        used = next(place.iterdir())
        old, young = place / "0123456789abcdef.png", self.home / "drafts-assets" / "fedcba9876543210.png"
        young.parent.mkdir()
        for path in (old, young):
            path.write_bytes(b"unused")
        day_ago = time.time() - 2 * 86400
        os.utime(old, (day_ago, day_ago))
        os.utime(used, (day_ago, day_ago))
        self.assertEqual(board.prune(self.home), 0)
        (self.home / board.PRUNED).unlink()
        self.assertEqual(board.prune(self.home), 1)
        self.assertFalse(old.exists())
        self.assertTrue(used.exists())
        self.assertTrue(young.exists())
        self.assertEqual(board.prune(self.home), 0)

    def test_pictures_come_from_folders_and_the_documents_a_decision_points_to(self):
        gallery = self.root / "docs" / "gallery" / "31_ground"
        gallery.mkdir(parents=True)
        for name in ("a.jpg", "b.png", "notes.txt"):
            (gallery / name).write_bytes(name.encode())
        page = self.root / "docs" / "review" / "index.html"
        page.parent.mkdir(parents=True)
        (page.parent / "c.png").write_bytes(b"c")
        page.write_text('<img src="c.png"><img src="../gallery/31_ground/a.jpg"><img src="https://x.org/y.png">'
                        '<img src="../../../outside.png"><a href="c.png">big</a>', encoding="utf-8")
        (self.root.parent / "outside.png").write_bytes(b"secret")
        notes = self.root / "docs" / "plan.md"
        notes.write_text("![sketch](review/c.png) and ![gone](missing.png)", encoding="utf-8")
        many = self.root / "docs" / "many"
        many.mkdir()
        for number in range(12):
            (many / f"{number:02d}.png").write_bytes(bytes([number]))
        self.save([task("a")], decisions=[
            {"ask": "Ground", "look": "docs/gallery/31_ground (now above, sample below)"},
            {"ask": "Page", "look": "docs/review/index.html"},
            {"ask": "Notes", "look": "docs/plan.md (section 2)"},
            {"ask": "Many", "images": ["docs/many"]}])
        content = self.page()
        cards = content.split('class="decision"')[1:]
        self.assertEqual([card.count('class="thumb"') for card in cards], [2, 2, 1, 8])
        self.assertIn('data-name="docs/gallery/31_ground/a.jpg"', cards[0])
        self.assertIn('data-name="docs/review/c.png"', cards[1])
        self.assertNotIn("outside", content)
        self.assertNotIn("x.org", content)

    def test_document_forms_fifos_links_and_heavy_input(self):
        docs = self.root / "docs"
        docs.mkdir(parents=True)
        for name in ("t.png", "my sketch.png", "u.png", "d.png"):
            (docs / name).write_bytes(name.encode())
        (docs / "forms.md").write_text('![a](t.png "Title") ![b](<my sketch.png>) <img src=u.png alt=x> '
                                       '<a href="d.png?download=1">full</a>', encoding="utf-8")
        outside = self.root.parent / "outer.md"
        outside.write_text('![x](t.png)', encoding="utf-8")
        (docs / "linked.md").symlink_to(outside)
        os.mkfifo(docs / "stream.md")
        (docs / "heavy.md").write_text("![" * 300_000, encoding="utf-8")
        self.save([task("a")], decisions=[{"ask": "Forms", "look": "docs/forms.md"},
                                          {"ask": "Odd", "images": ["docs/linked.md", "docs/stream.md", "docs/heavy.md"]}])
        started = time.monotonic()
        content = self.page()
        self.assertLess(time.monotonic() - started, 5)
        cards = content.split('class="decision"')[1:]
        self.assertEqual([card.count('class="thumb"') for card in cards], [4, 0])
        self.assertEqual(board.read_inside(docs / "linked.md", self.root.resolve()), "")

    def test_a_large_folder_keeps_only_the_first_pictures(self):
        folder = self.root / "big"
        folder.mkdir(parents=True)
        for number in range(300):
            (folder / f"{number:04d}.png").write_bytes(b"x")
        self.assertEqual([path.name for path in board.first_pictures(folder)], [f"{n:04d}.png" for n in range(8)])
        with mock.patch.object(board, "FOLDER_ENTRIES", 0):
            self.assertEqual(board.first_pictures(folder), [])

    def gallery(self):
        root = self.root / "docs" / "gallery"
        for folder, names in (("25_ground_sample_G1", ["camp_before_above_after_below.jpg"]),
                              ("31_ground_sample2_G2", ["camp_now_above_sample_below.jpg", "rock_close.jpg"]),
                              ("32_start_branches_G1b", ["branches.jpg"])):
            (root / folder).mkdir(parents=True)
            for name in names:
                (root / folder / name).write_bytes(folder.encode() + name.encode())
        (root / "index.html").write_text(
            "<h2>Ground (G1): sample A became the game's ground</h2>"
            "<figure><img src=\"25_ground_sample_G1/camp_before_above_after_below.jpg\"><figcaption>camp</figcaption></figure>"
            "<h2>Ground sample 2 (G2, waiting) &amp; <b>more</b></h2>"
            "<figure><a href=\"31_ground_sample2_G2/camp_now_above_sample_below.jpg\"><img src=\"31_ground_sample2_G2/camp_now_above_sample_below.jpg\"></a>"
            "<figcaption>Camp: above = now</figcaption></figure>"
            "<figure><img src=\"31_ground_sample2_G2/rock_close.jpg\"><figcaption>위 = 지금, 아래 = 견본 <script>x</script></figcaption></figure>",
            encoding="utf-8")
        return root

    def test_pictures_carry_their_caption_section_and_now_and_draft_labels(self):
        self.gallery()
        self.save([task("a")], lang="ko", decisions=[{"ask": "G2?", "images": ["docs/gallery/31_ground_sample2_G2"]}])
        content = self.page()
        card = content.split('class="decision"')[1]
        self.assertIn("Ground sample 2 (G2, waiting) &amp; more", card)
        self.assertIn("<figcaption>Camp: above = now</figcaption>", card)
        self.assertNotIn("<script>x", content)
        self.assertEqual(card.count('class="thumb rows"'), 2)
        self.assertIn('<span class="tag one">지금</span>', card)
        self.assertIn('<div class="frame">', content)
        self.assertIn("<h2>지금 하는 일</h2>", content)

    def test_why_steps_and_sources_come_first_and_evidence_is_folded(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        self.gallery()
        env = {**os.environ, "GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@a", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@a"}
        run = lambda *args: subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, env=env)
        run("init", "-q")
        run("add", "docs/gallery/25_ground_sample_G1")
        run("commit", "-q", "-m", "G1 sample")
        run("add", "docs/gallery")
        run("commit", "-q", "-m", "G2 sample")
        self.save([task("a")], lang="ko", decisions=[{
            "ask": "G2?", "images": ["docs/gallery/31_ground_sample2_G2"],
            "why": "문제: 땅이 어색하다는 말\n그래서 <b>세 가지</b>만 넣음", "sources": ["docs/research.md"],
            "history": [{"date": "11-17", "text": "G1을 만듦"}, {"date": "지금", "text": "결정을 기다림"}, "junk"]}])
        card = self.page().split('class="decision"')[1]
        words = board.LABELS["ko"]
        self.assertLess(card.index(words["why"]), card.index(words["path"]))
        self.assertLess(card.index(words["path"]), card.index('class="thumbs"'))
        self.assertIn("<p>그래서 &lt;b&gt;세 가지&lt;/b&gt;만 넣음</p>", card)
        self.assertIn("<code>docs/research.md</code>", card)
        evidence = card[card.index('class="history"'):]
        self.assertNotIn("open>", evidence.split("</summary>")[0])
        self.assertIn("Ground (G1): sample A", evidence)
        self.assertNotIn("branches", evidence)
        self.assertLess(evidence.index("G1 sample"), evidence.index("G2 sample"))
        self.save([task("a")], decisions=[{"ask": "x", "history": [{"date": "1"}]}])
        with self.assertRaises(ValueError):
            board.load(self.path)

    def test_evidence_skips_links_and_later_drafts_and_shares_one_time_budget(self):
        root = self.gallery()
        (root / "35_ground_sample3_G3").mkdir()
        (root / "35_ground_sample3_G3" / "later.jpg").write_bytes(b"later")
        outside = self.root.parent / "elsewhere"
        outside.mkdir()
        (outside / "secret.jpg").write_bytes(b"secret")
        (root / "20_ground_old_G0").symlink_to(outside, target_is_directory=True)
        found = board.family(root / "31_ground_sample2_G2", self.root.resolve())
        self.assertEqual([path.name for path in found], ["25_ground_sample_G1", "31_ground_sample2_G2"])
        with mock.patch.object(board, "EVIDENCE_SECONDS", 0):
            evidence = board.evidence_for({"pictures": [{"name": "docs/gallery/31_ground_sample2_G2/rock_close.jpg"}]},
                                          self.root.resolve(), time.monotonic())
        self.assertEqual(evidence["commits"], [])

    def test_captions_come_from_the_named_page_and_nothing_is_cut_silently(self):
        page = self.root / "docs" / "review.html"
        (self.root / "docs" / "art").mkdir(parents=True)
        for name in ("p.png", "q.png", "r.png"):
            (self.root / "docs" / "art" / name).write_bytes(name.encode())
        page.write_text("<h2>First</h2><figure><img src=\"art/p.png\"><figcaption>cap p</figcaption></figure>"
                        "<h2>Second</h2><figure><img src=\"art/q.png\"></figure><h2>Third</h2><figure><img src=\"art/r.png\"></figure>",
                        encoding="utf-8")
        sources = [f"docs/s{n}.md" for n in range(7)]
        self.save([task("a")], decisions=[{"ask": "x", "images": ["docs/review.html"], "sources": sources}])
        card = self.page().split('class="decision"')[1]
        self.assertIn("<figcaption>cap p</figcaption>", card)
        for heading in ("First", "Second", "Third"):
            self.assertIn(heading, card)
        self.assertIn("docs/s6.md", card)
        self.assertIn("b.closest('.thumbs') || b.closest('ol')", self.page())
        self.save([task("a")], decisions=[{"ask": "x", "sources": [f"s{n}" for n in range(21)]}])
        with self.assertRaises(ValueError):
            board.load(self.path)

    def test_a_picture_swapped_for_a_link_after_the_check_is_not_copied(self):
        inside = self.root / "a.png"
        self.root.mkdir(parents=True, exist_ok=True)
        inside.write_bytes(b"inside")
        outside = self.root.parent / "secret.png"
        outside.write_bytes(b"secret")
        swapped = self.root / "b.png"
        swapped.symlink_to(outside)
        with self.assertRaises(OSError):
            board.copy_inside(swapped, self.root.resolve(), self.home / "assets" / "x.png")
        board.copy_inside(inside, self.root.resolve(), self.home / "assets" / "y.png")
        self.assertEqual((self.home / "assets" / "y.png").read_bytes(), b"inside")
        self.assertFalse((self.home / "assets" / "x.png").exists())

    def test_overview_links_the_registry_page_when_it_exists(self):
        self.save([task("a")])
        self.page()
        self.assertNotIn("registry.html", (self.home / "index.html").read_text(encoding="utf-8"))
        (self.home / "registry.html").write_text("x", encoding="utf-8")
        self.page()
        self.assertIn('href="registry.html"', (self.home / "index.html").read_text(encoding="utf-8"))

    def test_korean_labels_and_unknown_language_falls_back(self):
        self.save([task("a", "done")], lang="ko")
        self.assertIn("전체 진행률", self.page())
        self.save([task("a", "done")], lang=["ko"])
        self.assertIn("Progress", self.page())

    def test_overview_lists_boards_and_drops_removed_ones(self):
        self.save([task("a", "done"), task("b")])
        board.publish(self.path)
        other = self.root.parent / "other"
        (other / ".harness").mkdir(parents=True)
        second = other / ".harness" / "board.json"
        second.write_text(json.dumps({"title": "Second", "tasks": [task("x")]}), encoding="utf-8")
        board.publish(second)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn("Demo", listing)
        self.assertIn("Second", listing)
        second.unlink()
        board.publish(self.path)
        self.assertNotIn("Second", (self.home / "index.html").read_text(encoding="utf-8"))

    def test_overview_lists_candidate_apps_under_the_projects(self):
        self.save([task("a")])
        self.home.mkdir(parents=True)
        (self.home / "ideas" / "한글 폴더").mkdir(parents=True)
        (self.home / "ideas" / "한글 폴더" / "index.html").write_text("x", encoding="utf-8")
        (self.root.parent / "secret.html").write_text("x", encoding="utf-8")
        (self.home / "ideas" / "link.html").symlink_to(self.root.parent / "secret.html")
        (self.home / "candidates.json").write_text(json.dumps([
            {"title": "Pixel <b>game", "note": "ten drafts", "status": "Reviewing", "page": "ideas/한글 폴더/index.html"},
            {"title": "Outside", "page": "../secret.html"},
            {"title": "Web", "page": "javascript:alert(1)"},
            {"title": "Linked", "page": "ideas/link.html"},
            {"title": "Nul", "page": "bad\u0000.html"},
            {"title": "Half\ud800", "note": "odd\udfff\u0007note", "page": "ideas/\ud800.html"},
            {"title": "Missing", "page": "ideas/none.html"},
            {"title": 3}, "text", {"note": "no title"}]), encoding="utf-8")
        board.publish(self.path)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertLess(listing.index("Demo"), listing.index("Candidate apps"))
        self.assertIn("<a href=\"ideas/%ED%95%9C%EA%B8%80%20%ED%8F%B4%EB%8D%94/index.html\"><b>Pixel &lt;b&gt;game</b></a>", listing)
        self.assertIn("ten drafts", listing)
        self.assertIn("Reviewing", listing)
        self.assertIn("<td><b>Outside</b></td>", listing)
        self.assertIn("<td><b>Web</b></td>", listing)
        self.assertIn("<td><b>Linked</b></td>", listing)
        self.assertIn("<td><b>Nul</b></td>", listing)
        self.assertIn("<td><b>Half</b></td>", listing)
        self.assertIn("oddnote", listing)
        self.assertIn("<td><b>Missing</b></td>", listing)
        self.assertNotIn("secret.html", listing)
        self.assertNotIn("javascript:", listing)
        self.assertNotIn("no title", listing)
        self.assertEqual(listing.count("<b>Demo</b>"), 1)

    def test_overview_moves_later_boards_into_their_own_section_below_the_projects(self):
        self.save([task("a")])
        board.publish(self.path)
        self.assertNotIn("id=\"hold\"", (self.home / "index.html").read_text(encoding="utf-8"))
        other = self.root.parent / "other"
        (other / ".harness").mkdir(parents=True)
        second = other / ".harness" / "board.json"
        second.write_text(json.dumps({"title": "Paused", "later": True, "tasks": [task("x")],
                                      "decisions": [{"ask": "Pick?"}]}), encoding="utf-8")
        board.publish(second)
        (self.home / "candidates.json").write_text(json.dumps([{"title": "Idea"}]), encoding="utf-8")
        board.publish(self.path)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertLess(listing.index("<b>Demo</b>"), listing.index("id=\"hold\""))
        self.assertLess(listing.index("id=\"hold\""), listing.index("<b>Paused</b>"))
        self.assertLess(listing.index("<b>Paused</b>"), listing.index("id=\"candidates\""))
        self.assertEqual(listing.count("<b>Paused</b>"), 1)
        second.write_text(json.dumps({"title": "Paused", "tasks": [task("x")]}), encoding="utf-8")
        os.utime(second, (time.time() + 5, time.time() + 5))
        board.publish(self.path)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("id=\"hold\"", listing)
        self.assertIn("<b>Paused</b>", listing)

    def test_overview_splits_boards_into_in_progress_released_and_on_hold(self):
        self.save([task("a", "doing")])
        board.publish(self.path)
        made = {}
        for name, extra in (("shipped", {"stage": "released", "release": {"version": "1.0.2", "where": ["App Store", "Play"],
                                                                         "date": "2026-12-07",
                                                                         "url": "https://example.com/app/"}}),
                            ("paused", {"later": True}), ("back", {"later": True, "stage": "active"})):
            folder = self.root.parent / name
            (folder / ".harness").mkdir(parents=True)
            made[name] = folder / ".harness" / "board.json"
            made[name].write_text(json.dumps({"title": name.title(), "tasks": [task("x")], "decisions": [{"ask": "Pick?"}],
                                              **extra}), encoding="utf-8")
            board.publish(made[name])
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        active, released, hold = (listing.index(f'<section id="{name}">') for name in ("active", "released", "hold"))
        self.assertLess(active, listing.index("<b>Demo</b>"))
        self.assertLess(listing.index("<b>Back</b>"), released)
        self.assertLess(released, listing.index("<b>Shipped</b>"))
        self.assertLess(listing.index("<b>Shipped</b>"), hold)
        self.assertLess(hold, listing.index("<b>Paused</b>"))
        shipped = listing[released:hold]
        self.assertIn("<b>1.0.2</b>", shipped)
        self.assertIn('<span class="store">App Store</span><span class="store">Play</span>', shipped)
        self.assertIn("2026-12-07", shipped)
        link = '<a class="store live" href="https://example.com/app/" target="_blank" rel="noopener">example.com/app</a>'
        self.assertIn(link, shipped)
        self.assertIn(link, next(self.home.glob("shipped-*.html")).read_text(encoding="utf-8"))
        tiles = listing[listing.index('<div class="tiles">'):active]
        self.assertEqual([part.split("<")[0] for part in tiles.split('<div class="n"')[1:]],
                         [">2", ">2", ">1", ">1", " data-stale-total>0"])
        self.assertIn("<b>1.0.2</b>", next(self.home.glob("shipped-*.html")).read_text(encoding="utf-8"))
        for fine in ("https://example.com?release=1", "https://example.com#download", "http://localhost:8791/a_b-c.html?x=1&y=%20"):
            self.save([task("a")], release={"url": fine})
            self.assertEqual(board.load(self.path)["release"]["url"], fine)
        for bad in ({"stage": "shipped"}, {"release": "1.0"}, {"release": {"where": "Play"}}, {"release": {"version": 2}},
                    {"release": {"url": "javascript:alert(1)"}}, {"release": {"url": "https://a.example/\"onclick=x"}},
                    {"release": {"url": "https://a.example/ b"}}, {"release": {"url": "https://a.example/" + "a" * 200}},
                    {"release": {"url": 3}}, {"release": {"url": "https://a.example/\ud800"}},
                    {"release": {"url": "https://a.example/<b>"}}, {"release": {"url": "https://a.example/`x`"}}):
            self.save([task("a")], **bad)
            with self.assertRaises(ValueError):
                board.load(self.path)

    def test_a_task_shows_how_long_it_has_been_in_progress_and_old_ones_are_marked(self):
        self.save([task("a", "doing"), task("b", "doing"), task("c")], lang="ko")
        content = self.page()
        self.assertEqual(content.count('class="age"'), 2)
        self.assertIn("오늘", content)
        state = next(self.home.glob("app-*.since"))
        saved = json.loads(state.read_text(encoding="utf-8"))
        kept = saved["doing"]
        self.assertEqual(sorted(kept), ["a", "b"])
        kept["a"] -= 5 * board.DAY_MS
        state.write_text(json.dumps(saved), encoding="utf-8")
        content = self.page()
        self.assertIn(f'class="age old" data-since="{kept["a"]}"', content)
        self.assertIn("5일째", content)
        self.assertEqual(content.count('class="spin"'), 1)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn('<li class="old">', listing)
        self.assertIn('<span class="n">1</span>', listing)
        self.assertIn("data-stale-total>1<", listing)
        self.assertIn(f'data-doing="{kept["a"]},{kept["b"]}"', listing)
        self.save([task("a", "done"), task("b", "doing"), task("c", "doing")], lang="ko")
        os.utime(self.path, (time.time() + 50, time.time() + 50))
        self.page()
        after = json.loads(state.read_text(encoding="utf-8"))["doing"]
        self.assertEqual(sorted(after), ["b", "c"])
        self.assertEqual(after["b"], kept["b"])
        self.assertEqual(after["c"], int(self.path.stat().st_mtime * 1000))
        self.assertIn("data-stale-total>0<", (self.home / "index.html").read_text(encoding="utf-8"))
        newer = {"board": int(self.path.stat().st_mtime * 1000) + 5000, "doing": {"b": after["b"], "c": after["c"], "z": 5}}
        state.write_text(json.dumps(newer), encoding="utf-8")
        self.page()
        self.assertEqual(json.loads(state.read_text(encoding="utf-8")), newer)
        many = [task(f"t{n}", "doing") for n in range(40)]
        self.save(many, lang="ko")
        os.utime(self.path, (time.time() + 90, time.time() + 90))
        self.page()
        saved = json.loads(state.read_text(encoding="utf-8"))
        saved["doing"]["t39"] -= 4 * board.DAY_MS
        state.write_text(json.dumps(saved), encoding="utf-8")
        self.page()
        self.assertIn("data-stale-total>1<", (self.home / "index.html").read_text(encoding="utf-8"))
        self.assertIn("if (spin && d >= lim) spin.remove();", self.page())
        summary = next(self.home.glob("app-*.json"))
        data = json.loads(summary.read_text(encoding="utf-8"))
        other = self.home / "foreign-00000000.json"
        other.write_text(json.dumps({**data, "title": "Foreign", "now": [{"title": "\ud800", "since": 1}]}), encoding="utf-8")
        self.page()
        self.assertNotIn("Foreign", (self.home / "index.html").read_text(encoding="utf-8"))
        other.unlink()
        state.write_text("{broken", encoding="utf-8")
        self.assertIn('class="age"', self.page())
        target = self.root.parent / "one.html"
        board.publish(self.path, out=target)
        self.assertEqual(list(target.parent.glob("*.since")), [])

    def test_the_first_reading_takes_the_start_of_a_task_from_the_board_history(self):
        if not shutil.which("git"):
            self.skipTest("git is not installed")

        def git(*args, day=None):
            env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
            if day:
                env.update(GIT_AUTHOR_DATE=day, GIT_COMMITTER_DATE=day)
            subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                           check=True, capture_output=True, env=env)

        git("init", "-q")
        for day, tasks in (("2026-11-01T00:00:00+0000", [task("a"), task("b", "doing")]),
                           ("2026-11-05T00:00:00+0000", [task("a", "doing"), task("b", "doing")]),
                           ("2026-11-09T00:00:00+0000", [task("a", "doing"), task("b", "done")]),
                           ("2026-11-12T00:00:00+0000", [task("a", "doing"), task("b", "doing")])):
            self.save(tasks)
            git("add", ".harness/board.json")
            git("commit", "-q", "-m", "board", day=day)
        self.save([task("a", "doing"), task("b", "doing"), task("c", "doing")])
        self.page()
        kept = json.loads(next(self.home.glob("app-*.since")).read_text(encoding="utf-8"))["doing"]
        self.assertEqual(kept["a"], 1793836800000)
        self.assertEqual(kept["b"], 1794441600000)
        self.assertEqual(kept["c"], int(self.path.stat().st_mtime * 1000))
        next(self.home.glob("app-*.since")).unlink()
        with mock.patch.object(board, "_history", [time.monotonic() - 1]):
            self.assertIn('class="age"', self.page())
        self.assertEqual(list(self.home.glob("app-*.since")), [])
        with mock.patch.object(board, "_history", []):
            self.page()
        self.assertEqual(json.loads(next(self.home.glob("app-*.since")).read_text(encoding="utf-8"))["doing"]["a"], 1793836800000)

    def test_session_start_names_tasks_left_in_progress_for_days(self):
        self.save([task("a", "doing"), task("b", "doing")])
        event = {"hook_event_name": "SessionStart", "cwd": str(self.root)}
        first = board.hook(event)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("Marked doing", first)
        state = next(self.home.glob("app-*.since"))
        kept = json.loads(state.read_text(encoding="utf-8"))
        kept["doing"]["b"] -= 4 * board.DAY_MS
        state.write_text(json.dumps(kept), encoding="utf-8")
        second = board.hook(event)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Marked doing for 3 days or more: b (4 d).", second)
        self.assertNotIn("a (", second)

    def test_the_three_pages_share_one_row_of_tabs(self):
        self.save([task("a")])
        self.page()
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn('<nav class="site"><a href="index.html" aria-current="page">All boards</a></nav>', listing)
        patch = mock.patch.object(sys, "path", [str(SCRIPT.parent), *sys.path])
        patch.start()
        self.addCleanup(patch.stop)
        (self.home / "registry.html").write_text("x", encoding="utf-8")
        (self.home / "tokens.json").write_text(json.dumps({"days": [], "week": {}}), encoding="utf-8")
        self.page()
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn('<a href="index.html" aria-current="page">All boards</a><a href="registry.html">Registry</a>'
                      '<a href="tokens.html">Tokens</a>', listing)
        tokens = (self.home / "tokens.html").read_text(encoding="utf-8")
        self.assertIn('<a href="index.html">All boards</a><a href="registry.html">Registry</a>'
                      '<a href="tokens.html" aria-current="page">Tokens</a>', tokens)

    def test_result_pictures_of_tasks_show_on_their_own_page(self):
        self.save([task("a", "done", title="Login screen"), task("b", "done", title="List screen"), task("c")], lang="ko")
        content = self.page()
        self.assertNotIn("-results.html", content)
        self.assertFalse(list(self.home.glob("*-results.html")))
        outside = self.root.parent / "secret.png"
        outside.write_bytes(b"secret")
        shot = self.root.parent / "login.png"
        shot.write_bytes(b"login-picture")
        saved = board.save_shot(self.path, "a", [str(shot)])
        self.assertEqual(saved, [self.root / ".harness" / "shots" / "a" / "login.png"])
        (self.root / "docs").mkdir()
        (self.root / "docs" / "list.png").write_bytes(b"list-picture")
        (self.root / ".harness" / "shots" / "a" / "link.png").symlink_to(outside)
        (self.root / ".harness" / "shots" / "bad name").mkdir()
        (self.root / ".harness" / "shots" / "bad name" / "x.png").write_bytes(b"bad")
        records = self.root / ".harness" / "records"
        records.mkdir()
        (records / "2026-12-01-list.md").write_text(
            "---\nid: x\ntitle: \"List rows\"\ntask: \"b\"\n---\nSee docs/list.png and ../secret.png and docs/none.png and "
            ".harness/shots/a/login.png\n", encoding="utf-8")
        (records / "2026-12-02-words.md").write_text("---\nid: y\ntitle: \"No picture\"\n---\nbody\n", encoding="utf-8")
        content = self.page()
        name = next(self.home.glob("app-*.json")).stem
        self.assertIn(f'<a href="{name}.html" aria-current="page">보드</a><a href="{name}-results.html">결과 화면 2</a>', content)
        results = (self.home / f"{name}-results.html").read_text(encoding="utf-8")
        self.assertEqual(results.count('<article class="rcard"'), 2)
        self.assertEqual(results.count("<img "), 3)
        self.assertEqual(results.count('<button class="thumb" type="button" data-full="assets/'), 2)
        self.assertRegex(results, r'<span class="id">a</span><span class="n"><svg[^>]*aria-label="그림">.*?</svg>1</span>')
        self.assertRegex(results, r'<span class="id">b</span><span class="n"><svg[^>]*aria-label="그림">.*?</svg>1</span>')
        self.assertIn('data-name="Login screen"', results)
        self.assertIn('<b>List screen</b><div class="meta"><span>2026-12-01</span></div>', results)
        self.assertIn('data-month="2026-12" data-text="b list screen"', results)
        self.assertLess(results.index("<b>Login screen</b>"), results.index("<b>List screen</b>"))
        self.assertEqual(results.count('class="latest"'), 1)
        self.assertLess(results.index('class="latest"'), results.index("<b>List screen</b>"))
        self.assertRegex(results, r'aria-label="작업 완료">.*?</svg>2</span><span><svg[^>]*aria-label="그림">.*?</svg>2</span>')
        self.assertIn('<option value="">전체 기간</option>', results)
        self.assertIn('<option value="2026-12">2026.12</option>', results)
        self.assertIn('<input id="rfind" type="search" placeholder="작업 번호, 제목"', results)
        self.assertIn(f'<button class="rmore" type="button" data-step="{board.RESULT_STEP}" hidden>더 보기</button>', results)
        self.assertIn('<dialog class="viewer"', results)
        self.assertIn("c.dataset.text.includes(q)", results)
        self.assertIn(f'<a href="{name}-results.html" aria-current="page">결과 화면 2</a>', results)
        copies = sorted(path.read_bytes() for path in (self.home / "assets").iterdir() if not path.name.startswith("."))
        self.assertEqual(copies, [b"list-picture", b"login-picture"])
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'href="{name}-results.html">', listing)
        self.assertRegex(listing, r'aria-label="결과 화면">.*?</svg>2</a>')
        for bad in (("zz", [str(shot)]), ("a", [str(self.path)]), ("a", [str(self.root / "none.png")])):
            with self.assertRaises(ValueError):
                board.save_shot(self.path, *bad)
        data = json.loads((self.home / f"{name}.json").read_text(encoding="utf-8"))
        for change in ({"results": "javascript:alert(1)"}, {"shots": "<b>"}, {"shots": -1}):
            (self.home / "foreign-00000000.json").write_text(json.dumps({**data, "title": "Foreign", **change}), encoding="utf-8")
            self.page()
            self.assertNotIn("Foreign", (self.home / "index.html").read_text(encoding="utf-8"))

    def test_the_results_total_counts_every_picture_of_a_task(self):
        self.save([task("a", "done", title="Five screens")])
        shots = self.root / ".harness" / "shots" / "a"
        shots.mkdir(parents=True)
        for number in range(5):
            (shots / f"{number}.{'svg' if number == 0 else 'png'}").write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'/>" if number == 0 else b"picture-%d" % number)
        self.page()
        results = next(self.home.glob("*-results.html")).read_text(encoding="utf-8")
        self.assertEqual(results.count('<button class="thumb"'), 4)
        self.assertEqual(results.count('<img class="vec" src="assets/'), 1)
        self.assertRegex(results, r'<span class="id">a</span><span class="n"><svg[^>]*>.*?</svg>5</span>')
        self.assertIn(f"<span>{board.icon('check', 'tasks done')}1</span><span>{board.icon('image', 'Picture')}5</span></div>", results)
        self.assertIn("e.touches.length === 1 ? e.touches[0].clientX : null", results)
        self.assertIn("viewer.addEventListener('touchcancel'", results)

    def test_the_shot_command_keeps_pictures_out_of_git_and_redraws(self):
        if not shutil.which("git"):
            self.skipTest("git is not installed")
        self.save([task("a", "done")])
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        subprocess.run(["git", "-C", str(self.root), "init", "-q"], check=True, capture_output=True, env=env)
        shot = self.root.parent / "one.png"
        shot.write_bytes(b"one")
        for _ in range(2):
            result = subprocess.run([sys.executable, str(SCRIPT), "shot", "a", str(shot), "--board", str(self.path)],
                                    capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr[-300:])
        self.assertEqual(result.stdout.strip(), str(self.root / ".harness" / "shots" / "a" / "one.png"))
        self.assertEqual((self.root / ".git" / "info" / "exclude").read_text(encoding="utf-8").count(".harness/shots/"), 1)
        status = subprocess.run(["git", "-C", str(self.root), "status", "--porcelain", "-uall"], capture_output=True, text=True,
                                env=env).stdout
        self.assertNotIn("shots", status)
        self.assertEqual(len(list(self.home.glob("app-*-results.html"))), 1)
        result = subprocess.run([sys.executable, str(SCRIPT), "shot", "zz", str(shot), "--board", str(self.path)],
                                capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no task zz", result.stderr)

    def test_session_start_asks_for_a_capture_in_app_projects_and_not_in_unity_ones(self):
        self.save([task("a")])
        event = {"hook_event_name": "SessionStart", "cwd": str(self.root)}
        self.assertIn(" shot <task id> <picture>.", board.hook(event)["hookSpecificOutput"]["additionalContext"])
        (self.root / "game" / "ProjectSettings").mkdir(parents=True)
        (self.root / "game" / "ProjectSettings" / "ProjectVersion.txt").write_text("m_EditorVersion: 6000.0.1f1\n", encoding="utf-8")
        self.assertNotIn("shot <task id>", board.hook(event)["hookSpecificOutput"]["additionalContext"])

    def test_a_task_gets_one_result_card_from_its_shots_and_records(self):
        self.save([task("a", "done", title="Login screen"), task("b", "done", title="List screen")])
        (self.root / ".harness" / "drafts.json").write_text(json.dumps({"folders": [], "chosen": []}), encoding="utf-8")
        docs = self.root / "docs"
        docs.mkdir()
        for name in ("one.png", "two.png", "login screen.png", "three.png"):
            (docs / name).write_bytes(name.encode())
        shot = self.root.parent / "cap.png"
        shot.write_bytes(b"cap")
        board.save_shot(self.path, "a", [str(shot)])
        records = self.root / ".harness" / "records"
        records.mkdir()
        (records / "2026-12-03-a.md").write_text("---\ntitle: \"A\"\ntask: \"a\"\n---\nSee `docs/login screen.png`, docs/one.png.\n",
                                                 encoding="utf-8")
        (records / "2026-12-04-b.md").write_text("---\ntitle: \"B1\"\ntask: \"b\"\n---\n![x](docs/two.png)\n", encoding="utf-8")
        (records / "2026-12-05-b.md").write_text("---\ntitle: \"B2\"\ntask: \"b\"\n---\ndocs/three.png docs/two.png\n", encoding="utf-8")
        for number in range(300):
            (records / f"2026-11-01-long{number:03}.md").write_text("---\ntitle: \"L\"\n---\n" + "a/" * 2048 + "\n", encoding="utf-8")
        started = time.monotonic()
        cards = board.result_cards(self.root, board.load(self.path))
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertEqual([(card["task"], card["count"], card["day"]) for card in cards],
                         [("a", 3, time.strftime("%Y-%m-%d")), ("b", 2, "2026-12-05")])
        self.assertEqual([path.name for path in cards[0]["files"]], ["cap.png", "login screen.png", "one.png"])
        self.page()
        name = next(self.home.glob("app-*.json")).stem
        drafts = (self.home / f"{name}-drafts.html").read_text(encoding="utf-8")
        self.assertIn(f'<a href="{name}.html">Board</a><a href="{name}-results.html">Results 2</a>'
                      f'<a href="{name}-drafts.html" aria-current="page">Drafts</a>', drafts)

    def test_a_saved_shot_never_replaces_another_picture_or_follows_a_link(self):
        self.save([task("a", "done")])
        first, second = self.root.parent / "one" / "cap.png", self.root.parent / "two" / "cap.png"
        for path, content in ((first, b"first"), (second, b"second")):
            path.parent.mkdir()
            path.write_bytes(content)
        folder = self.root / ".harness" / "shots" / "a"
        saved = board.save_shot(self.path, "a", [str(first), str(second), str(first)])
        self.assertEqual([path.name for path in saved], ["cap.png", "cap-2.png", "cap.png"])
        self.assertEqual((folder / "cap.png").read_bytes(), b"first")
        self.assertEqual((folder / "cap-2.png").read_bytes(), b"second")
        outside = self.root.parent / "keep.png"
        outside.write_bytes(b"keep")
        (folder / "new.png").symlink_to(outside)
        third = self.root.parent / "one" / "new.png"
        third.write_bytes(b"third")
        saved = board.save_shot(self.path, "a", [str(third)])
        self.assertEqual(outside.read_bytes(), b"keep")
        self.assertEqual(saved[0].name, "new-2.png")
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["cap-2.png", "cap.png", "new-2.png", "new.png"])
        self.save([task("a", "done"), task("z", "done")])
        (self.root.parent / "elsewhere").mkdir()
        (self.root / ".harness" / "shots" / "z").symlink_to(self.root.parent / "elsewhere")
        with self.assertRaises(ValueError):
            board.save_shot(self.path, "z", [str(first)])
        self.assertEqual(list((self.root.parent / "elsewhere").iterdir()), [])

    def test_shots_stay_out_of_git_in_a_worktree_and_when_some_pictures_are_already_ignored(self):
        if not shutil.which("git"):
            self.skipTest("git is not installed")
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)

        def git(where, *args):
            return subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                                  check=True, capture_output=True, text=True, env=env).stdout

        self.save([task("a", "done")])
        (self.root / ".gitignore").write_text("*.png\n", encoding="utf-8")
        git(self.root, "init", "-q")
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "first")
        png, jpg = self.root.parent / "one.png", self.root.parent / "two.jpg"
        png.write_bytes(b"png")
        jpg.write_bytes(b"jpg")
        with mock.patch.dict(os.environ, env):
            tree = self.root.parent / "tree"
            git(self.root, "worktree", "add", "-q", str(tree))
            board.save_shot(tree / ".harness" / "board.json", "a", [str(png), str(jpg)])
            self.assertNotIn("shots", git(tree, "status", "--porcelain", "-uall"))
            board.save_shot(self.path, "a", [str(png), str(jpg)])
            self.assertNotIn("shots", git(self.root, "status", "--porcelain", "-uall"))
        self.assertEqual((self.root / ".git" / "info" / "exclude").read_text(encoding="utf-8").count(".harness/shots/"), 1)

    def test_later_must_be_true_or_false(self):
        self.save([task("a")], later="yes")
        with self.assertRaises(ValueError):
            board.load(self.path)

    def test_overview_has_no_candidate_section_without_a_usable_file(self):
        self.save([task("a")])
        board.publish(self.path)
        self.assertNotIn("id=\"candidates\"", (self.home / "index.html").read_text(encoding="utf-8"))
        (self.home / "candidates.json").write_text("{broken", encoding="utf-8")
        board.publish(self.path)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("id=\"candidates\"", listing)
        self.assertIn("Demo", listing)

    def test_overview_keeps_a_broken_board_as_an_error_row_on_top(self):
        self.save([task("a", "done"), task("b")])
        board.publish(self.path)
        other = self.root.parent / "other"
        (other / ".harness").mkdir(parents=True)
        second = other / ".harness" / "board.json"
        second.write_text(json.dumps({"title": "Second", "tasks": [task("x")]}), encoding="utf-8")
        board.publish(second)
        second.write_text(json.dumps({"title": "Second", "tasks": [task("x"), task("x")]}), encoding="utf-8")
        os.utime(second, (time.time() + 5, time.time() + 5))
        board.publish(self.path)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn("Second", listing)
        self.assertIn("Board error", listing)
        self.assertIn("duplicate task x", listing)
        self.assertLess(listing.index("Second"), listing.index("Demo"))
        second.write_text(json.dumps({"title": "Second", "tasks": [task("x", after=["\ud800"])]}), encoding="utf-8")
        os.utime(second, (time.time() + 8, time.time() + 8))
        board.publish(self.path)
        self.assertIn("Board error", (self.home / "index.html").read_text(encoding="utf-8"))
        second.write_text(json.dumps({"title": "Second fixed", "tasks": [task("x", "done"), task("y")]}), encoding="utf-8")
        os.utime(second, (time.time() - 3600, time.time() - 3600))
        board.publish(self.path)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn("Second fixed", listing)
        self.assertIn('<span class="pct">50%</span><span class="meta">1 of 2</span>', listing)
        self.assertNotIn("Board error", listing)

    def test_overview_survives_any_exception_from_another_board(self):
        self.save([task("a")])
        board.publish(self.path)
        other = self.root.parent / "other"
        (other / ".harness").mkdir(parents=True)
        second = other / ".harness" / "board.json"
        second.write_text(json.dumps({"title": "Second", "tasks": [task("x")]}), encoding="utf-8")
        board.publish(second)
        os.utime(second, (time.time() + 5, time.time() + 5))
        with mock.patch.object(board, "render", side_effect=["<html></html>", OverflowError("too big")]):
            board.publish(self.path)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn("Second", listing)
        self.assertIn("too big", listing)

    def test_overview_ignores_summaries_it_did_not_write(self):
        self.save([task("a")])
        board.publish(self.path)
        good = json.loads(next(self.home.glob("app-*.json")).read_text(encoding="utf-8"))
        for number, change in enumerate(({"page": "javascript:alert(1)"}, {"percent": "<img src=x>"}, {"title": None},
                                         {"page": "../x.html"})):
            (self.home / f"foreign{number}.json").write_text(json.dumps({**good, "title": "Foreign", **change}),
                                                             encoding="utf-8")
        (self.home / "broken.json").write_text("{", encoding="utf-8")
        board.publish(self.path)
        listing = (self.home / "index.html").read_text(encoding="utf-8")
        self.assertIn("Demo", listing)
        self.assertNotIn("Foreign", listing)
        self.assertNotIn("javascript:", listing)
        self.assertNotIn("<img", listing)

    def test_invalid_boards_are_rejected(self):
        cases = [[], [task("a"), task("a")], [task("a", "finished")], [task("a", after=["missing"])],
                 [{"id": "a", "status": "todo"}], [task("bad id")]]
        for tasks in cases:
            self.save(tasks)
            with self.assertRaises(ValueError):
                board.publish(self.path)

    def test_command_reports_invalid_input_with_exit_2(self):
        for content in (json.dumps({"tasks": [task("a", "finished")]}), "{", "[" * 100000, json.dumps({"tasks": [{"id": ["a"]}]})):
            self.path.write_text(content, encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "render", str(self.path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr[-300:])
            self.assertIn("INVALID", result.stderr)

    def test_out_writes_one_page_and_no_overview(self):
        self.save([task("a")])
        target = self.root.parent / "page.html"
        board.publish(self.path, out=target)
        self.assertTrue(target.is_file())
        self.assertFalse(self.home.exists())

    def test_relative_page_folder_is_ignored(self):
        self.assertTrue(board.home().is_absolute())
        with mock.patch.dict(os.environ, {"HARNESS_BOARD_HOME": "pages"}):
            self.assertTrue(board.home().is_absolute())
            self.assertNotEqual(board.home().name, "pages")


class HookTests(Case):
    def event(self, name, **extra):
        return {"hook_event_name": name, "cwd": str(self.root), "session_id": "s1", **extra}

    def test_a_title_or_korean_word_that_says_decided_is_left_out(self):
        self.save([task("a")], decisions=[
            {"title": "Decided: the keeper is built", "ask": "Build the keeper?"},
            {"title": "(결정됨: 두 모드) 같이 막기", "ask": "모드를 고를까요?"},
            {"ask": "결정 완료. 추천안으로 갑니다"},
            {"title": "결정할 것: 색", "ask": "Which colour stays open?"},
            {"ask": "결정됨으로 표시할 기준을 정할까요?"}])
        content = self.page()
        self.assertIn("Which colour stays open?", content)
        self.assertIn("결정됨으로 표시할 기준", content)
        self.assertNotIn("Build the keeper?", content)
        self.assertNotIn("모드를 고를까요?", content)
        self.assertNotIn("추천안으로", content)

    def test_a_decision_shows_how_long_it_has_waited(self):
        long_ago = time.strftime("%Y-%m-%d", time.localtime(time.time() - 9 * 86400))
        today = time.strftime("%Y-%m-%d")
        self.save([task("a")], decisions=[{"ask": "Old question", "asked": long_ago},
                                          {"ask": "New question", "asked": today}, {"ask": "No date"}])
        content = self.page()
        old = content.split("Old question", 1)[1].split("</b>", 1)[0]
        new = content.split("New question", 1)[1].split("</b>", 1)[0]
        self.assertIn("class=\"age old\"", old)
        self.assertIn(f"data-limit=\"{board.DECISION_DAYS}\"", old)
        self.assertIn("class=\"age\"", new)
        self.assertIn("Waiting for your answer", old)
        self.assertNotIn("Looks stalled", old)
        self.assertNotIn("data-since", content.split("No date", 1)[1].split("</b>", 1)[0])

    def test_a_bad_asked_date_is_refused(self):
        later = time.strftime("%Y-%m-%d", time.localtime(time.time() + 3 * 86400))
        for value in ("12/21", "2026-1-5", "２０２６-12-21", later, 20261221):
            self.save([task("a")], decisions=[{"ask": "When?", "asked": value}])
            with self.assertRaises(ValueError, msg=value):
                board.load(self.root / board.BOARD)

    def pages(self):
        return list(self.home.glob("app-*.html")) if self.home.exists() else []

    def test_session_start_lists_the_open_decisions(self):
        long_ago = time.strftime("%Y-%m-%d", time.localtime(time.time() - 9 * 86400))
        self.save([task("a")], decisions=[{"title": "Roof colour", "ask": "Red or blue?", "asked": long_ago},
                                          {"ask": "Ship behind a flag?"}, {"ask": "Gone", "resolved": True},
                                          {"ask": "Asked today", "asked": time.strftime("%Y-%m-%d")}])
        said = board.hook(self.event("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Open decisions on the board: 3 (Roof colour; Ship behind a flag?; Asked today)", said)
        self.assertIn("\"resolved\": true", said)
        self.assertIn(f"Waiting {board.DECISION_DAYS} days or more: 1", said)
        self.assertIn("Without an asked date: 1", said)

    def test_session_start_counts_the_waiting_lines_of_the_working_file(self):
        self.save([task("a")], decisions=[{"ask": "On the board"}])
        (self.root / "WORKING.md").write_text(
            "## Waiting for the user\n\n- From working one\n- Decided: gone\n- From working two\n", encoding="utf-8")
        said = board.hook(self.event("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Open decisions on the board: 3 (On the board; From working one; From working two)", said)
        self.assertIn("2 of them are lines under", said)
        self.assertIn("Without an asked date: 1.", said)
        self.save([task("a")], working_decisions=False)
        said = board.hook(self.event("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("Open decisions", said)

    def test_optional_decisions_are_folded_and_not_counted(self):
        long_ago = time.strftime("%Y-%m-%d", time.localtime(time.time() - 9 * 86400))
        self.save([task("a")], decisions=[{"ask": "Going ahead with B", "optional": True, "asked": long_ago},
                                          {"ask": "Submit to the store?"}])
        (self.root / "WORKING.md").write_text("## Waiting for the user\n\n- From the working file\n", encoding="utf-8")
        content = board.publish(self.path, self.root).read_text(encoding="utf-8")
        must, folded = content.split("<details class=\"fold aside\" id=\"optional\">", 1)
        self.assertIn("<span class=\"n\">1</span><b>Submit to the store?", must)
        self.assertIn("<span class=\"n\">2</span><b>From the working file", must)
        self.assertIn("<span class=\"n\">3</span><b>Going ahead with B</b>", folded)
        self.assertNotIn("data-since", folded.split("</details>", 1)[0])
        (self.root / "WORKING.md").unlink()
        content = self.page()
        must, folded = content.split("<details class=\"fold aside\" id=\"optional\">", 1)
        self.assertIn("Submit to the store?", must)
        self.assertNotIn("Going ahead with B", must)
        self.assertIn("Going ahead with B", folded)
        self.assertIn("tell me only to change it 1</summary>", folded)
        self.assertIn("<span class=\"chip warn\">1</span>", must)
        entry = json.loads(next(self.home.glob("app-*.json")).read_text(encoding="utf-8"))
        self.assertEqual((entry["decisions"], entry["optional"]), (1, 1))
        said = board.hook(self.event("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Open decisions on the board: 1 (Submit to the store?)", said)
        self.assertIn("1 more are optional", said)

    def test_only_optional_decisions_leave_nothing_waiting(self):
        self.save([task("a")], decisions=[{"ask": "Going ahead with B", "optional": True}])
        content = self.page()
        self.assertIn(board.LABELS["en"]["none"], content)
        self.assertIn("Going ahead with B", content)
        self.assertNotIn("href=\"#decisions\"", content)
        self.assertNotIn("class=\"chip warn\"", content.split("id=\"decisions\"", 1)[1].split("<details", 1)[0])
        said = board.hook(self.event("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Open decisions on the board: 0. 1 more are optional", said)

    def test_optional_must_be_true_or_false(self):
        self.save([task("a")], decisions=[{"ask": "B?", "optional": "yes"}])
        with self.assertRaises(ValueError):
            board.load(self.root / board.BOARD)

    def test_session_start_says_nothing_about_decisions_when_none_is_open(self):
        self.save([task("a")], decisions=[{"ask": "Gone", "resolved": True}])
        said = board.hook(self.event("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("Open decisions", said)

    def test_no_board_means_no_output_and_no_files(self):
        self.assertIsNone(board.hook(self.event("SessionStart")))
        self.assertFalse(self.home.exists())

    def test_session_start_renders_and_tells_the_agent(self):
        self.save([task("a")])
        result = board.hook(self.event("SessionStart"))
        self.assertIn("board.json", result["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(len(self.pages()), 1)

    def test_edit_of_the_board_renders_and_other_edits_do_not(self):
        self.save([task("a")])
        board.hook(self.event("PostToolUse", tool_name="Edit", tool_input={"file_path": "README.md"}))
        self.assertEqual(self.pages(), [])
        board.hook(self.event("PostToolUse", tool_name="Edit", tool_input={"file_path": ".harness/board.json"}))
        self.assertEqual(len(self.pages()), 1)
        self.save([task("a", "done")])
        board.hook(self.event("PostToolUse", tool_name="Write", tool_input={"file_path": str(self.path)}))
        self.assertIn(">100%<", self.pages()[0].read_text(encoding="utf-8"))

    def test_relative_paths_are_read_from_the_working_directory(self):
        self.save([task("a")])
        sub = self.root / "sub"
        (sub / ".harness").mkdir(parents=True)
        (sub / ".harness" / "board.json").write_text("{}", encoding="utf-8")
        board.hook(self.event("PostToolUse", cwd=str(sub), tool_input={"file_path": ".harness/board.json"}))
        self.assertEqual(self.pages(), [])
        board.hook(self.event("PostToolUse", cwd=str(sub), tool_input={"file_path": "../.harness/board.json"}))
        self.assertEqual(len(self.pages()), 1)

    def test_root_is_found_from_a_subfolder_without_the_project_variable(self):
        self.save([task("a")])
        sub = self.root / "src" / "deep"
        sub.mkdir(parents=True)
        with mock.patch.dict(os.environ):
            del os.environ["CLAUDE_PROJECT_DIR"]
            board.hook(self.event("Stop", cwd=str(sub)))
        self.assertEqual(len(self.pages()), 1)

    @unittest.skipIf(os.name == "nt", "needs symlinks")
    def test_linked_board_folder_still_matches(self):
        real = self.root.parent / "state"
        self.save([task("a")])
        (self.root / ".harness").rename(real)
        os.symlink(real, self.root / ".harness")
        board.hook(self.event("PostToolUse", tool_input={"file_path": str(real / "board.json")}))
        self.assertEqual(len(self.pages()), 1)

    def test_page_opens_only_when_a_task_starts_and_never_on_connecting(self):
        self.save([task("a"), task("b")])
        with mock.patch.object(board, "launch") as launch:
            board.hook(self.event("PostToolUse", tool_input={"file_path": str(self.path)}))
            board.hook(self.event("SessionStart"))
            for session in ("s2", "s1", "s3"):
                board.hook(self.event("SessionStart", session_id=session))
                board.hook(self.event("Stop", session_id=session))
            self.assertEqual(launch.call_count, 0)
            self.save([task("a", "doing"), task("b")])
            board.hook(self.event("SessionStart", session_id="s5"))
            self.assertEqual(launch.call_count, 0)
            self.save([task("a", "doing"), task("b")])
            board.hook(self.event("PostToolUse", tool_input={"file_path": str(self.path)}))
            self.assertEqual(launch.call_count, 0)
            self.save([task("a", "todo"), task("b")])
            board.hook(self.event("Stop"))
            self.save([task("a", "doing"), task("b")])
            board.hook(self.event("PostToolUse", tool_input={"file_path": str(self.path)}))
            self.assertEqual(launch.call_count, 1)
            board.hook(self.event("SessionStart", session_id="s4"))
            self.assertEqual(launch.call_count, 1)
            self.save([task("a", "done"), task("b")])
            board.hook(self.event("Stop"))
            self.save([task("a", "done"), task("b", "doing")])
            board.hook(self.event("Stop"))
            self.assertEqual(launch.call_count, 2)

    def test_an_old_session_list_marker_does_not_open_the_page_again(self):
        self.save([task("a", "doing")])
        (self.home).mkdir(parents=True, exist_ok=True)
        (self.home / f"{board.slug(self.root.resolve())}.opened").write_text("s1\ns2", encoding="utf-8")
        with mock.patch.object(board, "launch") as launch:
            board.hook(self.event("SessionStart", session_id="s9"))
            self.assertEqual(launch.call_count, 0)
            self.save([task("a", "doing"), task("b", "doing")])
            board.hook(self.event("Stop"))
            self.assertEqual(launch.call_count, 1)
        (self.home / f"{board.slug(self.root.resolve())}.opened").write_text("{", encoding="utf-8")
        with mock.patch.object(board, "launch") as launch:
            board.hook(self.event("Stop"))
            self.save([task("a", "doing"), task("b", "doing"), task("c", "doing")])
            board.hook(self.event("Stop"))
            self.assertEqual(launch.call_count, 1)

    def test_broken_board_reports_and_does_not_raise(self):
        for content in ("{", json.dumps({"tasks": [{"id": ["a"]}]}), "[" * 100000):
            self.path.write_text(content, encoding="utf-8")
            result = board.hook(self.event("Stop"))
            self.assertIn("was not rendered", result["systemMessage"])

    def test_hook_command_never_fails(self):
        payloads = ["", "[]", "{", json.dumps(self.event("Unknown"))]
        for payload in payloads:
            result = subprocess.run([sys.executable, str(SCRIPT), "hook"], input=payload, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "")
        self.path.write_text("{", encoding="utf-8")
        result = subprocess.run([sys.executable, str(SCRIPT), "hook"], input=json.dumps(self.event("Stop")),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("was not rendered", json.loads(result.stdout)["systemMessage"])

    def test_browser_is_detached_and_can_be_switched_off(self):
        with mock.patch.object(board.subprocess, "Popen") as popen, mock.patch.object(board.sys, "platform", "darwin"):
            board.launch(self.path)
            self.assertEqual(popen.call_count, 0)
            with mock.patch.dict(os.environ, {"HARNESS_BOARD_OPEN": "1"}):
                board.launch(self.path)
            self.assertEqual(popen.call_count, 1)
            options = popen.call_args.kwargs
            self.assertEqual(options["stdout"], subprocess.DEVNULL)
            self.assertEqual(options["stderr"], subprocess.DEVNULL)
            popen.side_effect = OSError("no opener")
            with mock.patch.dict(os.environ, {"HARNESS_BOARD_OPEN": "1"}):
                board.launch(self.path)


class MediaTests(Case):
    def sounds(self, names, folder="candidates/A3"):
        place = self.root / folder
        place.mkdir(parents=True, exist_ok=True)
        for name in names:
            (place / name).write_bytes(b"RIFF" + name.encode())
        return folder

    def listen(self, content):
        link = content.split('class="listen-link"><a class="chip good" href="')[1].split('"')[0]
        return link, (self.home / link).read_text(encoding="utf-8")

    def test_sound_folder_becomes_a_numbered_listening_page_opened_in_a_new_tab(self):
        folder = self.sounds(["10_wind.ogg", "2_fire.wav", "1_rain.mp3", "notes.txt"])
        self.save([task("a")], lang="ko", decisions=[{"ask": "소리 고르기", "sounds": [folder], "sounds_label": "후보 듣기"}])
        content = self.page()
        self.assertIn('target="_blank" rel="noopener">▶ 후보 듣기</a>', content)
        self.assertIn("3개, 새 탭에서 열려요", content)
        link, listen = self.listen(content)
        self.assertIn('data-refresh="0"', listen)
        names = [part.split("</b>")[0] for part in listen.split("<b>")[2:]]
        self.assertEqual(["1_rain", "2_fire", "10_wind"], names)
        numbers = [part.split("</span>")[0] for part in listen.split('<li><span class="n">')[1:]]
        self.assertEqual(["1", "2", "10"], numbers)
        self.assertEqual(3, listen.count("<audio controls"))
        for src in [part.split('"')[0] for part in listen.split('src="assets/')[1:]]:
            self.assertTrue((self.home / "assets" / src).is_file())
        self.assertIn(f'href="{board.slug(self.root)}.html#decisions"', listen)

    def test_names_without_their_own_distinct_numbers_are_numbered_in_order(self):
        folder = self.sounds(["01_a.mp3", "1_b.mp3", "wind.mp3"])
        self.save([task("a")], decisions=[{"ask": "Pick", "sounds": [folder]}])
        link, listen = self.listen(self.page())
        numbers = [part.split("</span>")[0] for part in listen.split('<li><span class="n">')[1:]]
        self.assertEqual(["1", "2", "3"], numbers)

    def test_sounds_outside_the_project_or_too_large_are_left_out(self):
        outside = self.root.parent / "elsewhere.mp3"
        outside.write_bytes(b"x")
        folder = self.sounds(["a.mp4", "b.mp3", "c.mp3"])
        self.save([task("a")], decisions=[{"ask": "Pick", "sounds": [str(outside), "../elsewhere.mp3", folder]}])
        with mock.patch.object(board, "MEDIA_TOTAL", 2 * len(b"RIFFa.mp4")):
            content = self.page()
        link, listen = self.listen(content)
        self.assertNotIn("elsewhere", listen)
        self.assertEqual(1, listen.count("<audio controls"))
        self.assertEqual(1, listen.count("<video controls"))
        self.assertIn("1 files were left out", listen)

    def test_no_sounds_means_no_listening_button(self):
        self.save([task("a")], decisions=[{"ask": "Pick", "sounds": ["missing"]}])
        self.assertNotIn('class="listen-link"', self.page())
        self.assertEqual([], list(self.home.glob("listen-*.html")))

    def test_two_decisions_with_the_same_title_keep_their_own_listening_pages(self):
        first, second = self.sounds(["1_a.mp3"], "c/one"), self.sounds(["1_b.mp3"], "c/two")
        self.save([task("a")], decisions=[{"title": "Pick", "ask": "Pick", "sounds": [first]},
                                          {"title": "Pick", "ask": "Pick", "sounds": [second]}])
        content = self.page()
        links = [part.split('"')[0] for part in content.split('class="listen-link"><a class="chip good" href="')[1:]]
        self.assertEqual(2, len(set(links)))
        self.assertIn("c/one/1_a.mp3", (self.home / links[0]).read_text(encoding="utf-8"))
        self.assertIn("c/two/1_b.mp3", (self.home / links[1]).read_text(encoding="utf-8"))

    def test_a_named_output_page_is_the_listening_page_back_link(self):
        folder = self.sounds(["1_a.mp3"])
        self.save([task("a")], decisions=[{"ask": "Pick", "sounds": [folder]}])
        out = self.home / "review.html"
        content = board.publish(self.path, out=out).read_text(encoding="utf-8")
        link = content.split('class="listen-link"><a class="chip good" href="')[1].split('"')[0]
        self.assertIn('href="review.html#decisions"', (self.home / link).read_text(encoding="utf-8"))
        other = board.publish(self.path, out=self.home / "review#2.html").read_text(encoding="utf-8")
        second = other.split('class="listen-link"><a class="chip good" href="')[1].split('"')[0]
        self.assertNotEqual(link, second)
        self.assertIn('href="review.html#decisions"', (self.home / link).read_text(encoding="utf-8"))
        self.assertIn('href="review%232.html#decisions"', (self.home / second).read_text(encoding="utf-8"))

    def test_a_file_that_grows_past_the_limit_while_copied_is_left_out(self):
        source = self.root / "big.mp3"
        source.write_bytes(b"x" * 64)
        target = self.home / "assets" / "big.mp3"
        real = os.fstat

        def small(handle):
            info = list(real(handle))
            info[6] = 1
            return os.stat_result(info)

        with mock.patch.object(board.os, "fstat", small), self.assertRaises(OSError):
            board.copy_inside(source, self.root, target, 32)
        self.assertFalse(target.exists())
        self.assertEqual([], list((self.home / "assets").glob("*.tmp")))

    def test_a_card_says_so_when_every_sound_was_left_out(self):
        folder = self.sounds(["1_a.mp3"])
        self.save([task("a")], decisions=[{"ask": "Pick", "sounds": [folder]}])
        with mock.patch.object(board, "MEDIA_BYTES", 2):
            content = self.page()
        self.assertIn('<span class="chip warn">1 files were left out', content)
        self.assertEqual([], list(self.home.glob("listen-*.html")))

    def test_sounds_must_be_a_list_of_paths(self):
        self.save([task("a")], decisions=[{"ask": "Pick", "sounds": "candidates"}])
        with self.assertRaises(ValueError):
            board.load(self.path)


if __name__ == "__main__":
    unittest.main()
