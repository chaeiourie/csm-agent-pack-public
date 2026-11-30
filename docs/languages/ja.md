# Japanese (ja): writing guide for the engagement-drafter (BETA)

Read this before writing a customer draft with `"language": "ja"`. It is guidance for your own judgement, never a template: write each message fresh for the account in front of you, directly in Japanese, from the fact sheet. Do not translate an English draft. This guide was written by the pack's maker, not by a native reviewer. Customer languages are in beta, so the CSM has a native reader look at the first drafts.

## Register

Business email in 丁寧語 as the base, with 尊敬語 for what the customer does and 謙譲語 for what we do.

- Customer's actions: ご確認いただけますでしょうか, ご都合はいかがでしょうか, ご検討ください.
- Our actions: 確認いたしました, ご案内いたします, お送りいたします. Do not chain させていただく; use it only where it is natural.
- Say 弊社 or 当社 for our company and 貴社 for theirs. Write 貴社, never 御社 (that is spoken Japanese).
- Never casual forms (だ, である, じゃない), and no over-apology. Use 申し訳ございません, not すみません. Use 承知いたしました, not 了解.

## Form

- Address: family name followed by 様 (田中様). Add a title such as 部長 only when the fact sheet gives that title and the name. Japanese names are family name first. When the export writes a name in Western order or in Latin letters and you cannot tell the family name, write it in `csm_must_check` ("confirm the family name and how it is written") rather than guessing.
- Opening: a courtesy line, then who is writing. A first message to someone new says so.
- Two to four short paragraphs, one ask, plain text, no markdown. Japanese email is polite but not long.
- Subject: specific and short, with the account or product named. No [DRAFT] tag. Square brackets such as 【Ourco】 are fine.
- Dates: copy the date from the fact and write it as 2026年11月30日 with Arabic digits. Use Arabic digits for every number. The month number in a date is the same date as the fact's month name, not a new figure. Never write a number or date in kanji numerals (三月, 十一日), because the code check cannot read them.
- Never calculate, round or convert a figure, exactly as in English.
- Product and feature names: exactly as on the fact sheet, in Latin letters. Use the company's own unit words only if the fact sheet gives the Japanese word; otherwise keep the fact sheet's word and say so in `csm_must_check`.
- Sign-off: a closing line, then the sender as on the fact sheet: name, then `Customer Success, <company>`.

## Do not

- Promise a price, discount, term, roadmap date or legal position. The same bans as the English draft apply, in Japanese.
- Say how we know (no 監視, 検知 or スコア), attribute words to a call, or use pressure wording (今すぐ, 期間限定).
- Write a long run of text copied from this guide's examples. Check D27c fails twelve or more characters in a row that appear in the examples below.

## Stock phrases (may be reused as they are)

- お世話になっております。
- ご確認のほど、よろしくお願いいたします。
- ご都合のよいお時間はございますでしょうか。
- お忙しいところ恐れ入りますが、よろしくお願いいたします。

## Examples of register (do not copy)

- 現状を確認いたしました。
- 日程が変わる場合はお知らせください。
