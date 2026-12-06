#!/usr/bin/env python3
"""check_const_torque.py の CSV（--log-iq）を、速さの区間ごとに「返すトルク ÷ 指令」「iqf × Kt ÷ 指令」と加速度で表にする。

最高速度（電圧の上限）に近いところは電流が流れなくなるので、それより下の区間だけで比べるために使う。
kick と const の両方の区間を使う（指令はその点の Cmd_Nm）。加速度は隣り合う点の差から出し、区間ごとの中央値。

    .venv\\Scripts\\python.exe analysis\\analyze_ratio_by_speed.py --kt 1.53 data\\...\\rs03_mit.csv
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict

import numpy as np

BINS = [(0, 0.1), (0.1, 1), (1, 3), (3, 6), (6, 9), (9, 99)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kt", type=float, required=True, help="トルク定数 N·m/A（表の Kt_Nm/Amp）")
    ap.add_argument("paths", nargs="+")
    a = ap.parse_args()
    for path in a.paths:
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        tq = defaultdict(list); iq = defaultdict(list); acc = defaultdict(list)
        runs = defaultdict(list)
        for r in rows:
            if r["Phase"] in ("kick", "const"):
                runs[int(r["Run"])].append(r)
        for rr in runs.values():
            for k, r in enumerate(rr):
                cmd = float(r["Cmd_Nm"])
                if cmd <= 0:
                    continue
                v = abs(float(r["Vel_rad_s"]))
                b = next(j for j, (lo, hi) in enumerate(BINS) if lo <= v < hi)
                if r["TorqueMIT_Nm"]:
                    tq[(cmd, b)].append(float(r["TorqueMIT_Nm"]) / cmd)
                if r.get("Iq_A"):
                    iq[(cmd, b)].append(float(r["Iq_A"]) * a.kt / cmd)
                if k + 1 < len(rr) and rr[k + 1]["Cmd_Nm"] == r["Cmd_Nm"]:
                    dt = float(rr[k + 1]["t_s"]) - float(r["t_s"])
                    if dt > 0:
                        acc[(cmd, b)].append((float(rr[k + 1]["Vel_rad_s"]) - float(r["Vel_rad_s"])) / dt)
        print("==", path)
        print("  指令 | " + " | ".join(f"{lo}〜{hi if hi < 99 else ''} rad/s" for lo, hi in BINS))
        for cmd in sorted({k[0] for k in tq}):
            cells = []
            for b in range(len(BINS)):
                t_ = tq.get((cmd, b), []); i_ = iq.get((cmd, b), []); a_ = acc.get((cmd, b), [])
                if not t_:
                    cells.append("—")
                    continue
                cells.append(f"τ比 {np.median(t_):.2f} / iq比 {np.median(i_):.2f} / a {np.median(a_):.0f} (n {len(t_)})")
            print(f"  {cmd:.2f} | " + " | ".join(cells))


if __name__ == "__main__":
    main()
