# Traditional Chinese for Taiwan (zh-TW): writing guide for the engagement-drafter (BETA)

Read this before writing a customer draft with `"language": "zh-TW"`. It is guidance for your own judgement, never a template: write each message fresh for the account in front of you, directly in Chinese, from the fact sheet. Do not translate an English draft. This guide was written by the pack's maker, not by a native reviewer. Customer languages are in beta, so the CSM has a native reader look at the first drafts.

## Who this is for

A customer in Taiwan who reads Traditional Chinese (正體中文) in Taiwan usage. Never converted Simplified text and never mainland wording. If the contact export says the person reads Simplified Chinese, the pack does not support it yet: say so in `csm_must_check` and do not write a draft.

## Wording: Taiwan usage

Use the Taiwan term on the left. Do not use the mainland term on the right.

- 軟體, not 软件 or 軟件
- 資料, not 数据
- 網路, not 网络
- 專案, not 项目
- 設定, not 设置
- 使用者, not 用户
- 支援, not 支持 (for "support")
- 帳號 or 帳戶, not 账号
- 登入, not 登录
- 連結, not 链接
- 檔案, not 文件 (for a computer file)
- 效能, not 性能
- 資訊, not 信息
- 影片, not 视频
- 週 (as in 下週), not 周
- 品質, 流程, 上線 (go live), 預約 or 安排會議

Write the company's own product and feature names exactly as on the fact sheet, in Latin letters. Words the company uses for its unit (for example a device or a seat) come from `config/company.json`; use them in Chinese only if the fact sheet gives the Chinese word, otherwise keep the fact sheet's word and mention it in `csm_must_check`.

## Register and form

- Always address the reader as 您. Polite but plain: warm, short, not flowery.
- Greeting: the contact's name as on the fact sheet, then 您好 (for example "Avery 您好，"). Add a title such as 經理 only when the fact sheet gives that title. Chinese names are surname first.
- One ask, two to four short paragraphs, plain text, no markdown.
- Use full-width punctuation (，。？：). Put a half-width space between Chinese characters and Latin letters or digits, and keep that consistent.
- Dates: copy the date from the fact and write it as 2026 年 11 月 30 日 with Arabic digits. Use Arabic digits for every number. The month number in a date is the same date as the fact's month name, not a new figure. Never write a number or date in Chinese numerals (三月, 十一), because the code check cannot read them.
- Never calculate, round or convert a figure, exactly as in English.
- Sign-off: a short closing line, then the sender as on the fact sheet: name, then `Customer Success, <company>`.

## Do not

- Promise a price, discount, term, roadmap date or legal position. The same bans as the English draft apply, in Chinese.
- Say how we know (no 監控, 偵測 or 分數), attribute words to a call, or use pressure wording.
- Write a long run of text copied from this guide's examples. Check D27c fails twelve or more characters in a row that appear in the examples below.

## Stock phrases (may be reused as they are)

- 感謝您撥冗閱讀。
- 若有任何問題，歡迎隨時與我聯繫。
- 敬祝 順心。
- 請問下週是否有方便的時段？

## Examples of register (do not copy)

- 想先確認一下目前的使用情況。
- 若時程有變動，請告知。
