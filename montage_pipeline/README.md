# AAモンタージュ パーツ収集・訂正支援ツール群 (`montage_pipeline`)

AA モンタージュ機能向けのパーツ（顔・目・口・鼻・髪・服装＋肌・その他）を効率よく収集・検品・手動訂正し、将来のローカル自動パーツ分離に向けた教師データを蓄積するための補助ツール一式です。

> [!NOTE]
> **小型 AI による完全ローカル自動パーツ分離機能は現在開発中です。**  
> 本クリスマス公開版では、外部 AI（Web 版 Gemini Task 等）と連携する半自動ワークフローおよび手動訂正 GUI を先行収録しています。

## ディレクトリ・ツール構成

- `montage_factory_gui.py`（起動用: ルートの `AAモンタージュ量産ファクトリー.bat`）  
  PySide6 製のドラッグ＆ドロップ専用 GUI アプリ。MLT / AST / TXT の投入から作業 ZIP 生成、返送 ZIP の取り込み、統計確認までをコマンド不要で実行できます。
- `label_editor_gui.py`  
  ファクトリー内の「✏️ ラベル手動訂正」ボタンから起動できる PySide6 エディタ。MS Pゴシックレンダリング画像上で 8 色パレット（`1`〜`8`）・ブラシ塗り・矩形塗り・右クリックスポイト・Undo を使って分類や向きを直感的に修正し、手動登録パーツを保護しながら旧パーツのみ差し替え反映できます。
- `prepare_batch.py` : ローカルの `.mlt` / `.ast` / `.txt` から `inbox/<batch_id>/`（MS Pゴシック PNG ＋文字位置 JSON）を生成
- `pack_for_gemini_task.py` : `inbox/<batch_id>/` とルール定義・自己検品スクリプトをまとめた Web 版 Gemini Task 用 ZIP を生成
- `task_self_check.py` : 外部 AI 側の作業完了前にラベル JSON の整合性・重複・警告パターンを自動検査し、オーバーレイプレビュー画像を生成
- `validate_outbox.py` : `outbox/<batch_id>/` の JSON 形式・座標重複・カバー率を厳格検証（Python 標準ライブラリのみ）
- `ingest_batch.py` : 検証済みラベルを取り込み、`Release/MontageParts/*.ast`、`dataset/train.jsonl`、`review/<batch_id>/*_review.png` を生成（`--from-zip` で ZIP 直接展開に対応）
- `mlt/` : ローカル元の生 `.mlt` / `.ast` 置き場（`.gitignore` 対象）
- `task_packs/` : 外部 AI 連携用の一時 ZIP 置き場（`.gitignore` 対象）
- `review/` : ローカル目視検品用 PNG 出力先（`.gitignore` 対象）
- `inbox/` : 解析用バッチ入力置き場
- `outbox/` : ラベル JSON 納品置き場
- `dataset/` : 教師データ（`train.jsonl`）蓄積先

## 基本的な使い方（GUI 推奨）

1. 必要な Python パッケージ（`Pillow`, `PySide6`）をインストールします。
   ```powershell
   pip install pillow pyside6
   ```
2. リポジトリ直下の `AAモンタージュ量産ファクトリー.bat` を起動します。
3. **STEP 1**: `.mlt` / `.ast` / フォルダを左枠へ D&D すると、外部 AI 用 ZIP とプロンプトが自動生成されます。
4. **STEP 2**: 戻ってきた `result_labels.zip` を右枠へ D&D すると、パーツ庫への追記・教師データ更新・検品 PNG 生成が一括実行されます。
5. 誤分類がある場合は **「✏️ ラベル手動訂正」** ボタンからエディタを開き、ブラシ／矩形塗りで修正して **`Ctrl+S`** で反映します。

## コマンドラインからの実行例

リポジトリルートで実行します：

```powershell
# バッチ準備（例：複数MLTから5体おきに各2体）
python montage_pipeline/prepare_batch.py --input montage_pipeline/mlt --batch batch_001 --per-file 2 --stride 5

# 検証済み結果の取り込み
python montage_pipeline/ingest_batch.py --batch batch_001 --from-zip path\to\result_labels.zip
```

* `other` カテゴリは縦に 2 行以上の空白ギャップがある箇所で独立パーツへ自動分割して `other.ast` へ登録されます（頭リボン・頬染め・胸リボン等）。
