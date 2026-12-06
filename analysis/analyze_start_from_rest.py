#!/usr/bin/env python3
"""試験 B の CSV（check_start_from_rest.py）を解析する。

drive の区間を、隣り合う 2 点ごとに「加速度 = 速さの差 ÷ 時間」にし、その 2 点の |速さ| の平均で
0〜0.1・0.1〜0.3・0.3〜0.7・0.7〜1.5・1.5〜3・3 以上 rad/s に分ける。
指令ごと・向きごとに、各区間の 加速度・返すトルク・iqf の中央値（向きをそろえて正にした値）と点の数を出す。
最初の点（指令を変えた直後）も含む。

    .venv\\Scripts\\python.exe analysis\\analyze_start_from_rest.py data\\...\\startB_id2_noiq.csv
"""
from __future__ import annotations

import csv
import sys
from collections import defaultdict

import numpy as np

BINS = [(0, 0.1), (0.1, 0.3), (0.3, 0.7), (0.7, 1.5), (1.5, 3.0), (3.0, 99)]


def main(paths):
    for path in paths:
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        has_iq = any(r["Iq_A"] for r in rows)
        runs = defaultdict(list)
        for r in rows:
            runs[int(r["Run"])].append(r)
        acc = defaultdict(list); tq = defaultdict(list); iq = defaultdict(list)
        for rr in runs.values():
            d = [r for r in rr if r["Phase"] == "drive"]
            if len(d) < 2:
                continue
            c = float(d[0]["Level_Nm"]); s = int(d[0]["Sign"])
            t = np.array([float(r["t_s"]) for r in d])
            v = np.array([float(r["Vel_rad_s"]) for r in d]) * s
            q = np.array([float(r["TorqueMIT_Nm"]) for r in d]) * s
            i = np.array([float(r["Iq_A"]) if r["Iq_A"] else np.nan for r in d]) * s
            for k in range(len(d) - 1):
                vm = abs((v[k] + v[k + 1]) / 2)
                b = next(j for j, (lo, hi) in enumerate(BINS) if lo <= vm < hi)
                acc[(c, s, b)].append((v[k + 1] - v[k]) / (t[k + 1] - t[k]))
            for k in range(len(d)):
                b = next(j for j, (lo, hi) in enumerate(BINS) if lo <= abs(v[k]) < hi)
                tq[(c, s, b)].append(q[k]); iq[(c, s, b)].append(i[k])
        print("==", path)
        hdr = "  指令  向き | " + " | ".join(f"{lo}〜{hi if hi < 99 else ''} rad/s" for lo, hi in BINS)
        print(hdr)
        for c in sorted({k[0] for k in acc}):
            for s in (+1, -1):
                cells = []
                for b in range(len(BINS)):
                    a_ = acc.get((c, s, b), []); q_ = tq.get((c, s, b), []); i_ = iq.get((c, s, b), [])
                    if not a_ and not q_:
                        cells.append("—")
                        continue
                    am = f"{np.median(a_):.0f}" if a_ else "—"
                    qm = f"{np.median(q_):.3f}" if q_ else "—"
                    im = f"{np.nanmedian(i_):.3f}" if has_iq and i_ else "—"
                    cells.append(f"a {am} / τ {qm} / iq {im} (n {len(a_)})")
                print(f"  {c:.1f} {'+' if s > 0 else '-'}  | " + " | ".join(cells))


if __name__ == "__main__":
    main(sys.argv[1:])
