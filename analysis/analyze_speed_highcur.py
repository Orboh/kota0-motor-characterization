#!/usr/bin/env python3
"""試験 A の CSV（check_speed_highcur.py）を解析する。

区間ごと（0→+S、+S→−S、−S→+S、+S→0）に、速さが目標の 10%〜90% を通る間の
平均の加速度、その間の iqf の中央値・最大値、iqf から出すトルク（× Kt）と、
J = (iqf × Kt − 摩擦) ÷ |加速度| を表にする。

    .venv\\Scripts\\python.exe analysis\\analyze_speed_highcur.py data\\...\\spdA_id2_cur2.csv
"""
from __future__ import annotations

import csv
import sys

import numpy as np

KT = 0.68      # N·m/A（パラメーター表 Kt_Nm/Amp）
FRIC = 0.033   # N·m（MIT 試験の直線の切片）


def main(paths):
    for path in paths:
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        print("==", path)
        dts = np.array([float(r["dt_ms"]) for r in rows])
        print(f"  読み出しの間隔: 中央値 {np.median(dts):.1f} ms（最小 {dts.min():.1f}、最大 {dts.max():.1f}）")
        for run in sorted({int(r["Run"]) for r in rows}):
            rr = [r for r in rows if int(r["Run"]) == run]
            acc_set = rr[0]["Acc_set"]
            for seg in sorted({int(r["Seg"]) for r in rr}):
                s = [r for r in rr if int(r["Seg"]) == seg]
                prev = [r for r in rr if int(r["Seg"]) == seg - 1]
                v0 = float(prev[-1]["Vel_rad_s"]) if prev else 0.0
                tgt = float(s[0]["Target_rad_s"])
                if abs(tgt - v0) < 2:
                    continue
                t = np.array([float(r["t_s"]) for r in s])
                v = np.array([float(r["Vel_rad_s"]) for r in s])
                iq = np.array([float(r["Iq_A"]) if r["Iq_A"] else np.nan for r in s])
                lo, hi = v0 + 0.1 * (tgt - v0), v0 + 0.9 * (tgt - v0)
                inside = (v - lo) * (v - hi) <= 0
                idx = np.where(inside)[0]
                if len(idx) < 2:
                    print(f"  run {run} acc_set {acc_set} seg {seg} ({v0:+.1f}→{tgt:+.1f}): 10〜90% の点が {len(idx)} 個しかない。"
                          f" iqf 最大 {np.nanmax(np.abs(iq)):.3f} A")
                    continue
                i0, i1 = idx[0], idx[-1]
                acc = (v[i1] - v[i0]) / (t[i1] - t[i0])
                iq_in = np.abs(iq[i0:i1 + 1])
                iqm = np.nanmedian(iq_in)
                tq = iqm * KT
                J = (tq - FRIC) / abs(acc) if abs(acc) > 0 else np.nan
                print(f"  run {run} acc_set {acc_set:>6s} seg {seg} ({v0:+.1f}→{tgt:+.1f}): 点 {i1 - i0 + 1}、"
                      f"加速度 {acc:+7.0f} rad/s²、iqf 中央値 {iqm:.3f} A（最大 {np.nanmax(np.abs(iq)):.3f}）、"
                      f"iqf×Kt {tq:.3f} N·m、J = (iqf×Kt − {FRIC}) ÷ |加速度| = {J:.5f}")


if __name__ == "__main__":
    main(sys.argv[1:])
