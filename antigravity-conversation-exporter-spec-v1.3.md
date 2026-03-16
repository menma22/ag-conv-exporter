# Antigravity Conversation Exporter — 完全仕様書

> **Version**: 1.3.2
> **Date**: 2026-03-16
> **Author**: Mahiro (黒川まひろ)
> **Target**: Claude Code による実装 → GitHub OSS公開
> **Architecture**: Phase A（Python CLI + watchモード + マルチプロジェクトルーティング）→ Phase B（VS Code/Antigravity 拡張機能ラッパー）

---

## 1. プロジェクト概要

### 1.1 目的

Google Antigravity IDE の会話データを、**複数プロジェクトを同時に開いている場合でも、各会話を正しいプロジェクトに自動振り分け**し、各プロジェクトルートの `antigravity-data/` フォルダに **会話Markdown（conversations/）+ 思考・計画データ（brain/）** を他のAIエージェントが読み込める形式で自動保存する。

Phase A でPython CLIツール（手動実行 + watchdog常駐モード）を作り、Phase B でAntigravity/VS Code拡張機能としてラップしてwatchプロセスのライフサイクル管理を自動化する。

### 1.2 背景・動機

- Antigravityの会話は `~/.gemini/antigravity/conversations/` に `.pb`（Protocol Buffers バイナリ）形式で保存されており、Antigravity以外のツールでは直接読めない
- 他のAIエージェント（Claude Code, Cursor, GPT等）に過去の会話コンテキストを渡すには、人間可読かつ機械可読なMarkdown形式への変換が必要
- 既存OSSツール `antigravity-history`（Apache 2.0）が LanguageServer API 経由での会話データ取得・Markdownエクスポートを実現しているため、これを基盤として活用する
- `antigravity-history` 自体には「プロジェクト単位のフィルタリング」「自動実行」「artifacts の before/after 管理」がないため、これらが本ツールの独自価値となる

### 1.3 解決する課題

| # | 課題 | 本ツールの解決策 |
|---|------|-----------------|
| 1 | .pb バイナリで他ツールから読めない | antigravity-history API 経由でMarkdown変換 |
| 2 | 全会話がグローバル保存でプロジェクト単位のフィルタがない | ルーティングテーブルで会話→プロジェクトを自動マッピング |
| 3 | 複数プロジェクトを開いていると手動振り分けが面倒 | 会話IDから所属プロジェクトを自動判定し振り分け |
| 4 | AI生成・変更ファイルの diff が会話と紐づいていない | artifacts/ フォルダに before/after/diff を自動保存 |
| 5 | 手動エクスポートが面倒（ビルトインExport は v1.20.5 でバグ） | CLI手動実行 + watchモードでリアルタイム自動化 |
| 6 | antigravity-history に自動実行機能がない | watchdog で .pb 変更を検知し自動エクスポート |

---

## 2. 技術基盤（一次情報に基づく確認済み事実）

### 2.1 Antigravityのアーキテクチャ

- Google Antigravity は VS Code をフォークした Electron ベースの IDE（2025年11月18日リリース）
- 内部に `language_server_windows_x64.exe`（Golang製）を起動し、ローカル HTTPS サーバーを立てている
- API 名前空間: `exa.language_server_pb.LanguageServerService`
- CSRF トークン + ランダムポートで保護

### 2.2 会話データの保存場所（Windows）

```
C:\Users\<ユーザー名>\.gemini\antigravity\
├── conversations/          # 会話本体（.pb ファイル、1会話 = 1ファイル）
├── brain/                  # Knowledge Items・Artifacts
│   └── <conversation-id>/
│       ├── task.md
│       ├── implementation_plan.md
│       ├── walkthrough.md
│       └── artifacts/
├── knowledge/              # 永続的 Knowledge Items
│   └── <ki-name>/
│       ├── metadata.json
│       └── artifacts/
├── browser_recordings/     # ブラウザ操作の WebP 録画
├── mcp_config.json
└── user_settings.pb
```

### 2.3 ワークスペースとの紐づけ

- 各会話は Workspace ID（UUID）に紐づけされている
- インデックスは `state.vscdb`（SQLite）内の `chat.ChatSessionStore.index` テーブルに格納
- `state.vscdb` の場所:
  - Windows: `C:\Users\<ユーザー名>\AppData\Roaming\Antigravity\User\workspaceStorage\<ハッシュ>\state.vscdb`
- **重要**: `workspaceStorage/` 配下にはワークスペースごとにハッシュ化されたフォルダがあり、それぞれに `state.vscdb` が存在する。全ワークスペースの `state.vscdb` をスキャンすることで、会話ID→ワークスペースの完全なマッピングが構築できる

### 2.4 コアライブラリ: antigravity-history

- **GitHub**: https://github.com/neo1027144-creator/antigravity-history
- **PyPI**: `pip install antigravity-history==0.2.6`
- **ライセンス**: Apache 2.0（組み込み・再配布OK、帰属表示が必要）
- **最新バージョン**: v0.2.6（2026年3月12日リリース）
- **プラットフォーム**: Windows ✅ / macOS ⚠️（未テスト）/ Linux 🔜

#### 主要コマンド

| コマンド | 説明 |
|---------|------|
| `aghistory export` | 会話をMarkdown/JSONにエクスポート |
| `aghistory export --thinking` | + AI思考チェーン・タイムスタンプ・終了コード |
| `aghistory export --full` | + コードdiff・コマンド出力・検索結果・モデル名 |
| `aghistory list` | インデックス済み会話一覧 |
| `aghistory recover` | クラッシュ後に失われた会話の復元 |
| `aghistory info` | LanguageServer接続状態の表示 |

#### 動作原理

1. 起動中のAntigravityプロセスを検出（Windows: CIM/WMI + netstat）
2. `--extension_server_port` と `--csrf_token` をプロセス引数から自動取得
3. LanguageServer API に接続し、会話の trajectory（軌跡）データを取得
4. 内部でパースし Markdown / JSON に整形して出力

**重要**: Antigravity が起動中（ワークスペースを開いた状態）でないと動作しない。

#### Python ライブラリとしての利用

```python
from antigravity_history.discovery import discover_language_servers, find_all_endpoints
from antigravity_history.api import get_all_trajectories_merged, get_trajectory_steps
from antigravity_history.parser import parse_steps, FieldLevel
from antigravity_history.formatters import format_markdown, format_json
```

#### antigravity-history に「ない」機能（= 本ツールの独自価値）

- 複数プロジェクトへの自動振り分けルーティング
- .pb ファイル変更検知によるリアルタイム自動エクスポート（watchモード）
- artifacts の before/after/diff 分離保存
- プロジェクトルートへの自動配置
- 差分更新（インクリメンタルエクスポート）
- VS Code / Antigravity 拡張機能としてのUI統合

---

## 3. 全体アーキテクチャ

### 3.1 マルチプロジェクトルーティング（本ツールの核心）

```
Antigravityで3つのプロジェクトを開いている場合:

~/.gemini/antigravity/conversations/
  ├── aaa111.pb  ──→ プロジェクトA の会話
  ├── bbb222.pb  ──→ プロジェクトB の会話
  ├── ccc333.pb  ──→ プロジェクトA の会話
  ├── ddd444.pb  ──→ プロジェクトC の会話
  └── eee555.pb  ──→ どのプロジェクトにも属さない（Playground等）

            ┌──────────────────────────┐
            │   ルーティングテーブル      │
            │                          │
            │  aaa111 → C:\proj-A      │
            │  bbb222 → C:\proj-B      │
            │  ccc333 → C:\proj-A      │
            │  ddd444 → C:\proj-C      │
            │  eee555 → (unrouted)     │
            └──────────┬───────────────┘
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
  C:\proj-A\       C:\proj-B\    C:\proj-C\
  antigravity-data/antigravity-data/antigravity-data/
  ├── conversations/├── conversations/├── conversations/
  │   ├── aaa111/  │   ├── bbb222/  │   ├── ddd444/
  │   └── ccc333/  │   └── ...      │   └── ...
  └── brain/       └── brain/       └── brain/
      ├── aaa111/      └── bbb222/      └── ddd444/
      └── ccc333/
```

### 3.2 ルーティングテーブルの構築方法

```python
def build_routing_table() -> dict[str, Path]:
    """
    全ワークスペースの state.vscdb をスキャンし、
    {conversation_uuid: workspace_root_path} のマッピングを構築する。
    """
    routing = {}
    workspace_storage = Path.home() / "AppData/Roaming/Antigravity/User/workspaceStorage"
    
    for hash_dir in workspace_storage.iterdir():
        state_db = hash_dir / "state.vscdb"
        if not state_db.exists():
            continue
        
        # state.vscdb からワークスペースのルートパスを取得
        workspace_path = get_workspace_path_from_db(state_db)
        if not workspace_path or not Path(workspace_path).exists():
            continue
        
        # このワークスペースに属する会話IDリストを取得
        conv_ids = query_chat_session_store_index(state_db)
        
        for conv_id in conv_ids:
            routing[conv_id] = Path(workspace_path)
    
    return routing
```

ルーティングテーブルは以下のタイミングで再構築する:
- 手動実行時: 毎回
- watchモード起動時: 初回
- watchモード中: 60秒ごとに差分更新（新しいワークスペースが開かれた場合に対応）

### 3.3 全体アーキテクチャ図

```
┌──────────────────────────────────────────────────────────────────┐
│                      Phase B（将来）                               │
│                VS Code / Antigravity 拡張機能                      │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │  extension.ts                                            │    │
│  │  activate:                                               │    │
│  │    spawn("ag-export", ["--watch"])  ← プロジェクト指定不要   │    │
│  │  deactivate:                                             │    │
│  │    watchProcess.kill()                                    │    │
│  │  コマンドパレット:                                         │    │
│  │    exec("ag-export")  ← 全オープンプロジェクトを一括処理     │    │
│  │    exec("ag-export", ["--project", workspaceRoot])        │    │
│  └────────────────────────────┬─────────────────────────────┘    │
│                               │ プロセス管理                       │
├───────────────────────────────┼──────────────────────────────────┤
│                      Phase A（今回）                               │
│                    Python CLI ツール                               │
│                                                                  │
│  ┌────────────────────────────┴─────────────────────────────┐    │
│  │  ag-conv-exporter                                        │    │
│  │                                                          │    │
│  │  ┌──────────────────────────────────────────────────┐    │    │
│  │  │           ルーティングテーブル (router.py)          │    │    │
│  │  │                                                  │    │    │
│  │  │  全 state.vscdb をスキャン                         │    │    │
│  │  │  → {conv_uuid: workspace_path} マップ構築          │    │    │
│  │  │  → 60秒ごとに差分更新（watchモード時）             │    │    │
│  │  └──────────────────────┬───────────────────────────┘    │    │
│  │                         │                                │    │
│  │  ┌──────────┐  ┌───────┴──────┐  ┌──────────────────┐   │    │
│  │  │ watcher  │  │   exporter   │  │    formatter     │   │    │
│  │  │ .py      │  │   .py        │  │    .py           │   │    │
│  │  │          │  │              │  │                  │   │    │
│  │  │ watchdog │→│ antigravity- │→│ Markdown生成     │   │    │
│  │  │ デバウンス│  │ history API  │  │ artifacts分離    │   │    │
│  │  │ .pb監視  │  │ 会話データ取得│  │ 振り分け先に保存  │   │    │
│  │  └──────────┘  └──────────────┘  └──────────────────┘   │    │
│  └──────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────┘
```

---

## 4. Phase A: Python CLI ツール

### 4.1 動作モード

本ツールは 2つの動作モード を提供する。どちらもマルチプロジェクトルーティングに対応。

#### モード1: 手動実行（デフォルト）

```bash
# 全オープンプロジェクトの会話を一括エクスポート（振り分けは自動）
ag-export

# 特定プロジェクトの会話のみ
ag-export --project C:\Users\mahiro\projects\my-app
```

実行するたびにルーティングテーブルを構築 → 各会話を正しいプロジェクトに振り分け → conversations + brain をコピー → 終了。unrouted会話がある場合は最後に警告サマリーを表示する。

```
Exported 5 conversations + brain data across 2 projects.
⚠ 2 conversations could not be routed to any workspace:
  ⚠ eee555  "Hello test"
  ⚠ fff666  "Unknown chat"
```

#### モード2: watchモード（常駐）

```bash
# 全オープンプロジェクトを常駐監視（振り分けは自動）
ag-export --watch

# 特定プロジェクトの会話のみ監視
ag-export --watch --project C:\Users\mahiro\projects\my-app
```

バックグラウンドで常駐し、会話が終わるたびに正しいプロジェクトへ自動振り分けエクスポート。

### 4.2 watchモードの詳細設計

#### 監視対象

```
~/.gemini/antigravity/conversations/*.pb
```

watchdog の `FileSystemEventHandler` で `on_created` と `on_modified` イベントを監視する。単一のwatchプロセスで全プロジェクトをカバーする。

#### デバウンス処理

Antigravityは会話中に.pbファイルを何度も更新する。会話の途中で毎回エクスポートしても意味がないため、**デバウンス**（最後の変更から一定時間待ってから発火）を入れる。

```python
class DebouncedHandler(FileSystemEventHandler):
    def __init__(self, callback, debounce_seconds=3):
        self.callback = callback
        self.debounce_seconds = debounce_seconds
        self._timers: dict[str, threading.Timer] = {}  # ファイルごとにタイマー

    def on_modified(self, event):
        if not event.src_path.endswith('.pb'):
            return
        pb_path = event.src_path
        
        # 既存タイマーがあればキャンセル
        if pb_path in self._timers:
            self._timers[pb_path].cancel()
        
        # 新しいタイマーをセット
        self._timers[pb_path] = threading.Timer(
            self.debounce_seconds,
            self._fire,
            args=[pb_path]
        )
        self._timers[pb_path].start()

    def on_created(self, event):
        self.on_modified(event)

    def _fire(self, pb_path: str):
        del self._timers[pb_path]
        uuid = Path(pb_path).stem  # ファイル名 = 会話UUID
        self.callback(uuid)
```

デフォルトのデバウンス時間: **3秒**（CLI引数 `--debounce` で変更可能）

デバウンスは**ファイルごとに独立**している。プロジェクトAの会話が更新中でも、プロジェクトBの会話が完了すればすぐにエクスポートされる。

#### 発火後の処理フロー（マルチプロジェクトルーティング）

```
.pb変更検知（デバウンス後）
  ↓
変更された.pbのファイル名からUUIDを取得
  ↓
ルーティングテーブルを参照: routing_table[uuid]
  ├── キーが存在しない場合:
  │     ルーティングテーブルを再構築（新しい会話の可能性）
  │     再度参照
  │     ├── 見つかった → 下へ続行
  │     └── 見つからない → ⚠️ 警告ログ: "[14:30:05] ⚠ UNROUTED: abc123 — no workspace found"
  │
  └── キーが存在する場合:
        workspace_path = routing_table[uuid]  (例: C:\proj-A)
        ↓
        --project 指定がある場合:
          workspace_path == 指定パス ? → 続行 : スキップ
        ↓
        LanguageServer API 経由で該当会話のデータ取得
        ↓
        Markdown + metadata.json + artifacts を生成
        ↓
        workspace_path/antigravity-data/conversations/<フォルダ名>/ に保存
        ↓
        ~/.gemini/antigravity/brain/<uuid>/ の中身を
        workspace_path/antigravity-data/brain/<uuid>/ にコピー
        ↓
        workspace_path/antigravity-data/conversations/.index.json を更新
        ↓
        ログ: "[14:30:05] proj-A ← プロジェクト計画 (abc123)"
        ↓
        待機に戻る
```

#### ルーティングテーブルの定期更新

watchモード中に新しいワークスペースが開かれたり、新しい会話が始まった場合に対応するため、ルーティングテーブルを定期的に差分更新する。

```python
class RoutingTableManager:
    def __init__(self, refresh_interval=60):
        self._table: dict[str, Path] = {}
        self._refresh_interval = refresh_interval
        self._timer: threading.Timer | None = None

    def start(self):
        """初回構築 + 定期更新開始"""
        self._table = build_routing_table()
        self._schedule_refresh()

    def lookup(self, conv_uuid: str) -> Path | None:
        return self._table.get(conv_uuid)

    def refresh(self):
        """差分更新: 新しいワークスペース/会話のみ追加"""
        new_table = build_routing_table()
        added = set(new_table.keys()) - set(self._table.keys())
        if added:
            log(f"Routing table updated: {len(added)} new conversations detected")
        self._table = new_table
        self._schedule_refresh()

    def force_refresh_for(self, conv_uuid: str) -> Path | None:
        """特定UUIDが見つからない場合の即時再構築"""
        self._table = build_routing_table()
        return self._table.get(conv_uuid)

    def _schedule_refresh(self):
        self._timer = threading.Timer(self._refresh_interval, self.refresh)
        self._timer.daemon = True
        self._timer.start()

    def stop(self):
        if self._timer:
            self._timer.cancel()
```

#### LanguageServer 接続チェック

watchモードは常駐するため、Antigravityが再起動された場合にLanguageServer接続が切れる。接続エラー時は以下の挙動をとる。

```
API呼び出し失敗
  ↓
"LanguageServer not available. Waiting for reconnect..." をログ出力
  ↓
30秒ごとにリトライ（discover_language_servers を再実行）
  ↓
接続回復 → ルーティングテーブルを再構築 → 通常動作に戻る
```

### 4.3 CLI インターフェース

```bash
# ─── 手動実行 ───
ag-export                                    # 全プロジェクトの会話を自動振り分けエクスポート
ag-export --project C:\path\to\project       # 特定プロジェクトの会話のみ
ag-export --level full                       # 詳細レベル: full / thinking / basic
ag-export --force                            # 差分無視で全件再エクスポート
ag-export --id abc123                        # 特定会話のみ（振り分け先は自動判定）
ag-export --today                            # 今日の会話のみ
ag-export --all                              # フィルタなし全件（振り分けあり）
ag-export --dry-run                          # ファイル書き出しなし（振り分け結果だけ表示）

# ─── watchモード（常駐） ───
ag-export --watch                            # 全プロジェクトを常駐監視
ag-export --watch --project C:\path\to\proj  # 特定プロジェクトのみ監視
ag-export --watch --debounce 5               # デバウンス秒数変更（デフォルト3）

# ─── ステータス ───
ag-export status                             # 接続状態 + ルーティングテーブル表示
```

#### `ag-export status` の出力例

```
AG Conv Exporter v1.0.0

LanguageServer: ✅ Connected (port 19116)

Routing Table (3 workspaces, 12 conversations):
  C:\Users\mahiro\projects\my-app        →  5 conversations
  C:\Users\mahiro\projects\api-server    →  4 conversations
  C:\Users\mahiro\projects\landing-page  →  3 conversations
  ⚠ (unrouted)                           →  2 conversations — see below

Unrouted conversations (no workspace found):
  ⚠ eee555  Playground chat "Hello test"
  ⚠ fff666  Unknown workspace (deleted?)

Last export: 2026-03-16 14:30:05
```

#### `ag-export --dry-run` の出力例

```
[DRY RUN] Routing results:

  C:\Users\mahiro\projects\my-app\antigravity-data\
    conversations/
      ├── 2026-03-16_プロジェクト計画_aaa111  (new)
      └── 2026-03-15_デバッグ_ccc333          (updated)
    brain/
      ├── aaa111/  (new)
      └── ccc333/  (updated)

  C:\Users\mahiro\projects\api-server\antigravity-data\
    conversations/
      └── 2026-03-16_API設計_bbb222           (new)
    brain/
      └── bbb222/  (new)

  Skipped (⚠ unrouted — no workspace found):
    ⚠ eee555  "Hello test" (Playground?)
    ⚠ fff666  "Unknown chat"

Total: 3 conversations + brain data to export across 2 projects, 2 unrouted warnings
```

### 4.4 出力フォルダ構造

各プロジェクトに `antigravity-data/` 親フォルダが作られ、その中に `conversations/` と `brain/` が並列で配置される。

```
C:\Users\mahiro\projects\my-app\          ← プロジェクトA
├── antigravity-data/
│   ├── conversations/
│   │   ├── 2026-03-16_プロジェクト計画_aaa111/
│   │   │   ├── conversation.md
│   │   │   ├── metadata.json
│   │   │   └── artifacts/
│   │   ├── 2026-03-15_デバッグ_ccc333/
│   │   │   ├── conversation.md
│   │   │   ├── metadata.json
│   │   │   └── artifacts/
│   │   └── .index.json
│   └── brain/
│       ├── aaa111/                       ← conversations と同じUUIDで紐づく
│       │   ├── task.md
│       │   ├── implementation_plan.md
│       │   ├── walkthrough.md
│       │   └── artifacts/
│       └── ccc333/
│           ├── task.md
│           ├── walkthrough.md
│           └── artifacts/
├── src/
└── package.json

C:\Users\mahiro\projects\api-server\      ← プロジェクトB
├── antigravity-data/
│   ├── conversations/
│   │   ├── 2026-03-16_API設計_bbb222/
│   │   │   ├── conversation.md
│   │   │   ├── metadata.json
│   │   │   └── artifacts/
│   │   └── .index.json
│   └── brain/
│       └── bbb222/
│           ├── task.md
│           ├── implementation_plan.md
│           └── artifacts/
├── src/
└── package.json
```

フォルダ名: `<YYYY-MM-DD>_<タイトル（サニタイズ済み、最大50文字）>_<UUID先頭6文字>`

### 4.5 conversation.md のフォーマット

```markdown
# <会話タイトル>

- **Date**: 2026-03-16T14:30:00Z
- **Model**: gemini-3-pro
- **Workspace**: C:\Users\mahiro\projects\my-app
- **Conversation ID**: aaa111-bbb222-...

---

## User (14:30:00)

<ユーザーの入力テキスト>

---

## Assistant (14:30:15)

<AIの応答テキスト>

### Thinking Process

<AI思考チェーン（--full モードで取得）>

### Tool Calls

- **Tool**: edit_file
  - **File**: src/app.tsx
  - **Action**: modify
  - **Diff**:
    ```diff
    - const old = "before";
    + const new = "after";
    ```

- **Tool**: run_command
  - **Command**: `npm test`
  - **Exit Code**: 0
  - **Output**: (see artifacts/npm_test_output.txt)

---

## User (14:31:00)

...
```

### 4.6 metadata.json のスキーマ

```json
{
  "conversation_id": "aaa111-bbb222-...",
  "title": "プロジェクト計画",
  "created_at": "2026-03-16T14:30:00Z",
  "updated_at": "2026-03-16T15:45:00Z",
  "model": "gemini-3-pro",
  "workspace_path": "C:\\Users\\mahiro\\projects\\my-app",
  "message_count": 24,
  "artifacts": [
    {
      "file": "src/app.tsx",
      "action": "modify",
      "diff_file": "artifacts/src_app.tsx.diff",
      "before_file": "artifacts/src_app.tsx_before.txt",
      "after_file": "artifacts/src_app.tsx_after.txt"
    },
    {
      "file": "components/Button.tsx",
      "action": "create",
      "generated_file": "artifacts/components_Button.tsx_generated.txt"
    }
  ],
  "export_version": "1.0.0",
  "exported_at": "2026-03-16T10:00:00Z",
  "exported_by": "ag-conv-exporter v1.0.0"
}
```

### 4.7 Artifacts（生成・変更ファイル）の扱い

| AIの操作 | 保存内容 |
|---------|---------|
| ファイル新規生成 | `<ファイル名>_generated.txt`（生成コード全文） |
| ファイル変更 | `<ファイル名>_before.txt` + `<ファイル名>_after.txt` + `<ファイル名>.diff` |
| ファイル削除 | `<ファイル名>_deleted.txt`（削除前コード） |

ファイルパスの `/` `\` は `_` に置換してフラットに保存。

### 4.8 brain/ データの扱い

`~/.gemini/antigravity/brain/<conversation-uuid>/` の中身を、プロジェクトの `antigravity-data/brain/<conversation-uuid>/` にそのままコピーする。

#### コピー対象

| ファイル | 内容 |
|---------|------|
| `task.md` | エージェントのタスクチェックリスト |
| `task.md.resolved.N` | タスクのバージョン履歴 |
| `implementation_plan.md` | 実装計画 |
| `walkthrough.md` | 作業のウォークスルー・手順書 |
| `artifacts/` | エージェントが生成したファイル・図・スクリーンショット等 |

これらはすべて**平文のMarkdown**であり、他のAIエージェントがそのまま読み込める。

#### コピーのタイミング

- 手動実行時: 会話エクスポートと同時にコピー
- watchモード: .pb変更検知で会話をエクスポートした後、対応するbrain/もコピー
- brain/ フォルダが存在しない会話（短い会話等）はスキップ

#### conversations と brain の紐づけ

`conversations/` 内のフォルダ名にはUUID先頭6文字が含まれ、`brain/` 内のフォルダ名は完全なUUIDになっている。`metadata.json` の `conversation_id` で両者が紐づく。

### 4.9 .index.json のスキーマ（プロジェクトごとに1ファイル）

場所: `<project>/antigravity-data/conversations/.index.json`

```json
{
  "version": "1.0.0",
  "workspace_path": "C:\\Users\\mahiro\\projects\\my-app",
  "last_export": "2026-03-16T10:00:00Z",
  "conversations": {
    "aaa111-bbb222": {
      "title": "プロジェクト計画",
      "updated_at": "2026-03-16T15:45:00Z",
      "exported_at": "2026-03-16T10:00:00Z",
      "folder_name": "2026-03-16_プロジェクト計画_aaa111"
    }
  }
}
```

### 4.10 プロジェクト構成

```
ag-conv-exporter/
├── src/
│   └── ag_conv_exporter/
│       ├── __init__.py
│       ├── __main__.py           # python -m ag_conv_exporter 対応
│       ├── cli.py                # click ベースの CLI 定義
│       ├── router.py             # ルーティングテーブル構築・管理・定期更新
│       ├── workspace.py          # state.vscdb 解析・ワークスペースパス取得
│       ├── exporter.py           # antigravity-history API ラッパー
│       ├── watcher.py            # watchdog 監視 + デバウンス + 再接続
│       ├── formatter.py          # conversation.md / metadata.json 生成
│       ├── artifacts.py          # diff / before / after ファイル抽出・保存
│       ├── brain.py              # brain/ データのコピー管理
│       ├── index.py              # .index.json 差分管理
│       └── utils.py              # パス正規化・ファイル名サニタイズ等
├── tests/
│   ├── test_router.py
│   ├── test_workspace.py
│   ├── test_exporter.py
│   ├── test_watcher.py
│   ├── test_formatter.py
│   ├── test_artifacts.py
│   └── test_brain.py
├── pyproject.toml
├── README.md
├── README_ja.md
├── LICENSE                       # MIT License
├── CHANGELOG.md
└── .github/
    └── workflows/
        └── publish.yml           # PyPI 自動公開
```

### 4.11 依存関係

```toml
[project]
name = "ag-conv-exporter"
version = "1.0.0"
description = "Auto-route and export Antigravity conversations + brain data per-project as Markdown with real-time file watching"
requires-python = ">=3.10"
license = {text = "MIT"}
dependencies = [
    "antigravity-history>=0.2.6",
    "click>=8.0",
    "watchdog>=3.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "ruff>=0.1.0",
]

[project.scripts]
ag-export = "ag_conv_exporter.cli:main"
```

---

## 5. Phase B: VS Code / Antigravity 拡張機能（将来）

### 5.1 概要

Phase A の Python CLI を child_process で管理する TypeScript 拡張機能。拡張機能の役割は **watchプロセスのライフサイクル管理** と **設定UI** のみ。ルーティングロジックはすべてPython側にある。

`--watch` は `--project` なしで起動するだけで全オープンプロジェクトを自動カバーするため、拡張機能はどのウィンドウから起動しても同じ1つのwatchプロセスを共有する。

### 5.2 ライフサイクル

```
拡張機能 activate（最初のワークスペースが開かれた時）
  ↓
watchプロセスが既に起動しているか確認（PIDファイル or lockfile）
  ├── 起動済み → 何もしない
  └── 未起動 ↓
child_process.spawn("ag-export", ["--watch", "--level", config.exportLevel])
  ↓
watchプロセスがバックグラウンドで常駐（全プロジェクトを自動カバー）
  ↓
拡張機能 deactivate（最後のウィンドウが閉じた時）
  ↓
watchProcess.kill()
```

### 5.3 機能

| 機能 | 説明 |
|------|------|
| 自動watch起動 | 最初のワークスペースが開かれたら `--watch` プロセスを自動spawn |
| 自動watch停止 | 最後のウィンドウが閉じたら自動kill |
| プロセス共有 | 複数ウィンドウで同じwatchプロセスを共有（二重起動防止） |
| コマンドパレット | `AG Export: Export Now`（全プロジェクト一括）/ `AG Export: Export This Project` / `AG Export: Show Status` |
| 設定UI | `settings.json` でON/OFF・詳細レベル・デバウンス秒数 |
| ステータスバー | watch状態（▶ Watching 3 projects / ⏸ Stopped）|
| エラー通知 | LanguageServer接続エラー時に通知 |

### 5.4 settings.json

```json
{
  "agConvExporter.enabled": true,
  "agConvExporter.exportLevel": "full",
  "agConvExporter.debounceSeconds": 3,
  "agConvExporter.outputFolder": "conversations",
  "agConvExporter.autoWatchOnOpen": true
}
```

### 5.5 extension.ts の骨格

```typescript
import * as vscode from 'vscode';
import { spawn, exec, ChildProcess } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';

let watchProcess: ChildProcess | null = null;

export function activate(context: vscode.ExtensionContext) {
    const config = vscode.workspace.getConfiguration('agConvExporter');

    // 手動: 全プロジェクト一括エクスポート
    context.subscriptions.push(
        vscode.commands.registerCommand('agConvExporter.exportAll', () => {
            const level = config.get('exportLevel') || 'full';
            exec(`ag-export --level ${level}`, handleExecResult);
        })
    );

    // 手動: このプロジェクトのみ
    context.subscriptions.push(
        vscode.commands.registerCommand('agConvExporter.exportThis', () => {
            const root = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
            if (!root) return;
            const level = config.get('exportLevel') || 'full';
            exec(`ag-export --project "${root}" --level ${level}`, handleExecResult);
        })
    );

    // ステータス表示
    context.subscriptions.push(
        vscode.commands.registerCommand('agConvExporter.showStatus', () => {
            exec('ag-export status', (err, stdout) => {
                if (stdout) {
                    vscode.window.showInformationMessage(stdout.trim());
                }
            });
        })
    );

    // 自動watch起動
    if (config.get('autoWatchOnOpen') && config.get('enabled')) {
        startWatch(config);
    }
}

function startWatch(config: vscode.WorkspaceConfiguration) {
    if (watchProcess) return;

    const level = config.get('exportLevel') || 'full';
    const debounce = config.get('debounceSeconds') || 3;

    // --project 指定なし → 全プロジェクト自動振り分け
    watchProcess = spawn('ag-export', [
        '--watch',
        '--level', String(level),
        '--debounce', String(debounce),
    ]);

    watchProcess.stdout?.on('data', (data: Buffer) => {
        const msg = data.toString().trim();
        console.log(`[ag-export] ${msg}`);
    });

    watchProcess.stderr?.on('data', (data: Buffer) => {
        vscode.window.showWarningMessage(`AG Export: ${data.toString().trim()}`);
    });

    watchProcess.on('exit', (code) => {
        watchProcess = null;
        if (code !== 0 && code !== null) {
            vscode.window.showWarningMessage(`AG Export watch stopped (code ${code})`);
        }
    });
}

function handleExecResult(err: Error | null, stdout: string, stderr: string) {
    if (err) {
        vscode.window.showErrorMessage(`AG Export failed: ${stderr}`);
    } else {
        vscode.window.showInformationMessage(stdout.trim());
    }
}

export function deactivate() {
    if (watchProcess) {
        watchProcess.kill();
        watchProcess = null;
    }
}
```

---

## 6. 実装ステップ（Phase A）

### Step 1: プロジェクト初期化 + CLI骨組み（30分）

- `pyproject.toml` 作成
- `click` ベースの CLI エントリポイント
- `ag-export` / `ag-export --watch` / `ag-export status` の引数パース
- `ag-export status` で antigravity-history への接続確認

### Step 2: ルーティングテーブル構築（1-2時間）

- `workspaceStorage/` 配下の全 `state.vscdb` をスキャン
- SQLite で `chat.ChatSessionStore.index` を読み取り
- `{conversation_uuid: workspace_root_path}` マッピング構築
- `ag-export status` でルーティングテーブルを表示
- **注意**: state.vscdb の内部構造は実機で確認しながら実装。フォールバック: `--all` モード

### Step 3: 全会話エクスポート + 振り分け + brain コピー（1-2時間）

- `antigravity-history` の Python API で全会話取得
- ルーティングテーブルで振り分け先を決定
- 各プロジェクトの `antigravity-data/conversations/` にMarkdown + metadata.json を生成
- `~/.gemini/antigravity/brain/<uuid>/` を `antigravity-data/brain/<uuid>/` にコピー（存在する場合のみ）
- `--dry-run` で振り分け結果のプレビュー

### Step 4: Artifacts 処理（1-2時間）

- 会話データ内のツール呼び出し（edit_file, create_file 等）を検出
- before/after/diff ファイルの抽出・生成
- artifacts/ フォルダへの保存
- metadata.json への artifacts 情報追記

### Step 5: watchモード + デバウンス（1-2時間）

- `watchdog` の `Observer` + `DebouncedHandler` 実装（ファイルごと独立デバウンス）
- .pb 変更検知 → ルーティング → エクスポート発火
- ルーティングテーブルの60秒定期更新
- LanguageServer 再接続ロジック（30秒リトライ）
- Ctrl+C でのグレースフルシャットダウン

### Step 6: 差分更新（30分）

- `.index.json` の読み書き（プロジェクトごと）
- 新規・更新分のみ処理するロジック
- `--force` による全件再エクスポート

### Step 7: テスト + ドキュメント（1時間）

- 主要モジュールのユニットテスト（router, workspace, exporter, watcher, formatter, brain）
- README.md（英語）+ README_ja.md（日本語）
- CHANGELOG.md

### Step 8: GitHub + PyPI 公開（30分）

- GitHub リポジトリ作成
- GitHub Actions で PyPI 自動公開
- リリースタグ v1.0.0

---

## 7. GitHub リポジトリ

### 7.1 リポジトリ名

`ag-conv-exporter`

### 7.2 README.md 構成

1. ヘッダー（バッジ: PyPI / Python / License / Platform）
2. 一言説明 + マルチプロジェクト振り分けの概念図
3. Quick Start（pip install → `ag-export` or `ag-export --watch`）
4. Features（表形式: マルチプロジェクトルーティング、手動 + watchモード）
5. How It Works（ルーティングテーブル + watchdog の図解）
6. CLI Reference（全コマンド・オプション + status/dry-run出力例）
7. Output Format（フォルダ構造 + conversation.md サンプル）
8. Use with Other AI Agents（Claude Code / Cursor / GPT での活用例）
9. VS Code Extension（Phase B ロードマップ）
10. FAQ
11. Contributing
12. Credits（antigravity-history への帰属表示）
13. License

### 7.3 ライセンス

MIT License（antigravity-history の Apache 2.0 と互換、帰属表示をREADME + LICENSE に記載）

---

## 8. 非機能要件

### 8.1 プラットフォーム

- **Phase A 必須**: Windows 10/11
- **Phase B 対応予定**: macOS, Linux（antigravity-history の対応に依存）

### 8.2 前提条件

- Python 3.10+
- Antigravity IDE がインストール・起動済み（ワークスペースが開かれた状態）
- `pip install antigravity-history>=0.2.6`

### 8.3 パフォーマンス

- 手動実行: 100会話以下で10秒以内
- ルーティングテーブル構築: 全state.vscdbスキャンで2秒以内
- watchモード: .pb変更検知からMarkdown保存完了まで5秒以内（デバウンス後）
- watchモードのメモリ使用量: 50MB以下
- watchモードのCPU: アイドル時ほぼゼロ（watchdogはOS通知ベース）

### 8.4 セキュリティ・プライバシー

- 100% ローカル動作（外部通信なし）
- Antigravityのデータに対して読み取り専用（書き込み・変更・削除はしない）
- `.gitignore` への `antigravity-data/` 追加はユーザーの判断に委ねる（READMEでガイド）

---

## 9. 注意事項・未確定事項

### 9.1 確定している制約

1. **Antigravity起動必須**: LanguageServer API はAntigravity起動中のみ利用可能。watchモード中にAntigravityが閉じられた場合はリトライループに入る
2. **ビルトインExportのバグ**: Antigravity v1.20.5 のビルトインExport は壊れている（本ツールはこれに依存しない）
3. **antigravity-history は新しいツール**: v0.2.6、stars 7（2026年3月時点）。破壊的変更の可能性あり
4. **ルーティングはstate.vscdbに依存**: Antigravityのアップデートでインデックスの構造が変わる可能性がある

### 9.2 実装時に実機確認が必要な事項

1. **state.vscdb の内部構造**: `chat.ChatSessionStore.index` のカラム名・データ形式、およびワークスペースパスの取得方法を実機で確認する。フォールバック: `--all` モード
2. **workspaceStorage のハッシュ → ワークスペースパスのマッピング**: `workspace.json` や `state.vscdb` 内のどこにワークスペースの絶対パスが格納されているか確認
3. **antigravity-history の API レスポンス構造**: `get_all_trajectories_merged()` の返り値に conversation_id が含まれるか、それがルーティングテーブルのキーと一致するか確認
4. **artifacts データの取得方法**: 会話データ内のツール呼び出しからbefore/after をどう抽出するか
5. **watchdogのWindows動作確認**: `~/.gemini/antigravity/conversations/` がシンボリックリンクやネットワークドライブでないことを確認

### 9.3 将来拡張（スコープ外だが記録）

- Obsidian 形式エクスポート（内部リンク・タグ付き）
- 会話のセマンティック検索（embedding + vector store）
- MCP Server 化（他の AI エージェントからリアルタイム参照）
- Cursor / Windsurf 対応
- Playground会話の保存先を設定可能にする（現在はスキップ）
