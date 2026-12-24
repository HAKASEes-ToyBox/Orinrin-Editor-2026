#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
外部エージェントが outbox/<batch_id>/ へ納品したラベル JSON を
厳格検証するバリデータ（Python 標準ライブラリのみ使用・他環境でも即実行可能）。
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

VALID_DIRS = {"front", "left", "right", "back"}
VALID_CATS = {"face", "eyes", "mouth", "nose", "hair", "body", "other", "ignore"}
PART_CATS = VALID_CATS - {"ignore"}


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


def validate_single_item(
    item_meta: Dict[str, Any],
    inbox_dir: Path,
    outbox_dir: Path,
    min_coverage: float,
) -> Tuple[List[str], Dict[str, Any]]:
    """1体分の inbox JSON と outbox _labels.json を突き合わせて検証する"""
    aa_id = item_meta.get("id", "")
    errors: List[str] = []

    inbox_json_name = item_meta.get("json", f"{aa_id}.json")
    inbox_json_path = inbox_dir / inbox_json_name
    outbox_json_path = outbox_dir / f"{aa_id}_labels.json"

    if not inbox_json_path.exists():
        errors.append(f"[{aa_id}] 入力JSONが存在しません: {inbox_json_path}")
        return errors, {}

    try:
        inbox_data = json.loads(inbox_json_path.read_text(encoding="utf-8"))
    except Exception as e:
        errors.append(f"[{aa_id}] 入力JSONの読み込みに失敗しました: {e}")
        return errors, {}

    if not outbox_json_path.exists():
        errors.append(f"[{aa_id}] 納品ファイルが不足しています: {outbox_json_path}")
        return errors, {}

    try:
        out_data = json.loads(outbox_json_path.read_text(encoding="utf-8"))
    except Exception as e:
        errors.append(f"[{aa_id}] JSON パースエラー ({outbox_json_path.name}): {e}")
        return errors, {}

    if not isinstance(out_data, dict):
        errors.append(f"[{aa_id}] ルート要素は JSON オブジェクト (dict) である必要があります。")
        return errors, {}

    # ID 一致チェック
    if out_data.get("id") != aa_id:
        errors.append(f"[{aa_id}] id が一致しません (期待: '{aa_id}', 実際: {out_data.get('id')!r})")

    # direction チェック
    direction = out_data.get("direction")
    if direction not in VALID_DIRS:
        errors.append(
            f"[{aa_id}] direction が不正です: {direction!r} (許可: {sorted(VALID_DIRS)})"
        )

    # part_names チェック（任意項目だが存在する場合は厳格検証）
    if "part_names" in out_data and out_data["part_names"] is not None:
        part_names = out_data["part_names"]
        if not isinstance(part_names, dict):
            errors.append(f"[{aa_id}] part_names はオブジェクト (dict) である必要があります。")
        else:
            for k, v in part_names.items():
                if k not in PART_CATS:
                    errors.append(
                        f"[{aa_id}] part_names に許可されないキーがあります: {k!r} (許可: {sorted(PART_CATS)})"
                    )
                if not isinstance(v, str):
                    errors.append(f"[{aa_id}] part_names[{k!r}] の値は文字列である必要があります。")

    # spans チェック
    raw_lines: List[str] = inbox_data.get("raw_lines", [])
    spans = out_data.get("spans")
    if not isinstance(spans, list):
        errors.append(f"[{aa_id}] spans は配列 (list) である必要があります。")
        return errors, {}

    # 各行の文字ラベル配列を初期化（空白は "blank", 非空白は None）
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

    # どの span が既に割り当てたかを記録（重複検出用）
    assigned_span_idx: List[List[int]] = [[-1] * len(line) for line in raw_lines]

    for idx, sp in enumerate(spans):
        if not isinstance(sp, dict):
            errors.append(f"[{aa_id}] spans[{idx}] はオブジェクトである必要があります。")
            continue

        line_no = sp.get("line")
        start = sp.get("start")
        end = sp.get("end")
        cat = sp.get("cat")

        if not (is_strict_int(line_no) and is_strict_int(start) and is_strict_int(end)):
            errors.append(
                f"[{aa_id}] spans[{idx}] の line/start/end は整数である必要があります: {sp}"
            )
            continue

        if cat not in VALID_CATS:
            errors.append(
                f"[{aa_id}] spans[{idx}] の cat が不正です: {cat!r} (許可: {sorted(VALID_CATS)})"
            )
            continue

        if not (0 <= line_no < len(raw_lines)):
            errors.append(
                f"[{aa_id}] spans[{idx}] の line={line_no} が範囲外です (0..{len(raw_lines) - 1})"
            )
            continue

        line_len = len(raw_lines[line_no])
        if line_len == 0:
            errors.append(
                f"[{aa_id}] spans[{idx}] の line={line_no} は空行のため範囲指定できません。"
            )
            continue

        if not (0 <= start <= end < line_len):
            errors.append(
                f"[{aa_id}] spans[{idx}] (L{line_no:02d}) の範囲 [{start}, {end}] が不正です "
                f"(有効列: 0..{line_len - 1}、0始まり両端含む閉区間)"
            )
            continue

        for col in range(start, end + 1):
            ch = raw_lines[line_no][col]
            if is_blank_char(ch):
                continue
            prev_idx = assigned_span_idx[line_no][col]
            if prev_idx != -1:
                prev_cat = char_labels[line_no][col]
                errors.append(
                    f"[{aa_id}] L{line_no:02d} 列{col} 文字'{ch}' に対して span が重複しています "
                    f"(先行 spans[{prev_idx}]='{prev_cat}', 後続 spans[{idx}]='{cat}')"
                )
            else:
                assigned_span_idx[line_no][col] = idx
                char_labels[line_no][col] = cat

    # カバー率集計と未分類文字の抽出
    labeled_non_blank = 0
    missing_line_samples: List[str] = []
    for r, line in enumerate(raw_lines):
        row_missing: List[str] = []
        for c, ch in enumerate(line):
            if is_blank_char(ch):
                continue
            if char_labels[r][c]:
                labeled_non_blank += 1
            else:
                row_missing.append(f"{c}:{ch}")
        if row_missing and len(missing_line_samples) < 10:
            sample_str = " ".join(row_missing[:12])
            if len(row_missing) > 12:
                sample_str += f" ...(+{len(row_missing) - 12})"
            missing_line_samples.append(f"  L{r:02d}: {sample_str}")

    coverage = (labeled_non_blank / non_blank_total) if non_blank_total > 0 else 1.0
    if coverage < min_coverage:
        detail = "\n".join(missing_line_samples)
        errors.append(
            f"[{aa_id}] カバー率不足: {coverage:.1%} ({labeled_non_blank}/{non_blank_total}) "
            f"< 基準 {min_coverage:.0%}\n未分類文字サンプル:\n{detail}"
        )

    # teacher data 等で未分類非空白を "ignore" で確定させた配列も作成
    final_labels: List[List[str]] = []
    for r, row in enumerate(char_labels):
        final_labels.append([lbl if lbl else "ignore" for lbl in row])

    verified_record = {
        "id": aa_id,
        "inbox_data": inbox_data,
        "out_data": out_data,
        "char_labels": final_labels,
        "coverage": coverage,
        "non_blank_total": non_blank_total,
        "labeled_non_blank": labeled_non_blank,
    }
    return errors, verified_record


def validate_batch(
    root_dir: Path,
    batch_id: str,
    min_coverage: float = 0.85,
) -> Tuple[bool, List[Dict[str, Any]], List[str]]:
    """指定バッチ全体を検証し、(合格フラグ, 検証済みデータ一覧, エラー一覧) を返す"""
    inbox_dir = root_dir / "inbox" / batch_id
    outbox_dir = root_dir / "outbox" / batch_id
    manifest_path = inbox_dir / "manifest.json"

    if not manifest_path.exists():
        return False, [], [f"manifest.json が見つかりません: {manifest_path}"]

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as e:
        return False, [], [f"manifest.json の読み込みに失敗しました: {e}"]

    items = manifest.get("items", [])
    if not items:
        return False, [], [f"manifest.json の items が空です: {manifest_path}"]

    all_errors: List[str] = []
    verified_items: List[Dict[str, Any]] = []

    for meta in items:
        errs, rec = validate_single_item(meta, inbox_dir, outbox_dir, min_coverage)
        all_errors.extend(errs)
        if not errs and rec:
            verified_items.append(rec)

    ok = len(all_errors) == 0 and len(verified_items) == len(items)
    return ok, verified_items, all_errors


def main() -> int:
    parser = argparse.ArgumentParser(
        description="outbox/<batch_id>/*_labels.json の書式・座標・カバー率を検証する"
    )
    parser.add_argument("--batch", required=True, help="検証対象のバッチID（例: batch_001）")
    parser.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parent),
        help="montage_pipeline ルートディレクトリ（既定: 本スクリプトの親ディレクトリ）",
    )
    parser.add_argument(
        "--min-coverage",
        type=float,
        default=0.85,
        help="非空白文字の最小カバー率（既定: 0.85）",
    )
    args = parser.parse_args()

    root_dir = Path(args.root)
    ok, verified_items, errors = validate_batch(root_dir, args.batch, args.min_coverage)

    if errors:
        print(f"[FAIL] batch={args.batch}: {len(errors)} 件のエラーが見つかりました。", file=sys.stderr)
        for err in errors:
            print(err, file=sys.stderr)
        return 1

    avg_cov = (
        sum(x["coverage"] for x in verified_items) / len(verified_items)
        if verified_items
        else 0.0
    )
    print(
        f"[PASS] batch={args.batch}: 全 {len(verified_items)} 件が検証に合格しました "
        f"(平均カバー率: {avg_cov:.1%})。"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
