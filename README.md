# AI最前線新聞 | AI FRONTIER

**一次情報を起点に、AIの進化を日本語で伝えるニュースサイト。**

[公開サイト](https://ai-frontier-news.pages.dev/) · [自動発行の運用仕様](docs/AUTOPUBLISH.md) · [紙面デザイン仕様](docs/EDITORIAL_UI_DESIGN.md)

AI技術の公式発表、研究成果、開発ツールの更新を、30秒要約と技術解説の二層で届けるプロジェクトです。出典・発表日・掲載日・検証上の留意点を記事に記録します。

**ライセンス：ソフトウェアのみMIT。記事・画像・ブランド等は対象外です。** [適用範囲の詳細](docs/LICENSE_SCOPE.md)

## プロダクトの目的

AIに触れる機会を日常的に提供し、AIへの心理的ハードルを下げる。

読者が「AIって面白い」と感じ、自発的に学び、最終的には仕事で活用できるようになることを目指します。

## 技術的な特徴

- **一次情報を起点とする生成**：公式RSS・取得できた原文から根拠を選び、記事生成に利用する情報を制限する。
- **公開保留を優先する設計**：形式、根拠ID、数値、別工程のAI審査を通過した候補だけを発行対象とし、不合格なら保留する。
- **静的サイトと永続アーカイブ**：日付ごとの号をJSONに保存し、Astroで記事・バックナンバーを生成する。
- **無料枠を前提とした運用**：Cloudflare Workers Freeの確認と呼び出し上限を設け、月額0円を目指す。発行できない日は既存号を維持する。
- **外部API不要のテスト**：Pythonの自己テスト・オフライン統合テスト、コンテンツ形式検査、静的ビルドをCIで実行する。

## アーキテクチャ

```mermaid
flowchart TD
    A[公式RSS・公開原文] --> B[収集・候補選定]
    B --> C[根拠IDの選択・記事生成]
    C --> D[形式・数値・AI審査]
    D -->|不合格| H[保留・既存号を維持]
    D -->|合格| E[概念CG生成・号データ作成]
    E --> F[コンテンツ検査・Astroビルド]
    F -->|成功・変更あり| G[mainへコミット]
    G -.-> I[Cloudflare Pagesでの公開更新]
```

点線は実発行後の本番反映を別途確認する必要がある工程です。認証・無料プラン確認の不足や品質条件の未達時には、新号を発行しません。

| 技術 | 役割 |
| --- | --- |
| Astro / TypeScript | 新聞の一面・記事詳細・バックナンバーの静的生成 |
| Python | 公式情報収集、根拠選択、記事生成、審査、発行制御 |
| Cloudflare Workers AI | 記事生成・審査・編集用概念CGの生成 |
| GitHub Actions | 毎朝08:17 JSTの発行試行（遅延する場合あり）、PRのCI |
| Cloudflare Pages | 静的サイトの公開先 |
| JSON | 記事・日次号・画像メタデータの保存 |

## 現在の実装状況

| 項目 | 状態 |
| --- | --- |
| 創刊号・静的サイト | 2026-11-10の創刊号3記事をmainに保存 |
| 自動発行パイプライン | 実装済み・発行品質を改善中 |
| 実環境での自動発行 | 運用仕様に記録された実行 #24〜26 では発行0件。継続的な新号発行の成功は未確認 |
| 品質検査・CI | 実装済み。個別の実行結果は[Actions](https://github.com/fumitakaojima/ai-frontier-news/actions)を参照 |
| ブラウザ回帰テスト | 改善候補（[Issue #2](https://github.com/fumitakaojima/ai-frontier-news/issues/2)） |
| 月額0円 | 運用目標。実契約・利用量による費用を保証するものではない |

自動照合は独立した第三者による事実検証ではありません。元資料にない数値や裏付けのない主張を排除する設計ですが、誤報リスクがゼロになるわけではありません。概念CGは実際の製品画面や性能試験の結果ではありません。対象ソースの拡張や自動発行の安定化は今後の課題です。

## リポジトリ構成

| パス | 内容 |
| --- | --- |
| `src/pages/` | 一面・記事詳細・過去の発行号 |
| `src/data/articles.json` | 最新号 |
| `src/data/issues/` | 過去の発行号 |
| `scripts/publish_daily.py` | 自動編集・発行処理 |
| `scripts/test_daily_publisher.py` | オフライン統合テスト |
| `scripts/check-content.mjs` | 記事・アーカイブの形式検査 |
| `.github/workflows/` | CIと日次発行 |
| `docs/` | 運用・デザイン・画像の仕様 |

本リポジトリは公開サイトのコードと記事を管理するものであり、非公開のCodex実験環境や認証情報は対象外です。

## ローカル開発環境

### 前提条件

- Git
- Node.js 24
- npm
- Python 3（自動発行システムのテスト用）

### セットアップ

```bash
git clone https://github.com/fumitakaojima/ai-frontier-news.git
cd ai-frontier-news

npm install
npm run dev
```

ブラウザで http://localhost:4321 を開きます。

### 動作検証

```bash
npm run check:content
python3 scripts/publish_daily.py --self-test
python3 scripts/test_daily_publisher.py
npm run build
```

ローカルでのUI開発と上記のテストには、CloudflareのAPIキーは不要です。

## 開発への参加

改善提案・不具合報告は[Issues](https://github.com/fumitakaojima/ai-frontier-news/issues)へ。再現手順、期待する挙動、検証結果があると確認しやすくなります。

自動発行・課金・権限の変更は運用条件に影響するため、事前にIssueで相談してください。ローカルでのUI改善やテストは秘密情報を使わずに実施できます。

## ライセンス

権利を有するソースコード・テスト・設定・関連する技術文書に限り、[MIT License](LICENSE) を適用します。商用利用・改変・再配布は、MITの著作権表示・許諾表示を維持する条件で可能です。

記事・見出し・編集コンテンツ、記事/号のJSON、画像（AI生成画像を含む）、新聞名・ロゴ等のブランド素材はMITの対象外です。第三者のライブラリ・フォント・素材・サービスにはそれぞれの条件が適用されます。詳細な適用範囲は [LICENSE_SCOPE.md](docs/LICENSE_SCOPE.md) を確認してください。

開発への参加方法は [CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。
