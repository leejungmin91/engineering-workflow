import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import board
import token_cost

SESSION = "11111111-2222-3333-4444-555555555555"
AT = "2026-12-09T03:00:00Z"
DAY = token_cost.day(AT)


def ask(text):
    return {"type": "user", "timestamp": AT, "message": {"role": "user", "content": text}}


def answer(key, read=0, output=0, write=0, given=0):
    return {"type": "assistant", "timestamp": AT, "message": {"id": key, "role": "assistant", "content": [], "usage": {
        "input_tokens": given, "cache_creation_input_tokens": write, "cache_read_input_tokens": read, "output_tokens": output}}}


def attach(**extra):
    return {"type": "attachment", "timestamp": AT, "attachment": extra}


def hint(text):
    return attach(type="hook_additional_context", hookEvent="UserPromptSubmit", content=[text])


def summary():
    return {"type": "user", "timestamp": AT, "isCompactSummary": True, "message": {"role": "user", "content": "summary"}}


class TokenCostTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.app = self.root / "work" / "game"
        self.app.mkdir(parents=True)
        config = self.root / "registry.json"
        config.write_text(json.dumps({"apps": [{"name": "game", "path": str(self.app)}]}))
        self.claude = self.root / "claude"
        (self.claude / "projects" / "p").mkdir(parents=True)
        self.transcript = self.claude / "projects" / "p" / f"{SESSION}.jsonl"
        patcher = mock.patch.dict("os.environ", {
            "HARNESS_TOKEN_COST": str(self.root / "token-cost"), "HARNESS_BOARD_HOME": str(self.root / "boards"),
            "HARNESS_REGISTRY_CONFIG": str(config), "CLAUDE_CONFIG_DIR": str(self.claude)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def lines(self, *entries, path=None, end="\n"):
        path = path or self.transcript
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            for entry in entries:
                handle.write(json.dumps(dict(entry, cwd=str(self.app / "deep")), ensure_ascii=False) + end)

    def row(self):
        return token_cost.scan()["days"][f"{DAY}|game"]

    def test_usage_is_counted_once_per_answer_and_requests_exclude_system_text(self):
        self.lines(ask("만들어줘"), answer("a", read=1000, output=10, write=100, given=5), answer("a", read=1000, output=10),
                   ask("<system-reminder>x</system-reminder>"), answer("b", read=2000, output=20))
        row = self.row()
        self.assertEqual((row["prompts"], row["calls"], row["read"], row["output"], row["write"], row["input"]),
                         (1, 2, 3000, 30, 100, 5))
        self.assertEqual(token_cost.weighted(row), 5 + 125 + 300 + 150)

    def test_hook_text_is_carried_on_every_later_call_until_a_summary(self):
        text = "Registry candidates for this prompt. " + "x" * 363
        self.lines(ask("하나"), hint(text), answer("a"), answer("b"), summary(), answer("c"),
                   hint("Notices other sessions on this machine left"), answer("d"))
        row = self.row()
        self.assertEqual((row["direct_registry"], row["carried_registry"]), (100, 100))
        self.assertEqual((row["direct_notices"], row.get("carried_notices", 0), row["summaries"]), (11, 0, 1))
        self.assertEqual(token_cost.share(row, token_cost.HARNESS), 125 + 10 + 11 * 1.25)

    def test_text_put_back_just_before_a_summary_line_is_still_carried_after_it(self):
        self.lines(ask("하나"), answer("a"), attach(type="instructions", files=[{"path": "CLAUDE.md", "content": "d" * 400}]),
                   summary(), attach(type="invoked_skills", skills=[{"path": "plugin:engineering-workflow:game-dev", "content": "a" * 40}]),
                   answer("b"), answer("c"), attach(type="invoked_skills", skills=7), attach(type="instructions", files=3))
        row = self.row()
        self.assertEqual((row["direct_instructions"], row["carried_instructions"], row["carried_plugin-skills"]), (100, 100, 10))

    def test_skill_bodies_and_fixed_text_are_sorted_by_where_they_come_from(self):
        mine = "Base directory for this skill: /opt/c/plugins/cache/engineering-workflow/engineering-workflow/0.6.64/skills/korean-copy\n" + "가" * 40
        self.lines(dict(ask(mine), isMeta=True), dict(ask("meta words"), isMeta=True),
                   ask("Base directory for this skill: /opt/c/skills/dev-disk\nbody"),
                   attach(type="invoked_skills", skills=[{"path": "plugin:engineering-workflow:game-dev", "content": "a" * 40},
                                                          {"path": "userSettings:dev-disk", "content": "b" * 80}]),
                   attach(type="skill_listing", content="c" * 400),
                   attach(type="instructions", files=[{"path": "CLAUDE.md", "content": "d" * 800}]),
                   attach(type="hook_additional_context", content=["Contents of something else " + "e" * 13]), answer("a"))
        row = self.row()
        self.assertEqual(row.get("prompts", 0), 0)
        self.assertEqual(row["direct_plugin-skills"], token_cost.tokens(mine) + 10)
        self.assertEqual((row["direct_other-skills"], row["direct_skill-list"], row["direct_instructions"], row["direct_other-hooks"]),
                         (token_cost.tokens("Base directory for this skill: /opt/c/skills/dev-disk\nbody") + 20, 100, 200, 10))

    def test_a_second_scan_reads_only_new_whole_lines(self):
        self.lines(ask("하나"), hint("Progress board: " + "x" * 24), answer("a", read=100))
        self.lines(answer("b", read=100), end="")
        self.assertEqual(self.row()["read"], 100)
        self.lines(ask("둘"))
        self.transcript.write_text(self.transcript.read_text(encoding="utf-8").replace("}{", "}\n{", 1), encoding="utf-8")
        with open(self.transcript, "a", encoding="utf-8") as handle:
            handle.write("\n")
        row = self.row()
        self.assertEqual((row["read"], row["calls"], row["prompts"], row["direct_board"], row["carried_board"]), (200, 2, 2, 10, 10))
        self.assertEqual(self.row(), row)

    def test_subagent_usage_counts_but_carries_no_harness_text(self):
        side = self.claude / "projects" / "p" / SESSION / "subagents" / "agent-1.jsonl"
        self.lines(ask("하나"), hint("Registry candidates " + "x" * 20), answer("a", read=10), dict(answer("i", read=5), isSidechain=True),
                   answer("b"))
        self.lines(ask("side task"), answer("s", read=1000), path=side)
        row = self.row()
        self.assertEqual((row["read"], row["calls"], row["prompts"], row["carried_registry"]), (1015, 4, 1, 10))

    def test_the_report_gives_per_request_cost_and_shares_and_the_page_shows_them(self):
        self.lines(ask("하나"), hint("Registry candidates " + "x" * 3180), answer("a", read=100000, output=2000))
        plugin = self.claude / "plugins/cache/engineering-workflow/engineering-workflow/0.6.64/skills/game-dev"
        plugin.mkdir(parents=True)
        (plugin / "SKILL.md").write_text("s" * 400, encoding="utf-8")
        data = token_cost.hook()
        day = data["days"][-1]
        self.assertEqual((day["prompts"], day["cost"], day["per_prompt"], day["harness"]), (1, 20000, 20000, 1000))
        self.assertEqual((day["harness_percent"], data["week"]["harness_percent"], data["apps"][0]["app"]), (5.0, 5.0, "game"))
        self.assertEqual([(item["version"], item["total"]) for item in data["versions"]], [("0.6.64", 100)])
        folder = self.root / "boards"
        self.assertTrue(token_cost.render(folder, "ko"))
        page = (folder / "tokens.html").read_text(encoding="utf-8")
        for words in ("요청 1건당 토큰", "20k", "5.0%", "하네스 글", "0.6.64", "game"):
            self.assertIn(words, page)
        self.assertIn("tokens.html", board.overview([], "ko", tokens=True))
        self.assertNotIn("tokens.html", board.overview([], "ko"))

    def test_a_broken_board_file_makes_no_page(self):
        folder = self.root / "boards"
        folder.mkdir()
        (folder / "tokens.json").write_text("[1]", encoding="utf-8")
        self.assertFalse(board.token_page(folder, "ko"))
        self.assertFalse((folder / "tokens.html").exists())

    def test_the_time_limit_stops_the_scan_and_the_next_one_continues(self):
        self.lines(ask("하나"), answer("a", read=100))
        with mock.patch.object(token_cost.time, "monotonic", side_effect=[0, 100, 100, 100]):
            state = token_cost.scan(1)
        self.assertEqual((state["complete"], state["days"]), (False, {}))
        self.assertEqual((token_cost.scan(60)["complete"], self.row()["read"]), (True, 100))

    def test_a_scan_cut_inside_a_file_is_not_complete_and_resumes_without_counting_twice(self):
        self.lines(ask("하나"), answer("a", read=100), answer("b", read=100), answer("c", read=100))
        with mock.patch.object(token_cost.time, "monotonic", side_effect=[0, 0, 0, 0, 100, 100, 100]):
            state = token_cost.scan(1)
        self.assertEqual((state["complete"], state["days"][f"{DAY}|game"]["read"]), (False, 100))
        self.assertEqual((token_cost.scan(60)["complete"], self.row()["read"]), (True, 300))

    @unittest.skipUnless(token_cost.fcntl, "needs file locks")
    def test_a_timed_scan_skips_instead_of_waiting_for_another_scan(self):
        self.lines(ask("하나"), answer("a", read=100))
        folder = self.root / "token-cost"
        folder.mkdir()
        with open(folder / ".lock", "w") as held:
            token_cost.fcntl.flock(held, token_cost.fcntl.LOCK_EX)
            self.assertEqual(token_cost.scan(5)["days"], {})
        self.assertEqual(self.row()["read"], 100)

    def test_a_file_that_got_shorter_is_left_alone(self):
        self.lines(ask("하나"), answer("a", read=100), answer("b", read=100))
        self.row()
        self.transcript.write_text(self.transcript.read_text(encoding="utf-8").split("\n")[0] + "\n", encoding="utf-8")
        self.assertEqual((self.row()["read"], self.row()["prompts"]), (200, 1))


if __name__ == "__main__":
    unittest.main()
