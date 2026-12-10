# Token cost

`scripts/token_cost.py` measures what the harness costs in tokens, from the session transcripts on this machine. It sends nothing anywhere and makes no model calls.

```sh
python3 scripts/token_cost.py report          # read new transcript lines, print the days, refresh the board file
python3 scripts/token_cost.py report --json
python3 scripts/token_cost.py fixed           # size of the skill texts in each installed plugin version
```

The daily `doctor` hook runs the same measurement (at most 15 seconds a run; an unfinished first read continues next time) and writes `boards/tokens.json`. The overview page then shows a Tokens link to `tokens.html`.

## What is measured

| Number | Meaning |
| --- | --- |
| Weighted tokens | input x 1 + cache write x 1.25 + cache read x 0.1 + output x 5, from the usage each answer reports. The weights are a fixed convention for comparing days, not a bill. |
| Tokens per request | weighted tokens of a day divided by the messages the user typed that day. Subagent usage is included. |
| Harness text | text the plugin puts into a conversation: registry candidates, notices, the board hint, and the plugin's skill bodies. Each piece is counted once as a cache write, then as a cache read on every later main-thread call until the conversation is summarised. |
| Other fixed text | the skill list, instruction files (CLAUDE.md), skills from outside the plugin, and other hooks. Shown for scale; not part of the harness share. |
| Skill text per version | size of the `SKILL.md` files in each plugin version still in the plugin cache. |

## Limits

- Text size is an estimate: bytes divided by 4. Korean text is usually more tokens than that.
- A day mixes projects, models, and kinds of work, and several plugin versions can be installed on one day. A change between two days is a hint, not proof. To judge one harness change, compare the same project over several days before and after, or run the same task both ways.
- The measurement shows what the harness costs. It cannot show what the harness saves (rework avoided by checks and reviews).
- A request longer than 200,000 bytes or with only an image is not counted as a request, so tokens per request reads slightly high.
- On a machine with many old transcripts the daily hook needs several runs to finish the first read; the page says so until then. Run `token_cost.py report` once to finish it at once.
- Hook messages shown only to the user (`systemMessage`) and the scripts' own running time are not counted.
- State is kept in `~/.cache/engineering-workflow/token-cost/state.json` (`HARNESS_TOKEN_COST` to move it). Delete it to measure again from the start.
