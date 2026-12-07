# 現場技術のつなぎ帖 — 運営作業台帳
2026-12-06 新運用開始。公開記事管理数157（slug重複なし）。開始時点 main: 51d0e42ce071d4ef696b63bb3241c8bb00826d7f。
## 運用ルール
- GitHub Actions の site-audit は読み取り専用。結果は Actions の実行サマリーと site-audit artifact/report.json に残す。自動修正・外部広告クリック・外部SNS投稿・IndexNow再送は行わない。
- AIは最初に main、catalog.js、この台帳、直近の監査結果を取得。未処理項目を選び、実ファイルの修正・コミット・再取得を行い、台帳に根拠を追記。監査結果の指摘は候補であり、誤検出を確認してから修正する。
- 追加費用なし。既存サイト設計、出典、広告開示、安全、著作権を維持。サイトの公開・検索登録・計測実績は保存と分ける。
- 成果判定：修正コミットと再取得が揃った回数／予定回数。目標は7日間で改善率を比較する。調査・案だけは実装と区別。時間不明は不明。日次総括では訪問、検索表示/クリック、記事別閲覧、広告・会社クリック、外部実投稿を実測のみ集計。
- 自動生成された repair-candidates.json と repair-candidates.patch も参照する。候補は検査対象SHAに紐づくため、現行ファイルと照合し、広告・権利・安全・アクセシビリティを確認して選択適用する。自動公開・広告クリック・外部送信はしない。
## 優先キュー
| ID | 状態 | 作業 | 完了条件 |
|---|---|---|---|
| Q01 | 完了 | 自動監査の初回実行 | Actions実行結果・JSON取得 |
| Q02 | 継続 | 157記事のStats4U JS・広告イベント整合 | 全記事の現状件数と漏れ、修正・再取得、管理画面で実測確認（権限がある場合） |
| Q03 | 未確認 | Bing登録・既存IndexNowキー・通知結果 | 正規画面または保存ログ確認、再送しない |
| Q04 | 12/7–8確認 | Google Search Console再確認 | 登録・表示・クリックを区別。提出済みXML/TXT再提出不要 |
| Q05 | 継続 | 既存記事SEO・専門品質・安全・アクセシビリティ | 監査候補を個別確認、実機未確認は明記 |
| Q06 | 未確認 | note/Pinterest/Facebook/X/LinkedIn集客 | 正規権限で実投稿したURL、共有機能と区別 |
| Q07 | 継続 | 海外技術・季節記事・購入導線 | 一次資料確認、重複回避、広告クリック計測の漏れを修正 |
## 前回までの確認済み事項
- 12/6 最新の5記事計測方式改修: 51d0e42ce071d4ef696b63bb3241c8bb00826d7f（公開配信・実測未確認）。
- Stats4U ID 4227535141。個人情報最小化、日をまたぐ再訪の識別不可。自己広告クリック禁止。
- Amazon ID genbatsunagi-22。会社リンクはコア抜き・切断・アンカー等の直接関連記事のみ、運営者関係会社と開示。
## 作業記録
- 2026-12-06: scripts/site_audit.py を作成・再取得一致。cd0c5b9f8eadb531a573b9686c452db381bbc034。実行未確認。

- 2026-12-06: 初回監査成功。実行 https://github.com/tsumagi-cho/genba/actions/runs/47639944043 、成果物 site-audit (ID 15983965322、7日保持)。監査対象コミット bbe3a0547fba61de3864e7931eb9da33e2060fb6。記事157、HTML171、サイトマップ169、JS計測対応記事36・未対応121、Amazonリンク49中イベント要確認36、会社リンク20中イベント要確認9・rel要確認2、スキップリンク要確認154。内部リンク切れ・alt欠落・記事構造化データ欠落は検出なし（静的検査範囲）。トップ・robots.txt・sitemap.xml はHTTP 200。実測訪問・クリック、検索登録、個別公開記事の最新反映は未確認。
- AIの既存タスクを1日4回（JST 00:10, 06:10, 12:10, 18:10）に変更。初回予定12/7 00:10。新規タスクなし。7日間成果率を比較する。
- Actions実行ログのNode.js 20依存非推奨警告は次回保守時に公式対応版を確認。今回の実行は成功。

- 2026-12-07: 6:10のAIタスクは約5.25秒で終了、取得・修正・コミットなし。成果率では未達。対策として scripts/site_repair_candidates.py と .github/workflows/site-audit.yml を拡張。監査対象 fdc6c1ebb29ffd9772476efb889cf7b05576d22a、実行 https://github.com/tsumagi-cho/genba/actions/runs/47730149878 、artifact site-audit ID 16021790092。自己テスト、git apply --check、成果物保存成功。修正候補89ファイル、個別確認項目242件（重複する指摘を含み得る）。JS計測36/157。トップ、robots、sitemap HTTP 200。候補生成は公開修正とは別計上。
- 同日、既存CSS確認後にスキップリンクを3記事へ個別適用、保存・再取得一致: articles/core-cutting-slurry-management.html f4a38d6cf0a68b98d60e6b1d360d429b29a6b3f2; articles/post-installed-anchor-selection-basics.html 68cbf45a0b7f1beda013e48d002b9b9a1efd87a2; articles/underground-low-vibration-core-cut-demolition.html 93d5a3c88c5faf1f6189d938c6f3e92aa2373312。公開配信・実機・計測実績未確認。追加費用なし。実測総作業時間不明。

- 2026-12-07: 4記事の既存Stats4U計測方式を統一、会社クリックイベント2件追加（既存PRリンクのみ）。保存・再取得一致: core-wall-design 8ed08dc5e4c29bbcfd76c7a1416b74abe58ec7fb; underground-low-vibration-core-cut-demolition b25a447217e42e10bb8b52d223dab8534d9f0444; pressure-washer-diy 30e8580200565a2ef52100728ab2709098c7b848; electric-kettle-safety 98265ccffd63684db5ff553868f81b2d87660f16。前回の監査36記事から4件追加、全体の最新実測監査待ち。catalog.jsに既存の動的スキップリンク実装を確認したため、監査で静的リンクと共通JSによる補完候補を区別するよう変更 17eb8d9692abda081872abbee6846ed4291600b6。ブラウザ動作は未検証。Actionsは読み取り専用のまま、権限変更なし。今後は候補を現行ファイルと照合し、定型的な変更をまとめて適用し、個別の内容・安全・広告判断は手動確認。公開配信、計測実績、検索登録は未確認。
