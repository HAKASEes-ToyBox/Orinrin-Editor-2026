#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_outbox.py で検証済みの outbox/<batch_id>/ を取り込み、
1. Release/MontageParts/*.ast（CP932 + CRLF）へのパーツ追記（重複スキップ）
2. 教師データ montage_pipeline/dataset/train.jsonl への保存（重複上書き更新）
3. 色分け検品画像 montage_pipeline/review/<batch_id>/*_review.png の生成
を一括実行するスクリプト。
"""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from PIL import Image, ImageDraw, ImageFont

# 同階層の validate_outbox を確実にインポート可能にする
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from validate_outbox import is_blank_char, validate_batch  # noqa: E402

# ---------------------------------------------------------------------------
# 定数定義（OrinrinEditor 本体の MontageCtrl.cpp と完全一致）
# ---------------------------------------------------------------------------
FONT_PATH = r"C:\Windows\Fonts\msgothic.ttc"
FONT_INDEX = 2  # MS PGothic
FONT_SIZE = 16

CAT_META: Dict[str, Tuple[str, str]] = {
    "face": ("顔", "face.ast"),
    "eyes": ("目", "eyes.ast"),
    "mouth": ("口", "mouth.ast"),
    "nose": ("鼻", "nose.ast"),
    "hair": ("髪", "hair.ast"),
    "body": ("服装＋肌", "body.ast"),
    "other": ("その他", "other.ast"),
}

DIR_META: Dict[str, str] = {
    "front": "正面",
    "left": "左向き",
    "right": "右向き",
    "back": "背面",
}

CAT_ORDER = ["face", "eyes", "mouth", "nose", "hair", "body", "other"]

# 検品画像用パステル背景色（文字が黒でも読める明るめ配色）
CAT_COLORS: Dict[str, Tuple[str, str]] = {
    "face": ("#FFDAB9", "顔(face)"),
    "eyes": ("#99CCFF", "目(eyes)"),
    "mouth": ("#FFB6C1", "口(mouth)"),
    "nose": ("#FF8C8C", "鼻(nose)"),
    "hair": ("#98FB98", "髪(hair)"),
    "body": ("#FFE484", "服+肌(body)"),
    "other": ("#D8B4FE", "他(other)"),
    "ignore": ("#E0E0D0", "除外(ignore)"),
}

RE_NCR_DEC = re.compile(r"&#(\d+);")
RE_NCR_HEX = re.compile(r"&#[xX]([0-9a-fA-F]+);")
RE_AST_LINE = re.compile(r"^\[AA\]\[.*\]\s*$")


def load_fonts() -> Tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont]:
    """MS Pゴシック 16px (index=2) と凡例・軸用小フォントを読み込む"""
    if not Path(FONT_PATH).exists():
        raise FileNotFoundError(
            f"フォントが見つかりません: {FONT_PATH} (Windows環境の MS Pゴシックが必要です)"
        )
    aa_font = ImageFont.truetype(FONT_PATH, FONT_SIZE, index=FONT_INDEX)
    ui_font = ImageFont.truetype(FONT_PATH, 11, index=FONT_INDEX)
    return aa_font, ui_font


def make_aa_padding(gap: int) -> Tuple[str, float]:
    """
    目標ドット gap を全角スペース(11px)と半角スペース(5px)の最適組合せで埋める。
    |11*a + 5*b - gap| 最小を第一優先とし、同誤差時は半角2連続を避けるため
    全角優先・かつ「　 」の交互配置で文字列を生成する。
    戻り値: (パディング文字列, 実際の合計幅px)
    """
    if gap <= 2:
        return "", 0.0

    max_a = gap // 11 + 2
    max_b = gap // 5 + 2
    best_ab = (0, 0)
    best_score = (10**9, 10**9, 10**9)

    for a in range(max_a + 1):
        for b in range(max_b + 1):
            w = 11 * a + 5 * b
            err = abs(w - gap)
            # 半角スペースが全角+1個を超えると必ず連続が生じるためペナルティ
            consec_penalty = max(0, b - (a + 1))
            total_chars = a + b
            score = (err, consec_penalty, total_chars)
            if score < best_score:
                best_score = score
                best_ab = (a, b)

    a, b = best_ab
    if a == 0 and b == 0:
        return "", 0.0

    # 可能な限り半角スペース2連続を避ける交互配置
    parts: List[str] = []
    rem_a, rem_b = a, b
    if rem_b > rem_a:
        # 半角の方が1つ多い場合は先頭に半角を置いて " 　 　 ..." にする
        parts.append(" ")
        rem_b -= 1
    while rem_a > 0 or rem_b > 0:
        if rem_a > 0:
            parts.append("\u3000")
            rem_a -= 1
        if rem_b > 0:
            parts.append(" ")
            rem_b -= 1

    pad_str = "".join(parts)
    actual_w = float(11 * a + 5 * b)
    return pad_str, actual_w


def sanitize_part_name(name: str) -> str:
    """ヘッダ [AA][タイトル|Cat:...|Dir:...] 内の予約記号を安全な文字へ置換する"""
    s = name.replace("\r", " ").replace("\n", " ")
    s = s.replace("|", "｜").replace("[", "［").replace("]", "］")
    return s.strip() or "無題パーツ"


def decode_numeric_char_refs(text: str) -> str:
    """既存 .ast との重複判定用に数値文字参照をデコードする"""
    text = RE_NCR_DEC.sub(lambda m: chr(int(m.group(1), 10)) if 0 < int(m.group(1), 10) <= 0x10FFFF else m.group(0), text)
    text = RE_NCR_HEX.sub(lambda m: chr(int(m.group(1), 16)) if 0 < int(m.group(1), 16) <= 0x10FFFF else m.group(0), text)
    return text


def encode_cp932_ncr(text: str) -> bytes:
    """
    1文字ずつ CP932 へ変換し、非対応文字のみ &#10進数; 形式へ変換する。
    改行は必ず CRLF (\\r\\n) とする。
    """
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n")
    out = bytearray()
    for ch in normalized:
        if ch in ("\r", "\n"):
            out.extend(ch.encode("ascii"))
            continue
        try:
            out.extend(ch.encode("cp932"))
        except UnicodeEncodeError:
            out.extend(f"&#{ord(ch)};".encode("ascii"))
    return bytes(out)


def normalize_body_for_dedup(body: str) -> str:
    """末尾空行と各行末の改行揺れを統一した重複比較用キーを返す"""
    lines = decode_numeric_char_refs(body.replace("\r\n", "\n").replace("\r", "\n")).split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def load_existing_ast_bodies(ast_path: Path) -> Set[str]:
    """既存の .ast ファイルから登録済みパーツ本文セットを読み込む"""
    bodies: Set[str] = set()
    if not ast_path.exists():
        return bodies
    raw = ast_path.read_bytes()
    text = raw.decode("cp932", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    buf: List[str] = []
    in_entry = False
    for line in text.split("\n"):
        if RE_AST_LINE.match(line):
            if in_entry:
                norm = normalize_body_for_dedup("\n".join(buf))
                if norm:
                    bodies.add(norm)
            in_entry = True
            buf = []
        else:
            if in_entry:
                buf.append(line)
    if in_entry:
        norm = normalize_body_for_dedup("\n".join(buf))
        if norm:
            bodies.add(norm)
    return bodies


def _reconstruct_rows_aa(
    target_chars_by_row: Dict[int, List[Tuple[float, float, str]]],
    grp_rows: List[int],
) -> Optional[str]:
    """指定された行グループに属する文字群から、そのグループ固有の min_x 基準で AA を構築する"""
    if not grp_rows:
        return None

    min_x: Optional[float] = None
    for r in grp_rows:
        for orig_x, _, _ in target_chars_by_row[r]:
            if min_x is None or orig_x < min_x:
                min_x = orig_x

    if min_x is None:
        return None

    min_line = grp_rows[0]
    max_line = grp_rows[-1]
    out_lines: List[str] = []
    for r in range(min_line, max_line + 1):
        items = target_chars_by_row.get(r)
        if not items:
            out_lines.append("")
            continue
        cur_x = 0.0
        line_buf: List[str] = []
        for orig_x, w, ch in items:
            target_x = orig_x - min_x
            gap = int(round(target_x - cur_x))
            pad_str, pad_w = make_aa_padding(gap)
            if pad_str:
                line_buf.append(pad_str)
                cur_x += pad_w
            line_buf.append(ch)
            cur_x += w
        out_lines.append("".join(line_buf))

    while out_lines and out_lines[-1] == "":
        out_lines.pop()

    return "\n".join(out_lines) if out_lines else None


def extract_category_parts_aa(
    raw_lines: List[str],
    char_labels: List[List[str]],
    target_cat: str,
    aa_font: ImageFont.FreeTypeFont,
    split_row_gap: int = 0,
) -> List[str]:
    """
    対象カテゴリに属する非空白文字のみを抽出し、
    行頭捨てピリオド等を取り除いたうえで MS Pゴシック厳密ドット位置を保持した AA テキスト群を返す。
    split_row_gap > 0 の場合、文字存在行の行間が split_row_gap 行より開いた箇所で別パーツへ分割する。
    """
    target_chars_by_row: Dict[int, List[Tuple[float, float, str]]] = {}

    for r, line in enumerate(raw_lines):
        cur_x = 0.0
        row_items: List[Tuple[float, float, str]] = []
        for c, ch in enumerate(line):
            w = aa_font.getlength(ch)
            if not is_blank_char(ch) and char_labels[r][c] == target_cat:
                row_items.append((cur_x, w, ch))
            cur_x += w
        if row_items:
            target_chars_by_row[r] = row_items

    if not target_chars_by_row:
        return []

    active_rows = sorted(target_chars_by_row.keys())
    groups: List[List[int]] = []
    cur_grp: List[int] = [active_rows[0]]

    for r in active_rows[1:]:
        if split_row_gap > 0 and (r - cur_grp[-1]) > split_row_gap:
            groups.append(cur_grp)
            cur_grp = [r]
        else:
            cur_grp.append(r)
    groups.append(cur_grp)

    results: List[str] = []
    for grp in groups:
        aa_text = _reconstruct_rows_aa(target_chars_by_row, grp)
        if aa_text:
            results.append(aa_text)
    return results


def extract_category_part_aa(
    raw_lines: List[str],
    char_labels: List[List[str]],
    target_cat: str,
    aa_font: ImageFont.FreeTypeFont,
) -> Optional[str]:
    """後方互換ラッパー：単一結合テキストを返す"""
    parts = extract_category_parts_aa(raw_lines, char_labels, target_cat, aa_font, split_row_gap=0)
    return parts[0] if parts else None


def render_review_image(
    raw_lines: List[str],
    char_labels: List[List[str]],
    aa_id: str,
    title: str,
    direction: str,
    extracted_cats: List[str],
    aa_font: ImageFont.FreeTypeFont,
    ui_font: ImageFont.FreeTypeFont,
    out_path: Path,
) -> None:
    """カテゴリごとにパステル背景色で塗り分けた検品用 PNG を生成する"""
    line_h = 18
    top_margin = 30
    left_margin = 38
    right_margin = 20
    legend_h = 56

    max_w = 0.0
    for line in raw_lines:
        cw = sum(aa_font.getlength(ch) for ch in line)
        if cw > max_w:
            max_w = cw

    content_w = max(int(round(max_w)), 440)
    content_h = max(len(raw_lines) * line_h, line_h)
    img_w = left_margin + content_w + right_margin
    img_h = top_margin + content_h + legend_h + 12

    img = Image.new("RGB", (img_w, img_h), "#FFFFF2")
    draw = ImageDraw.Draw(img)

    # ヘッダ情報
    dir_ja = DIR_META.get(direction, direction)
    cats_ja = " / ".join(CAT_META[c][0] for c in extracted_cats) if extracted_cats else "なし"
    header_text = f"[{aa_id}] {title} | 向き: {dir_ja} | 抽出: {cats_ja}"
    draw.text((8, 6), header_text, font=ui_font, fill="#222222")

    # 行番号・背景ハイライト・文字描画
    for r, line in enumerate(raw_lines):
        py = top_margin + r * line_h
        draw.text((6, py + 3), f"{r:02d}", font=ui_font, fill="#888877")
        cur_x = float(left_margin)
        for c, ch in enumerate(line):
            w = aa_font.getlength(ch)
            if not is_blank_char(ch):
                lbl = char_labels[r][c]
                bg_hex = CAT_COLORS.get(lbl, CAT_COLORS["ignore"])[0]
                x0 = int(round(cur_x))
                x1 = max(x0 + 1, int(round(cur_x + w)))
                draw.rectangle([x0, py, x1, py + line_h - 1], fill=bg_hex)
                draw.text((x0, py + 1), ch, font=aa_font, fill="#111111")
            cur_x += w

    # 凡例エリア（下部に2行×4列、重ならない十分な幅を確保）
    leg_top = top_margin + content_h + 8
    draw.line([(8, leg_top - 4), (img_w - 8, leg_top - 4)], fill="#CCCCCC", width=1)
    legend_keys = ["face", "eyes", "mouth", "nose", "hair", "body", "other", "ignore"]
    col_w = max(108, (img_w - 16) // 4)
    for idx, key in enumerate(legend_keys):
        row_i = idx // 4
        col_i = idx % 4
        lx = 10 + col_i * col_w
        ly = leg_top + row_i * 22
        color_hex, label_txt = CAT_COLORS[key]
        draw.rectangle([lx, ly + 2, lx + 14, ly + 15], fill=color_hex, outline="#555555")
        draw.text((lx + 19, ly + 3), label_txt, font=ui_font, fill="#222222")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")


def update_train_jsonl(dataset_path: Path, new_records: List[Dict[str, Any]]) -> Tuple[int, int]:
    """
    dataset/train.jsonl へ (batch_id, id) キーで重複なく追記・更新保存する。
    戻り値: (今回新規/更新件数, 合計レコード数)
    """
    existing: List[Dict[str, Any]] = []
    index_map: Dict[Tuple[str, str], int] = {}

    if dataset_path.exists():
        for raw_line in dataset_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            obj = json.loads(line)
            key = (str(obj.get("batch_id", "")), str(obj.get("id", "")))
            index_map[key] = len(existing)
            existing.append(obj)

    for rec in new_records:
        key = (str(rec["batch_id"]), str(rec["id"]))
        if key in index_map:
            existing[index_map[key]] = rec
        else:
            index_map[key] = len(existing)
            existing.append(rec)

    dataset_path.parent.mkdir(parents=True, exist_ok=True)
    with dataset_path.open("w", encoding="utf-8", newline="\n") as f:
        for obj in existing:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    return len(new_records), len(existing)


def main() -> int:
    repo_root = SCRIPT_DIR.parent
    parser = argparse.ArgumentParser(
        description="outbox/<batch_id> を検証し、.ast パーツ庫・教師データ・検品画像を生成する"
    )
    parser.add_argument("--batch", required=True, help="対象バッチID（例: batch_001）")
    parser.add_argument("--root", default=str(SCRIPT_DIR), help="montage_pipeline ルートディレクトリ")
    parser.add_argument(
        "--parts-dir",
        default=str(repo_root / "Release" / "MontageParts"),
        help="出力先 MontageParts ディレクトリ",
    )
    parser.add_argument(
        "--dataset",
        default=None,
        help="教師データ jsonl 出力先（既定: <root>/dataset/train.jsonl）",
    )
    parser.add_argument(
        "--review-dir",
        default=None,
        help="検品画像出力先（既定: <root>/review/<batch_id>）",
    )
    parser.add_argument(
        "--min-coverage",
        type=float,
        default=0.85,
        help="非空白文字の最小カバー率（既定: 0.85）",
    )
    parser.add_argument("--dry-run", action="store_true", help="ファイルを書き込まず検証・集計のみ行う")
    parser.add_argument(
        "--from-zip",
        default=None,
        help="Web版 Gemini Task 等から受け取った result_labels.zip を指定（outbox/<batch>/ へ安全に展開してから取り込む）",
    )
    args = parser.parse_args()

    root_dir = Path(args.root)
    parts_dir = Path(args.parts_dir)
    dataset_path = Path(args.dataset) if args.dataset else (root_dir / "dataset" / "train.jsonl")
    review_dir = Path(args.review_dir) if args.review_dir else (root_dir / "review" / args.batch)

    if args.from_zip:
        if args.dry_run:
            print(
                "[ERROR] --from-zip は outbox/<batch>/ へラベルJSONを展開するため --dry-run と併用できません。",
                file=sys.stderr,
            )
            return 1
        zip_path = Path(args.from_zip)
        if not zip_path.exists():
            print(f"[ERROR] 指定された ZIP ファイルが見つかりません: {zip_path}", file=sys.stderr)
            return 1
        outbox_dir = root_dir / "outbox" / args.batch
        outbox_dir.mkdir(parents=True, exist_ok=True)
        extracted_cnt = 0
        with zipfile.ZipFile(zip_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                base_name = Path(info.filename).name
                if not base_name.endswith("_labels.json"):
                    continue
                (outbox_dir / base_name).write_bytes(zf.read(info))
                extracted_cnt += 1
        if extracted_cnt == 0:
            print(
                f"[ERROR] ZIP 内に *_labels.json が1件も見つかりませんでした: {zip_path}",
                file=sys.stderr,
            )
            return 1
        print(f"[OK] ZIP から {extracted_cnt} 件のラベルJSONを {outbox_dir} へ展開しました。")

    ok, verified_items, errors = validate_batch(root_dir, args.batch, args.min_coverage)
    if not ok:
        print(f"[ERROR] 事前検証に失敗したため取り込みを中止しました ({len(errors)}件):", file=sys.stderr)
        for err in errors:
            print(err, file=sys.stderr)
        return 1

    try:
        aa_font, ui_font = load_fonts()
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    # 既存 .ast の本文キャッシュを事前ロード（重複追記防止）
    dedup_sets: Dict[str, Set[str]] = {}
    pending_appends: Dict[str, List[bytes]] = {}
    for cat in CAT_ORDER:
        _, fname = CAT_META[cat]
        ast_path = parts_dir / fname
        dedup_sets[cat] = load_existing_ast_bodies(ast_path)
        pending_appends[cat] = []

    added_count = 0
    skipped_dup_count = 0
    teacher_records: List[Dict[str, Any]] = []

    for item in verified_items:
        aa_id = item["id"]
        inbox_data = item["inbox_data"]
        out_data = item["out_data"]
        char_labels = item["char_labels"]
        raw_lines: List[str] = inbox_data["raw_lines"]
        title = str(inbox_data.get("title") or aa_id)
        direction = str(out_data["direction"])
        dir_ja = DIR_META[direction]
        part_names = out_data.get("part_names") or {}

        extracted_cats: List[str] = []
        for cat in CAT_ORDER:
            # other カテゴリは縦に2行以上の空白ギャップがある場合に独立パーツへ分割
            gap_threshold = 2 if cat == "other" else 0
            body_list = extract_category_parts_aa(
                raw_lines, char_labels, cat, aa_font, split_row_gap=gap_threshold
            )
            if not body_list:
                continue
            extracted_cats.append(cat)

            cat_ja, _ = CAT_META[cat]
            raw_pname = part_names.get(cat)
            base_pname = (
                sanitize_part_name(raw_pname)
                if raw_pname
                else sanitize_part_name(f"{title} ({cat_ja})")
            )
            total_parts = len(body_list)
            for part_idx, body_text in enumerate(body_list, start=1):
                norm_key = normalize_body_for_dedup(body_text)
                if norm_key in dedup_sets[cat]:
                    skipped_dup_count += 1
                    continue

                dedup_sets[cat].add(norm_key)
                pname = (
                    sanitize_part_name(f"{base_pname} ({part_idx})")
                    if total_parts > 1
                    else base_pname
                )
                header_line = f"[AA][{pname}|Cat:{cat_ja}|Dir:{dir_ja}]"
                entry_text = f"{header_line}\n{body_text}\n"
                pending_appends[cat].append(encode_cp932_ncr(entry_text))
                added_count += 1

        teacher_records.append({
            "batch_id": args.batch,
            "id": aa_id,
            "source_file": inbox_data.get("source_file", ""),
            "title": title,
            "direction": direction,
            "summary": out_data.get("summary", ""),
            "raw_lines": raw_lines,
            "char_labels": char_labels,
        })

        if not args.dry_run:
            render_review_image(
                raw_lines=raw_lines,
                char_labels=char_labels,
                aa_id=aa_id,
                title=title,
                direction=direction,
                extracted_cats=extracted_cats,
                aa_font=aa_font,
                ui_font=ui_font,
                out_path=review_dir / f"{aa_id}_review.png",
            )

    if args.dry_run:
        print(
            f"[DRY-RUN] batch={args.batch}: 対象 {len(verified_items)} 件 / "
            f"新規パーツ追加予定 {added_count} 件 / 重複スキップ {skipped_dup_count} 件"
        )
        return 0

    # .ast ファイルへの書き込み（既存末尾に改行を補ってから安全に追記）
    parts_dir.mkdir(parents=True, exist_ok=True)
    for cat in CAT_ORDER:
        chunks = pending_appends[cat]
        if not chunks:
            continue
        _, fname = CAT_META[cat]
        ast_path = parts_dir / fname
        prefix = b""
        if ast_path.exists():
            existing_bytes = ast_path.read_bytes()
            if existing_bytes and not existing_bytes.endswith((b"\r\n", b"\n")):
                prefix = b"\r\n"
            mode_bytes = existing_bytes + prefix + b"".join(chunks)
        else:
            mode_bytes = b"".join(chunks)
        ast_path.write_bytes(mode_bytes)

    updated_cnt, total_cnt = update_train_jsonl(dataset_path, teacher_records)

    print(
        f"[OK] batch={args.batch}: AA {len(verified_items)} 件を取り込みました。"
        f" 新規パーツ={added_count}件, 重複スキップ={skipped_dup_count}件, "
        f"教師データ更新={updated_cnt}件 (累計={total_cnt}件)"
    )
    print(f"     パーツ庫: {parts_dir}")
    print(f"     検品画像: {review_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
