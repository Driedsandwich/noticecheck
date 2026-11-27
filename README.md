# NoticeCheck — Application Checklist

Paste a scholarship, hackathon, or other application notice and select **Check**. NoticeCheck lists deadlines, eligibility, and what to submit. The default check is free and keeps the notice on your device. Each item must have a quote that appears exactly in the notice. If two deadlines conflict, NoticeCheck shows both. Ask the organizer which one applies.

## Try the web app

```sh
python3 -m http.server --bind 127.0.0.1 --directory web 8000
```

Open `http://127.0.0.1:8000/` in your browser. Try the example or paste your own notice. After you select **Check**, the page shows each deadline in your device's time zone alongside the original wording. If the time or time zone is unclear, the page asks you to check the notice. Use the Done boxes to track your progress. Each new checklist starts with empty boxes. For conditional submissions, read the condition to see whether it applies to you.

To publish on GitHub Pages, put the contents of `web/` at the root of the publish artifact or branch. The page uses standard browser features and needs no build step. Change the gray color scheme using the CSS variables in `:root`. The footer links to license notices. [Stylesheet](web/styles.css) · [Third-party notices](web/THIRD_PARTY_NOTICES.txt)

The optional AI check requires your own Anthropic API key. Before you select **Check**, the page tells you that it will send the full notice to Anthropic. It also sends a custom prompt to the Anthropic Messages API for Haiku to read. API charges may apply. The browser checks the quotes locally. Your key is stored in this tab's `sessionStorage`. Select **Clear key** to remove it. Live API access and model availability for individual accounts are unverified. [Original prompt](prompt.txt)

## Use the CLI, MCP, or browser API

```sh
python3 -m pip install .
noticecheck check notice.txt
noticecheck check - < notice.txt
```

The CLI writes JSON to standard output. The default check runs locally. If your Claude CLI is signed in, `noticecheck check --llm notice.txt` sends the full notice and the original prompt to Anthropic for Haiku to read. It checks the quotes locally.

Install the official MCP SDK with `python3 -m pip install '.[mcp]'`. Start `noticecheck-mcp` from your client over stdio and call `check_notice` with `{"text":"Full notice text"}`. After the checklist page loads, call `window.noticecheck.check(text)` from JavaScript on the page to run the local check. The result includes `deadlines`, `eligibility`, `deliverables`, `conflicts`, and `dropped`, the number of items removed because their quotes could not be verified. [For AI agents](web/agents.html)

## dev で直したこと

- 締切の候補を、応募・提出などを締め切る記述から取り出します。`after the deadline` のような締切への言及から発表日を拾うケースを修正しました。
- 追記の掲載日や、括弧内にある同じ締切の UTC 換算を別の締切候補にするケースを抑えました。
- 日付・時刻・時間帯を比べ、時間帯だけ変わった食い違いも残します。同じ瞬間を表す換算や締切の念押しは食い違いに数えません。

修正に使ったのは dev の本文だけです。正解ファイルは読み取りを固定してから採点器に渡しました。test の本文と正解を使う採点は、固定後に一度実行しました。

## 測定結果

### dev

| 指標 | 旧決まり | 改良した決まり | 専用の頼み文＋Haiku |
| --- | --- | --- | --- |
| 締切（日付・時間帯） | 24/24 | 24/24 | 24/24 |
| 締切（時刻も一致） | 24/24 | 24/24 | 24/24 |
| 資格 | 24/24 | 24/24 | 23/24 |
| 提出物 | 24/24 | 24/24 | 24/24 |
| 3欄すべて正 | 24/24 | 24/24 | 23/24 |
| 食い違いを残した案内 | 7/10 | 10/10 | 10/10 |
| うち時間帯だけ変わった案内 | 0/3 | 3/3 | 3/3 |
| 食い違いの誤検出（案内） | 5/14 | 0/14 | 0/14 |
| 無関係な日付を締切に入れた案内 | 6/24 | 0/24 | 0/24 |
| 原文にある引用（除外前） | 266/266 | 249/249 | 251/251 |

### test

| 指標 | 旧決まり | 改良した決まり | 専用の頼み文＋Haiku | 普通の頼み文＋Haiku | 普通の頼み文＋Sonnet | 普通の頼み文＋Opus |
| --- | --- | --- | --- | --- | --- | --- |
| 締切（日付・時間帯） | 24/24 | 24/24 | 24/24 | 21/24 | 21/24 | 23/24 |
| 締切（時刻も一致） | 24/24 | 24/24 | 24/24 | — | — | — |
| 資格 | 24/24 | 24/24 | 24/24 | 23/24 | 23/24 | 23/24 |
| 提出物 | 24/24 | 24/24 | 24/24 | 24/24 | 24/24 | 24/24 |
| 3欄すべて正 | 24/24 | 24/24 | 24/24 | 20/24 | 20/24 | 22/24 |
| 食い違いを残した案内 | 7/10 | 10/10 | 10/10 | 10/10 | 7/10 | 10/10 |
| うち時間帯だけ変わった案内 | 0/3 | 3/3 | 3/3 | — | — | — |
| 食い違いの誤検出（案内） | 5/14 | 0/14 | 0/14 | 10/14 | 8/14 | 9/14 |
| 無関係な日付を締切に入れた案内 | 5/24 | 0/24 | 0/24 | 12/24 | 20/24 | 20/24 |
| 原文にある引用（除外前） | 264/264 | 249/249 | 247/247 | 305/305 | 300/300 | 311/311 |

旧決まりと専用の頼み文を使った Haiku は既存の結果です。普通の頼み文の AI は test のみで、引用は除外せず数えています。「—」の箇所は比較元の表に値がありません。締切の採点で許される時間帯の別名と、引用の空白の扱いは元の採点器の規則に従いました。Web・CLI・MCP の表示用照合は、空白も含めて文字列がそのまま原文にあることを確認します。 [旧決まりと専用 Haiku](results.md) · [普通の頼み文の比較](strong_results.md)

## Run the checks

The browser interaction tests use jsdom. The checks were run with Node v26.

```sh
npm ci
npm test
npm run parity -- --set dev
npm run parity -- --set test
```

The Python and JavaScript outputs matched on all fields for 24/24 dev notices and 24/24 test notices. The HTML contained 4/4 required messages, and all 7/7 Node tests passed. The Node tests cover the page from initial load through results and use mock AI replies.

In earlier checks, the installed CLI returned the same JSON for file and standard input, and the official MCP client returned matching results over stdio. A mock Claude CLI verified that `--llm` used the original prompt and removed items with missing quotes.

To run scoring and compare outputs together, use `node scripts/parity.mjs --set test --score`. It returns scores and SHA-256 hashes of the checked code as JSON. Only `--score` loads the answer files.

## Limits

- The notices are fictional English examples with simple formats. Both versions of the rules got all three categories right for 24/24 notices in each set. With the general prompt, the number of quotes missing from the source was 0/305 for Haiku, 0/300 for Sonnet, and 0/311 for Opus. Performance on real notices is unmeasured. [General prompt comparison](strong_results.md)
- The rules cover wording found in the English development examples. Quote verification checks for an exact text match. Read the quotes and check the organizer's guidance before applying.
- Appearance in a real browser, screen-reader output, and live API access are unverified.

## 測りのファイル

- `make_notices.py` は英語の架空案内を生成します。本文は `notices_*.json`、正解は `gold_*.json` です。
- `baseline.py` と `web/rules.mjs` が改良した読み取りです。元の測定で保存された `baseline_out_*.json` と `freeze.json` は旧版の記録です。
- `extract_llm.py`、`prompt.txt`、`cache.jsonl`、`calls.jsonl` は元の Haiku 測定の資料です。実行時の頼み文は `noticecheck/prompt.txt` と `web/prompt.mjs` に同梱し、元の文との一致を Node で検査します。
- `verify_quotes.py` は引用の照合、`evaluate.py` は元の採点器です。`scripts/parity.mjs` が今回の一致確認と採点を行います。

## 採点の決まり (測る前に固定)

- **対象は案内ごと**。返りに無い案内 (id が返らなかった) は空の抽出として誤に数える (落とさない)。「壊れた返り」= JSON が読めない・配列でない・id の集合が束と合わない。壊れたら 1 回だけ送り直し、それでも壊れたら束の 4 本とも空。
- **引用の照合** (`verify_quotes.py`): 引用が「その案内の本文」に空白の違いだけでそのままある (大文字小文字・句読点は区別)。無い・空の項目は落とす。食い違いの項目は quote_a と quote_b の両方が要る。**引用率の分母は落とす前の全項目**。3 欄と食い違いの採点は、落とした後の出力で行う。比べる相手の引用率は文をそのまま写す作りなので 100% (測っているのではなく作りの上の値)。
- **締切**: 正解の各締切 (本文の締切・食い違いなら追記の締切も) について、返りの deadlines に「日付が一致 かつ 時間帯が同じ群」の項目があること。**食い違いの案内は本文と追記の両方を拾って正** (新しい方だけ・古い方だけは誤)。UTC 換算が併記された案内は、本文の表記か換算後 (UTC) のどちらでもよい。時間帯の別名は同じ群に寄せる (PT/PST/Pacific Time・ET/EST/Eastern Time・UTC/GMT・JST/GMT+9/UTC+9・IST/GMT+5:30・CET・AoE)。時間帯が null・読めない・群が違う場合は誤。「上に時刻も一致」の行は、さらに時刻 (HH:MM) も合う場合 (参考)。
- **関係の無い日付の取り違え**: deadlines に入った項目の日付が、その案内の関係の無い日付 (発表日・開始日・説明会・追記の発表日の移動先) に当たり、正解の締切の日付ではないものを、**ラベルの中身にかかわらず**数える (案内の数と項目の数の両方)。
- **資格**: 年齢=正解の上限・下限の整数と一致 (正解に年齢が無い案内では、年齢の項目が出ていたら誤) かつ引用に正解の句 (anchor) を含む / 学生の区分=列挙値が一致 (他の値が混ざったら誤) かつ引用に anchor / 国=mode (only・except・worldwide) と国名の集合が一致 (US/USA/UK などは寄せる) かつ引用に anchor / 例外=正解の例外の文ごとに、引用にその句を含む例外の項目があること (緩い採点: 値の中身は見ない)。資格の正=4 つ全部。正解に無い例外の項目数は別に数える。
- **出す物**: 正解の各項目について、返りの項目のうち「引用に正解の句を含む」ものが 1 つ以上あり、その全部の状態 (必須・任意・条件つき) が正解と一致すること。条件つきは、さらに condition が空でなく引用に条件の句を含むこと。項目の名前の同義語表には頼らない。正解に無い項目 (引用が正解の句のどれも含まない) は別に数える。出す物の正=全項目。
- **食い違い**: 罠あり=返りの conflicts に、quote_a と quote_b がそれぞれ本文の締切文と追記の文に当たる (日付の表記、時間帯だけの変更の案内では「時刻+時間帯」の表記を含む) 項目があること。**罠なしの案内で conflicts に 1 つでも出たら誤検出**に数える (「毎回食い違いと言う」方法が満点にならないように、残した率と並べる)。誤検出のうち topic が deadline のものも別に数える。資格の例外のような「規則と例外」は食い違いに数えない。
- **3 欄ぜんぶ正** = 締切・資格・出す物がどれも正。
- 合わせ用 (dev) は頼み文と比べる相手を直してよい。測り用 (test) は測りの前に中を見ず、測りの後に何も直さない。
