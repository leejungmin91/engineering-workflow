import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import board
import doctor
import notices
import talk_save

SESSION = "11111111-2222-3333-4444-555555555555"
NOW = 1796800000


def user(text, at="2026-12-09T01:00:00Z"):
    return {"type": "user", "timestamp": at, "message": {"role": "user", "content": text}}


def reply(text):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def summary():
    return {"type": "user", "isCompactSummary": True, "message": {"role": "user", "content": "summary"}}


class DoctorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.app = self.root / "work" / "game"
        (self.app / ".harness").mkdir(parents=True)
        self.config = self.root / "registry.json"
        self.config.write_text(json.dumps({"apps": [{"name": "game", "path": str(self.app)}]}))
        self.claude = self.root / "claude"
        (self.claude / "projects" / "p").mkdir(parents=True)
        self.transcript = self.claude / "projects" / "p" / f"{SESSION}.jsonl"
        patcher = mock.patch.dict("os.environ", {
            "HARNESS_TALK": str(self.root / "talk"), "HARNESS_HOOK_LOG": str(self.root / "hook-log"),
            "HARNESS_REGISTRY_CONFIG": str(self.config), "HARNESS_REGISTRY_LOG": str(self.root / "registry-log"),
            "HARNESS_BOARD_HOME": str(self.root / "boards"), "HARNESS_NOTICES": str(self.root / "notices"),
            "HARNESS_TOKEN_COST": str(self.root / "token-cost"),
            "CLAUDE_CONFIG_DIR": str(self.claude)})
        patcher.start()
        self.addCleanup(patcher.stop)
        doctor.os.environ.pop("CLAUDE_PROJECT_DIR", None)

    def lines(self, *entries):
        with open(self.transcript, "a", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(dict(entry, cwd=str(self.app)), ensure_ascii=False) + "\n")

    def keys(self, **extra):
        return [item["key"] for item in doctor.run(self.now(), **extra)]

    def now(self):
        return self.transcript.stat().st_mtime + 60 if self.transcript.exists() else NOW

    def test_a_summary_after_unsaved_exchanges_is_found_and_repaired(self):
        self.lines(user("하나"), reply("1"), user("둘"), reply("2"), user("셋"), reply("3"), summary(), user("넷"), reply("4"))
        self.assertEqual(self.keys(), ["talk-unsaved"])
        found = doctor.run(self.now(), repair=True)
        self.assertIn("saved 1 notes", found[0]["text"])
        self.assertEqual((found[0]["names"], found[0]["saved"]), (SESSION[:8], 1))
        self.assertIn(SESSION[:8], found[0]["text"])
        note = next((self.root / "talk" / "game").glob("*.md")).read_text(encoding="utf-8")
        self.assertIn("하나", note)
        self.assertEqual(self.keys(), [])

    def test_a_summary_right_after_a_normal_save_is_not_reported(self):
        self.lines(user("하나"), reply("1"), user("둘"), reply("2"), user("셋"), reply("3"))
        talk_save.save({"hook_event_name": "PreCompact", "session_id": SESSION, "transcript_path": str(self.transcript),
                        "cwd": str(self.app)}, NOW)
        self.lines(summary(), user("넷"), reply("4"))
        self.assertEqual(self.keys(), [])

    def test_save_hook_errors_are_reported_but_other_events_are_not(self):
        log = self.root / "hook-log" / "talk_save.jsonl"
        log.parent.mkdir()
        log.write_text(json.dumps({"at": "2026-12-09T10:00:00", "result": "skipped: not a save event"}) + "\n"
                       + json.dumps({"at": "2026-12-09T10:00:00", "result": "skipped: transcript is missing"}) + "\n")
        stamp = doctor.datetime.fromisoformat("2026-12-09T10:00:00").timestamp() + 3600
        self.assertEqual(doctor.check_runs(stamp), [])
        with open(log, "a") as handle:
            handle.write(json.dumps({"at": "2026-12-09T10:00:00", "result": "error: OSError"}) + "\n")
        self.assertIn("error: OSError", doctor.check_runs(stamp)[0]["text"])
        self.assertEqual(doctor.check_runs(stamp + 10 * 86400), [])

    def test_projects_and_notes_outside_the_registry_are_named(self):
        (self.root / "work" / "other" / ".harness").mkdir(parents=True)
        (self.root / "work" / "plain").mkdir()
        (self.root / "work" / "my game" / ".harness").mkdir(parents=True)
        self.config.write_text(json.dumps({"apps": [{"name": "game", "path": str(self.app)},
                                                    {"name": "My Game", "path": str(self.root / "work" / "my game")}]}))
        found = {item["key"]: item["text"] for item in doctor.check_registry()}
        self.assertTrue(found["registry-apps"].endswith(": other."))
        self.assertEqual(list(found), ["registry-apps"])

    def test_a_sync_that_keeps_rewriting_is_reported(self):
        log = self.root / "registry-log" / "sync.jsonl"
        log.parent.mkdir()
        stamp = doctor.datetime.fromisoformat("2026-12-09T10:00:00").timestamp() + 3600
        log.write_text("".join(json.dumps({"at": "2026-12-09T10:00:00", "changed": changed}) + "\n" for changed in (1014, 2, 3, 1015))
                       + json.dumps({"at": "2026-12-01T10:00:00", "changed": 5000}) + "\n")
        self.assertEqual(doctor.check_sync(stamp), [])
        with open(log, "a") as handle:
            handle.write(json.dumps({"at": "2026-12-09T10:00:00", "changed": 1013}) + "\nnot json\n")
        self.assertEqual([item["key"] for item in doctor.check_sync(stamp)], ["sync-repeats"])
        self.assertEqual(doctor.check_sync(stamp + 10 * 86400), [])

    def test_a_project_pinned_to_an_older_plugin_is_named(self):
        (self.claude / "plugins").mkdir()
        (self.claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"plugins": {
            "engineering-workflow@engineering-workflow": [
                {"scope": "user", "version": "0.6.59"},
                {"scope": "project", "version": "0.6.6", "projectPath": str(self.app)},
                {"scope": "project", "version": "0.6.4", "projectPath": str(self.root / "gone")}],
            "other@x": [{"scope": "project", "version": "0.1.0", "projectPath": str(self.app)}]}}))
        found = doctor.check_plugins()
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0]["text"].endswith(": game 0.6.6."))
        self.assertEqual(found[0]["names"], "game 0.6.6")
        self.assertTrue(doctor.behind((0, 6, 49), (0, 6, 59)))
        self.assertFalse(doctor.behind((0, 6, 50), (0, 6, 59)))
        self.assertTrue(doctor.behind((0, 5, 99), (0, 6, 0)))
        self.assertFalse(doctor.behind((0, 6, 59), (0, 6, 59)))

    def test_a_project_on_hold_is_not_named_for_its_old_plugin(self):
        (self.claude / "plugins").mkdir()
        (self.claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"plugins": {
            "engineering-workflow@engineering-workflow": [
                {"scope": "user", "version": "0.6.59"},
                {"scope": "project", "version": "0.6.6", "projectPath": str(self.app)}]}}))
        board = self.app / ".harness" / "board.json"
        board.parent.mkdir(parents=True, exist_ok=True)
        named = [({"stage": "active"}, True), ({"stage": "released", "later": True}, True), ({}, True),
                 ({"later": "yes"}, True), ({"stage": None, "later": True}, True), ({"stage": "hold"}, False), ({"later": True}, False),
                 ({"stage": "odd", "later": True}, True), ({"stage": "hold", "later": False}, False)]
        for head, expected in named:
            board.write_text(json.dumps({"title": "game", **head, "tasks": []}))
            self.assertEqual(bool(doctor.check_plugins()), expected, head)
        for text in ("not json", "[1]"):
            board.write_text(text)
            self.assertEqual(len(doctor.check_plugins()), 1, text)
        board.unlink()
        self.assertEqual(len(doctor.check_plugins()), 1)
        board.write_text(json.dumps({"stage": "hold"}))
        other = self.root / "work" / "demo"
        other.mkdir(parents=True)
        installed = self.claude / "plugins" / "installed_plugins.json"
        rows = json.loads(installed.read_text())
        rows["plugins"]["engineering-workflow@engineering-workflow"].append(
            {"scope": "project", "version": "0.6.7", "projectPath": str(other)})
        installed.write_text(json.dumps(rows))
        found = doctor.check_plugins()
        self.assertEqual([item["names"] for item in found], ["demo 0.6.7"])
        self.assertTrue(found[0]["text"].endswith(": demo 0.6.7."))

    def test_the_hook_runs_once_a_day_and_posts_the_board_file_and_notices(self):
        (self.root / "work" / "other" / ".harness").mkdir(parents=True)
        self.assertEqual([item["key"] for item in doctor.hook(NOW)], ["registry-apps"])
        saved = json.loads((self.root / "boards" / "checks.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["at"], saved["hook_at"], len(saved["findings"])), (NOW, NOW, 1))
        posted = [row["text"] for row in notices.load_all()]
        self.assertEqual(len(posted), 1)
        self.assertTrue(posted[0].startswith("HARNESS CHECK: Projects with a .harness folder are not in the registry"))
        self.assertEqual(doctor.hook(NOW + 3600), [])
        doctor.write(doctor.run(NOW + 7200), NOW + 7200)
        self.assertEqual(doctor.last_run(), NOW)
        self.assertEqual(len(doctor.hook(NOW + 21 * 3600)), 1)
        self.assertEqual(len(notices.load_all()), 1)

    def test_the_hook_also_measures_token_cost_for_the_board(self):
        self.lines(user("하나"), {"type": "assistant", "timestamp": "2026-12-09T01:00:05Z", "message": {
            "id": "m1", "role": "assistant", "content": [], "usage": {"input_tokens": 10, "output_tokens": 2}}})
        doctor.hook(self.now())
        data = json.loads((self.root / "boards" / "tokens.json").read_text(encoding="utf-8"))
        self.assertEqual((data["days"][0]["prompts"], data["days"][0]["cost"], data["apps"][0]["app"]), (1, 20, "game"))

    @unittest.skipUnless(doctor.fcntl, "no file locks on this system")
    def test_a_second_hook_does_not_run_while_one_is_checking(self):
        (self.root / "work" / "other" / ".harness").mkdir(parents=True)
        (self.root / "boards").mkdir()
        with open(self.root / "boards" / ".checks.lock", "w") as held:
            doctor.fcntl.flock(held, doctor.fcntl.LOCK_EX)
            self.assertEqual(doctor.hook(NOW), [])
            self.assertFalse((self.root / "boards" / "checks.json").exists())
        self.assertEqual(len(doctor.hook(NOW)), 1)

    def test_the_repair_reads_a_whole_large_transcript_and_leaves_the_open_exchange(self):
        self.lines(*[entry for number in range(12) for entry in (user(f"질문 {number}"), reply(f"답 {number}"))], summary(),
                   user("아직 답이 없는 말"))
        with mock.patch.object(doctor.talk_save, "FIRST_READ", 4000):
            doctor.run(self.now(), repair=True)
            self.assertEqual(doctor.talk_save.FIRST_READ, 4000)
        text = "".join(path.read_text(encoding="utf-8") for path in (self.root / "talk" / "game").glob("*.md"))
        self.assertIn("질문 0", text)
        self.assertIn("답 11", text)
        self.assertNotIn("아직 답이 없는 말", text)
        self.lines(reply("이제 답"))
        doctor.talk_save.save({"hook_event_name": "SessionEnd", "session_id": SESSION, "transcript_path": str(self.transcript),
                               "cwd": str(self.app)}, self.now() + 5)
        text = "".join(path.read_text(encoding="utf-8") for path in (self.root / "talk" / "game").glob("*.md"))
        self.assertEqual((text.count("): 아직 답이 없는 말"), text.count("답: 이제 답")), (1, 1))

    def test_one_failing_check_does_not_hide_the_others(self):
        (self.root / "work" / "other" / ".harness").mkdir(parents=True)
        with mock.patch.object(doctor, "check_sync", side_effect=RuntimeError("boom")):
            self.assertEqual(self.keys(), ["registry-apps", "check-failed"])


class BoardChecksTests(unittest.TestCase):
    def test_the_overview_lists_findings_above_the_projects_and_ignores_a_broken_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "checks.json"
            path.write_text(json.dumps({"at": 1796862420, "findings": [
                {"key": "k", "text": "Notes <b>lost</b>", "fix": "Read the log."}, {"key": "bad"}, "junk",
                {"key": "talk-unsaved", "names": "4e45f98f, <i>x</i>", "saved": 143, "text": "English text.", "fix": "English fix."}]}))
            rows = board.check_rows(folder)
            self.assertEqual(rows[0], {"text": "Notes <b>lost</b>", "fix": "Read the log.", "at": 1796862420000})
            korean = board.overview([], "ko", checks=rows)
            self.assertIn("하네스 점검 2", korean)
            self.assertIn("Notes &lt;b&gt;lost&lt;/b&gt;", korean)
            self.assertIn("저장되지 않은 세션: 4e45f98f, &lt;i&gt;x&lt;/i&gt;. 지금 143개를 저장했어요.", korean)
            self.assertNotIn("English text.", korean)
            self.assertNotIn("English fix.", korean)
            self.assertIn("hook-log/talk_save.jsonl에서 볼 수 있어요.", korean)
            self.assertIn("</span> Notes &lt;b&gt;", korean)
            self.assertIn('data-at="1796862420000"', korean)
            self.assertLess(korean.index('id="checks"'), korean.index('class="quiet"'))
            english = board.overview([], "en", checks=rows)
            self.assertIn("English text.", english)
            self.assertIn("English fix.", english)
            path.write_text(json.dumps({"at": 1, "findings": [{"text": f"n{i}", "fix": ""} for i in range(30)]}))
            self.assertEqual(len(board.check_rows(folder)), board.CHECK_ROWS)
            path.write_text(json.dumps({"at": 1, "findings": [{"key": "plugin-pins", "text": "Old text.", "fix": "", "saved": True},
                                                                {"key": "sync-repeats", "text": "Sync text.", "fix": ""}]}))
            page = board.overview([], "ko", checks=board.check_rows(folder))
            self.assertIn("Old text.", page)
            self.assertNotIn("Sync text.", page)
            self.assertNotIn("저장했어요", page)
            path.write_text("[1, 2")
            self.assertEqual(board.check_rows(folder), [])
        self.assertNotIn('id="checks"', board.overview([], "ko"))

    def test_every_finding_the_doctor_can_post_has_korean_words(self):
        source = (HERE.parent / "scripts" / "doctor.py").read_text(encoding="utf-8")
        import re
        self.assertEqual(sorted(set(re.findall(r'"key": "([\w-]+)"', source))), sorted(board.CHECK_KO))


if __name__ == "__main__":
    unittest.main()
