#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MLT / AST / TXT から AA を抽出し、MS Pゴシック 16px のレンダリング画像と
行・列インデックス付き JSON を inbox/<batch_id>/ へ生成するバッチ準備スクリプト。
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# 定数定義（OrinrinEditor 本体の MontageCtrl.cpp と完全一致）
# ---------------------------------------------------------------------------
FONT_PATH = r"C:\Windows\Fonts\msgothic.ttc"
FONT_INDEX = 2  # 0: MS Gothic, 1: MS UI Gothic, 2: MS PGothic
FONT_SIZE = 16

LINE_HEIGHT = 18
TOP_MARGIN = 26
LEFT_MARGIN = 38
RIGHT_MARGIN = 16
BOTTOM_MARGIN = 16

BG_COLOR = "#FFFFF2"
GRID_COLOR = "#EAEAD6"
AXIS_TEXT_COLOR = "#888877"
TEXT_COLOR = "#111111"

RE_NCR_DEC = re.compile(r"&#(\d+);")
RE_NCR_HEX = re.compile(r"&#[xX]([0-9a-fA-F]+);")
RE_AST_HEADER = re.compile(r"^\[AA\]\[(.*)\]\s*$")


def is_blank_char(ch: str) -> bool:
    """MontageCtrl.cpp の IsMtgBlankChar と同一の空白文字判定"""
    if ch in (" ", "\u3000", "\t"):
        return True
    code = ord(ch)
    if 0x2000 <= code <= 0x200B:
        return True
    return False


def decode_numeric_char_refs(text: str) -> str:
    """数値文字参照 (&#12345; / &#x3042;) のみをデコードする（名前付き実体は触らない）"""
    def _dec_repl(m: re.Match) -> str:
        val = int(m.group(1), 10)
        if 0 < val <= 0x10FFFF:
            return chr(val)
        return m.group(0)

    def _hex_repl(m: re.Match) -> str:
        val = int(m.group(1), 16)
        if 0 < val <= 0x10FFFF:
            return chr(val)
        return m.group(0)

    text = RE_NCR_DEC.sub(_dec_repl, text)
    text = RE_NCR_HEX.sub(_hex_repl, text)
    return text


def read_text_with_fallback(path: Path) -> str:
    """CP932 -> UTF-8-SIG -> CP932(replace) の順で読み込み、数値文字参照を復元する"""
    raw = path.read_bytes()
    text: Optional[str] = None
    for enc in ("cp932", "utf-8-sig"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("cp932", errors="replace")

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return decode_numeric_char_refs(text)


def trim_trailing_empty_lines(lines: List[str]) -> List[str]:
    """末尾の完全空行を除去する"""
    res = list(lines)
    while res and res[-1] == "":
        res.pop()
    return res


def has_non_blank(lines: List[str]) -> bool:
    """1文字でも非空白文字が含まれているか判定する"""
    for line in lines:
        for ch in line:
            if not is_blank_char(ch):
                return True
    return False


def split_mlt(lines: List[str], base_name: str) -> List[Tuple[str, List[str]]]:
    """[SPLIT] 単独行で分割する"""
    entries: List[Tuple[str, List[str]]] = []
    buf: List[str] = []
    idx = 1
    for line in lines:
        if line.strip() == "[SPLIT]":
            trimmed = trim_trailing_empty_lines(buf)
            if trimmed and has_non_blank(trimmed):
                entries.append((f"{base_name}_{idx:03d}", trimmed))
                idx += 1
            buf = []
        else:
            buf.append(line)
    trimmed = trim_trailing_empty_lines(buf)
    if trimmed and has_non_blank(trimmed):
        entries.append((f"{base_name}_{idx:03d}", trimmed))
    return entries


def split_ast(lines: List[str], base_name: str) -> List[Tuple[str, List[str]]]:
    """[AA][タイトル] 行で分割しタイトルを保持する"""
    entries: List[Tuple[str, List[str]]] = []
    cur_title: Optional[str] = None
    buf: List[str] = []
    idx = 1

    for line in lines:
        m = RE_AST_HEADER.match(line)
        if m:
            if cur_title is not None or buf:
                trimmed = trim_trailing_empty_lines(buf)
                if trimmed and has_non_blank(trimmed):
                    title = cur_title if cur_title else f"{base_name}_{idx:03d}"
                    entries.append((title, trimmed))
                    idx += 1
            raw_header = m.group(1).strip()
            # "|Cat:..." 等が付いている場合はタイトル部分のみ抽出
            cur_title = raw_header.split("|", 1)[0].strip() if raw_header else f"{base_name}_{idx:03d}"
            buf = []
        else:
            if cur_title is not None:
                buf.append(line)
            else:
                # 先頭ヘッダ前の行は無視せず、非空なら拾えるようにバッファ
                if line.strip():
                    cur_title = f"{base_name}_{idx:03d}"
                    buf.append(line)

    trimmed = trim_trailing_empty_lines(buf)
    if trimmed and has_non_blank(trimmed):
        title = cur_title if cur_title else f"{base_name}_{idx:03d}"
        entries.append((title, trimmed))
    return entries


def parse_aa_file(path: Path, min_lines: int) -> List[Dict]:
    """ファイル種別に応じて AA リストを抽出する"""
    text = read_text_with_fallback(path)
    lines = text.split("\n")
    ext = path.suffix.lower()
    base_name = path.stem

    if ext == ".mlt":
        raw_entries = split_mlt(lines, base_name)
    elif ext == ".ast":
        raw_entries = split_ast(lines, base_name)
    else:
        # .txt 等は内容から判定
        has_split = any(ln.strip() == "[SPLIT]" for ln in lines)
        has_ast = any(RE_AST_HEADER.match(ln) for ln in lines)
        if has_split:
            raw_entries = split_mlt(lines, base_name)
        elif has_ast:
            raw_entries = split_ast(lines, base_name)
        else:
            trimmed = trim_trailing_empty_lines(lines)
            raw_entries = [(base_name, trimmed)] if (trimmed and has_non_blank(trimmed)) else []

    results: List[Dict] = []
    for title, aa_lines in raw_entries:
        if len(aa_lines) < min_lines:
            continue
        if not has_non_blank(aa_lines):
            continue
        results.append({
            "source_file": path.name,
            "title": title,
            "raw_lines": aa_lines,
        })
    return results


def collect_input_files(inputs: List[str]) -> List[Path]:
    """入力引数（ファイルまたはディレクトリ）から対象ファイル一覧を収集する"""
    target_exts = {".mlt", ".ast", ".txt"}
    files: List[Path] = []
    seen = set()
    for item in inputs:
        p = Path(item)
        if not p.exists():
            raise FileNotFoundError(f"入力パスが見つかりません: {p}")
        if p.is_file():
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                files.append(p)
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix.lower() in target_exts:
                    rp = child.resolve()
                    if rp not in seen:
                        seen.add(rp)
                        files.append(child)
    return files


def load_fonts() -> Tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont]:
    """MS Pゴシック 16px (index=2) と軸目盛り用小フォントを読み込む"""
    if not Path(FONT_PATH).exists():
        raise FileNotFoundError(
            f"フォントが見つかりません: {FONT_PATH} (Windows環境の MS Pゴシックが必要です)"
        )
    aa_font = ImageFont.truetype(FONT_PATH, FONT_SIZE, index=FONT_INDEX)
    axis_font = ImageFont.truetype(FONT_PATH, 10, index=FONT_INDEX)
    return aa_font, axis_font


def measure_max_dot_width(raw_lines: List[str], font: ImageFont.FreeTypeFont) -> int:
    """1文字ごとの getlength 積算で最大ドット幅を算出する"""
    max_w = 0.0
    for line in raw_lines:
        cur_w = 0.0
        for ch in line:
            cur_w += font.getlength(ch)
        if cur_w > max_w:
            max_w = cur_w
    return int(round(max_w))


def build_indexed_lines(raw_lines: List[str]) -> List[Dict]:
    """非空白文字のみを col:ch 形式で列挙した行インデックス表を作成する"""
    indexed: List[Dict] = []
    for r, line in enumerate(raw_lines):
        toks: List[str] = []
        for c, ch in enumerate(line):
            if not is_blank_char(ch):
                toks.append(f"{c}:{ch}")
        indexed.append({
            "line": r,
            "length": len(line),
            "tokens": " ".join(toks),
        })
    return indexed


def render_aa_image(
    raw_lines: List[str],
    max_dot_width: int,
    aa_font: ImageFont.FreeTypeFont,
    axis_font: ImageFont.FreeTypeFont,
    out_path: Path,
) -> None:
    """MS Pゴシック 16px と行・座標ガイド線付きの PNG を生成する"""
    content_w = max(max_dot_width, 100)
    content_h = max(len(raw_lines) * LINE_HEIGHT, LINE_HEIGHT)
    img_w = LEFT_MARGIN + content_w + RIGHT_MARGIN
    img_h = TOP_MARGIN + content_h + BOTTOM_MARGIN

    img = Image.new("RGB", (img_w, img_h), BG_COLOR)
    draw = ImageDraw.Draw(img)

    # 垂直ガイド線（50px刻み）および上部のX座標目盛り
    for gx in range(0, content_w + 1, 50):
        px = LEFT_MARGIN + gx
        draw.line([(px, TOP_MARGIN - 4), (px, TOP_MARGIN + content_h)], fill=GRID_COLOR, width=1)
        draw.text((px + 2, 6), str(gx), font=axis_font, fill=AXIS_TEXT_COLOR)

    # 水平ガイド線（5行ごと）および左余白の2桁行番号
    for r in range(len(raw_lines)):
        py = TOP_MARGIN + r * LINE_HEIGHT
        if r % 5 == 0:
            draw.line([(LEFT_MARGIN - 4, py), (LEFT_MARGIN + content_w, py)], fill=GRID_COLOR, width=1)
        draw.text((6, py + 3), f"{r:02d}", font=axis_font, fill=AXIS_TEXT_COLOR)

    # コンテンツ枠の左線・上線
    draw.line([(LEFT_MARGIN - 2, TOP_MARGIN - 2), (LEFT_MARGIN + content_w, TOP_MARGIN - 2)], fill="#D8D8C0", width=1)
    draw.line([(LEFT_MARGIN - 2, TOP_MARGIN - 2), (LEFT_MARGIN - 2, TOP_MARGIN + content_h)], fill="#D8D8C0", width=1)

    # AA本文を1文字ずつ正確なプロポーショナル幅で描画
    for r, line in enumerate(raw_lines):
        py = TOP_MARGIN + r * LINE_HEIGHT + 1
        cur_x = float(LEFT_MARGIN)
        for ch in line:
            if not is_blank_char(ch):
                draw.text((round(cur_x), py), ch, font=aa_font, fill=TEXT_COLOR)
            cur_x += aa_font.getlength(ch)

    img.save(out_path, format="PNG")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="MLT/AST/TXT から外部エージェント作業用の inbox バッチを生成する"
    )
    parser.add_argument("--input", nargs="+", required=True, help="入力ファイルまたはディレクトリ（.mlt/.ast/.txt）")
    parser.add_argument("--batch", required=True, help="バッチID（例: batch_001）")
    parser.add_argument("--limit", type=int, default=0, help="抽出上限体数（0で無制限）")
    parser.add_argument("--offset", type=int, default=0, help="先頭からスキップする体数")
    parser.add_argument("--stride", type=int, default=1, help="間引きステップ数（既定: 1=連続抽出）")
    parser.add_argument(
        "--per-file",
        type=int,
        default=0,
        help="各入力ファイルごとに取得する上限体数（0で全体合算モード）",
    )
    parser.add_argument("--min-lines", type=int, default=3, help="最小行数フィルタ（既定: 3）")
    parser.add_argument(
        "--out-root",
        default=str(Path(__file__).resolve().parent),
        help="montage_pipeline ルートディレクトリ（既定: 本スクリプトの親ディレクトリ）",
    )
    args = parser.parse_args()

    if args.stride < 1:
        print("[ERROR] --stride は 1 以上の整数を指定してください。", file=sys.stderr)
        return 1
    if args.offset < 0:
        print("[ERROR] --offset は 0 以上の整数を指定してください。", file=sys.stderr)
        return 1

    try:
        aa_font, axis_font = load_fonts()
        files = collect_input_files(args.input)
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    if not files:
        print("[ERROR] 対象となる .mlt / .ast / .txt ファイルが見つかりませんでした。", file=sys.stderr)
        return 1

    sliced: List[Dict] = []
    if args.per_file > 0:
        for f in files:
            file_entries = parse_aa_file(f, args.min_lines)
            picked = file_entries[args.offset :: args.stride][: args.per_file]
            sliced.extend(picked)
        if args.limit > 0:
            sliced = sliced[: args.limit]
    else:
        all_entries: List[Dict] = []
        for f in files:
            all_entries.extend(parse_aa_file(f, args.min_lines))
        sliced = all_entries[args.offset :: args.stride]
        if args.limit > 0:
            sliced = sliced[: args.limit]

    if not sliced:
        print("[ERROR] 条件に合致するAAが0件でした。", file=sys.stderr)
        return 1

    out_root = Path(args.out_root)
    batch_dir = out_root / "inbox" / args.batch
    batch_dir.mkdir(parents=True, exist_ok=True)

    manifest_items: List[Dict] = []
    for i, entry in enumerate(sliced, start=1):
        aa_id = f"aa_{i:03d}"
        raw_lines = entry["raw_lines"]
        max_dot_width = measure_max_dot_width(raw_lines, aa_font)
        indexed_lines = build_indexed_lines(raw_lines)

        img_name = f"{aa_id}.png"
        json_name = f"{aa_id}.json"

        render_aa_image(raw_lines, max_dot_width, aa_font, axis_font, batch_dir / img_name)

        aa_payload = {
            "id": aa_id,
            "batch_id": args.batch,
            "source_file": entry["source_file"],
            "title": entry["title"],
            "line_count": len(raw_lines),
            "max_dot_width": max_dot_width,
            "raw_lines": raw_lines,
            "indexed_lines": indexed_lines,
        }
        (batch_dir / json_name).write_text(
            json.dumps(aa_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        manifest_items.append({
            "id": aa_id,
            "image": img_name,
            "json": json_name,
            "title": entry["title"],
            "line_count": len(raw_lines),
            "max_dot_width": max_dot_width,
        })

    manifest = {
        "batch_id": args.batch,
        "created_at": datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(),
        "per_file": args.per_file,
        "stride": args.stride,
        "offset": args.offset,
        "item_count": len(manifest_items),
        "items": manifest_items,
    }
    (batch_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"[OK] batch={args.batch}: {len(manifest_items)} 件を {batch_dir} へ生成しました。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
