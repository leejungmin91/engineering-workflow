# AI tells in Korean app copy

Generated Korean reads as generated in a few repeatable ways. The script warns on the phrases below; the reading
list after it covers what a pattern cannot see. Judge by clusters, not single hits: correct spelling, one consistent
formal style, a passive verb, or a long sentence is ordinary Korean and is not a tell.

## What the script flags (`ai-tell`)

| Pattern | Examples | Instead |
| --- | --- | --- |
| Chat-assistant leftovers | 도움이 되셨길 바라요, 물론입니다, 궁금한 점이 있으시면 | Say the result. An app is not a chat partner |
| Flattery | 좋은 질문이에요, 탁월한 선택이에요 | Drop it |
| Empty reassurance | 걱정 마세요, 안심하세요 | Say what the app did: "자동으로 저장했어요" |
| Announcing | 지금부터 알아볼게요, 살펴보겠습니다 | Start with the content |
| "Not X but Y" | 단순한 메모가 아니라 | Say what it is |
| Translated phrasing | ~를 통해, ~를 가지고 있어요, 만약, 그것은 | A plain verb: "버튼을 눌러 저장해요" |
| Stock conclusions | 결론적으로, 궁극적으로, 요컨대 | Drop it |
| Dashes | — – -- | A comma, a period, or two sentences |
| Exclamation pile-up | two `!` in one text | One at most, for real good news |
| Emoji | any | The app's icon set, with a screen-reader label |
| Stacked buzzwords | two or more of 다양한, 혁신적, 원활, 극대화, 최적화된, 완벽한, 놀라운, 스마트한, 획기적, 차별화된, 손쉽게, 효율적, 강력한 | Keep the one that says something, or a number |
| Extra honorifics (해요 apps) | ~하시겠어요?, ~시나요?, ~께서, 여쭈- | "예약할까요?", "어디로 가요?", 에게, 묻다 |
| Stiff 되어요 (해요 apps) | 되어요, 되었어요 | 돼요, 됐어요 |

A hit that is right for the app goes into the style sheet's `allow` list with the reason in the commit message.

## Read for these (no pattern)

- A sentence that carries no information: "더 나은 경험을 위해 노력하고 있어요."
- An error that says what failed but not what to do next.
- Three items listed for rhythm, where the third adds nothing.
- Every string a full 해요 sentence, headings, buttons, and labels included. See "Form by role" in the skill.
- One thing called by several names on one screen; use the first name everywhere.
- A thing doing what a person does: "데이터가 말해줘요".
- Several short punchy sentences in a row, written for drama.
- Pushing or scaring the reader into an action ("지금 안 하면 손해예요").
- A negative where a positive says the same: "안 돼요" when "~하면 할 수 있어요" fits.

## Not tells

- One consistent formal style (합니다체) in a game or a legal notice.
- 해요 sentences in the body of an app whose sheet says `haeyo`, when headings and buttons keep their own forms.
- Passive verbs where nobody acts: 저장되었습니다, 연결이 끊겼어요.
- Hedging that carries real uncertainty in medical, legal, or money notices.
- Noun-form labels (`켬`, `받음`, `3개 획득`) on buttons, chips, and game logs.

## Sources

- Patterns adapted from [IsaacEryn/humanizer-ko](https://github.com/IsaacEryn/humanizer-ko) (MIT, version 1.5.1,
  read 2026-12-07), itself based on Wikipedia "Signs of AI writing" and
  [blader/humanizer](https://github.com/blader/humanizer), and from
  [epoko77-ai/im-not-ai](https://github.com/epoko77-ai/im-not-ai) (MIT, v2.4.8). Only the ideas were taken, chosen
  for short app copy and reworded; no text or code was copied.
- Toss, [8 writing principles](https://toss.tech/article/8-writing-principles-of-toss) (no pressure, no empty
  sentences) and the [Apps in Toss UX writing guide](https://developers-apps-in-toss.toss.im/design/ux-writing.md)
  (read 2026-12-07: 되어요 → 돼요, 없어요 → 있어요, 안 돼요 → ~하면 할 수 있어요, 계시다 → 있다, 여쭈다 → 묻다,
  께 → 에게). `~시겠어요` and `~시나요` come from secondary summaries of the same guide whose text is in images; they
  were not read in the source. These rules describe 해요-style service apps; games keep their own style sheet.
