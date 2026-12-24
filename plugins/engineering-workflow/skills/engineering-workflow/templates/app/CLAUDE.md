# Project rules: {{app}}

App-specific rules go in their own sections below the shared ones. The shared sections come from the app template
of the engineering-workflow skill; change them there and run `app_template.py drift` to find the apps that still
have the old text.

## Workflow

Use the engineering-workflow skill for code, configuration, and technical documentation changes, except a small
change: one that stays within a few files, touches no saved data, schema, shared state, hook, or release, and
finishes in one session. Do a small change directly and run the tests that cover it. Run the checks the change
needs, and state in the commit message which ran and which were left out.

## Progress board

Keep `.harness/board.json` current: every known task with its prerequisites, and the decisions waiting for the
user with the default in use meanwhile.

## Work records

When a board task is finished, write one record in `.harness/records/` in the same change with
`python3 scripts/record.py new "<title>" --task <id> --skills <skills used>`. The title is the commit subject.

## Reuse what another app already shipped

Before deploying, releasing to a store, or setting up push, ads, sign-in, cloud save, or a privacy policy, load the
skill that covers it (for deploys and store releases, `store-release-kr` when it is installed) before
the first step, even when the request is only "배포해". When the skill names an app that already went through it,
read that app's scripts, workflows, and records and follow its steps instead of designing new ones. Do not wait for
the user to name the other app. After the work ships, add what was new, what differed, and what failed to that
skill, with this app's name, the date, and the record that shows it, so the next app starts from it.

## Commit and push

Commit only the task's files, by name, and confirm the push reached the remote before reporting it.
