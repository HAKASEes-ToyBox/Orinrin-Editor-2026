# Orinrin Editor 2026 変更履歴（CHANGELOG）

ベース: **Orinrin Editor 2024年 v3 高速化改修版**（オリジナル: Orinrin / SikigamiHNQ 氏）

本 2026 年版の改良・文書整備には生成 AI（AI コーディングエージェント等）を活用しています。

---

## 2026年12月（クリスマス公開版）

### 2026-12-23 — ラベル手動訂正エディタ追加
- **変更ファイル**: `montage_pipeline/label_editor_gui.py`（新規）, `montage_pipeline/montage_factory_gui.py`
- 量産ファクトリー GUI の「✏️ ラベル手動訂正」ボタンから起動できる PySide6 エディタを追加。
- MS Pゴシック 16px 厳密座標上で 8 色パレット（`1`〜`8`）・ブラシ塗り（小/中/大）・矩形塗り・右クリックスポイト・Undo（最大50段）・向き/概要/パーツ名編集に対応。
- 保存反映時に `.ast` パーツ庫から消滅した旧パーツのみを削除し、手動登録パーツを無傷保護したまま `train.jsonl` と検品 PNG を一括更新。

### 2026-12-22 — タブ並び替え順の内部リスト同期＆INI永続化
- **変更ファイル**: `DocCore.cpp`, `OrinrinEditor.cpp`, `OrinrinEditor.h`
- ドラッグ＆ドロップで並び替えたタブ順序が内部リスト（`gltMultiFiles`）と `Utuho.ini`（`[MultiOpen]`）へ確実に保存され、再起動後も維持されるよう修正。

### 2026-12-17〜12-21 — AAモンタージュ パーツ収集パイプライン ＆ 量産ファクトリー GUI
- **変更ファイル**: `AAモンタージュ量産ファクトリー.bat`, `montage_pipeline/montage_factory_gui.py`, `montage_pipeline/pack_for_gemini_task.py`, `montage_pipeline/task_self_check.py`, `montage_pipeline/ingest_batch.py`, `montage_pipeline/prepare_batch.py`, `montage_pipeline/validate_outbox.py`
- MLT / AST / TXT をドラッグ＆ドロップするだけで Web 版 Gemini Task 等へ渡す作業用 ZIP・プロンプトを生成し、返送 ZIP のドロップで検証・パーツ庫追記・教師データ（`dataset/train.jsonl`）更新・検品画像出力を行う D&D 専用アプリを整備。
- `other` カテゴリの縦2行ギャップ自動分割、CP932+CRLF+数値文字参照（NCR）出力、重複スキップに対応。

### 2026-12-16 — 空間選択モード（自由範囲選択 ＆ 専用テキスト入力レイヤボックス）
- **変更ファイル**: `MontageCtrl.cpp`, `ContextCtrl.cpp`, `ViewCentral.cpp`, `ViewKeyButton.cpp`, `ViewSelect.cpp`, `OrinrinEditor.h`, `OrinrinEditor.rc`, `resource.h`
- 改行や文字が存在しない空白空間でも操作可能な「空間選択モード」（`IDM_FREE_RECT_MODE`）を追加。
- 1回クリックで「空間テキスト入力」レイヤボックスを起動（`Ctrl+Enter` で上書き、「挿入」ボタン、`Alt+矢印` / `Shift` 併用で微調整、`Esc` でキャンセル）。
- ドラッグで空間枠（`○○dot x △行`）を確定すると自動で AA モンタージュを起動し、範囲に収まるパーツを即座に絞り込み表示。

### 2026-12-16 — AAモンタージュ機能（フェーズ1）＆「顔」カテゴリ追加
- **変更ファイル**: `MontageCtrl.cpp`, `ContextCtrl.cpp`, `ViewCentral.cpp`, `ViewSelect.cpp`, `OrinrinEditor.cpp`, `OrinrinEditor.h`, `OrinrinEditor.rc`, `OrinrinEditor.vcxproj`, `OrinrinEditor.vcxproj.filters`, `resource.h`
- 7カテゴリ（`顔`・`目`・`口`・`鼻`・`髪`・`服装＋肌`・`その他`）× 4向き（`正面`・`左向き`・`右向き`・`背面`）のパーツ管理と、選択サイズに連動した SQLite オンメモリ検索・サムネイル表示を実装。
- 両目パーツの自動左右分割および `[両目]` `[左目]` `[右目]`（`Tab` 切替）個別微調整（`← 狭める` / `広げる →`、矢印 1dot / `Shift`: 11dot / `Ctrl+Shift`: 5dot）、「上書き貼り付け（`Enter`）」「挿入貼り付け」を実装。

---

## 2026年11月

### 2026-11-01 — ペイント式ブラシ選択（部分抽出モード改）＆ 連続抽出・一括空白化
- **変更ファイル**: `DocSelect.cpp`, `DraughtBoard.cpp`, `OrinrinEditor.h`, `ViewCentral.cpp`, `ViewKeyButton.cpp`, `ViewSelect.cpp`
- 従来の部分抽出モード（`IDM_EXTRACTION_MODE`）の4大問題（2箇所目クリック解除・行またぎ全選択・往復トグル反転・境界丸めズレ）を解消。
- 未選択文字ドラッグ＝ブラシ塗り、選択済み文字ドラッグ＝消しゴム（`Shift` 強制塗り / `Ctrl`・`Alt` 強制消しゴム）、空白自動スキップを実装。
- 抽出時の既存スペース完全温存、モード維持による連続抽出、同一行複数塊の一括空白化、`Esc` 2段階解除に対応。

---

## 2026年10月

### 2026-10-31 — タブ Live Reordering・文字AA変換ボックス救済・アルファベット対応・ビルド自己完結化
- ファイルタブのマウスドラッグ動的並び替え（`xMid` 中心点ヒステリシス判定、Win32k 同期的再入ガード、`Esc` 巻き戻し）を実装。
- 文字AA変換ボックス（`MoziScript.cpp`）に実行ファイル同階層の `.ast` 自動検出フォールバックを追加し、大文字・小文字全52文字（全角・半角計104エントリ）収録の `アルファベット.ast` を新規同梱。
- 前開発者のローカル絶対パス依存（`D:\...`）を撤廃し、Visual Studio 2022（`v143` / Win32 Release）での自己完結ビルドに対応。

---

## 既知の制限・今後の予定

- **小型 AI による完全ローカル自動パーツ分離機能**は、現在開発途中のため本クリスマス公開版には含まれていません。
- AA モンタージュ用パーツの初期登録には、エディタ本体のブラシ選択＋右クリック登録、または `montage_pipeline/` の外部連携支援ツールをご利用ください。

---

## 謝辞

オリジナル作者の **Orinrin / SikigamiHNQ** 氏、および **2024年 v3 高速化改修作者** 氏に深く感謝申し上げます。ご本人様からの公開停止申請があった場合は、速やかに公開を停止いたします。
