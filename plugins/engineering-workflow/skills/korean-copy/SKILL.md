---
name: korean-copy
description: "Use when writing, translating, or reviewing Korean text that users will read: app screens, buttons, errors, notifications, store listings, release notes. Gives each kind of text its own form (noun-phrase headings, 합니다 statements, ~하세요 requests, noun-form buttons) and does not make every string a 해요 sentence; keeps the app's speech level, terms, and earlier corrections, with a script that fails on a speech level the sheet does not allow, avoided words, common misspellings, and broken placeholders and warns on common AI tells; then compares the copy with how well-known apps word the same moment. 한국어 문구, 말투, 맞춤법, 번역투, 존댓말, 해요체, 합니다체, 어색한 문구, AI 같은 문구, AI 티, 다른 앱 문구."
metadata:
  keywords: 한국어 문구, 말투, 맞춤법, 번역투, 존댓말, 현지화, AI 티, 어색함, UX 라이팅, Korean copy, localization, speech level, style sheet, AI tells
---

# Korean copy

Korean product text goes wrong in ways a reader notices at once and a model often does not: `합니다` on one
screen and `해요` on the next, two words for one thing, a wording the user already corrected coming back, and
sentences that read as translated. The first three are mechanical, so a script checks them. The last needs a
read, and the list below says what to look for.

## Before writing

1. Read the app's style sheet, `.harness/copy-style.json`, and its correction log,
   `.harness/copy-corrections.md`. The formats are in [references/style-sheet.md](references/style-sheet.md).
2. If the app has no style sheet, read 20 or more existing strings, write down the speech level and the terms they
   already use, and create the sheet from that. Ask the user only about a real conflict, such as two speech levels
   in equal use.
3. Look before you write (user, 2026-12-31): for a moment the style sheet and the project's recorded comparisons do
   not cover yet, first collect how similar apps and well-known Korean apps word that moment
   ([references/compare.md](references/compare.md), sections 1 and 2), and record what you found where the project
   keeps its copy notes so the lookup is not repeated. Name the apps you checked in the report.
4. Write Korean directly from what the screen has to say. Do not write English first and translate it.

## Form by role

Do not write every string as a full 해요 sentence (user, 2026-12-21: "무조건적인 해요체는 너무 ai스럽잖아"). What reads
as machine-made is one ending on headings, buttons, labels, and body alike. Give each kind of text its own form:

| Text | Form | Example |
| --- | --- | --- |
| Heading, hero line | Noun phrase or fragment, no verb ending | `첫 배포, 그다음 성장까지.` |
| Asking the reader to act | `~하세요` | `변경을 미리보기에서 확인하고 배포하세요.` |
| Saying what the product does or what is true | `합니다` | `요청 로그를 보며 다음 개선을 이어갑니다.`, `제품 예시입니다.` |
| Button, link | `~하기` or a noun | `프로젝트 시작하기` |
| Tab, chip, label, state | Noun | `만들기`, `연결하기`, `제품 예시` |

This is the sheet level `formal`, and it is the default for an app, site, or tool that has no style sheet. An app
whose sheet already says `haeyo`, `hapsyo`, or `plain` keeps it for its sentences, and still takes the heading,
button, and label rows above. Games stay `hapsyo` with noun-form system messages. Move an existing app to `formal`
only when the user asks for that app.

## Check

```bash
python3 scripts/copy_check.py                      # the sources listed in the style sheet
python3 scripts/copy_check.py lib/l10n/app_ko.arb --base lib/l10n/app_en.arb
```

It reads `.json`, `.arb`, `.strings`, `.properties`, Android `strings.xml`, and plain text, and checks only text
that contains Hangul.

Run it with a Python that has `kiwipiepy` when one exists (the harness registry's
`~/.local/share/engineering-workflow/kiwi-venv/bin/python`). The Kiwi analyzer then reads each sentence's ending,
which catches casual endings (`고마워`, `할게`, `가자`) the plain ending guess misses. A level that only Kiwi reads is
a warning, and a text Kiwi could also read as ending in a noun (`불 피해`, `얼음 갈래`) is not judged. The last line of
the output names the reader used. `COPY_CHECK_KIWI=0` forces the ending guess. Exit 0 means no errors, 1 means errors (or warnings with `--strict`), 2 means the check could
not run.

| Rule | Fails when |
| --- | --- |
| `speech-level` | A sentence ends in a different style than the sheet's `level`. With `formal`, 합니다 sentences and `~하세요` requests pass, and 해요 statements, `~세요?` questions, and 한다 fail. Without a sheet level, the minority style fails, and so does one text that mixes two |
| `term` | A word the sheet lists under a preferred term appears |
| `corrected` | A wording from the left side of the correction log appears |
| `banned` | A phrase from the sheet's `banned` list appears |
| `spelling` | One of a short list of misspellings that are never right appears, such as `되요` or `몇일` |
| `spacing` | Two spaces in a row, or a space before closing punctuation |
| `period` | The text breaks the sheet's `period` rule |
| `length` | The text is longer than the sheet's limit for its key |
| `placeholder` | With `--base`, the placeholders differ from the same key in the base file |
| `paired-particle` | Warning: `을(를)`, `이(가)`, and the like |
| `translated` | Warning: a few phrases that usually mark translated text, such as `되어집니다` or `당신` |
| `ai-tell` | Warning (the sheet's `ai_tells` can make it an error or turn it off): chat-assistant leftovers, flattery, empty reassurance, announcing, "not X but Y", `~를 통해`, stock conclusions, dashes, two exclamation marks, emoji, two or more buzzwords in one text; with `level: haeyo` also `~시겠어요`, `~시나요`, `되어요`. See [references/ai-tells.md](references/ai-tells.md) |

Labels that end in a noun, such as `설정` or `저장하기`, have no speech level and are not judged. A finding that is
right for this app goes into the sheet's `allow` list, with the reason in the commit message. Do not reword a
string only to get past the check.

## Read it once more

The script cannot tell whether a sentence sounds like a person. After it passes, read every changed string in
its place on the screen and fix these:

- A subject or `당신` that Korean would leave out.
- Passive voice where the app did something: `저장되었습니다` is fine, `저장되어졌습니다` is not, and `저장했어요`
  is often better.
- Noun chains joined by `의`, and `~에 대한`, `~를 통해`, `~하는 것이 가능합니다` where a verb would do.
- An apology or an exclamation the situation does not call for.
- An error that says what went wrong and not what to do next.
- A particle that does not fit the word a placeholder will be filled with. Reword so that no particle follows
  the placeholder, or choose the particle in code.
- A button that does not say what happens when it is pressed.
- Honorifics applied to things: `결제가 완료되셨습니다`.

Then go through the reading list in [references/ai-tells.md](references/ai-tells.md) for what a pattern cannot
catch, such as a sentence that says nothing or three items listed for rhythm. Judge by clusters: one passive or one
formal ending is normal Korean, not an AI tell.

## Compare with real apps

The lookup comes before writing (see "Before writing"). When the user calls existing copy awkward or "AI 같다", follow
[references/compare.md](references/compare.md) in full: collect how well-known apps word the same moments, and show
the current text, theirs, and the proposed text side by side before changing the strings.

## When the user corrects a wording

Add one line to `.harness/copy-corrections.md` in the same change: `- wrong => right | reason`. The check then
fails whenever the old wording comes back, in this file or any other. If the correction is a choice between two
words for one thing, add it to `terms` in the style sheet as well.

## Limits

- Speech level is read from the last word of each sentence. Unusual endings and quoted speech can be missed or
  misread. `allow` covers the second case.
- Under `formal`, a `~세요` ending counts as a request. A statement about the reader that ends the same way
  (`매일 운동하세요` said of someone) passes, and only `~이세요` and `~아니세요` after a noun are caught. A quoted
  question before the last sentence of one text is not seen.
- The misspelling list holds only forms that are wrong in every context. It is not a spell checker.
- The script does not judge tone, clarity, or whether the text fits its space on screen.
- `ai-tell` patterns are a short list for app copy. They flag phrases, not meaning, and a hit can be right for the
  app: put it in `allow` with the reason.
- Kiwi can misread a short label; that is why its own findings stay warnings.
