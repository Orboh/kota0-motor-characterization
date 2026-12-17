#!/usr/bin/env python3
"""PR の見張り（Orboh 共通。正本は Orboh/claude-plugins の plugins/orboh-dev/ci/。各リポジトリの .github/scripts/ に同じものを置く）

止めること（2026-12-17 上田の決定。kota0-design-plan・kota0-sim で起きたことの再発防止）
  A. PR の行き先が既定のブランチ（main）でない → 積み重ねの PR は作らない
  B. 番号の重なり（今の main と比べる）
     - 実験の番号: Markdown の見出し「### E113 …」を足したのに、main の同じファイルに同じ番号の別の見出しがある
     - 版の番号: 文書の頭の「版: v0.25」を main より小さくした・変更の記録の表に足した行の版が、main の別の行と同じ

使い方（GitHub Actions から）:
    python3 .github/scripts/pr_guard.py --base-ref main --default main --main-ref origin/main
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

HEADING_E = re.compile(r"^#{1,6}\s+(E\d+[a-z]?)(?=[\s:：（(])")
HEADER_VER = re.compile(r"版[:：]\s*\**v(\d+(?:\.\d+)*)([a-z]*)")
ROW_VER = re.compile(r"^\|\s*\d{4}-\d{2}-\d{2}[^|]*\|\s*\**v(\d+(?:\.\d+)*[a-z]*)\**\s*\|")


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"git {' '.join(args)} に失敗: {r.stderr.strip()}")
    return r.stdout


def show(ref: str, path: str) -> str | None:
    r = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def added_lines(fork: str, path: str) -> list[str]:
    out = git("diff", "--unified=0", fork, "HEAD", "--", path)
    return [l[1:] for l in out.splitlines() if l.startswith("+") and not l.startswith("+++")]


def ver_key(v: str) -> tuple:
    m = re.match(r"(\d+(?:\.\d+)*)([a-z]*)", v)
    nums = tuple(int(x) for x in m.group(1).split(".")) if m else (0,)
    return nums + ((m.group(2) if m else ""),)


def check_file(path: str, fork: str, main_ref: str) -> list[str]:
    errs: list[str] = []
    head = show("HEAD", path)
    main = show(main_ref, path)
    if head is None or main is None:
        return errs
    added = added_lines(fork, path)
    fork_text = show(fork, path) or ""
    main_lines = main.splitlines()

    # 実験の番号
    main_heads = {}
    for l in main_lines:
        m = HEADING_E.match(l)
        if m:
            main_heads.setdefault(m.group(1), set()).add(l.strip())
    for l in added:
        m = HEADING_E.match(l)
        if m and m.group(1) in main_heads and l.strip() not in main_heads[m.group(1)]:
            other = sorted(main_heads[m.group(1)])[0]
            errs.append(f"{path}: 実験の番号 {m.group(1)} は main で別の実験に使われています\n"
                        f"    この PR: {l.strip()[:90]}\n    main   : {other[:90]}\n"
                        f"    → main の最後の番号の次を使ってください")

    # 文書の頭の版
    hm, mm = HEADER_VER.search(head[:2000]), HEADER_VER.search(main[:2000])
    if hm and mm:
        hv, mv = hm.group(1) + hm.group(2), mm.group(1) + mm.group(2)
        if hv != mv and ver_key(hv) < ver_key(mv):
            errs.append(f"{path}: 版 v{hv} が main の v{mv} より小さくなっています（main で先に版が進んだ）。main を取り込み、版を付け直してください")

    # 変更の記録の表の版
    main_rows = {}
    for l in main_lines:
        m = ROW_VER.match(l)
        if m:
            main_rows.setdefault(m.group(1), set()).add(l.strip())
    for l in added:
        m = ROW_VER.match(l)
        if m and m.group(1) in main_rows and l.strip() not in main_rows[m.group(1)]:
            # 分かれた後に main に入った行と同じ版なら重なり。分かれる前からある行をこの PR で書き直したのは重なりではない
            if any(r not in fork_text for r in main_rows[m.group(1)]) or any(r in head for r in main_rows[m.group(1)]):
                errs.append(f"{path}: 変更の記録の版 v{m.group(1)} が main の別の行と重なっています\n"
                            f"    この PR: {l.strip()[:90]}\n    main   : {sorted(main_rows[m.group(1)])[0][:90]}\n"
                            f"    → main を取り込み、この PR の行を main の最後の版の次に付け直してください")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-ref", required=True, help="PR の行き先のブランチ")
    ap.add_argument("--default", required=True, help="リポジトリの既定のブランチ")
    ap.add_argument("--main-ref", required=True, help="比べる相手（例: origin/main）")
    a = ap.parse_args()

    errs: list[str] = []
    if a.base_ref != a.default:
        errs.append(f"PR の行き先が {a.base_ref} になっています。行き先は {a.default} にしてください"
                    f"（PR を積み重ねない。前の PR をマージしてから、{a.default} から始める）")

    fork = git("merge-base", a.main_ref, "HEAD").strip()
    changed = git("diff", "--name-only", "--diff-filter=AM", fork, "HEAD").splitlines()
    for path in changed:
        if path.endswith(".md"):
            errs += check_file(path, fork, a.main_ref)

    if errs:
        print("PR の見張りで止めました:\n")
        print("\n\n".join("- " + e for e in errs))
        return 1
    print(f"OK（行き先 {a.base_ref}・Markdown {sum(p.endswith('.md') for p in changed)} 本の番号を確かめた）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
