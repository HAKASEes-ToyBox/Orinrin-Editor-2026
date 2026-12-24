#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
inbox/<batch_id>/ から指定ID（または全件）を抽出し、
Web版 Gemini「Task モード」へ添付するための作業ミニパック（ディレクトリ + 単一ZIP）を生成する。
各文字の MS Pゴシック 16px ピクセル矩形座標 (char_boxes) と X座標併記インデックス (col@x:ch) を同梱。
"""

import argparse
import json
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List

from PIL import ImageFont

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from prepare_batch import (  # noqa: E402
    FONT_INDEX,
    FONT_PATH,
    FONT_SIZE,
    LEFT_MARGIN,
    LINE_HEIGHT,
    TOP_MARGIN,
    is_blank_char,
)


RULES_SUMMARY_V4 = {
    "directions": {
        "front": "正面（首を軽く傾げただけの正面顔含む）",
        "left": "左向き・斜め左向き（鼻や口・輪郭が左寄り／左右の目の遠近差がある斜め顔も積極的に left）",
        "right": "右向き・斜め右向き（鼻や口・輪郭が右寄り／左右の目の遠近差がある斜め顔も積極的に right）",
        "back": "背面（後ろ姿・後頭部）",
    },
    "categories": {
        "face": "目（上まつ毛）との間に1行以上の明確な隙間がある独立した細い眉、頬・顎・額・耳の輪郭線、泣きボクロ・ほくろ（瞳の直上1行に密着した上まつ毛を face に分離しないこと！首から下は body）",
        "eyes": "瞳・ハイライト・下まつ毛に加え、瞳と縦に密着（空白行0行で直結）している1行上の上まつ毛／太いまぶたライン（例：彡ミﾐ、ｲ^ﾃﾐヽ、/ﾁﾐ､、=z、斧芋芋示）も必ず eyes に含めること。ただし上まつ毛のすぐ横や眉間に垂れ下がる縦線・毛束（例：ヽ|、|、l、i）は前髪の毛先なので hair に残す。瞳内部の『::::』トーンを絶対 hair に飛ばさないこと！",
        "mouth": "唇・口元・歯・舌。口と同じ行で、中央の口記号（r、ー、ω 等）のすぐ左右に空白を挟んで近接配置された点・記号（、 , ' 等）は口角・唇の端なので必ず mouth に含めること。首元や襟元の横線を誤って mouth にしない（口は顔の下部1箇所のみ）",
        "nose": "両目の下・口の上の中央付近にある鼻の点・鼻筋。アニメAAで鼻が描かれていない場合は省略可（無理に作らない）",
        "hair": "前髪・横髪・後髪・アホ毛・ツインテール・髪トーン（髪飾りは other、服内部トーンは body）",
        "body": "首・鎖骨・肩・腕・手・服装（シャツ・制服・セーラー襟・スカート・服内部の『::::』トーン含む）",
        "other": "眼鏡、ネクタイ、胸リボン、髪飾り（頭リボン・カチューシャ・ヘアピン・帽子）、頬染め（///, xxx）、漫符・エフェクト",
        "ignore": "列0だけでなく各行先頭の孤立捨てピリオド『.』、絵の外の文字メモ行（差分等）、外枠・キャラ外側背景トーン",
    },
    "required_fields": {
        "id": "対象の AA ID（例: 'aa_004'）",
        "direction": "'front' / 'left' / 'right' / 'back' のいずれか",
        "summary": "日本語の簡潔な説明（必須・空文字不可）",
        "part_names": "spans に出現した非 ignore カテゴリすべての日本語パーツ名 dict（必須・欠落時エラー）",
        "spans": "0始まり・両端含む閉区間 [start, end] の配列（同一非空白文字への重複指定厳禁）",
    },
    "example_output": {
        "id": "aa_004",
        "direction": "left",
        "summary": "左向き斜め顔のツインテール制服少女（閉じ目、小口、セーラー襟）",
        "part_names": {
            "face": "左向き輪郭・顎",
            "eyes": "閉じ目（左向き）",
            "mouth": "小さい口（口角あり）",
            "hair": "ツインテール・前髪（トーン）",
            "body": "セーラー服・襟元"
        },
        "spans": [
            {"line": 0, "start": 10, "end": 15, "cat": "hair"},
            {"line": 9, "start": 10, "end": 14, "cat": "eyes"},
            {"line": 12, "start": 10, "end": 16, "cat": "mouth"}
        ]
    },
    "index_rule": "line と start..end は 0始まり・両端含む閉区間 [start, end]。同一非空白文字への重複指定は厳禁。",
    "self_check_workflow": [
        "1. task_bundle.json と aa_XXX.png（上部X目盛りと indexed_lines_with_x の col@x:ch が完全一致）を見て、必須フィールド（id, direction, summary, part_names, spans）すべてを備えた aa_XXX_labels.json を作成する。",
        "2. `python task_self_check.py` を実行し、エラー有無・[WARN]・previews/aa_XXX_preview.png を確認する。",
        "3. 生成された previews/*_preview.png を自分で必ず目視し、目の穴あき(瞳内が緑になっていないか)・上まつ毛の取りこぼし・口角の取りこぼし・服への髪/口混入・direction誤判定を修正する。",
        "4. 修正後に再度 `python task_self_check.py` を実行し、[PASS] と result_labels.zip 出力を確認する。",
    ],
}


def compute_boxes_and_tokens(
    raw_lines: List[str],
    aa_font: ImageFont.FreeTypeFont,
) -> Dict[str, Any]:
    """prepare_batch.py と完全同一の描画ロジックで char_boxes と indexed_lines_with_x を計算する"""
    char_boxes: List[List[List[int]]] = []
    indexed_lines_with_x: List[Dict[str, Any]] = []

    for r, line in enumerate(raw_lines):
        y0 = TOP_MARGIN + r * LINE_HEIGHT
        y1 = y0 + LINE_HEIGHT - 1
        cur_x = float(LEFT_MARGIN)
        row_boxes: List[List[int]] = []
        toks: List[str] = []

        for c, ch in enumerate(line):
            w = aa_font.getlength(ch)
            if not is_blank_char(ch):
                x0 = int(round(cur_x))
                x1 = max(x0 + 1, int(round(cur_x + w)))
                rel_x = int(round(cur_x - LEFT_MARGIN))
                row_boxes.append([c, x0, y0, x1, y1])
                toks.append(f"{c}@{rel_x}:{ch}")
            cur_x += w

        char_boxes.append(row_boxes)
        indexed_lines_with_x.append({
            "line": r,
            "length": len(line),
            "tokens": " ".join(toks),
        })

    return {
        "char_boxes": char_boxes,
        "indexed_lines_with_x": indexed_lines_with_x,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Web版 Gemini Task 用の作業ミニパック（PNG + task_bundle.json + task_self_check.py + 単一ZIP）を生成する"
    )
    parser.add_argument("--batch", required=True, help="対象バッチID（例: batch_002）")
    parser.add_argument("--ids", nargs="*", default=None, help="抽出対象の AA ID（省略時はバッチ全件）")
    parser.add_argument(
        "--root",
        default=str(SCRIPT_DIR),
        help="montage_pipeline ルートディレクトリ（既定: 本スクリプトの親ディレクトリ）",
    )
    parser.add_argument("--pack-name", default=None, help="出力サブフォルダおよびZIP接尾辞名")
    parser.add_argument("--out-dir", default=None, help="出力先ディレクトリを直接指定する場合のパス")
    args = parser.parse_args()

    root_dir = Path(args.root)
    inbox_dir = root_dir / "inbox" / args.batch
    manifest_path = inbox_dir / "manifest.json"
    self_check_src = SCRIPT_DIR / "task_self_check.py"

    if not manifest_path.exists():
        print(f"[ERROR] manifest.json が見つかりません: {manifest_path}", file=sys.stderr)
        return 1
    if not self_check_src.exists():
        print(f"[ERROR] task_self_check.py が見つかりません: {self_check_src}", file=sys.stderr)
        return 1
    if not Path(FONT_PATH).exists():
        print(f"[ERROR] フォントが見つかりません: {FONT_PATH}", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    all_items: List[Dict[str, Any]] = manifest.get("items", [])

    if args.ids:
        wanted = set(args.ids)
        selected_meta = [it for it in all_items if it.get("id") in wanted]
        found_ids = {it.get("id") for it in selected_meta}
        missing = [x for x in args.ids if x not in found_ids]
        if missing:
            print(f"[ERROR] 指定IDが manifest.json に見つかりません: {missing}", file=sys.stderr)
            return 1
    else:
        selected_meta = list(all_items)

    if not selected_meta:
        print("[ERROR] 対象アイテムが0件です。", file=sys.stderr)
        return 1

    if args.out_dir:
        out_dir = Path(args.out_dir)
        pack_name = args.pack_name or out_dir.name
    else:
        pack_name = args.pack_name or (
            f"{args.batch}_{len(selected_meta)}items" if args.ids else f"{args.batch}_all"
        )
        out_dir = root_dir / "task_packs" / pack_name

    out_dir.mkdir(parents=True, exist_ok=True)
    aa_font = ImageFont.truetype(FONT_PATH, FONT_SIZE, index=FONT_INDEX)

    bundle_items: List[Dict[str, Any]] = []
    files_to_zip: List[Path] = []

    for meta in selected_meta:
        aa_id = str(meta["id"])
        img_name = str(meta.get("image", f"{aa_id}.png"))
        json_name = str(meta.get("json", f"{aa_id}.json"))

        src_img = inbox_dir / img_name
        src_json = inbox_dir / json_name
        if not src_img.exists() or not src_json.exists():
            print(f"[ERROR] 入力ファイルが不足しています: {aa_id}", file=sys.stderr)
            return 1

        dst_img = out_dir / img_name
        shutil.copy2(src_img, dst_img)
        files_to_zip.append(dst_img)

        aa_data = json.loads(src_json.read_text(encoding="utf-8"))
        raw_lines: List[str] = aa_data.get("raw_lines", [])
        geom = compute_boxes_and_tokens(raw_lines, aa_font)

        bundle_items.append({
            "id": aa_id,
            "image": img_name,
            "source_file": aa_data.get("source_file", ""),
            "title": aa_data.get("title", aa_id),
            "line_count": len(raw_lines),
            "max_dot_width": aa_data.get("max_dot_width", 0),
            "raw_lines": raw_lines,
            "indexed_lines_with_x": geom["indexed_lines_with_x"],
            "char_boxes": geom["char_boxes"],
        })

    bundle = {
        "batch_id": args.batch,
        "pack_name": pack_name,
        "rules_version": "v4",
        "coord_system": {
            "line_base": 0,
            "col_base": 0,
            "span_inclusive": True,
            "token_format": "col@x_dot:char (x_dot matches the top axis 0,50,100... in aa_XXX.png)",
        },
        "rules_summary": RULES_SUMMARY_V4,
        "item_count": len(bundle_items),
        "items": bundle_items,
    }
    bundle_path = out_dir / "task_bundle.json"
    bundle_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    files_to_zip.append(bundle_path)

    dst_check = out_dir / "task_self_check.py"
    shutil.copy2(self_check_src, dst_check)
    files_to_zip.append(dst_check)

    zip_path = out_dir.parent / f"gemini_task_{pack_name}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in files_to_zip:
            zf.write(fp, arcname=fp.name)

    print(f"[OK] ミニパック生成完了 ({len(files_to_zip)} files):")
    print(f"     ディレクトリ: {out_dir}")
    print(f"     単一ZIP     : {zip_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
