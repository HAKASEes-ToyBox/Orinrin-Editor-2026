#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AAモンタージュ 量産ファクトリー（D&D専用 PySide6 デスクトップアプリ）
コマンドライン不要で以下の2ステップを自動化する：
  STEP 1: MLT/AST/フォルダを D&D -> Web版 Gemini Task 用 ZIP & 依頼プロンプト自動生成
  STEP 2: result_labels.zip を D&D -> パーツ庫追記・教師データ更新・検品PNG・GitHub自動同期
"""

import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from label_editor_gui import LabelEditorWindow  # noqa: E402
TARGET_EXTS = {".mlt", ".ast", ".txt"}
RE_BATCH_DIR = re.compile(r"^batch_(\d+)$")

AST_CATEGORIES: List[Tuple[str, str]] = [
    ("顔", "face.ast"),
    ("目", "eyes.ast"),
    ("口", "mouth.ast"),
    ("鼻", "nose.ast"),
    ("髪", "hair.ast"),
    ("服", "body.ast"),
    ("他", "other.ast"),
]


# ---------------------------------------------------------------------------
# 純粋ロジック関数群（単体テスト可能）
# ---------------------------------------------------------------------------
def get_next_batch_id(inbox_dir: Path) -> str:
    """inbox/batch_NNN を走査して最大番号 + 1（例: batch_004）を返す"""
    max_num = 0
    if inbox_dir.exists():
        for child in inbox_dir.iterdir():
            if not child.is_dir():
                continue
            m = RE_BATCH_DIR.match(child.name)
            if m:
                val = int(m.group(1))
                if val > max_num:
                    max_num = val
    return f"batch_{max_num + 1:03d}"


def list_existing_batches(inbox_dir: Path, outbox_dir: Path) -> List[Tuple[str, bool]]:
    """既存バッチ一覧と outbox 納品済みフラグのタプルリストを新しい順で返す"""
    items: List[Tuple[int, str, bool]] = []
    if not inbox_dir.exists():
        return []
    for child in inbox_dir.iterdir():
        if not child.is_dir():
            continue
        if not (child / "manifest.json").exists():
            continue
        m = RE_BATCH_DIR.match(child.name)
        sort_key = int(m.group(1)) if m else 0
        ob = outbox_dir / child.name
        has_outbox = ob.exists() and any(ob.glob("*_labels.json"))
        items.append((sort_key, child.name, has_outbox))
    items.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [(name, done) for _, name, done in items]


def detect_zip_batch_id(zip_path: Path) -> Optional[str]:
    """ZIP 内の _batch_meta.json を読み、有効な batch_id があれば返す"""
    if not zip_path.exists() or not zip_path.is_file():
        return None
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if Path(info.filename).name == "_batch_meta.json":
                    meta = json.loads(zf.read(info).decode("utf-8"))
                    bid = meta.get("batch_id")
                    if isinstance(bid, str) and bid.strip():
                        return bid.strip()
    except Exception:
        return None
    return None


def _collect_target_files(input_paths: List[Path]) -> List[Path]:
    """入力パス一覧から重複なく .mlt / .ast / .txt ファイルを列挙する"""
    files: List[Path] = []
    seen = set()
    for p in input_paths:
        if not p.exists():
            continue
        if p.is_file():
            if p.suffix.lower() in TARGET_EXTS:
                rp = p.resolve()
                if rp not in seen:
                    seen.add(rp)
                    files.append(rp)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix.lower() in TARGET_EXTS:
                    rp = child.resolve()
                    if rp not in seen:
                        seen.add(rp)
                        files.append(rp)
    return files


def calc_extract_plan(
    input_paths: List[Path], target_count: int, stride: int, offset: int
) -> Dict[str, Any]:
    """入力ファイル数に応じた最適な抽出計画（--per-file / --limit 等）を計算する"""
    target_files = _collect_target_files(input_paths)
    n_files = len(target_files)
    if n_files >= 2:
        per_file = max(1, (target_count + n_files - 1) // n_files)
    else:
        per_file = 0
    return {
        "n_files": n_files,
        "files": target_files,
        "per_file": per_file,
        "limit": target_count,
        "stride": stride,
        "offset": offset,
    }


def make_input_key(input_paths: List[Path]) -> str:
    """factory_state.json で入力セットを識別するための正規化キーを返す"""
    resolved = sorted(str(p.resolve()).lower() for p in input_paths)
    return "|".join(resolved)


def infer_initial_offset(
    input_paths: List[Path], inbox_dir: Path, state_file: Path
) -> int:
    """factory_state.json または既存 inbox マニフェストから続きの安全オフセットを推定する"""
    key = make_input_key(input_paths)
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
            if key in state and isinstance(state[key], dict):
                val = state[key].get("next_offset")
                if isinstance(val, int) and val >= 0:
                    return val
        except Exception:
            pass

    # 初回 state 未登録時：投入ファイルのソース名が既存 batch_NNN と重複しているなら続き位置を推定
    target_names = {f.name for f in _collect_target_files(input_paths)}
    if not target_names or not inbox_dir.exists():
        return 0

    max_next = 0
    for child in inbox_dir.iterdir():
        man_path = child / "manifest.json"
        if not child.is_dir() or not man_path.exists():
            continue
        try:
            man = json.loads(man_path.read_text(encoding="utf-8"))
            items = man.get("items", [])
            # 同バッチ内に同ソースファイルが含まれているか1件確認
            matched = False
            for it in items:
                jpath = child / it.get("json", "")
                if jpath.exists():
                    jd = json.loads(jpath.read_text(encoding="utf-8"))
                    if jd.get("source_file") in target_names:
                        matched = True
                        break
            if matched:
                off = int(man.get("offset", 0))
                st = max(1, int(man.get("stride", 1)))
                pf = int(man.get("per_file", 0))
                cnt = pf if pf > 0 else len(items)
                max_next = max(max_next, off + cnt * st)
        except Exception:
            continue
    return max_next


def save_next_offset(
    state_file: Path, input_paths: List[Path], next_offset: int, batch_id: str
) -> None:
    """今回の抽出後の次回オフセットを factory_state.json へ記録する"""
    state: Dict[str, Any] = {}
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    key = make_input_key(input_paths)
    state[key] = {
        "next_offset": int(next_offset),
        "last_batch": batch_id,
    }
    state_file.write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def build_gemini_prompt(batch_id: str, zip_name: str, item_ids: List[str]) -> str:
    """Web版 Gemini Task（Hydrogen）へそのまま送れる v4 依頼プロンプトを生成する"""
    if item_ids:
        first_id, last_id = item_ids[0], item_ids[-1]
        id_range = f"{first_id}〜{last_id}" if len(item_ids) > 1 else first_id
        first_json = f"{first_id}_labels.json"
        last_json = f"{last_id}_labels.json"
        json_range = f"`{first_json}` 〜 `{last_json}`" if len(item_ids) > 1 else f"`{first_json}`"
    else:
        id_range = "aa_001〜aa_010"
        json_range = "`aa_001_labels.json` 〜 `aa_010_labels.json`"

    count_str = f"{len(item_ids)}体" if item_ids else "全件"
    return (
        f"添付した `{zip_name}`（バッチ `{batch_id}`）を使って、アスキーアート（AA）{count_str}"
        f"（{id_range}）の部位ラベリング作業を行ってください。\n\n"
        f"【適用ルール（v4）】\n"
        f"`task_bundle.json` の `rules_summary`（v4）と各画像の X目盛り・`indexed_lines_with_x`"
        f"（`列番号@画像X座標:文字`）に従って、全{count_str}について {json_range}（UTF-8・BOMなし）を作成してください。\n\n"
        f"特に徹底するポイント：\n"
        f"1. **必須フィールド**: 全ファイルに `id`, `direction`, `summary`（日本語）, "
        f"`part_names`（出現した非 `ignore` カテゴリすべての日本語パーツ名）, `spans` を必ず含めること。\n"
        f"2. **上まつ毛は `eyes`（毛先縦線は `hair`）**: 瞳と縦に密着している1行上の上まつ毛（太いライン）も `eyes`、"
        f"その横に垂れる前髪縦線は `hair`、瞳内部の `:` / `.` トーンも絶対 `hair` に飛ばさず `eyes`。\n"
        f"3. **服内部トーンは `body` ／ 髪飾り・フキダシは `other`**:\n"
        f"   - セーラー服・コート等の内部 `::::` や `#` トーンも `hair` にせず `body`。\n"
        f"   - 頭リボン・星ヘアピン・マフラー・胸リボン・頬染めは `other`。\n"
        f"   - フキダシと中の台詞文字がある場合は、フキダシ一式を `other` として分離すること。\n"
        f"4. **口・鼻の誤認防止**: 同じ行の口角の近接点（`、` 等）は `mouth`。鼻がない AA で無理に `nose` を作らず、"
        f"首元や襟元を `mouth` にしないこと。\n"
        f"5. **向き判定**: 左向き・右向きの斜め顔や振り返り構図は機械的に `front` にせず、`left` / `right` を正しく判定すること。\n\n"
        f"【自己検品＆納品手順】\n"
        f"1. すべてのラベル JSON を作成後、`python task_self_check.py` を実行してください。\n"
        f"2. 生成された `previews/*_preview.png` を **必ず目視確認** し、`[FAIL]` はもちろん "
        f"**`[WARN]`（目の穴あき／上まつ毛の `face` 誤分離／`mouth` の `body` 行混入）がなくなるまで修正・再実行** してください。\n"
        f"3. 全件 `[PASS]` で生成された **`result_labels.zip`**（中の `_batch_meta.json` は自動生成されます）をダウンロードできるよう出力して完了報告してください。"
    )


def count_montage_stats(parts_dir: Path, dataset_path: Path) -> Dict[str, Any]:
    """パーツ庫のカテゴリ別件数・総数および train.jsonl の累計体数を集計する"""
    by_cat: Dict[str, int] = {}
    total_parts = 0
    for label_ja, fname in AST_CATEGORIES:
        ast_path = parts_dir / fname
        cnt = 0
        if ast_path.exists():
            try:
                txt = ast_path.read_bytes().decode("cp932", errors="replace")
                cnt = txt.count("[AA][")
            except Exception:
                cnt = 0
        by_cat[label_ja] = cnt
        total_parts += cnt

    dataset_count = 0
    if dataset_path.exists():
        try:
            dataset_count = sum(
                1 for ln in dataset_path.read_text(encoding="utf-8").splitlines() if ln.strip()
            )
        except Exception:
            dataset_count = 0

    return {
        "total_parts": total_parts,
        "by_cat": by_cat,
        "dataset_count": dataset_count,
    }


# ---------------------------------------------------------------------------
# サブプロセス実行用ワーカースレッド
# ---------------------------------------------------------------------------
def _popen_kwargs() -> Dict[str, Any]:
    """Windows で子プロセスの黒いコンソールウィンドウを抑止する kwargs を返す"""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


class Step1Worker(QThread):
    """STEP 1: prepare_batch.py -> pack_for_gemini_task.py を順次実行するワーカー"""

    log_signal = Signal(str)
    finished_signal = Signal(bool, dict)

    def __init__(
        self,
        input_paths: List[Path],
        batch_id: str,
        target_count: int,
        stride: int,
        continue_offset: bool,
        root_dir: Path,
    ) -> None:
        super().__init__()
        self.input_paths = input_paths
        self.batch_id = batch_id
        self.target_count = target_count
        self.stride = stride
        self.continue_offset = continue_offset
        self.root_dir = root_dir

    def _run_cmd(self, cmd: List[str]) -> int:
        self.log_signal.emit(f"$ {' '.join(cmd)}")
        proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **_popen_kwargs(),
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            self.log_signal.emit(line.rstrip("\r\n"))
        return proc.wait()

    def run(self) -> None:
        try:
            inbox_dir = self.root_dir / "inbox"
            state_file = self.root_dir / "factory_state.json"

            offset = (
                infer_initial_offset(self.input_paths, inbox_dir, state_file)
                if self.continue_offset
                else 0
            )
            plan = calc_extract_plan(
                self.input_paths, self.target_count, self.stride, offset
            )
            if plan["n_files"] == 0:
                self.log_signal.emit(
                    "[ERROR] 有効な .mlt / .ast / .txt ファイルが見つかりませんでした。"
                )
                self.finished_signal.emit(False, {})
                return

            self.log_signal.emit(
                f"=== STEP 1 開始: {self.batch_id} (入力ファイル数={plan['n_files']}, "
                f"offset={offset}, stride={self.stride}, per_file={plan['per_file']}, limit={plan['limit']}) ==="
            )

            prep_cmd = [
                sys.executable,
                str(self.root_dir / "prepare_batch.py"),
                "--input",
                *[str(p) for p in self.input_paths],
                "--batch",
                self.batch_id,
                "--offset",
                str(offset),
                "--stride",
                str(self.stride),
                "--limit",
                str(plan["limit"]),
                "--out-root",
                str(self.root_dir),
            ]
            if plan["per_file"] > 0:
                prep_cmd.extend(["--per-file", str(plan["per_file"])])

            rc1 = self._run_cmd(prep_cmd)
            if rc1 != 0:
                self.log_signal.emit("[ERROR] prepare_batch.py が失敗しました。")
                self.finished_signal.emit(False, {})
                return

            manifest_path = inbox_dir / self.batch_id / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            items = manifest.get("items", [])
            item_ids = [it["id"] for it in items]

            pack_name = f"{self.batch_id}_{len(item_ids)}items"
            pack_cmd = [
                sys.executable,
                str(self.root_dir / "pack_for_gemini_task.py"),
                "--batch",
                self.batch_id,
                "--pack-name",
                pack_name,
                "--root",
                str(self.root_dir),
            ]
            rc2 = self._run_cmd(pack_cmd)
            if rc2 != 0:
                self.log_signal.emit("[ERROR] pack_for_gemini_task.py が失敗しました。")
                self.finished_signal.emit(False, {})
                return

            # オフセット継続情報を保存
            if self.continue_offset:
                step_units = plan["per_file"] if plan["per_file"] > 0 else len(item_ids)
                next_offset = offset + step_units * self.stride
                save_next_offset(state_file, self.input_paths, next_offset, self.batch_id)
                self.log_signal.emit(
                    f"[INFO] 次回の開始オフセットを {next_offset} として保存しました。"
                )

            zip_path = self.root_dir / "task_packs" / f"gemini_task_{pack_name}.zip"
            prompt = build_gemini_prompt(self.batch_id, zip_path.name, item_ids)

            self.finished_signal.emit(
                True,
                {
                    "batch_id": self.batch_id,
                    "zip_path": str(zip_path),
                    "pack_dir": str(self.root_dir / "task_packs" / pack_name),
                    "item_ids": item_ids,
                    "prompt": prompt,
                },
            )
        except Exception as e:
            self.log_signal.emit(f"[ERROR] 予期せぬエラー: {e}")
            self.finished_signal.emit(False, {})


class Step2Worker(QThread):
    """STEP 2: ingest_batch.py --from-zip -> 任意で GitHub 自動同期を実行するワーカー"""

    log_signal = Signal(str)
    finished_signal = Signal(bool, dict)

    def __init__(
        self,
        zip_path: Path,
        batch_id: str,
        auto_git_sync: bool,
        root_dir: Path,
    ) -> None:
        super().__init__()
        self.zip_path = zip_path
        self.batch_id = batch_id
        self.auto_git_sync = auto_git_sync
        self.root_dir = root_dir

    def _run_cmd(self, cmd: List[str]) -> int:
        self.log_signal.emit(f"$ {' '.join(cmd)}")
        proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **_popen_kwargs(),
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            self.log_signal.emit(line.rstrip("\r\n"))
        return proc.wait()

    def run(self) -> None:
        try:
            self.log_signal.emit(
                f"=== STEP 2 開始: batch={self.batch_id}, zip={self.zip_path.name} ==="
            )
            ing_cmd = [
                sys.executable,
                str(self.root_dir / "ingest_batch.py"),
                "--batch",
                self.batch_id,
                "--from-zip",
                str(self.zip_path),
                "--root",
                str(self.root_dir),
            ]
            rc = self._run_cmd(ing_cmd)
            if rc != 0:
                self.log_signal.emit("[ERROR] ingest_batch.py が失敗しました。")
                self.finished_signal.emit(False, {})
                return

            review_dir = self.root_dir / "review" / self.batch_id

            if self.auto_git_sync:
                self.log_signal.emit("=== GitHub 自動同期を開始 ===")
                add_targets: List[str] = []
                for rel in (
                    f"montage_pipeline/inbox/{self.batch_id}",
                    f"montage_pipeline/outbox/{self.batch_id}",
                    "montage_pipeline/dataset/train.jsonl",
                ):
                    if (REPO_ROOT / rel).exists():
                        add_targets.append(rel)

                if add_targets:
                    rc_add = self._run_cmd(["git", "add", *add_targets])
                    if rc_add != 0:
                        self.log_signal.emit("[WARN] git add に失敗しました（取り込み自体は完了しています）。")
                    else:
                        rc_diff = self._run_cmd(["git", "diff", "--cached", "--quiet"])
                        if rc_diff == 0:
                            self.log_signal.emit("[INFO] コミット対象の新規差分がないため push をスキップしました。")
                        else:
                            msg = f"feat(montage): {self.batch_id} を量産ファクトリーから取り込み"
                            if self._run_cmd(["git", "commit", "-m", msg]) == 0:
                                if self._run_cmd(["git", "push", "origin", "main"]) == 0:
                                    self.log_signal.emit("[OK] GitHub (main) への同期が完了しました。")
                                else:
                                    self.log_signal.emit("[WARN] git push origin main に失敗しました。")

            self.finished_signal.emit(
                True,
                {
                    "batch_id": self.batch_id,
                    "review_dir": str(review_dir),
                },
            )
        except Exception as e:
            self.log_signal.emit(f"[ERROR] 予期せぬエラー: {e}")
            self.finished_signal.emit(False, {})


# ---------------------------------------------------------------------------
# D&D ドロップゾーンウィジェット
# ---------------------------------------------------------------------------
class DropZoneWidget(QFrame):
    """ファイル・フォルダのドラッグ＆ドロップとクリック両方に対応する大型ボタン枠"""

    paths_dropped = Signal(list)
    clicked = Signal()

    def __init__(self, title_text: str, accent_color: str, bg_tint: str, parent=None) -> None:
        super().__init__(parent)
        self.accent_color = accent_color
        self.bg_tint = bg_tint
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(170)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        self.label = QLabel(title_text)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setWordWrap(True)
        self.label.setStyleSheet("border: none; background: transparent; font-size: 13px;")
        layout.addWidget(self.label)

        self._apply_style(hovered=False)

    def _apply_style(self, hovered: bool) -> None:
        bg = "#FFFFFF" if not hovered else self.bg_tint
        border_w = "3px" if hovered else "2px"
        self.setStyleSheet(
            f"DropZoneWidget {{ "
            f"  background-color: {bg}; "
            f"  border: {border_w} dashed {self.accent_color}; "
            f"  border-radius: 12px; "
            f"}} "
            f"DropZoneWidget:hover {{ background-color: {self.bg_tint}; }}"
        )

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self.isEnabled() and event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._apply_style(hovered=True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self._apply_style(hovered=False)

    def dropEvent(self, event: QDropEvent) -> None:
        self._apply_style(hovered=False)
        if not self.isEnabled():
            return
        urls = event.mimeData().urls()
        paths = [Path(u.toLocalFile()) for u in urls if u.isLocalFile()]
        if paths:
            self.paths_dropped.emit(paths)

    def mouseReleaseEvent(self, event) -> None:
        if self.isEnabled() and event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# メインウィンドウ
# ---------------------------------------------------------------------------
class MontageFactoryWindow(QMainWindow):
    """AAモンタージュ 量産ファクトリー メインウィンドウ"""

    def __init__(self, root_dir: Path = SCRIPT_DIR) -> None:
        super().__init__()
        self.root_dir = root_dir
        self.parts_dir = self.root_dir.parent / "Release" / "MontageParts"
        self.dataset_path = self.root_dir / "dataset" / "train.jsonl"

        self.last_prompt: str = ""
        self.last_zip_path: Optional[Path] = None
        self.last_review_dir: Optional[Path] = None
        self.worker: Optional[QThread] = None
        self.label_editor_win: Optional[LabelEditorWindow] = None

        self.setWindowTitle("🦢 AAモンタージュ 量産ファクトリー (v4 / Web版 Gemini Task 連携)")
        self.resize(960, 740)

        self._build_ui()
        self.refresh_status()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_lay = QVBoxLayout(central)
        root_lay.setSpacing(10)
        root_lay.setContentsMargins(14, 14, 14, 14)

        # 1. ヘッダ＆ライブ統計バー
        header_box = QFrame()
        header_box.setStyleSheet(
            "QFrame { background: #F5F7FA; border: 1px solid #D8E0EA; border-radius: 8px; }"
        )
        h_lay = QVBoxLayout(header_box)
        title_lbl = QLabel("🦢 AAモンタージュ 量産ファクトリー（Web版 Gemini Task / Hydrogen 連携）")
        title_lbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #1E293B; border: none;")
        self.stats_lbl = QLabel("読み込み中...")
        self.stats_lbl.setStyleSheet("font-size: 12px; color: #334155; border: none;")
        h_lay.addWidget(title_lbl)
        h_lay.addWidget(self.stats_lbl)
        root_lay.addWidget(header_box)

        # 2. 設定バー
        cfg_box = QFrame()
        cfg_box.setStyleSheet(
            "QFrame { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px; }"
        )
        cfg_lay = QHBoxLayout(cfg_box)
        cfg_lay.setContentsMargins(10, 8, 10, 8)

        cfg_lay.addWidget(QLabel("抽出体数:"))
        self.spin_count = QSpinBox()
        self.spin_count.setRange(1, 50)
        self.spin_count.setValue(10)
        cfg_lay.addWidget(self.spin_count)

        cfg_lay.addWidget(QLabel("間引き(stride):"))
        self.spin_stride = QSpinBox()
        self.spin_stride.setRange(1, 50)
        self.spin_stride.setValue(5)
        cfg_lay.addWidget(self.spin_stride)

        self.chk_continue = QCheckBox("同じMLTは前回の続きから自動抽出")
        self.chk_continue.setChecked(True)
        cfg_lay.addWidget(self.chk_continue)

        self.chk_git_sync = QCheckBox("取込後に自動 GitHub 同期 (commit & push)")
        self.chk_git_sync.setChecked(True)
        cfg_lay.addWidget(self.chk_git_sync)
        cfg_lay.addStretch()
        root_lay.addWidget(cfg_box)

        # 3. 中央2大 D&D ゾーン
        zones_lay = QHBoxLayout()
        zones_lay.setSpacing(14)

        # 左側コンテナ (STEP 1)
        left_col = QVBoxLayout()
        self.drop_step1 = DropZoneWidget(
            "📥 STEP 1：MLT / AST / フォルダをここへ D&D\n"
            "（クリックでファイル選択も可）\n\n"
            "➔ Web版 Gemini Task 用 ZIP & プロンプトを自動生成\n"
            "（プロンプト自動コピー＆ZIPフォルダ表示）",
            accent_color="#2563EB",
            bg_tint="#EFF6FF",
        )
        self.drop_step1.paths_dropped.connect(self._on_step1_paths)
        self.drop_step1.clicked.connect(self._on_step1_click_files)
        left_col.addWidget(self.drop_step1)

        left_sub_btns = QHBoxLayout()
        btn_pick_files = QPushButton("📄 MLTファイル選択...")
        btn_pick_files.clicked.connect(self._on_step1_click_files)
        btn_pick_dir = QPushButton("📁 MLTフォルダ選択...")
        btn_pick_dir.clicked.connect(self._on_step1_click_folder)
        left_sub_btns.addWidget(btn_pick_files)
        left_sub_btns.addWidget(btn_pick_dir)
        left_col.addLayout(left_sub_btns)
        zones_lay.addLayout(left_col, 1)

        # 右側コンテナ (STEP 2)
        right_col = QVBoxLayout()
        target_bar = QHBoxLayout()
        target_bar.addWidget(QLabel("取込先バッチ(自動判定優先):"))
        self.combo_batch = QComboBox()
        self.combo_batch.setMinimumWidth(210)
        target_bar.addWidget(self.combo_batch, 1)
        right_col.addLayout(target_bar)

        self.drop_step2 = DropZoneWidget(
            "📤 STEP 2：戻ってきた result_labels.zip をここへ D&D\n"
            "（クリックで ZIP ファイル選択も可）\n\n"
            "➔ バッチ自動識別・パーツ庫追記・教師データ更新\n"
            "・検品画像生成・GitHub 同期まで一括実行",
            accent_color="#059669",
            bg_tint="#ECFDF5",
        )
        self.drop_step2.paths_dropped.connect(self._on_step2_paths)
        self.drop_step2.clicked.connect(self._on_step2_click_zip)
        right_col.addWidget(self.drop_step2)

        btn_pick_zip = QPushButton("📦 result_labels.zip を選択...")
        btn_pick_zip.clicked.connect(self._on_step2_click_zip)
        right_col.addWidget(btn_pick_zip)
        zones_lay.addLayout(right_col, 1)

        root_lay.addLayout(zones_lay)

        # 4. プログレスバー & クイックボタン
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setRange(0, 0)
        root_lay.addWidget(self.progress)

        quick_lay = QHBoxLayout()
        self.btn_open_editor = QPushButton("✏️ ラベル手動訂正")
        self.btn_open_editor.clicked.connect(self._open_label_editor)

        self.btn_copy_prompt = QPushButton("📋 プロンプト再コピー")
        self.btn_copy_prompt.setEnabled(False)
        self.btn_copy_prompt.clicked.connect(self._copy_last_prompt)

        self.btn_open_zip_dir = QPushButton("📂 ZIPフォルダを開く")
        self.btn_open_zip_dir.clicked.connect(self._open_zip_dir)

        self.btn_open_review = QPushButton("🎨 検品画像を開く")
        self.btn_open_review.clicked.connect(self._open_review_dir)

        self.btn_open_parts = QPushButton("📦 パーツ庫を開く")
        self.btn_open_parts.clicked.connect(self._open_parts_dir)

        self.btn_refresh = QPushButton("🔄 統計更新")
        self.btn_refresh.clicked.connect(self.refresh_status)

        for b in (
            self.btn_open_editor,
            self.btn_copy_prompt,
            self.btn_open_zip_dir,
            self.btn_open_review,
            self.btn_open_parts,
            self.btn_refresh,
        ):
            quick_lay.addWidget(b)
        root_lay.addLayout(quick_lay)

        # 5. ログ欄
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))
        self.log_view.setPlaceholderText("ここに処理ログと生成結果が表示されます...")
        root_lay.addWidget(self.log_view, 1)

    def append_log(self, text: str) -> None:
        self.log_view.appendPlainText(text)
        sb = self.log_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def refresh_status(self, prefer_batch: Optional[str] = None) -> None:
        inbox_dir = self.root_dir / "inbox"
        outbox_dir = self.root_dir / "outbox"
        stats = count_montage_stats(self.parts_dir, self.dataset_path)
        next_bid = get_next_batch_id(inbox_dir)

        cat_str = " / ".join(f"{k}:{v}" for k, v in stats["by_cat"].items())
        self.stats_lbl.setText(
            f"パーツ庫: {stats['total_parts']} 件（{cat_str}）  |  "
            f"教師データ: {stats['dataset_count']} 体  |  次回バッチ: {next_bid}"
        )

        cur_data = prefer_batch or self.combo_batch.currentData()
        batches = list_existing_batches(inbox_dir, outbox_dir)
        self.combo_batch.clear()
        # 未納品バッチを先頭に並べる
        ordered = sorted(batches, key=lambda x: (x[1],), reverse=False)
        for bid, done in ordered:
            mark = " [取込済]" if done else " [未取込]"
            self.combo_batch.addItem(f"{bid}{mark}", userData=bid)

        if cur_data:
            idx = self.combo_batch.findData(cur_data)
            if idx >= 0:
                self.combo_batch.setCurrentIndex(idx)

    def _set_busy(self, busy: bool) -> None:
        self.drop_step1.setEnabled(not busy)
        self.drop_step2.setEnabled(not busy)
        self.progress.setVisible(busy)

    # --- STEP 1 イベント ---
    def _on_step1_click_files(self) -> None:
        if self.worker is not None:
            return
        start_dir = str(self.root_dir / "mlt") if (self.root_dir / "mlt").exists() else str(self.root_dir)
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "MLT / AST / TXT ファイルを選択",
            start_dir,
            "AA Files (*.mlt *.ast *.txt);;All Files (*)",
        )
        if files:
            self._start_step1([Path(f) for f in files])

    def _on_step1_click_folder(self) -> None:
        if self.worker is not None:
            return
        start_dir = str(self.root_dir / "mlt") if (self.root_dir / "mlt").exists() else str(self.root_dir)
        d = QFileDialog.getExistingDirectory(self, "MLT フォルダを選択", start_dir)
        if d:
            self._start_step1([Path(d)])

    def _on_step1_paths(self, paths: List[Path]) -> None:
        if self.worker is not None:
            return
        self._start_step1(paths)

    def _start_step1(self, paths: List[Path]) -> None:
        next_bid = get_next_batch_id(self.root_dir / "inbox")
        self._set_busy(True)
        w = Step1Worker(
            input_paths=paths,
            batch_id=next_bid,
            target_count=self.spin_count.value(),
            stride=self.spin_stride.value(),
            continue_offset=self.chk_continue.isChecked(),
            root_dir=self.root_dir,
        )
        w.log_signal.connect(self.append_log)
        w.finished_signal.connect(self._on_step1_finished)
        self.worker = w
        w.start()

    def _on_step1_finished(self, ok: bool, info: Dict[str, Any]) -> None:
        self._set_busy(False)
        self.worker = None
        if not ok:
            QMessageBox.warning(self, "STEP 1 エラー", "パック生成に失敗しました。ログ欄をご確認ください。")
            return

        prompt = info.get("prompt", "")
        zip_path = Path(info["zip_path"])
        batch_id = info["batch_id"]
        self.last_prompt = prompt
        self.last_zip_path = zip_path
        self.btn_copy_prompt.setEnabled(bool(prompt))

        if prompt:
            QApplication.clipboard().setText(prompt)
            self.append_log("[OK] Web版 Gemini Task 用プロンプトをクリップボードへコピーしました。")

        if sys.platform == "win32" and zip_path.exists():
            subprocess.Popen(["explorer", "/select,", str(zip_path)])

        self.refresh_status(prefer_batch=batch_id)
        QMessageBox.information(
            self,
            "STEP 1 完了",
            f"バッチ '{batch_id}' の ZIP パックを生成しました！\n\n"
            f"・プロンプトはクリップボードへ自動コピー済みです（Ctrl+V で貼付可）。\n"
            f"・出力 ZIP: {zip_path.name}\n\n"
            f"Web版 Gemini（Task モード）へ ZIP を添付し、そのまま Ctrl+V で送信してください。",
        )

    # --- STEP 2 イベント ---
    def _on_step2_click_zip(self) -> None:
        if self.worker is not None:
            return
        dl_dir = Path.home() / "Downloads"
        start_dir = str(dl_dir) if dl_dir.exists() else str(self.root_dir / "task_packs")
        f, _ = QFileDialog.getOpenFileName(
            self,
            "result_labels.zip を選択",
            start_dir,
            "ZIP Archives (*.zip);;All Files (*)",
        )
        if f:
            self._start_step2(Path(f))

    def _on_step2_paths(self, paths: List[Path]) -> None:
        if self.worker is not None:
            return
        zips = [p for p in paths if p.is_file() and p.suffix.lower() == ".zip"]
        if not zips:
            QMessageBox.warning(self, "ファイル形式エラー", ".zip ファイルをドロップしてください。")
            return
        self._start_step2(zips[0])

    def _start_step2(self, zip_path: Path) -> None:
        detected = detect_zip_batch_id(zip_path)
        if detected:
            batch_id = detected
            self.append_log(f"[INFO] ZIP 内 _batch_meta.json からバッチ '{batch_id}' を自動特定しました。")
        else:
            batch_id = self.combo_batch.currentData()
            if not batch_id:
                QMessageBox.warning(
                    self,
                    "バッチ未選択",
                    "ZIP 内に _batch_meta.json がなく、取込先バッチも選択されていません。",
                )
                return
            self.append_log(
                f"[INFO] ZIP に _batch_meta.json がないため、選択中のバッチ '{batch_id}' へ取り込みます。"
            )

        self._set_busy(True)
        w = Step2Worker(
            zip_path=zip_path,
            batch_id=batch_id,
            auto_git_sync=self.chk_git_sync.isChecked(),
            root_dir=self.root_dir,
        )
        w.log_signal.connect(self.append_log)
        w.finished_signal.connect(self._on_step2_finished)
        self.worker = w
        w.start()

    def _on_step2_finished(self, ok: bool, info: Dict[str, Any]) -> None:
        self._set_busy(False)
        self.worker = None
        if not ok:
            QMessageBox.warning(self, "STEP 2 エラー", "取り込みに失敗しました。ログ欄をご確認ください。")
            return

        batch_id = info["batch_id"]
        self.last_review_dir = Path(info["review_dir"])
        self.refresh_status(prefer_batch=batch_id)

        stats = count_montage_stats(self.parts_dir, self.dataset_path)
        QMessageBox.information(
            self,
            "STEP 2 完了",
            f"バッチ '{batch_id}' の取り込みが完了しました！\n\n"
            f"・現在のパーツ庫合計: {stats['total_parts']} 件\n"
            f"・現在の教師データ累計: {stats['dataset_count']} 体\n"
            f"・検品画像フォルダ: {self.last_review_dir}",
        )

    # --- クイックアクション ---
    def _open_label_editor(self) -> None:
        batch_id = self.combo_batch.currentData()
        if self.label_editor_win is None:
            self.label_editor_win = LabelEditorWindow(
                root_dir=self.root_dir,
                parts_dir=self.parts_dir,
                dataset_path=self.dataset_path,
                initial_batch=batch_id,
            )
            self.label_editor_win.saved_signal.connect(self.refresh_status)
        elif batch_id:
            self.label_editor_win.select_batch(batch_id)
        self.label_editor_win.show()
        self.label_editor_win.raise_()
        self.label_editor_win.activateWindow()

    def _copy_last_prompt(self) -> None:
        if self.last_prompt:
            QApplication.clipboard().setText(self.last_prompt)
            self.append_log("[OK] 直前のプロンプトをクリップボードへ再コピーしました。")

    def _open_folder(self, target: Path) -> None:
        target.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(target))

    def _open_zip_dir(self) -> None:
        if self.last_zip_path and self.last_zip_path.exists() and sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(self.last_zip_path)])
        else:
            self._open_folder(self.root_dir / "task_packs")

    def _open_review_dir(self) -> None:
        if self.last_review_dir and self.last_review_dir.exists():
            self._open_folder(self.last_review_dir)
        else:
            self._open_folder(self.root_dir / "review")

    def _open_parts_dir(self) -> None:
        self._open_folder(self.parts_dir)


def main() -> int:
    app = QApplication(sys.argv)
    win = MontageFactoryWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
