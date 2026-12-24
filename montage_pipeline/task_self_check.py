#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Web版 Gemini Task（クラウド Linux VM / 日本語フォントなし環境）上で実行し、
1. <id>_labels.json の厳格バリデーション（Python標準ライブラリのみ）
2. 目の内部への hair トーン混入等のヒューリスティック [WARN] 検出
3. 元 PNG への半透明カラー重ね塗りプレビュー画像生成（英語凡例・日本語フォント不要）
4. 全件 PASS 時の納品用 result_labels.zip 作成
を行う自己検品スクリプト。
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

VALID_DIRS = {"front", "left", "right", "back"}
VALID_CATS = {"face", "eyes", "mouth", "nose", "hair", "body", "other", "ignore"}
PART_CATS = VALID_CATS - {"ignore"}

# 半透明オーバーレイ配色 (R, G, B, Alpha=115)
PALETTE_RGBA: Dict[str, Tuple[int, int, int, int]] = {
    "face": (255, 190, 140, 115),
    "eyes": (60, 160, 255, 115),
    "mouth": (255, 105, 160, 115),
    "nose": (255, 70, 70, 115),
    "hair": (70, 220, 110, 115),
    "body": (255, 200, 40, 115),
    "other": (185, 115, 255, 115),
    "ignore": (160, 160, 150, 115),
}

TONE_LIKE_CHARS = set(":.;i|l'`!｝ﾉヽ}リ")


def is_blank_char(ch: str) -> bool:
    """OrinrinEditor 本体の IsMtgBlankChar と同一の空白文字判定"""
    if ch in (" ", "\u3000", "\t"):
        return True
    code = ord(ch)
    if 0x2000 <= code <= 0x200B:
        return True
    return False


def is_strict_int(val: Any) -> bool:
    """bool を除外した純粋な int 判定"""
    return isinstance(val, int) and not isinstance(val, bool)


def _build_eye_geometry(
    raw_lines: List[str],
    char_labels: List[List[str]],
    char_boxes: List[List[List[int]]],
) -> Tuple[List[Dict[int, Tuple[int, int]]], List[List[Tuple[int, int]]]]:
    """各行の col->(x0,x1) マップと、片目ごとの X クラスタ一覧を構築する"""
    n_rows = len(raw_lines)
    col_x_by_row: List[Dict[int, Tuple[int, int]]] = []
    eye_clusters_by_row: List[List[Tuple[int, int]]] = []

    for r in range(n_rows):
        cmap: Dict[int, Tuple[int, int]] = {}
        eye_xs: List[Tuple[int, int]] = []
        for box in char_boxes[r]:
            col, x0, _, x1, _ = box
            cmap[col] = (x0, x1)
            if col < len(char_labels[r]) and char_labels[r][col] == "eyes":
                eye_xs.append((x0, x1))
        col_x_by_row.append(cmap)

        eye_xs.sort()
        clusters: List[Tuple[int, int]] = []
        for x0, x1 in eye_xs:
            if not clusters:
                clusters.append((x0, x1))
            else:
                px0, px1 = clusters[-1]
                if x0 - px1 <= 18:
                    clusters[-1] = (px0, max(px1, x1))
                else:
                    clusters.append((x0, x1))
        eye_clusters_by_row.append(clusters)

    return col_x_by_row, eye_clusters_by_row


def _format_col_ranges(cols: List[int]) -> str:
    """ソート済み列番号リストを読みやすい区間文字列へ整形する"""
    if not cols:
        return ""
    sorted_cols = sorted(set(cols))
    ranges: List[str] = []
    s = prev = sorted_cols[0]
    for c in sorted_cols[1:]:
        if c <= prev + 2:
            prev = c
        else:
            ranges.append(f"{s}..{prev}" if s != prev else str(s))
            s = prev = c
    ranges.append(f"{s}..{prev}" if s != prev else str(s))
    return ",".join(ranges)


def detect_eye_tone_warnings(
    aa_id: str,
    raw_lines: List[str],
    char_labels: List[List[str]],
    col_x_by_row: List[Dict[int, Tuple[int, int]]],
    eye_clusters_by_row: List[List[Tuple[int, int]]],
) -> List[str]:
    """
    目の領域内（同側目の左右・直下など）に hair ラベルのトーン文字が混入していないか検査し、
    [WARN] メッセージ一覧を返す（エラー扱いにはしない）。
    """
    warnings: List[str] = []
    n_rows = len(raw_lines)

    for r in range(n_rows):
        ref_clusters: List[Tuple[int, int]] = []
        for rr in (r - 1, r, r + 1):
            if 0 <= rr < n_rows:
                for x0, x1 in eye_clusters_by_row[rr]:
                    ref_clusters.append((x0 - 4, x1 + 10))

        row_eyes = eye_clusters_by_row[r]
        for i in range(len(row_eyes) - 1):
            if row_eyes[i + 1][0] - row_eyes[i][1] <= 30:
                ref_clusters.append((row_eyes[i][1], row_eyes[i + 1][0]))

        if not ref_clusters:
            continue

        suspect_cols: List[int] = []
        for c, ch in enumerate(raw_lines[r]):
            if char_labels[r][c] != "hair" or ch not in TONE_LIKE_CHARS:
                continue
            box = col_x_by_row[r].get(c)
            if not box:
                continue
            cx = (box[0] + box[1]) // 2
            in_eye_x = any(rx0 <= cx <= rx1 for rx0, rx1 in ref_clusters)
            near_row_eye = any(
                abs(cx - (ex0 + ex1) // 2) <= 45 and (ex0 - 18 <= cx <= ex1 + 24)
                for ex0, ex1 in row_eyes
            )
            if in_eye_x and near_row_eye:
                suspect_cols.append(c)

        if suspect_cols:
            warnings.append(
                f"[WARN] [{aa_id}] L{r:02d} col {_format_col_ranges(suspect_cols)}: "
                f"目の領域内に hair トーンが混入している可能性があります（previews/{aa_id}_preview.png で要確認）"
            )

    return warnings


def detect_upper_eyelash_and_mouth_warnings(
    aa_id: str,
    raw_lines: List[str],
    char_labels: List[List[str]],
    col_x_by_row: List[Dict[int, Tuple[int, int]]],
    eye_clusters_by_row: List[List[Tuple[int, int]]],
) -> List[str]:
    """
    1. 目の最上端行の直上1行に密着して face が置かれていないか（上まつ毛取りこぼし疑い）
    2. mouth が離れた複数行帯に分かれていないか（襟・首元の誤爆疑い）
    を検出し [WARN] リストを返す。
    """
    warnings: List[str] = []
    n_rows = len(raw_lines)

    # 1. 上まつ毛の face 誤分離チェック
    for r in range(1, n_rows):
        if not eye_clusters_by_row[r]:
            continue
        prev_eyes = eye_clusters_by_row[r - 1]
        # 行 r-1 の同位置X帯にまだ eyes がないクラスタ（＝目の最上端行の片目）だけを対象にする
        top_clusters: List[Tuple[int, int]] = []
        for ex0, ex1 in eye_clusters_by_row[r]:
            has_eye_above = any(
                not (px1 < ex0 - 6 or px0 > ex1 + 6) for px0, px1 in prev_eyes
            )
            if not has_eye_above:
                top_clusters.append((ex0 - 6, ex1 + 6))

        if not top_clusters:
            continue

        face_cols: List[int] = []
        for c, ch in enumerate(raw_lines[r - 1]):
            if char_labels[r - 1][c] != "face" or is_blank_char(ch):
                continue
            box = col_x_by_row[r - 1].get(c)
            if not box:
                continue
            cx = (box[0] + box[1]) // 2
            if any(tx0 <= cx <= tx1 for tx0, tx1 in top_clusters):
                face_cols.append(c)

        if face_cols:
            warnings.append(
                f"[WARN] [{aa_id}] L{r - 1:02d} col {_format_col_ranges(face_cols)}: "
                f"目の直上1行に密着した face があります。眉ではなく上まつ毛(eyes)の可能性があるため "
                f"previews/{aa_id}_preview.png で確認してください"
            )

    # 2. mouth 飛び地チェック
    mouth_rows = [
        r for r, row in enumerate(char_labels) if any(lbl == "mouth" for lbl in row)
    ]
    if len(mouth_rows) >= 2 and any(
        mouth_rows[i] - mouth_rows[i - 1] > 1 for i in range(1, len(mouth_rows))
    ):
        row_tags = ", ".join(f"L{r:02d}" for r in mouth_rows)
        warnings.append(
            f"[WARN] [{aa_id}] mouth が離れた複数行帯 ({row_tags}) に分かれています。"
            f"襟や首元を誤って mouth にしていないか previews/{aa_id}_preview.png で確認してください"
        )

    # 3. mouth と body の行重なり（襟元誤認）チェック
    body_rows = [
        r for r, row in enumerate(char_labels) if any(lbl == "body" for lbl in row)
    ]
    if mouth_rows and body_rows:
        min_body_row = body_rows[0]
        overlap_rows = [r for r in mouth_rows if r >= min_body_row]
        if overlap_rows:
            ov_tags = ", ".join(f"L{r:02d}" for r in overlap_rows)
            warnings.append(
                f"[WARN] [{aa_id}] mouth が body 開始行(L{min_body_row:02d})以降 ({ov_tags}) に出現しています。"
                f"首元・襟元を誤って mouth にし、本来の口を nose にしていないか "
                f"previews/{aa_id}_preview.png で確認してください"
            )

    return warnings


def validate_item(
    item: Dict[str, Any],
    labels_dir: Path,
    min_coverage: float,
) -> Tuple[List[str], List[str], Optional[Dict[str, Any]]]:
    """1体分のラベル JSON を検証する"""
    aa_id = str(item.get("id", ""))
    errors: List[str] = []
    warnings: List[str] = []

    lbl_path = labels_dir / f"{aa_id}_labels.json"
    if not lbl_path.exists():
        errors.append(f"[{aa_id}] ラベルファイルが見つかりません: {lbl_path}")
        return errors, warnings, None

    try:
        out_data = json.loads(lbl_path.read_text(encoding="utf-8"))
    except Exception as e:
        errors.append(f"[{aa_id}] JSON パースエラー ({lbl_path.name}): {e}")
        return errors, warnings, None

    if not isinstance(out_data, dict):
        errors.append(f"[{aa_id}] ルート要素は JSON オブジェクトである必要があります。")
        return errors, warnings, None

    if out_data.get("id") != aa_id:
        errors.append(f"[{aa_id}] id が一致しません (期待: '{aa_id}', 実際: {out_data.get('id')!r})")

    direction = out_data.get("direction")
    if direction not in VALID_DIRS:
        errors.append(f"[{aa_id}] direction が不正です: {direction!r} (許可: {sorted(VALID_DIRS)})")

    summary = out_data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        errors.append(f"[{aa_id}] summary（日本語の簡潔な説明）が必須です。")

    pnames = out_data.get("part_names")
    if not isinstance(pnames, dict):
        errors.append(f"[{aa_id}] part_names オブジェクト（出現カテゴリの日本語名辞書）が必須です。")
    else:
        for k, v in pnames.items():
            if k not in PART_CATS:
                errors.append(f"[{aa_id}] part_names に不正キーがあります: {k!r}")
            if not isinstance(v, str) or not v.strip():
                errors.append(f"[{aa_id}] part_names[{k!r}] は空でない文字列である必要があります。")

    raw_lines: List[str] = item.get("raw_lines", [])
    spans = out_data.get("spans")
    if not isinstance(spans, list):
        errors.append(f"[{aa_id}] spans は配列 (list) である必要があります。")
        return errors, warnings, None

    char_labels: List[List[str]] = []
    non_blank_total = 0
    for line in raw_lines:
        row: List[str] = []
        for ch in line:
            if is_blank_char(ch):
                row.append("blank")
            else:
                row.append("")
                non_blank_total += 1
        char_labels.append(row)

    assigned_idx: List[List[int]] = [[-1] * len(line) for line in raw_lines]

    for idx, sp in enumerate(spans):
        if not isinstance(sp, dict):
            errors.append(f"[{aa_id}] spans[{idx}] はオブジェクトである必要があります。")
            continue

        line_no = sp.get("line")
        start = sp.get("start")
        end = sp.get("end")
        cat = sp.get("cat")

        if not (is_strict_int(line_no) and is_strict_int(start) and is_strict_int(end)):
            errors.append(f"[{aa_id}] spans[{idx}] の line/start/end は整数である必要があります: {sp}")
            continue
        if cat not in VALID_CATS:
            errors.append(f"[{aa_id}] spans[{idx}] の cat が不正です: {cat!r}")
            continue
        if not (0 <= line_no < len(raw_lines)):
            errors.append(f"[{aa_id}] spans[{idx}] の line={line_no} が範囲外です (0..{len(raw_lines)-1})")
            continue
        line_len = len(raw_lines[line_no])
        if line_len == 0 or not (0 <= start <= end < line_len):
            errors.append(
                f"[{aa_id}] spans[{idx}] (L{line_no:02d}) の範囲 [{start}, {end}] が不正です (0..{max(0, line_len-1)})"
            )
            continue

        for col in range(start, end + 1):
            ch = raw_lines[line_no][col]
            if is_blank_char(ch):
                continue
            prev_idx = assigned_idx[line_no][col]
            if prev_idx != -1:
                errors.append(
                    f"[{aa_id}] L{line_no:02d} 列{col} '{ch}' に span 重複 "
                    f"(spans[{prev_idx}]='{char_labels[line_no][col]}', spans[{idx}]='{cat}')"
                )
            else:
                assigned_idx[line_no][col] = idx
                char_labels[line_no][col] = cat

    labeled_count = 0
    missing_samples: List[str] = []
    for r, line in enumerate(raw_lines):
        row_miss: List[str] = []
        for c, ch in enumerate(line):
            if is_blank_char(ch):
                continue
            if char_labels[r][c]:
                labeled_count += 1
            else:
                row_miss.append(f"{c}:{ch}")
        if row_miss and len(missing_samples) < 10:
            missing_samples.append(f"  L{r:02d}: {' '.join(row_miss[:12])}")

    coverage = (labeled_count / non_blank_total) if non_blank_total > 0 else 1.0
    if coverage < min_coverage:
        errors.append(
            f"[{aa_id}] カバー率不足: {coverage:.1%} ({labeled_count}/{non_blank_total}) < {min_coverage:.0%}\n"
            + "\n".join(missing_samples)
        )

    # spans に実際に登場した非 ignore カテゴリの part_names 欠落チェック
    if isinstance(pnames, dict):
        used_cats = sorted(
            {
                lbl
                for row in char_labels
                for lbl in row
                if lbl in PART_CATS
            }
        )
        missing_pnames = [
            cat
            for cat in used_cats
            if not isinstance(pnames.get(cat), str) or not pnames[cat].strip()
        ]
        if missing_pnames:
            errors.append(
                f"[{aa_id}] part_names に使用済みカテゴリの日本語名が不足しています: {missing_pnames}"
            )

    # spans 解析が完了していればエラー有無に関わらず警告検出を実行（手戻り防止）
    char_boxes = item.get("char_boxes", [])
    if char_boxes and len(char_boxes) == len(raw_lines):
        col_x_by_row, eye_clusters_by_row = _build_eye_geometry(raw_lines, char_labels, char_boxes)
        warnings.extend(
            detect_eye_tone_warnings(aa_id, raw_lines, char_labels, col_x_by_row, eye_clusters_by_row)
        )
        warnings.extend(
            detect_upper_eyelash_and_mouth_warnings(
                aa_id, raw_lines, char_labels, col_x_by_row, eye_clusters_by_row
            )
        )

    return errors, warnings, {
        "id": aa_id,
        "direction": str(direction) if direction in VALID_DIRS else "?",
        "label_path": lbl_path,
        "char_labels": char_labels,
        "coverage": coverage,
    }


def render_overlay_preview(
    item: Dict[str, Any],
    rec: Dict[str, Any],
    images_dir: Path,
    preview_dir: Path,
) -> Optional[Path]:
    """
    元 PNG の上から char_boxes の座標へ半透明カラー矩形を重ね塗りし、
    下部に英語凡例を付与して保存する（日本語フォント不要）。
    """
    if not HAS_PIL:
        return None

    aa_id = rec["id"]
    img_name = item.get("image", f"{aa_id}.png")
    src_img_path = images_dir / img_name
    if not src_img_path.exists():
        return None

    base = Image.open(src_img_path).convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)

    char_labels: List[List[str]] = rec["char_labels"]
    char_boxes: List[List[List[int]]] = item.get("char_boxes", [])

    for r, row_boxes in enumerate(char_boxes):
        if r >= len(char_labels):
            break
        for box in row_boxes:
            col, x0, y0, x1, y1 = box
            if col >= len(char_labels[r]):
                continue
            lbl = char_labels[r][col]
            if not lbl or lbl == "blank":
                continue
            rgba = PALETTE_RGBA.get(lbl, PALETTE_RGBA["ignore"])
            draw_ov.rectangle([x0, y0, x1, y1], fill=rgba)

    composited = Image.alpha_composite(base, overlay).convert("RGB")

    # 下部に英語凡例バー (高さ 42px) を結合（ASCII のみのため標準フォントで文字化けゼロ）
    bar_h = 42
    min_w = 460
    out_w = max(composited.width, min_w)
    out_h = composited.height + bar_h
    canvas = Image.new("RGB", (out_w, out_h), "#FFFFFF")
    canvas.paste(composited, (0, 0))

    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    y_line = composited.height
    draw.line([(0, y_line), (out_w, y_line)], fill="#CCCCCC", width=1)

    legend_row1 = [
        ("face", "face"),
        ("eyes", "eyes"),
        ("mouth", "mouth"),
        ("nose", "nose"),
    ]
    legend_row2 = [
        ("hair", "hair"),
        ("body", "body"),
        ("other", "other"),
        ("ignore", "ignore"),
    ]

    for row_idx, entries in enumerate((legend_row1, legend_row2)):
        ly = y_line + 4 + row_idx * 18
        for col_idx, (key, label) in enumerate(entries):
            lx = 8 + col_idx * 88
            r_c, g_c, b_c, _ = PALETTE_RGBA[key]
            draw.rectangle([lx, ly + 1, lx + 11, ly + 12], fill=(r_c, g_c, b_c), outline="#444444")
            draw.text((lx + 15, ly + 1), label, font=font, fill="#222222")

    # 右端に id と direction を記載
    info_txt = f"{aa_id} [{rec['direction']}] {rec['coverage']:.0%}"
    draw.text((max(365, out_w - 115), y_line + 14), info_txt, font=font, fill="#333333")

    preview_dir.mkdir(parents=True, exist_ok=True)
    out_path = preview_dir / f"{aa_id}_preview.png"
    canvas.save(out_path, format="PNG")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Gemini Task VM 用の自己検品＆半透明プレビュー生成＆ZIP化スクリプト"
    )
    parser.add_argument("--bundle", default="task_bundle.json", help="入力 task_bundle.json パス")
    parser.add_argument("--labels-dir", default=".", help="*_labels.json の探索ディレクトリ")
    parser.add_argument("--images-dir", default=".", help="元 aa_XXX.png の探索ディレクトリ")
    parser.add_argument("--preview-dir", default="previews", help="色分けプレビュー出力先ディレクトリ")
    parser.add_argument("--pack-zip", default="result_labels.zip", help="PASS 時に出力する ZIP パス")
    parser.add_argument("--min-coverage", type=float, default=0.85, help="最小カバー率（既定: 0.85）")
    args = parser.parse_args()

    bundle_path = Path(args.bundle)
    if not bundle_path.exists():
        print(f"[ERROR] task_bundle.json が見つかりません: {bundle_path}", file=sys.stderr)
        return 1

    try:
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[ERROR] task_bundle.json の読み込みに失敗しました: {e}", file=sys.stderr)
        return 1

    items = bundle.get("items", [])
    if not items:
        print("[ERROR] task_bundle.json の items が空です。", file=sys.stderr)
        return 1

    labels_dir = Path(args.labels_dir)
    images_dir = Path(args.images_dir)
    preview_dir = Path(args.preview_dir)

    all_errors: List[str] = []
    all_warnings: List[str] = []
    passed_recs: List[Dict[str, Any]] = []

    for item in items:
        errs, warns, rec = validate_item(item, labels_dir, args.min_coverage)
        all_errors.extend(errs)
        all_warnings.extend(warns)
        if rec is not None:
            passed_recs.append(rec)
            prev_path = render_overlay_preview(item, rec, images_dir, preview_dir)
            if prev_path:
                print(f"[PREVIEW] {prev_path}")

    for w in all_warnings:
        print(w)

    if all_errors:
        print(f"[FAIL] {len(all_errors)} 件のエラーが見つかりました。", file=sys.stderr)
        for err in all_errors:
            print(err, file=sys.stderr)
        return 1

    # 全件 PASS 時に result_labels.zip をフラット生成（バッチ識別メタも同梱）
    zip_path = Path(args.pack_zip)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    batch_meta = {
        "batch_id": str(bundle.get("batch_id", "")),
        "pack_name": str(bundle.get("pack_name", "")),
        "item_count": len(passed_recs),
    }
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rec in passed_recs:
            lp: Path = rec["label_path"]
            zf.write(lp, arcname=lp.name)
        zf.writestr(
            "_batch_meta.json",
            json.dumps(batch_meta, ensure_ascii=False, indent=2),
        )

    avg_cov = sum(r["coverage"] for r in passed_recs) / len(passed_recs)
    print(
        f"[PASS] 全 {len(passed_recs)} 件が検証に合格しました (平均カバー率: {avg_cov:.1%})。"
    )
    if all_warnings:
        print(
            f"[NOTE] {len(all_warnings)} 件の [WARN] が検出されています。"
            "previews/*.png を目視確認して問題があれば修正・再実行してください。"
        )
    if not HAS_PIL:
        print("[NOTE] Pillow が未導入のため previews/*.png は生成されませんでした（検証とZIP化は完了）。")
    print(f"[ZIP] {zip_path.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
