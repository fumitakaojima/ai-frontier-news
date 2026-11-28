# AI最前線新聞｜毎朝自動発行の運用仕様

状態：**プログラム実装／実アカウント接続は未検証**。この文書の作成だけでは自動発行が稼働したことにはなりません。

## 発行サイクル

毎朝08:17（日本時間）に GitHub Actions の `AI FRONTIER Daily Edition` が実行されます。GitHub側の混雑により遅延する場合があります。全候補が品質条件を満たさなければ新号は発行せず、最新の検証済み号を維持します。

### 自動処理の順序

1. 公式RSS（OpenAI、Google DeepMind、GitHub Blog、Claude Code）を読み、公開日・トピック・許可ドメイン・重複を確認
2. 元ページが取得できれば本文を、取得できなければ公式RSS内の情報だけを根拠に使用。不足する場合は公開保留
3. Workers AIが候補の根拠IDを2〜6個選択。プログラムが元の出典文を取得し直し、AIによる事実の補完を許さない
4. 選択済み原文のみを根拠として記事を生成。技術説明と適用範囲の2項目をプログラムで既存の2段落に変換。文字数・根拠・引用した原文内の数値を確認し、別のAIレビューで取得済み出典との矛盾や留保の欠落も確認。不一致なら保留
5. 記事の内容から概念CGを独自生成。画像は実製品写真、実際の操作画面、性能試験結果とは表示しない
6. 1～2記事が通過した場合のみ次号JSONと画像を作成し、全アーカイブの静的検査・Astroビルドを実施
7. 成功した場合にだけ `main` にコミットし、Cloudflare PagesのGitHub連携で本番更新を試みる

各候補のテキスト生成は原文選択・記事生成・審査の最大3回（従来の最大3回以内）。失敗時の再生成は行わず保留します。候補最大4件、各応答最大1800トークン、最大発行2記事、画像生成条件は変更しません。呼び出し上限は費用の保証ではなく、Freeプランの実契約確認が必要です。選択された原文は独立に検証された事実ではなく発表元の主張です。

APIキーを表示したり、ログに吐いたり、Gitへ格納したりしません。

## 絶対条件：月額0円

**Workers AIは必ずCloudflare Workers Freeプランで使用してください。** 2026年11月のCloudflare公式資料では、Workers Freeは1日10,000 Neuronsまで無料で、超過時はリクエストが失敗します。Workers Paidにすると超過利用が課金されるため、移行しないでください。

採用モデル：
- 日本語記事と照合：`@cf/zai-org/glm-4.7-flash`（Workers Free対象）
- 編集用概念CG：`@cf/black-forest-labs/flux-1-schnell`（Workers Freeの無料枠内で使用）
- 他社の有料生成API、画像配信、課金サービスは使用しません

同一Cloudflareアカウントで別のWorkers AI機能を大量利用した場合、無料枠を消費して本紙の発行が停止する可能性があります。**発行停止は許容、勝手に課金することは許容しない**方針です。

## 最初の1回だけ必要なアカウント設定

AIモデルをGitHub Actionsから呼ぶにはCloudflareのアカウントIDと専用APIトークンが必要です。**値をChatGPTや公開Issue、PR、README、ターミナルのスクリーンショットに貼り付けないでください。**

1. Cloudflare管理画面で Workers **Free** プランであることを確認（Paidにしない）
2. Workers AIの「Use REST API」から、必要最小限の `Workers AI Read` / `Workers AI Edit` 権限を持つ専用APIトークンを作る（Global API Keyは使わない）
3. GitHubリポジトリ `Settings → Secrets and variables → Actions → Repository secrets` に次の2つを登録する：
   - `CF_ACCOUNT_ID`：CloudflareのアカウントID
   - `CF_WORKERS_AI_TOKEN`：上で作成したWorkers AI専用APIトークン
4. 同じ `Actions → Variables` に `CF_WORKERS_FREE_CONFIRMED` を値 `true` で作成する。Freeプランを確認できた場合に限る
5. GitHub `Actions → AI FRONTIER Daily Edition → Run workflow` で手動試験する。新号生成・ビルド・自動コミット・Cloudflareへの反映が確認できれば日次自動発行のセットアップ完了

いずれかが未設定なら処理は `NO_EDITION` で安全停止します。

## 確認と異常時の対応

- `NO_EDITION`：新着なし／根拠不足／API認証不足／無料枠未確認。新号を発行しない
- `HELD`：候補記事に根拠不足、内容検査不合格、画像生成失敗などがあり保留した
- `EDITION_CREATED`：新号JSON・画像が生成された（その後のビルド・コミットの成功も別途確認する）
- `src/data/issues/YYYY-MM-DD.json`：発行済み号の永続スナップショット
- `src/data/articles.json`：最新号
- `src/data/visuals.generated.json`：自動生成画像の出典表示とalt
- `public/images/auto/*.jpg`：自動生成した概念CG

発行停止・訂正が必要なときはGitHub Actionsでワークフローを無効化し、新しい記事を公開しない状態にしてください。既存の公開記事は消しません。事実誤認の訂正は専用コミットで履歴を残してください。

## 2026-11-28 実運用 #24 を踏まえた生成指示の改善

実行 #24 は4候補すべて根拠選択に成功したが、要約60文字、適用範囲61・59・57文字で最初の形式検査に不合格。最低65文字は維持する。記事生成の終了理由は全件 stop、出力211〜319トークンで1800の上限には未到達。

根拠選択では関連する原文が十分にある場合に4〜6文を優先する（既存の2〜6文の受理条件は維持）。固定の2文の出力例を削除。記事生成時に各項目の必須文字数と目標を明示し、確認済みの適用範囲と未確認事項を区別するように指示する。根拠が足りなければ保留する。本文の機械的な水増し、検査閾値の緩和、追加AI呼び出しは行わない。

実行 #24: https://github.com/fumitakaojima/ai-frontier-news/actions/runs/46143991397

これは観測に基づく改善仮説であり、根拠の文数が原因と証明されたわけではない。実際の通過率は次回の本番ログで検証する。

## 2026-11-28 実運用 #25 を踏まえた改善

実行 #25: 4候補中、根拠選択不備2件、根拠にない数値1件、審査の出力途切れ1件。原稿検証通過1件、発行0件。#24との差は観測値であり因果効果ではない。審査出力は1800トークンで length 終了したが、内部で何を生成していたかは未確認。

根拠選択の拒否条件を変更せず、キー・型・件数・重複ID・未知ID・重複原文を区別する固定ラベルを追加。数値検査は未支持の異なる数値トークン数のみ記録し、実値は出力しない。生成指示には根拠にない数値や換算を禁止する条件を補足。審査は全材料を確認した上で短いJSON判定のみ返すよう指示し、根拠不足・矛盾・留保欠落・不確実性は拒否する。審査の受理条件、入力資料、モデル、1800トークン上限、AI呼び出し上限は維持する。

実行 #25: https://github.com/fumitakaojima/ai-frontier-news/actions/runs/46144486120

## 診断ログ

- `AI_PHASE`：根拠選択・記事生成・審査の開始を区別する。
- `AI_COMPLETION`：許可リスト内の終了理由と、応答に含まれる整数のトークン使用量のみ記録する。取得できない場合は unavailable。実費や無料枠消費量を保証しない。
- `EDITORIAL_DIAGNOSTIC`：形式検査で最初に不合格となった固定項目名、文字数、許容範囲、理由を記録する。後続の項目まで検査したことを意味しない。
- `SELECTION_DIAGNOSTIC`：最初の根拠選択不備を固定ラベルで記録。モデルの返したキー名・ID・本文は出力しない。
- `NUMERIC_DIAGNOSTIC`：根拠にない異なる数値トークン数のみ記録。
- `DRAFT_VALIDATION_OK`、`FACT_REVIEW_OK`：各判定の通過。画像生成・ビルド・公開成功とは区別する。

原稿、根拠文、プロンプト、モデルの生応答、トークンの秘密値、URL、任意のエラー文は追加ログに出さない。文字数基準、モデル、呼び出し回数、公開条件は変更しない。実運用での原因特定は新たな実行ログの確認が必要。

## 残る運用品質上の課題

- 完全独立の第三者ファクトチェックではない。自動照合は根拠ID・数値とモデル審査の組み合わせであり、誤報リスクはゼロではない
- Web本文の取得がブロックされるサイトは、公式RSSの要約だけから推測せず公開保留する可能性がある
- AI生成の概念CGはニュースを説明するための表現であり、実物・実測値・機能動作を示さない
- 技術者・研究者・PdM・ビジネス実践者の自動発掘は今回の公式ソースMVPの対象外。後続の拡張候補
- GitHub ActionsによるコミットがCloudflare Pages側で確実に新しい本番デプロイを起動するかは、認証情報登録後の実発行テストで確認が必要
- GitHub Actionsは60日間リポジトリ活動がない公開リポジトリで定期実行が停止する場合がある
- モデルとCloudflareのFree枠・使用条件は変更される可能性があるため、定期的に公式ドキュメントを確認

参考：
- https://developers.cloudflare.com/workers-ai/platform/pricing/
- https://developers.cloudflare.com/workers-ai/get-started/rest-api/
- https://developers.cloudflare.com/workers-ai/models/glm-4.7-flash/
- https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/
- https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
