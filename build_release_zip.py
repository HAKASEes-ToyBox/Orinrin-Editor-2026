#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GitHub Releases 用のクリーン配布 ZIP を生成するスクリプト。
個人設定（Utuho.ini）・お気に入りDB（Favorite.qmt）・バックアップ・ビルド中間生成物・
テスト動画が1件も混入しないこと、また同梱プリセット INI（Satori.ini / Koisi.ini）に
個人パスが含まれないことを機械検証してから出力する。
"""

import argparse
import re
import sys
import zipfile
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_OUT_DIR = REPO_ROOT / "release_packages"
DEFAULT_ZIP_NAME = "OrinrinEditor_2026_Christmas_Win32.zip"
TOP_DIR = "OrinrinEditor_2026"

FORBIDDEN_SUBSTRINGS = (
    "utuho.ini",
    "favorite.qmt",
    "backup/",
    "backup\\",
)
FORBIDDEN_EXTS = (".obj", ".pdb", ".pch", ".iobj", ".ipdb", ".res", ".recipe", ".tlog", ".mp4")

AST_DICTS = ("ひらがな.ast", "カタカナ.ast", "数字.ast", "アルファベット.ast")
PRESET_INIS = ("Satori.ini", "Koisi.ini")
PRESET_MONTAGE_PARTS = ("manpu.ast", "fukidashi.ast")
RE_ABS_PATH = re.compile(r"(?<![\\A-Za-z0-9])[A-Za-z]:\\")
FORBIDDEN_INI_TERMS = ("\\users\\", "\\desktop\\", "\\documents\\", "デスクトップ")

MONTAGE_PARTS_README = """\
Orinrin Editor 2026 - MontageParts フォルダについて
====================================================

このフォルダには、AAモンタージュ機能で使用するパーツファイル（*.ast）が保存されます。

■ 初期状態について
標準プリセットとして以下の汎用パーツ（計944種類）を最初から同梱しています。
  manpu.ast     : 漫符（651パーツ / 専用「漫符」タブ）
  fukidashi.ast : 吹き出し（293パーツ / 専用「吹き出し」タブ）

※ キャラクター由来パーツ（顔・目・口・鼻・髪・服装＋肌・その他）は
   著作権・利用規約への配慮のため初期状態では空にしています。
   以下の方法で自由に追加・収集できます。

1. エディタ本体から手動登録（おすすめ・オフライン完結）
   - メニューまたは右クリックで「部分抽出モード」（ブラシ選択）を使い、
     登録したいパーツをなぞって選択します。
   - 右クリック「選択範囲をAAモンタージュへ登録」を選ぶと、
     カテゴリと向きを指定して本フォルダ内の対応する .ast ファイルへ保存されます。

2. パーツ収集支援ツール（ソースリポジトリ同梱の montage_pipeline/）
   - ソース版リポジトリに同梱されている `AAモンタージュ量産ファクトリー.bat`
     （Python + PySide6）を使うと、手持ちの MLT/AST から半自動でパーツ収集・手動訂正が可能です。

■ 保存されるファイル名とカテゴリ
  face.ast      : 顔
  eyes.ast      : 目（左右貫通スペースがある両目素材は自動で左右分割調整に対応）
  mouth.ast     : 口
  nose.ast      : 鼻
  hair.ast      : 髪
  body.ast      : 服装＋肌
  manpu.ast     : 漫符（専用タブ / 初期同梱 651パーツ）
  fukidashi.ast : 吹き出し（専用タブ / 初期同梱 293パーツ）
  other.ast     : その他

■ メタデータ書式
  [AA][パーツ名|Cat:目|Dir:正面]
  (本文: Shift-JIS / CP932、Unicode文字は &#10進数; 数値文字参照)
"""


def _pick_existing(*candidates: Path) -> Path:
    for c in candidates:
        if c.exists() and c.is_file():
            return c
    raise FileNotFoundError(
        "必須ファイルが見つかりません: " + ", ".join(str(c) for c in candidates)
    )


def _assert_clean_preset_ini(path: Path) -> None:
    """同梱用プリセット INI（Satori.ini / Koisi.ini）に個人パスやローカル情報が無いことを検証する"""
    text = path.read_bytes().decode("cp932", errors="replace")
    abs_hits = RE_ABS_PATH.findall(text)
    if abs_hits:
        raise RuntimeError(f"プリセット INI にローカル絶対パスが検出されました ({path.name}): {abs_hits}")
    for term in FORBIDDEN_INI_TERMS:
        if term.lower() in text.lower():
            raise RuntimeError(f"プリセット INI に個人・環境固有語が検出されました ({path.name}): {term}")


def build_zip(out_zip: Path, include_montage_parts: bool = False) -> Path:
    """クリーン配布 ZIP を構築し、混入禁止ファイル検査を実施する"""
    rel_dir = REPO_ROOT / "Release"
    entries: List[Tuple[str, Path]] = []

    # 必須バイナリ & DLL
    entries.append((f"{TOP_DIR}/OrinrinEditor.exe", _pick_existing(rel_dir / "OrinrinEditor.exe")))
    entries.append((f"{TOP_DIR}/sqlite3.dll", _pick_existing(rel_dir / "sqlite3.dll", REPO_ROOT / "sqlite3.dll")))

    # プリセット INI（枠・吹き出し20種 / 文字AA辞書・ショートカット初期設定）
    for ini_name in PRESET_INIS:
        ini_path = _pick_existing(rel_dir / ini_name, REPO_ROOT / ini_name)
        _assert_clean_preset_ini(ini_path)
        entries.append((f"{TOP_DIR}/{ini_name}", ini_path))

    # 文字AA変換ボックス辞書
    for dname in AST_DICTS:
        entries.append((f"{TOP_DIR}/{dname}", _pick_existing(rel_dir / dname, REPO_ROOT / dname)))

    # 今日のヒント & ドキュメント
    entries.append((f"{TOP_DIR}/Today_Hint.txt", _pick_existing(REPO_ROOT / "Today_Hint.txt")))
    for doc_name in ("README.md", "CHANGELOG_2026.md", "LICENSE", "2024_高速化改修について.txt"):
        entries.append((f"{TOP_DIR}/{doc_name}", _pick_existing(REPO_ROOT / doc_name)))

    # 公式ユーザーマニュアル（docs/ に存在する場合に配布 ZIP 直下へ自動同梱）
    docs_dir = REPO_ROOT / "docs"
    for manual_name in ("OrinrinEditor2026_Manual.html", "OrinrinEditor2026_Manual.md"):
        manual_path = docs_dir / manual_name
        if manual_path.exists() and manual_path.is_file():
            entries.append((f"{TOP_DIR}/{manual_name}", manual_path))

    # Templates/
    tpl_dir = rel_dir / "Templates"
    if not tpl_dir.exists():
        raise FileNotFoundError(f"Templates ディレクトリが見つかりません: {tpl_dir}")
    for f in sorted(tpl_dir.iterdir()):
        if f.is_file():
            entries.append((f"{TOP_DIR}/Templates/{f.name}", f))

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for arcname, src in entries:
            zf.write(src, arcname=arcname)

        # MontageParts/README_MontageParts.txt（CP932 + CRLF でメモ帳でも確実に読める形式）
        mp_readme_bytes = MONTAGE_PARTS_README.replace("\r\n", "\n").replace("\n", "\r\n").encode("cp932")
        zf.writestr(f"{TOP_DIR}/MontageParts/README_MontageParts.txt", mp_readme_bytes)

        # 標準プリセット（漫符・吹き出し）は既定で常時同梱
        added_mp = set()
        for mp_name in PRESET_MONTAGE_PARTS:
            src_mp = _pick_existing(REPO_ROOT / "MontageParts" / mp_name, rel_dir / "MontageParts" / mp_name)
            zf.write(src_mp, arcname=f"{TOP_DIR}/MontageParts/{mp_name}")
            added_mp.add(mp_name.lower())

        if include_montage_parts:
            mp_dir = rel_dir / "MontageParts"
            if mp_dir.exists():
                for f in sorted(mp_dir.glob("*.ast")):
                    if f.name.lower() in added_mp:
                        continue
                    zf.write(f, arcname=f"{TOP_DIR}/MontageParts/{f.name}")

    # 混入禁止ファイル検査（アサーション）
    with zipfile.ZipFile(out_zip, "r") as zf:
        names = zf.namelist()
        bad: List[str] = []
        for nm in names:
            low = nm.lower()
            if any(sub in low for sub in FORBIDDEN_SUBSTRINGS):
                bad.append(nm)
            if any(low.endswith(ext) for ext in FORBIDDEN_EXTS):
                bad.append(nm)
        if bad:
            out_zip.unlink(missing_ok=True)
            raise RuntimeError(f"混入禁止ファイルが検出されたため ZIP を削除しました: {bad}")

    return out_zip


def main() -> int:
    parser = argparse.ArgumentParser(description="Orinrin Editor 2026 クリーン配布 ZIP を生成する")
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUT_DIR / DEFAULT_ZIP_NAME),
        help=f"出力 ZIP パス（既定: {DEFAULT_OUT_DIR / DEFAULT_ZIP_NAME}）",
    )
    parser.add_argument(
        "--include-montage-parts",
        action="store_true",
        help="Release/MontageParts/*.ast を同梱する（既定は空パーツ庫＋説明メモのみ）",
    )
    args = parser.parse_args()

    out_zip = build_zip(Path(args.output), include_montage_parts=args.include_montage_parts)
    with zipfile.ZipFile(out_zip, "r") as zf:
        infos = zf.infolist()
    print(
        f"[OK] クリーン配布 ZIP を生成しました: {out_zip} "
        f"({out_zip.stat().st_size:,} bytes, {len(infos)} files)"
    )
    for info in infos:
        print(f"  - {info.filename} ({info.file_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
