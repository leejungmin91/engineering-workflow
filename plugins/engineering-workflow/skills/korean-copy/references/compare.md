# Compare copy with real apps

A rule list says what to avoid; real apps show what reads naturally. Before writing copy for a moment the
project has not looked up yet (sections 1 and 2), and before rewriting copy the user called awkward (all sections),
put it next to how well-known apps say the same thing.

## 1. List the moments

Group the strings by the moment they appear in, not by screen: first run, permission request, empty list, loading,
success, error with a fix, error without one, confirm before deleting, paywall, push notification, settings label.
Read the code to know when each one shows (see "Before writing" in the skill).

## 2. Collect references for each moment

Use sources that show real wording, newest first:

- Store screenshots of similar apps. The `app-idea-vetting` skill already collects them for a new app (Korea first);
  reuse its folder before downloading again.
- Published writing guides: Toss [8 writing principles](https://toss.tech/article/8-writing-principles-of-toss) and
  the [Apps in Toss UX writing guide](https://developers-apps-in-toss.toss.im/design/ux-writing.md) for 해요-style
  service apps. For games, collect system messages and item text from Korean releases of well-known games in the
  same genre; do not hold a game to a service app's guide.
- Screens on the user's phone, only when the user offers them.

Take two or three references per moment. Write down where each came from (app, version or date, screen). Quote
short strings only; do not copy whole screens of another app's text into this app.

## 3. Show them side by side

Make one table or draft page per moment group and put it on the dashboard drafts page (see the `design-drafts`
skill), or in the reply for a few strings:

| Moment | Now | Reference (source) | Proposed | Why |
| --- | --- | --- | --- | --- |
| Empty list | 저장된 사진이 없습니다. | 긍정적 말하기: "안 돼요, 없어요" → "~하면 할 수 있어요" (Apps in Toss UX writing guide) | 사진을 저장하면 여기에 모여요. | 해요 app, says what to do instead of what is missing |

The proposal follows this app's style sheet, not the reference's: a 합니다-style game keeps 합니다체 even when the
reference uses 해요체.

## 4. Apply after the user picks

Change the strings the user approved, run `copy_check.py`, and add each user correction to the correction log so it
does not come back. For a new tone across the app, change one screen first and show it, as with any design change.
