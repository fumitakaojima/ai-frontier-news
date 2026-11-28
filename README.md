# ai-frontier-news
AI最前線新聞（AI FRONTIER）は、AI技術の公式発表、研究論文、開発ツールの更新、専門家・実践者の公開情報を収集・検証し、日本語で届けるニュースサイトです。OpenAI、Anthropic、Google DeepMind、xAI、Cursor、GitHubなどを横断し、技術的ブレークスルーと今すぐ使える実践知をバランスよく紹介します。一般読者向けの30秒要約と、開発者向けの技術解説を一体化し、出典・発表日・訂正履歴を明示。記事の選定・生成・品質検査・公開を自動化し、Astro、Cloudflare Pages、GitHub Actionsの無料枠を活用して月額0円運用を目指します。公開サイトのコードと記事を管理するリポジトリであり、非公開のCodex実験室や認証情報は含みません。

## プロダクトの目的

AIに触れる機会を日常的に提供し、AIへの心理的ハードルを下げる。

読者が「AIって面白い」と感じ、自発的に学び、最終的には仕事で活用できるようになることを目指します。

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
