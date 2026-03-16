# ag-conv-exporter

[![PyPI](https://img.shields.io/pypi/v/ag-conv-exporter)](https://pypi.org/project/ag-conv-exporter/)
[![Python](https://img.shields.io/pypi/pyversions/ag-conv-exporter)](https://pypi.org/project/ag-conv-exporter/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Google Antigravity IDE の会話データを、プロジェクトごとに自動振り分けしてMarkdownエクスポートするCLIツール。**

## 概要

Antigravityの会話は `~/.gemini/antigravity/conversations/` に `.pb`（Protocol Buffers）形式で一括保存されており、他のAIエージェントからは読めません。本ツールは：

1. 全会話を各プロジェクトに**自動振り分け**
2. 人間可読・機械可読な**Markdown**に変換
3. **brain/データ**（タスク計画、実装計画、ウォークスルー）もコピー
4. **watchモード**で変更をリアルタイム検知・自動エクスポート

## クイックスタート

```bash
pip install ag-conv-exporter

# 全プロジェクトの会話を一括エクスポート
ag-export

# watchモード（常駐監視）
ag-export --watch

# ステータス確認
ag-export status
```

**前提条件**: Antigravity IDE が起動中（ワークスペースが開かれた状態）であること。

## 主な機能

| 機能 | 説明 |
|------|------|
| マルチプロジェクトルーティング | 会話を正しいプロジェクトフォルダに自動振り分け |
| 手動エクスポート | `ag-export` で全会話を一括処理 |
| watchモード | `.pb`ファイル変更を検知して自動エクスポート |
| brain データコピー | task.md, implementation_plan.md 等を同期 |
| Artifacts | AIのコード変更diff を抽出・保存 |
| 差分更新 | 新規・更新分のみ処理（`--force` で全件） |
| 3段階の詳細度 | `basic` / `thinking` / `full` |

## CLI リファレンス

```bash
# 手動実行
ag-export                              # 全プロジェクト
ag-export --project C:\path\to\proj    # 特定プロジェクト
ag-export --level full                 # 詳細度: basic / thinking / full
ag-export --force                      # 全件再エクスポート
ag-export --id abc123                  # 特定会話のみ
ag-export --today                      # 今日の会話のみ
ag-export --dry-run                    # 振り分け結果のプレビュー

# watchモード
ag-export --watch                      # 全プロジェクト監視
ag-export --watch --debounce 5         # デバウンス秒数変更

# ステータス
ag-export status                       # 接続状態 + ルーティングテーブル
```

## 出力フォルダ構造

```
<プロジェクト>/antigravity-data/
├── conversations/
│   ├── 2026-03-16_プロジェクト計画_aaa111/
│   │   ├── conversation.md      # 会話全文（Markdown）
│   │   ├── metadata.json        # メタデータ
│   │   └── artifacts/           # コードdiff
│   └── .index.json              # 差分管理インデックス
└── brain/
    └── aaa111-uuid/
        ├── task.md              # タスクチェックリスト
        ├── implementation_plan.md
        └── walkthrough.md
```

## クレジット

[antigravity-history](https://github.com/neo1027144-creator/antigravity-history)（Apache 2.0）を基盤として使用しています。

## ライセンス

MIT
