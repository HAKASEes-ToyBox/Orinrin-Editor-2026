#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AAモンタージュ ラベル手動訂正エディタ（PySide6 デスクトップGUI）
Web版 Gemini Task 等から取り込んだ outbox/<batch_id>/*_labels.json を
MS Pゴシックレンダリング画像上でブラシ／矩形塗りして直感的に訂正し、
ワンクリックでパーツ庫(.ast)・教師データ(train.jsonl)・検品PNGへ反映する。
"""

import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from PIL import ImageFont
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QThread, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ingest_batch import (  # noqa: E402
    CAT_COLORS,
    CAT_META,
    CAT_ORDER,
    DIR_META,
    RE_AST_LINE,
    extract_category_parts_aa,
    load_fonts,
    normalize_body_for_dedup,
)
from validate_outbox import VALID_CATS, is_blank_char  # noqa: E402

# ---------------------------------------------------------------------------
# 座標定数（prepare_batch.py / pack_for_gemini_task.py と完全一致）
# ---------------------------------------------------------------------------
FONT_PATH = r"C:\Windows\Fonts\msgothic.ttc"
FONT_INDEX = 2  # MS PGothic
FONT_SIZE = 16
LEFT_MARGIN = 38
TOP_MARGIN = 26
LINE_HEIGHT = 18

RE_BATCH_DIR = re.compile(r"^batch_(\d+)$")

# パレット定義（キー番号, カテゴリID, 短縮ラベル, フル表示名, 色HEX）
PALETTE_ITEMS: List[Tuple[str, str, str, str, str]] = [
    ("1", "face", "顔", "顔(face)", CAT_COLORS["face"][0]),
    ("2", "eyes", "目", "目(eyes)", CAT_COLORS["eyes"][0]),
    ("3", "mouth", "口", "口(mouth)", CAT_COLORS["mouth"][0]),
    ("4", "nose", "鼻", "鼻(nose)", CAT_COLORS["nose"][0]),
    ("5", "hair", "髪", "髪(hair)", CAT_COLORS["hair"][0]),
    ("6", "body", "服+肌", "服+肌(body)", CAT_COLORS["body"][0]),
    ("7", "other", "他", "他(other)", CAT_COLORS["other"][0]),
    ("8", "ignore", "除外", "除外(ignore)", CAT_COLORS["ignore"][0]),
]

CAT_LABEL_MAP: Dict[str, str] = {cat: full for _, cat, _, full, _ in PALETTE_ITEMS}
CAT_HEX_MAP: Dict[str, str] = {cat: hx for _, cat, _, _, hx in PALETTE_ITEMS}

DIR_ITEMS: List[Tuple[str, str]] = [
    ("front", "正面 (front)"),
    ("left", "左向き (left)"),
    ("right", "右向き (right)"),
    ("back", "背面 (back)"),
]

BRUSH_RADII: Dict[str, int] = {
    "small": 0,   # 直撃1文字（またはボックス判定）
    "medium": 10, # 半径10px
    "large": 22,  # 半径22px
}

MAX_UNDO_STEPS = 50


def _popen_kwargs() -> Dict[str, Any]:
    """Windows で子プロセスの黒いコンソールウィンドウを抑止する kwargs を返す"""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


# ---------------------------------------------------------------------------
# 純粋ロジック関数群（単体・隔離テスト可能）
# ---------------------------------------------------------------------------
def expand_spans_to_char_labels(
    raw_lines: List[str], spans: List[Dict[str, Any]]
) -> List[List[str]]:
    """
    閉区間 spans を各行・各文字のラベル2次元配列へ展開する。
    空白文字は "blank"、span 未指定の非空白文字は "ignore" とする。
    """
    labels: List[List[str]] = []
    for line in raw_lines:
        row: List[str] = ["blank" if is_blank_char(ch) else "" for ch in line]
        labels.append(row)

    for sp in spans:
        if not isinstance(sp, dict):
            continue
        line_no = sp.get("line")
        start = sp.get("start")
        end = sp.get("end")
        cat = sp.get("cat")
        if (
            not isinstance(line_no, int)
            or isinstance(line_no, bool)
            or not isinstance(start, int)
            or isinstance(start, bool)
            or not isinstance(end, int)
            or isinstance(end, bool)
            or cat not in VALID_CATS
        ):
            continue
        if not (0 <= line_no < len(raw_lines)):
            continue
        line_len = len(raw_lines[line_no])
        if line_len == 0:
            continue
        s = max(0, start)
        e = min(line_len - 1, end)
        for col in range(s, e + 1):
            if not is_blank_char(raw_lines[line_no][col]):
                labels[line_no][col] = cat

    for r in range(len(labels)):
        for c in range(len(labels[r])):
            if labels[r][c] == "":
                labels[r][c] = "ignore"
    return labels


def compress_char_labels_to_spans(
    raw_lines: List[str], char_labels: List[List[str]]
) -> List[Dict[str, Any]]:
    """
    2次元文字ラベル配列を重複ゼロ・非空白カバー率100%の閉区間 spans へ圧縮する。
    空白文字のみの span は生成しない（start/end は必ず非空白文字）。
    """
    spans: List[Dict[str, Any]] = []
    for r, line in enumerate(raw_lines):
        row_labels = char_labels[r] if r < len(char_labels) else []
        cur_cat: Optional[str] = None
        cur_start: int = -1
        cur_end: int = -1

        for c, ch in enumerate(line):
            if is_blank_char(ch):
                continue
            lbl = row_labels[c] if c < len(row_labels) else "ignore"
            if lbl not in VALID_CATS:
                lbl = "ignore"

            if cur_cat is None:
                cur_cat = lbl
                cur_start = c
                cur_end = c
            elif lbl == cur_cat:
                cur_end = c
            else:
                spans.append({
                    "line": r,
                    "start": cur_start,
                    "end": cur_end,
                    "cat": cur_cat,
                })
                cur_cat = lbl
                cur_start = c
                cur_end = c

        if cur_cat is not None:
            spans.append({
                "line": r,
                "start": cur_start,
                "end": cur_end,
                "cat": cur_cat,
            })

    return spans


def compute_char_boxes(
    raw_lines: List[str], aa_font: Optional[ImageFont.FreeTypeFont] = None
) -> List[List[List[int]]]:
    """
    prepare_batch.py と完全同一の MS Pゴシック座標計算で各文字の矩形 [x0, y0, x1, y1] を返す。
    """
    if aa_font is None:
        aa_font, _ = load_fonts()

    boxes: List[List[List[int]]] = []
    for r, line in enumerate(raw_lines):
        y0 = TOP_MARGIN + r * LINE_HEIGHT
        y1 = y0 + LINE_HEIGHT
        cur_x = float(LEFT_MARGIN)
        row_boxes: List[List[int]] = []
        for ch in line:
            w = aa_font.getlength(ch)
            x0 = int(round(cur_x))
            x1 = max(x0 + 1, int(round(cur_x + w)))
            row_boxes.append([x0, y0, x1, y1])
            cur_x += w
        boxes.append(row_boxes)
    return boxes


def remove_ast_entries_by_bodies(ast_path: Path, bodies_to_remove: Set[str]) -> int:
    """
    .ast ファイル（CP932 + CRLF）を [AA][...] セクション単位で走査し、
    normalize_body_for_dedup が bodies_to_remove に一致するセクションのみ削除する。
    一致しないセクション（手動登録パーツ・他AAパーツ）はバイト単位で無傷保持する。
    戻り値: 削除されたセクション数
    """
    if not bodies_to_remove or not ast_path.exists():
        return 0

    raw_bytes = ast_path.read_bytes()
    if not raw_bytes:
        return 0

    # 改行文字 (\n) を含めたまま行分割してバイト完全性を保つ
    raw_lines = raw_bytes.splitlines(keepends=True)

    preamble: List[bytes] = []
    sections: List[Tuple[bytes, List[bytes]]] = []
    cur_header: Optional[bytes] = None
    cur_body: List[bytes] = []

    for bline in raw_lines:
        txt_line = bline.decode("cp932", errors="replace").rstrip("\r\n")
        if RE_AST_LINE.match(txt_line):
            if cur_header is not None:
                sections.append((cur_header, cur_body))
            cur_header = bline
            cur_body = []
        else:
            if cur_header is None:
                preamble.append(bline)
            else:
                cur_body.append(bline)

    if cur_header is not None:
        sections.append((cur_header, cur_body))

    kept_chunks: List[bytes] = list(preamble)
    removed_count = 0

    for header_b, body_bs in sections:
        body_text = b"".join(body_bs).decode("cp932", errors="replace")
        norm_key = normalize_body_for_dedup(body_text)
        if norm_key in bodies_to_remove:
            removed_count += 1
            continue
        kept_chunks.append(header_b)
        kept_chunks.extend(body_bs)

    if removed_count > 0:
        ast_path.write_bytes(b"".join(kept_chunks))

    return removed_count


def list_labeled_batches(root_dir: Path) -> List[str]:
    """outbox/ に *_labels.json が存在するバッチIDを新しい順で返す"""
    outbox_root = root_dir / "outbox"
    if not outbox_root.exists():
        return []
    found: List[Tuple[int, str]] = []
    for child in outbox_root.iterdir():
        if not child.is_dir():
            continue
        if not any(child.glob("*_labels.json")):
            continue
        m = RE_BATCH_DIR.match(child.name)
        sort_key = int(m.group(1)) if m else 0
        found.append((sort_key, child.name))
    found.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [name for _, name in found]


def _extract_bodies_by_cat(
    raw_lines: List[str],
    char_labels: List[List[str]],
    aa_font: ImageFont.FreeTypeFont,
) -> Dict[str, Set[str]]:
    """カテゴリごとに正規化済みパーツ本文集合を返す（other は縦2行ギャップで分割）"""
    result: Dict[str, Set[str]] = {}
    for cat in CAT_ORDER:
        gap = 2 if cat == "other" else 0
        parts = extract_category_parts_aa(
            raw_lines, char_labels, cat, aa_font, split_row_gap=gap
        )
        result[cat] = {normalize_body_for_dedup(p) for p in parts if p}
    return result


def apply_single_aa_correction(
    root_dir: Path,
    parts_dir: Path,
    dataset_path: Path,
    review_dir: Path,
    batch_id: str,
    aa_id: str,
    new_direction: str,
    new_summary: str,
    new_part_names: Dict[str, str],
    new_char_labels: List[List[str]],
) -> Dict[str, Any]:
    """
    1体分の手動訂正内容を outbox/<batch_id>/<aa_id>_labels.json に保存し、
    旧パーツ（今回の訂正で消滅した本文）のみを .ast から安全に削除したうえで
    ingest_batch.py を再実行し、パーツ庫・教師データ・検品PNGを一括更新する。
    """
    inbox_path = root_dir / "inbox" / batch_id / f"{aa_id}.json"
    outbox_path = root_dir / "outbox" / batch_id / f"{aa_id}_labels.json"

    if not inbox_path.exists():
        raise FileNotFoundError(f"入力JSONが見つかりません: {inbox_path}")

    inbox_data = json.loads(inbox_path.read_text(encoding="utf-8"))
    raw_lines: List[str] = inbox_data.get("raw_lines", [])
    title = str(inbox_data.get("title") or aa_id)

    aa_font, _ = load_fonts()

    # 既存ラベル JSON があれば旧パーツ本文集合を記録
    old_data: Dict[str, Any] = {}
    old_bodies: Dict[str, Set[str]] = {c: set() for c in CAT_ORDER}
    if outbox_path.exists():
        old_data = json.loads(outbox_path.read_text(encoding="utf-8"))
        old_spans = old_data.get("spans", [])
        old_char_labels = expand_spans_to_char_labels(raw_lines, old_spans)
        old_bodies = _extract_bodies_by_cat(raw_lines, old_char_labels, aa_font)

    # 新しいラベル配列を spans へ圧縮し、新パーツ本文集合を算出
    new_spans = compress_char_labels_to_spans(raw_lines, new_char_labels)
    expanded_check = expand_spans_to_char_labels(raw_lines, new_spans)
    new_bodies = _extract_bodies_by_cat(raw_lines, expanded_check, aa_font)

    # 出現している非 ignore カテゴリに合わせて part_names を整理・補完
    clean_part_names: Dict[str, str] = {}
    for cat in CAT_ORDER:
        if not new_bodies.get(cat):
            continue
        raw_name = str(new_part_names.get(cat, "") or "").strip()
        if raw_name:
            clean_part_names[cat] = raw_name
        else:
            cat_ja = CAT_META[cat][0]
            clean_part_names[cat] = f"{title} ({cat_ja})"

    # outbox JSON を UTF-8（BOMなし）で保存
    save_payload: Dict[str, Any] = {
        "id": aa_id,
        "direction": new_direction,
        "summary": new_summary.strip(),
        "part_names": clean_part_names,
        "spans": new_spans,
    }
    outbox_path.parent.mkdir(parents=True, exist_ok=True)
    outbox_path.write_text(
        json.dumps(save_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # 消滅した旧パーツ本文のみを .ast から削除（手動登録・継続パーツは無傷保護）
    total_removed = 0
    for cat in CAT_ORDER:
        obsolete = old_bodies.get(cat, set()) - new_bodies.get(cat, set())
        if not obsolete:
            continue
        ast_path = parts_dir / CAT_META[cat][1]
        total_removed += remove_ast_entries_by_bodies(ast_path, obsolete)

    # ingest_batch.py を再実行して新パーツ追記・train.jsonl 更新・検品PNG 再生成
    ing_script = SCRIPT_DIR / "ingest_batch.py"
    cmd = [
        sys.executable,
        str(ing_script),
        "--batch",
        batch_id,
        "--root",
        str(root_dir),
        "--parts-dir",
        str(parts_dir),
        "--dataset",
        str(dataset_path),
        "--review-dir",
        str(review_dir),
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        **_popen_kwargs(),
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"ingest_batch.py の再取り込みに失敗しました (code={proc.returncode}):\n{proc.stdout}"
        )

    return {
        "removed_parts": total_removed,
        "batch_id": batch_id,
        "aa_id": aa_id,
        "stdout": proc.stdout,
    }


def _make_swatch_icon(hex_color: str, size: int = 14) -> QIcon:
    """パレットボタン用の色スウォッチアイコンを生成する"""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setBrush(QColor(hex_color))
    p.setPen(QPen(QColor("#334155"), 1))
    p.drawRect(0, 0, size - 1, size - 1)
    p.end()
    return QIcon(pm)


# ---------------------------------------------------------------------------
# GitHub 同期用ワーカースレッド
# ---------------------------------------------------------------------------
class BatchGitSyncWorker(QThread):
    """対象バッチの inbox / outbox / train.jsonl のみをコミット＆プッシュする"""

    finished_signal = Signal(bool, str)

    def __init__(self, batch_id: str, repo_root: Path = REPO_ROOT) -> None:
        super().__init__()
        self.batch_id = batch_id
        self.repo_root = repo_root

    def _run_git(self, args: List[str]) -> Tuple[int, str]:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(self.repo_root),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            **_popen_kwargs(),
        )
        return proc.returncode, proc.stdout.strip()

    def run(self) -> None:
        try:
            targets: List[str] = []
            for rel in (
                f"montage_pipeline/inbox/{self.batch_id}",
                f"montage_pipeline/outbox/{self.batch_id}",
                "montage_pipeline/dataset/train.jsonl",
            ):
                if (self.repo_root / rel).exists():
                    targets.append(rel)

            if not targets:
                self.finished_signal.emit(False, "同期対象のファイルが見つかりませんでした。")
                return

            rc, out = self._run_git(["add", *targets])
            if rc != 0:
                self.finished_signal.emit(False, f"git add 失敗:\n{out}")
                return

            rc_diff, _ = self._run_git(["diff", "--cached", "--quiet"])
            if rc_diff == 0:
                self.finished_signal.emit(True, f"{self.batch_id}: 新規の差分はありませんでした（同期済み）。")
                return

            msg = f"fix(montage): {self.batch_id} のラベルを手動訂正"
            rc, out = self._run_git(["commit", "-m", msg])
            if rc != 0:
                self.finished_signal.emit(False, f"git commit 失敗:\n{out}")
                return

            rc, out = self._run_git(["push", "origin", "main"])
            if rc != 0:
                self.finished_signal.emit(False, f"git push origin main 失敗:\n{out}")
                return

            self.finished_signal.emit(True, f"{self.batch_id} の手動訂正を GitHub (main) へ同期しました。")
        except Exception as e:
            self.finished_signal.emit(False, f"同期中にエラーが発生しました: {e}")


# ---------------------------------------------------------------------------
# キャンバスウィジェット（ブラシ／矩形塗り／スポイト／ズーム／Undo）
# ---------------------------------------------------------------------------
class LabelCanvasWidget(QWidget):
    """MS Pゴシック画像上に半透明カテゴリ枠を重ね、直感的に塗り直せるキャンバス"""

    dirty_signal = Signal()
    hover_signal = Signal(str)
    eyedrop_signal = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)

        self.pixmap: Optional[QPixmap] = None
        self.raw_lines: List[str] = []
        self.char_boxes: List[List[List[int]]] = []
        self.char_labels: List[List[str]] = []

        self.current_cat: str = "eyes"
        self.tool_mode: str = "brush"   # "brush" | "rect"
        self.brush_size: str = "medium" # "small" | "medium" | "large"
        self.zoom: float = 1.0

        self.undo_stack: List[List[List[str]]] = []

        self._dragging_brush: bool = False
        self._brush_undo_pushed: bool = False
        self._brush_changed: bool = False
        self._last_logic_pos: Optional[QPointF] = None

        self._dragging_rect: bool = False
        self._rect_start: Optional[QPointF] = None
        self._rect_end: Optional[QPointF] = None
        self._hover_logic_pos: Optional[QPointF] = None

        self.setMinimumSize(400, 300)

    def load_data(
        self,
        image_path: Path,
        raw_lines: List[str],
        char_boxes: List[List[List[int]]],
        char_labels: List[List[str]],
    ) -> None:
        """AA画像・文字座標・ラベル配列を読み込み、Undoスタックを初期化する"""
        pm = QPixmap(str(image_path))
        self.pixmap = pm if not pm.isNull() else None
        self.raw_lines = raw_lines
        self.char_boxes = char_boxes
        self.char_labels = copy.deepcopy(char_labels)
        self.undo_stack.clear()
        self._dragging_brush = False
        self._dragging_rect = False
        self._rect_start = None
        self._rect_end = None
        self._update_widget_size()
        self.update()

    def clear_data(self) -> None:
        self.pixmap = None
        self.raw_lines = []
        self.char_boxes = []
        self.char_labels = []
        self.undo_stack.clear()
        self.update()

    def set_zoom(self, zoom: float) -> None:
        self.zoom = max(0.5, min(3.0, zoom))
        self._update_widget_size()
        self.update()

    def _update_widget_size(self) -> None:
        if self.pixmap is not None:
            w = max(1, int(round(self.pixmap.width() * self.zoom)))
            h = max(1, int(round(self.pixmap.height() * self.zoom)))
            self.setFixedSize(w, h)
        else:
            self.setFixedSize(480, 320)

    def _to_logic(self, pos: QPointF) -> QPointF:
        return QPointF(pos.x() / self.zoom, pos.y() / self.zoom)

    def _push_undo_snapshot(self) -> None:
        self.undo_stack.append(copy.deepcopy(self.char_labels))
        if len(self.undo_stack) > MAX_UNDO_STEPS:
            self.undo_stack.pop(0)

    def undo(self) -> bool:
        """直前の編集を1段階元に戻す"""
        if not self.undo_stack:
            return False
        self.char_labels = self.undo_stack.pop()
        self.update()
        self.dirty_signal.emit()
        return True

    def _find_char_at(self, lx: float, ly: float) -> Optional[Tuple[int, int]]:
        """論理座標 (lx, ly) の直下にある非空白文字 (row, col) を返す"""
        if not self.char_boxes:
            return None
        row = int((ly - TOP_MARGIN) // LINE_HEIGHT)
        if not (0 <= row < len(self.raw_lines)):
            return None
        line = self.raw_lines[row]
        rboxes = self.char_boxes[row]
        for c, box in enumerate(rboxes):
            if is_blank_char(line[c]):
                continue
            if box[0] <= lx < box[2] and box[1] <= ly < box[3]:
                return (row, c)
        return None

    def _paint_brush_circle(self, lx: float, ly: float) -> bool:
        """現在のブラシサイズで論理座標 (lx, ly) 周辺の非空白文字を塗る"""
        radius = BRUSH_RADII.get(self.brush_size, 0)
        changed = False

        if radius <= 0:
            hit = self._find_char_at(lx, ly)
            if hit is not None:
                r, c = hit
                if self.char_labels[r][c] != self.current_cat:
                    self.char_labels[r][c] = self.current_cat
                    changed = True
            return changed

        r_sq = float(radius * radius)
        min_row = max(0, int((ly - radius - TOP_MARGIN) // LINE_HEIGHT))
        max_row = min(
            len(self.raw_lines) - 1,
            int((ly + radius - TOP_MARGIN) // LINE_HEIGHT),
        )
        for r in range(min_row, max_row + 1):
            line = self.raw_lines[r]
            rboxes = self.char_boxes[r]
            for c, box in enumerate(rboxes):
                if is_blank_char(line[c]):
                    continue
                # 矩形と円の最短距離判定
                nx = max(float(box[0]), min(lx, float(box[2])))
                ny = max(float(box[1]), min(ly, float(box[3])))
                dx = lx - nx
                dy = ly - ny
                if dx * dx + dy * dy <= r_sq:
                    if self.char_labels[r][c] != self.current_cat:
                        self.char_labels[r][c] = self.current_cat
                        changed = True
        return changed

    def _paint_brush_stroke(self, p0: QPointF, p1: QPointF) -> bool:
        """高速ドラッグでも塗り漏れが出ないよう線分上を補間して塗る"""
        dx = p1.x() - p0.x()
        dy = p1.y() - p0.y()
        dist = (dx * dx + dy * dy) ** 0.5
        steps = max(1, int(dist / 4.0))
        any_changed = False
        for i in range(steps + 1):
            t = i / steps
            if self._paint_brush_circle(p0.x() + dx * t, p0.y() + dy * t):
                any_changed = True
        return any_changed

    def apply_rect_paint(self, rect_logic: QRectF) -> int:
        """指定論理矩形と交差する非空白文字すべてを現在カテゴリで一括塗りする"""
        norm = rect_logic.normalized()
        to_paint: List[Tuple[int, int]] = []
        for r, line in enumerate(self.raw_lines):
            if r >= len(self.char_boxes):
                continue
            rboxes = self.char_boxes[r]
            for c, ch in enumerate(line):
                if is_blank_char(ch):
                    continue
                box = rboxes[c]
                br = QRectF(box[0], box[1], box[2] - box[0], box[3] - box[1])
                if norm.intersects(br):
                    if self.char_labels[r][c] != self.current_cat:
                        to_paint.append((r, c))

        if not to_paint:
            return 0

        self._push_undo_snapshot()
        for r, c in to_paint:
            self.char_labels[r][c] = self.current_cat
        self.update()
        self.dirty_signal.emit()
        return len(to_paint)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#F1F5F9"))

        if self.pixmap is None:
            painter.setPen(QColor("#64748B"))
            painter.drawText(self.rect(), Qt.AlignCenter, "左の一覧からバッチと AA を選択してください。")
            painter.end()
            return

        painter.save()
        painter.scale(self.zoom, self.zoom)

        # 元画像
        painter.drawPixmap(0, 0, self.pixmap)

        # 半透明カテゴリハイライト (alpha=120)
        painter.setPen(Qt.NoPen)
        color_cache: Dict[str, QColor] = {}
        for cat, hx in CAT_HEX_MAP.items():
            qc = QColor(hx)
            qc.setAlpha(120)
            color_cache[cat] = qc

        for r, line in enumerate(self.raw_lines):
            if r >= len(self.char_boxes) or r >= len(self.char_labels):
                continue
            rboxes = self.char_boxes[r]
            rlabels = self.char_labels[r]
            for c, ch in enumerate(line):
                if is_blank_char(ch):
                    continue
                lbl = rlabels[c]
                qc = color_cache.get(lbl, color_cache["ignore"])
                box = rboxes[c]
                painter.fillRect(QRect(box[0], box[1], box[2] - box[0], box[3] - box[1]), qc)

        # 矩形選択ドラッグ枠
        if self._dragging_rect and self._rect_start is not None and self._rect_end is not None:
            drag_r = QRectF(self._rect_start, self._rect_end).normalized()
            fill_c = QColor("#2563EB")
            fill_c.setAlpha(35)
            painter.fillRect(drag_r, fill_c)
            pen = QPen(QColor("#2563EB"), 1.5 / self.zoom, Qt.DashLine)
            painter.setPen(pen)
            painter.drawRect(drag_r)

        # ブラシカーソルプレビュー
        if self.tool_mode == "brush" and self._hover_logic_pos is not None:
            rad = BRUSH_RADII.get(self.brush_size, 0)
            if rad > 0:
                pen = QPen(QColor("#1E293B"), 1.0 / self.zoom, Qt.DashLine)
                painter.setPen(pen)
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(self._hover_logic_pos, rad, rad)
            else:
                hit = self._find_char_at(self._hover_logic_pos.x(), self._hover_logic_pos.y())
                if hit is not None:
                    box = self.char_boxes[hit[0]][hit[1]]
                    pen = QPen(QColor("#1E293B"), 1.5 / self.zoom, Qt.SolidLine)
                    painter.setPen(pen)
                    painter.setBrush(Qt.NoBrush)
                    painter.drawRect(QRect(box[0], box[1], box[2] - box[0], box[3] - box[1]))

        painter.restore()
        painter.end()

    def _emit_hover(self, lp: QPointF) -> None:
        hit = self._find_char_at(lp.x(), lp.y())
        if hit is not None:
            r, c = hit
            ch = self.raw_lines[r][c]
            lbl = self.char_labels[r][c]
            lbl_disp = CAT_LABEL_MAP.get(lbl, lbl)
            self.hover_signal.emit(f"L{r:02d} col {c} '{ch}' [{lbl_disp}]")
        else:
            row = int((lp.y() - TOP_MARGIN) // LINE_HEIGHT)
            if 0 <= row < len(self.raw_lines):
                self.hover_signal.emit(f"L{row:02d} (空白 / 文字外)")
            else:
                self.hover_signal.emit("（キャンバス外）")

    def mousePressEvent(self, event) -> None:
        if self.pixmap is None:
            return
        lp = self._to_logic(event.position())

        # 右クリック: スポイト
        if event.button() == Qt.RightButton:
            hit = self._find_char_at(lp.x(), lp.y())
            if hit is not None:
                lbl = self.char_labels[hit[0]][hit[1]]
                if lbl in VALID_CATS:
                    self.eyedrop_signal.emit(lbl)
            return

        if event.button() != Qt.LeftButton:
            return

        if self.tool_mode == "brush":
            self._dragging_brush = True
            self._brush_undo_pushed = False
            self._brush_changed = False
            self._last_logic_pos = lp
            snapshot = copy.deepcopy(self.char_labels)
            if self._paint_brush_circle(lp.x(), lp.y()):
                self.undo_stack.append(snapshot)
                if len(self.undo_stack) > MAX_UNDO_STEPS:
                    self.undo_stack.pop(0)
                self._brush_undo_pushed = True
                self._brush_changed = True
                self.update()
            self._emit_hover(lp)
        else:
            self._dragging_rect = True
            self._rect_start = lp
            self._rect_end = lp
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self.pixmap is None:
            return
        lp = self._to_logic(event.position())
        self._hover_logic_pos = lp

        if self._dragging_brush and self._last_logic_pos is not None:
            snapshot = None if self._brush_undo_pushed else copy.deepcopy(self.char_labels)
            if self._paint_brush_stroke(self._last_logic_pos, lp):
                if not self._brush_undo_pushed and snapshot is not None:
                    self.undo_stack.append(snapshot)
                    if len(self.undo_stack) > MAX_UNDO_STEPS:
                        self.undo_stack.pop(0)
                    self._brush_undo_pushed = True
                self._brush_changed = True
            self._last_logic_pos = lp
            self.update()
        elif self._dragging_rect:
            self._rect_end = lp
            self.update()
        elif self.tool_mode == "brush":
            self.update()

        self._emit_hover(lp)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        if self._dragging_brush:
            self._dragging_brush = False
            self._last_logic_pos = None
            if self._brush_changed:
                self._brush_changed = False
                self.dirty_signal.emit()
        elif self._dragging_rect:
            self._dragging_rect = False
            if self._rect_start is not None and self._rect_end is not None:
                self.apply_rect_paint(QRectF(self._rect_start, self._rect_end))
            self._rect_start = None
            self._rect_end = None
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover_logic_pos = None
        if self.tool_mode == "brush":
            self.update()
        super().leaveEvent(event)


# ---------------------------------------------------------------------------
# メインウィンドウ
# ---------------------------------------------------------------------------
class LabelEditorWindow(QMainWindow):
    """ラベル手動訂正エディタ メインウィンドウ"""

    saved_signal = Signal(str)

    def __init__(
        self,
        root_dir: Path = SCRIPT_DIR,
        parts_dir: Optional[Path] = None,
        dataset_path: Optional[Path] = None,
        initial_batch: Optional[str] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.root_dir = Path(root_dir)
        self.parts_dir = Path(parts_dir) if parts_dir else (self.root_dir.parent / "Release" / "MontageParts")
        self.dataset_path = Path(dataset_path) if dataset_path else (self.root_dir / "dataset" / "train.jsonl")

        self._aa_font: Optional[ImageFont.FreeTypeFont] = None
        try:
            self._aa_font, _ = load_fonts()
        except Exception:
            self._aa_font = None

        self.current_batch: Optional[str] = None
        self.current_aa_id: Optional[str] = None
        self.current_items: List[Dict[str, Any]] = []
        self._dirty: bool = False
        self._loading_ui: bool = False
        self._git_worker: Optional[BatchGitSyncWorker] = None

        self.setWindowTitle("✏️ AAモンタージュ ラベル手動訂正エディタ")
        self.resize(1280, 820)

        self._build_ui()
        self._bind_shortcuts()
        self.refresh_batches(prefer_batch=initial_batch)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        # --- 上部ツールバー ---
        tb = QFrame()
        tb.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; }"
        )
        tb_lay = QHBoxLayout(tb)
        tb_lay.setContentsMargins(8, 6, 8, 6)
        tb_lay.setSpacing(6)

        self.cat_group = QButtonGroup(self)
        self.cat_group.setExclusive(True)
        self.cat_buttons: Dict[str, QPushButton] = {}

        for key_no, cat_id, short_ja, full_ja, hex_c in PALETTE_ITEMS:
            btn = QPushButton(f"{key_no}:{short_ja}")
            btn.setCheckable(True)
            btn.setIcon(_make_swatch_icon(hex_c))
            btn.setToolTip(f"{full_ja}（キー {key_no}）")
            btn.setStyleSheet(
                "QPushButton { padding: 4px 8px; border: 1px solid #94A3B8; border-radius: 4px; background: #FFFFFF; }"
                "QPushButton:checked { background: #1E293B; color: #FFFFFF; border: 2px solid #0F172A; font-weight: bold; }"
            )
            btn.clicked.connect(lambda checked=False, c=cat_id: self._select_category(c))
            self.cat_group.addButton(btn)
            self.cat_buttons[cat_id] = btn
            tb_lay.addWidget(btn)

        self.cat_buttons["eyes"].setChecked(True)

        tb_lay.addSpacing(8)

        # ツール切替
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        self.btn_tool_brush = QPushButton("🖌️ ブラシ")
        self.btn_tool_brush.setCheckable(True)
        self.btn_tool_brush.setChecked(True)
        self.btn_tool_brush.clicked.connect(lambda: self._set_tool_mode("brush"))
        self.btn_tool_rect = QPushButton("⬜ 矩形塗り")
        self.btn_tool_rect.setCheckable(True)
        self.btn_tool_rect.clicked.connect(lambda: self._set_tool_mode("rect"))
        self.tool_group.addButton(self.btn_tool_brush)
        self.tool_group.addButton(self.btn_tool_rect)
        tb_lay.addWidget(self.btn_tool_brush)
        tb_lay.addWidget(self.btn_tool_rect)

        # サイズ
        tb_lay.addWidget(QLabel("サイズ:"))
        self.combo_brush_size = QComboBox()
        self.combo_brush_size.addItem("小", "small")
        self.combo_brush_size.addItem("中", "medium")
        self.combo_brush_size.addItem("大", "large")
        self.combo_brush_size.setCurrentIndex(1)
        self.combo_brush_size.currentIndexChanged.connect(self._on_brush_size_changed)
        tb_lay.addWidget(self.combo_brush_size)

        # ズーム
        tb_lay.addWidget(QLabel("表示:"))
        self.combo_zoom = QComboBox()
        self.combo_zoom.addItem("100%", 1.0)
        self.combo_zoom.addItem("150%", 1.5)
        self.combo_zoom.addItem("200%", 2.0)
        self.combo_zoom.currentIndexChanged.connect(self._on_zoom_changed)
        tb_lay.addWidget(self.combo_zoom)

        self.btn_undo = QPushButton("↩️ 元に戻す (Ctrl+Z)")
        self.btn_undo.clicked.connect(self._on_undo)
        tb_lay.addWidget(self.btn_undo)

        tb_lay.addStretch()
        outer.addWidget(tb)

        # --- メイン3ペイン ---
        splitter = QSplitter(Qt.Horizontal)

        # 左ペイン：バッチ & AA一覧
        left_w = QWidget()
        left_lay = QVBoxLayout(left_w)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.addWidget(QLabel("対象バッチ:"))
        self.combo_batch = QComboBox()
        self.combo_batch.currentIndexChanged.connect(self._on_batch_combo_changed)
        left_lay.addWidget(self.combo_batch)

        left_lay.addWidget(QLabel("AA一覧（●=未保存）:"))
        self.list_aa = QListWidget()
        self.list_aa.currentRowChanged.connect(self._on_aa_row_changed)
        left_lay.addWidget(self.list_aa, 1)

        nav_lay = QHBoxLayout()
        self.btn_prev = QPushButton("◀ 前へ")
        self.btn_prev.clicked.connect(self._go_prev_aa)
        self.btn_next = QPushButton("次へ ▶")
        self.btn_next.clicked.connect(self._go_next_aa)
        nav_lay.addWidget(self.btn_prev)
        nav_lay.addWidget(self.btn_next)
        left_lay.addLayout(nav_lay)
        left_w.setMinimumWidth(200)
        left_w.setMaximumWidth(280)
        splitter.addWidget(left_w)

        # 中央ペイン：キャンバス＋ホバーステータス
        center_w = QWidget()
        center_lay = QVBoxLayout(center_w)
        center_lay.setContentsMargins(0, 0, 0, 0)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.canvas = LabelCanvasWidget()
        self.canvas.dirty_signal.connect(self._mark_dirty)
        self.canvas.hover_signal.connect(self._on_canvas_hover)
        self.canvas.eyedrop_signal.connect(self._on_canvas_eyedrop)
        self.scroll_area.setWidget(self.canvas)
        center_lay.addWidget(self.scroll_area, 1)

        self.status_hover_lbl = QLabel("（左ドラッグで塗り / 右クリックでスポイト / 数字キー 1〜8 で色切替）")
        self.status_hover_lbl.setFont(QFont("Consolas", 9))
        self.status_hover_lbl.setStyleSheet(
            "background: #F1F5F9; border: 1px solid #CBD5E1; border-radius: 4px; padding: 4px 8px; color: #1E293B;"
        )
        center_lay.addWidget(self.status_hover_lbl)
        splitter.addWidget(center_w)

        # 右ペイン：属性編集＆保存・同期
        right_w = QWidget()
        right_lay = QVBoxLayout(right_w)
        right_lay.setContentsMargins(4, 0, 0, 0)
        right_lay.setSpacing(8)

        form = QFormLayout()
        self.combo_direction = QComboBox()
        for d_key, d_lbl in DIR_ITEMS:
            self.combo_direction.addItem(d_lbl, d_key)
        self.combo_direction.currentIndexChanged.connect(self._on_meta_edited)
        form.addRow("向き:", self.combo_direction)

        self.edit_summary = QLineEdit()
        self.edit_summary.setPlaceholderText("AAの概要（日本語）")
        self.edit_summary.textEdited.connect(self._on_meta_edited)
        form.addRow("概要:", self.edit_summary)

        right_lay.addLayout(form)

        pn_lbl = QLabel("カテゴリ別パーツ名（空欄なら自動補完）:")
        pn_lbl.setStyleSheet("font-weight: bold; color: #334155;")
        right_lay.addWidget(pn_lbl)

        pn_form = QFormLayout()
        self.part_name_edits: Dict[str, QLineEdit] = {}
        for cat in CAT_ORDER:
            ed = QLineEdit()
            ed.setPlaceholderText(f"{CAT_META[cat][0]}のパーツ名")
            ed.textEdited.connect(self._on_meta_edited)
            self.part_name_edits[cat] = ed
            pn_form.addRow(f"{CAT_META[cat][0]}:", ed)
        right_lay.addLayout(pn_form)

        right_lay.addStretch(1)

        self.btn_save = QPushButton("💾 保存＆パーツ庫・教師データへ反映 (Ctrl+S)")
        self.btn_save.setMinimumHeight(44)
        self.btn_save.setStyleSheet(
            "QPushButton { background: #059669; color: #FFFFFF; font-weight: bold; font-size: 13px; border-radius: 6px; padding: 8px; }"
            "QPushButton:hover { background: #047857; }"
            "QPushButton:disabled { background: #94A3B8; }"
        )
        self.btn_save.clicked.connect(self._on_save_clicked)
        right_lay.addWidget(self.btn_save)

        self.btn_git_sync = QPushButton("☁️ このバッチを GitHub へ同期")
        self.btn_git_sync.setMinimumHeight(34)
        self.btn_git_sync.setStyleSheet(
            "QPushButton { background: #2563EB; color: #FFFFFF; font-weight: bold; border-radius: 6px; padding: 6px; }"
            "QPushButton:hover { background: #1D4ED8; }"
            "QPushButton:disabled { background: #94A3B8; }"
        )
        self.btn_git_sync.clicked.connect(self._on_git_sync_clicked)
        right_lay.addWidget(self.btn_git_sync)

        self.info_lbl = QLabel("")
        self.info_lbl.setWordWrap(True)
        self.info_lbl.setStyleSheet("color: #334155; font-size: 11px;")
        right_lay.addWidget(self.info_lbl)

        right_w.setMinimumWidth(260)
        right_w.setMaximumWidth(360)
        splitter.addWidget(right_w)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        outer.addWidget(splitter, 1)

    def _bind_shortcuts(self) -> None:
        for key_no, cat_id, _, _, _ in PALETTE_ITEMS:
            sc = QShortcut(QKeySequence(key_no), self)
            sc.setContext(Qt.WindowShortcut)
            sc.activated.connect(lambda c=cat_id: self._select_category_and_check(c))

        sc_undo = QShortcut(QKeySequence("Ctrl+Z"), self)
        sc_undo.activated.connect(self._on_undo)

        sc_save = QShortcut(QKeySequence("Ctrl+S"), self)
        sc_save.activated.connect(self._on_save_clicked)

    # --- ツール操作 ---
    def _select_category(self, cat_id: str) -> None:
        self.canvas.current_cat = cat_id

    def _select_category_and_check(self, cat_id: str) -> None:
        if cat_id in self.cat_buttons:
            self.cat_buttons[cat_id].setChecked(True)
            self._select_category(cat_id)

    def _set_tool_mode(self, mode: str) -> None:
        self.canvas.tool_mode = mode
        self.canvas.update()

    def _on_brush_size_changed(self) -> None:
        self.canvas.brush_size = self.combo_brush_size.currentData() or "medium"
        self.canvas.update()

    def _on_zoom_changed(self) -> None:
        z = self.combo_zoom.currentData() or 1.0
        self.canvas.set_zoom(float(z))

    def _on_undo(self) -> None:
        self.canvas.undo()

    def _on_canvas_hover(self, text: str) -> None:
        self.status_hover_lbl.setText(text)

    def _on_canvas_eyedrop(self, cat_id: str) -> None:
        self._select_category_and_check(cat_id)
        self.info_lbl.setText(f"スポイト取得: {CAT_LABEL_MAP.get(cat_id, cat_id)}")

    # --- 未保存マーク管理 ---
    def _mark_dirty(self) -> None:
        if self._loading_ui or not self.current_aa_id:
            return
        if not self._dirty:
            self._dirty = True
            self._update_list_item_marker()

    def _clear_dirty(self) -> None:
        self._dirty = False
        self._update_list_item_marker()

    def _on_meta_edited(self) -> None:
        self._mark_dirty()

    def _update_list_item_marker(self) -> None:
        row = self.list_aa.currentRow()
        if not (0 <= row < len(self.current_items)):
            return
        item_meta = self.current_items[row]
        aa_id = item_meta["id"]
        title = item_meta.get("title", aa_id)
        prefix = "● " if self._dirty else ""
        list_item = self.list_aa.item(row)
        if list_item is not None:
            list_item.setText(f"{prefix}{aa_id}: {title}")

    def _confirm_discard_or_save(self) -> bool:
        """未保存変更があればユーザーに確認し、遷移してよいなら True を返す"""
        if not self._dirty or not self.current_batch or not self.current_aa_id:
            return True
        res = QMessageBox.question(
            self,
            "未保存の変更",
            f"{self.current_batch} / {self.current_aa_id} に未保存の訂正があります。\n"
            f"保存してから移動しますか？",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        if res == QMessageBox.Save:
            return self._perform_save()
        if res == QMessageBox.Discard:
            self._clear_dirty()
            return True
        return False

    # --- バッチ / AA ロード ---
    def refresh_batches(self, prefer_batch: Optional[str] = None) -> None:
        batches = list_labeled_batches(self.root_dir)
        self.combo_batch.blockSignals(True)
        self.combo_batch.clear()
        for bid in batches:
            self.combo_batch.addItem(bid, userData=bid)
        target_bid = prefer_batch if (prefer_batch and prefer_batch in batches) else (batches[0] if batches else None)
        if target_bid:
            idx = self.combo_batch.findData(target_bid)
            if idx >= 0:
                self.combo_batch.setCurrentIndex(idx)
        self.combo_batch.blockSignals(False)

        if target_bid:
            self._load_batch(target_bid)
        else:
            self.current_batch = None
            self.current_aa_id = None
            self.current_items = []
            self.list_aa.clear()
            self.canvas.clear_data()
            self.info_lbl.setText("取り込み済みバッチ（outbox/*_labels.json）がありません。")

    def select_batch(self, batch_id: str) -> None:
        """外部（量産ファクトリーGUI等）から表示バッチを切り替える"""
        if batch_id == self.current_batch:
            return
        if not self._confirm_discard_or_save():
            return
        self.refresh_batches(prefer_batch=batch_id)

    def _on_batch_combo_changed(self) -> None:
        bid = self.combo_batch.currentData()
        if not bid or bid == self.current_batch:
            return
        if not self._confirm_discard_or_save():
            # キャンセルされたら選択を戻す
            self.combo_batch.blockSignals(True)
            old_idx = self.combo_batch.findData(self.current_batch)
            if old_idx >= 0:
                self.combo_batch.setCurrentIndex(old_idx)
            self.combo_batch.blockSignals(False)
            return
        self._load_batch(bid)

    def _load_batch(self, batch_id: str) -> None:
        self.current_batch = batch_id
        self.current_aa_id = None
        self.current_items = []
        self._dirty = False

        manifest_path = self.root_dir / "inbox" / batch_id / "manifest.json"
        if manifest_path.exists():
            try:
                man = json.loads(manifest_path.read_text(encoding="utf-8"))
                self.current_items = list(man.get("items", []))
            except Exception as e:
                QMessageBox.warning(self, "読込エラー", f"manifest.json の読込に失敗しました:\n{e}")
                self.current_items = []

        self.list_aa.blockSignals(True)
        self.list_aa.clear()
        for it in self.current_items:
            aa_id = it.get("id", "")
            title = it.get("title", aa_id)
            item = QListWidgetItem(f"{aa_id}: {title}")
            item.setData(Qt.UserRole, aa_id)
            self.list_aa.addItem(item)
        self.list_aa.blockSignals(False)

        if self.current_items:
            self.list_aa.setCurrentRow(0)
            self._load_aa(batch_id, self.current_items[0]["id"])
        else:
            self.canvas.clear_data()

    def _on_aa_row_changed(self, row: int) -> None:
        if not (0 <= row < len(self.current_items)) or not self.current_batch:
            return
        next_id = self.current_items[row]["id"]
        if next_id == self.current_aa_id:
            return
        if not self._confirm_discard_or_save():
            # キャンセルされたら選択を戻す
            self.list_aa.blockSignals(True)
            for idx, it in enumerate(self.current_items):
                if it["id"] == self.current_aa_id:
                    self.list_aa.setCurrentRow(idx)
                    break
            self.list_aa.blockSignals(False)
            return
        self._load_aa(self.current_batch, next_id)

    def _load_aa(self, batch_id: str, aa_id: str) -> None:
        inbox_json = self.root_dir / "inbox" / batch_id / f"{aa_id}.json"
        inbox_png = self.root_dir / "inbox" / batch_id / f"{aa_id}.png"
        outbox_json = self.root_dir / "outbox" / batch_id / f"{aa_id}_labels.json"

        if not inbox_json.exists():
            self.info_lbl.setText(f"入力JSONが見つかりません: {inbox_json.name}")
            return

        self._loading_ui = True
        try:
            in_data = json.loads(inbox_json.read_text(encoding="utf-8"))
            raw_lines: List[str] = in_data.get("raw_lines", [])

            out_data: Dict[str, Any] = {}
            if outbox_json.exists():
                out_data = json.loads(outbox_json.read_text(encoding="utf-8"))

            spans = out_data.get("spans", [])
            char_labels = expand_spans_to_char_labels(raw_lines, spans)
            char_boxes = compute_char_boxes(raw_lines, self._aa_font)

            self.canvas.load_data(inbox_png, raw_lines, char_boxes, char_labels)

            direction = str(out_data.get("direction", "front"))
            d_idx = self.combo_direction.findData(direction)
            self.combo_direction.setCurrentIndex(d_idx if d_idx >= 0 else 0)

            self.edit_summary.setText(str(out_data.get("summary", "")))
            pnames = out_data.get("part_names") or {}
            for cat in CAT_ORDER:
                self.part_name_edits[cat].setText(str(pnames.get(cat, "")))

            self.current_aa_id = aa_id
            self._dirty = False
            self.info_lbl.setText(f"読込完了: {batch_id} / {aa_id}")
        except Exception as e:
            QMessageBox.warning(self, "読込エラー", f"{batch_id}/{aa_id} の読込に失敗しました:\n{e}")
        finally:
            self._loading_ui = False

    def _go_prev_aa(self) -> None:
        row = self.list_aa.currentRow()
        if row > 0:
            self.list_aa.setCurrentRow(row - 1)

    def _go_next_aa(self) -> None:
        row = self.list_aa.currentRow()
        if row + 1 < self.list_aa.count():
            self.list_aa.setCurrentRow(row + 1)

    # --- 保存・反映 & GitHub 同期 ---
    def _on_save_clicked(self) -> None:
        self._perform_save()

    def _perform_save(self) -> bool:
        if not self.current_batch or not self.current_aa_id:
            return False

        direction = self.combo_direction.currentData() or "front"
        summary = self.edit_summary.text()
        part_names = {cat: ed.text() for cat, ed in self.part_name_edits.items()}
        review_dir = self.root_dir / "review" / self.current_batch

        self.btn_save.setEnabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = apply_single_aa_correction(
                root_dir=self.root_dir,
                parts_dir=self.parts_dir,
                dataset_path=self.dataset_path,
                review_dir=review_dir,
                batch_id=self.current_batch,
                aa_id=self.current_aa_id,
                new_direction=direction,
                new_summary=summary,
                new_part_names=part_names,
                new_char_labels=self.canvas.char_labels,
            )
            self._clear_dirty()
            removed = res.get("removed_parts", 0)
            msg = (
                f"保存・反映完了: {self.current_batch}/{self.current_aa_id} "
                f"(旧パーツ差し替え削除: {removed}件)"
            )
            self.info_lbl.setText(msg)
            self.saved_signal.emit(self.current_batch)
            return True
        except Exception as e:
            QMessageBox.critical(self, "保存・反映エラー", str(e))
            self.info_lbl.setText(f"エラー: {e}")
            return False
        finally:
            QApplication.restoreOverrideCursor()
            self.btn_save.setEnabled(True)

    def _on_git_sync_clicked(self) -> None:
        if not self.current_batch or self._git_worker is not None:
            return
        if not self._confirm_discard_or_save():
            return
        self.btn_git_sync.setEnabled(False)
        self.info_lbl.setText(f"{self.current_batch} を GitHub へ同期中...")
        w = BatchGitSyncWorker(self.current_batch, repo_root=REPO_ROOT)
        w.finished_signal.connect(self._on_git_sync_finished)
        self._git_worker = w
        w.start()

    def _on_git_sync_finished(self, ok: bool, message: str) -> None:
        self._git_worker = None
        self.btn_git_sync.setEnabled(True)
        self.info_lbl.setText(message)
        if ok:
            QMessageBox.information(self, "GitHub 同期完了", message)
        else:
            QMessageBox.warning(self, "GitHub 同期エラー", message)

    def closeEvent(self, event) -> None:
        if self._confirm_discard_or_save():
            event.accept()
        else:
            event.ignore()


def main() -> int:
    app = QApplication(sys.argv)
    win = LabelEditorWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
