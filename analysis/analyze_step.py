#!/usr/bin/env python3
r"""check_sine_step.py --mode step の CSV を解析する。
区間ごとに: 記録の間隔・返すトルクの推移（最初の数点）・ステップ中の平均・速さの直線当てはめの傾き（加速度）・
終わりの速さ・見かけの J（(指令 − 摩擦 0.033) ÷ 加速度）・0 にした後の減速度。グラフ（PNG）も書く。

    .venv\Scripts\python.exe analysis\analyze_step.py data\...\step.csv
"""
from __future__ import annotations
import csv, sys
from pathlib import Path
import numpy as np

FRICTION = 0.033


def main(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    segs = list(dict.fromkeys(r["Segment"] for r in rows))
    fig, axs = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    for s in segs:
        R = [r for r in rows if r["Segment"] == s]
        t = np.array([float(r["t_s"]) for r in R]); c = np.array([float(r["Cmd_Nm"]) for r in R])
        v = np.array([float(r["Vel_rad_s"]) for r in R]); q = np.array([float(r["TorqueMIT_Nm"]) for r in R])
        tm = np.array([float(r["Time_ms"]) for r in R]) / 1000
        dt = np.median(np.diff(t)) if len(t) > 1 else float("nan")
        if s.endswith("_zero"):
            m = np.abs(v) >= 0.5
            dec = np.polyfit(t[m], v[m], 1)[0] if m.sum() >= 3 else float("nan")
            print(f"  {s:20s} {len(t):3d} 点 間隔 {dt*1000:4.1f} ms  指令 0  速さ {v[0]:+6.2f} → {v[-1]:+6.2f}  |速さ|≥0.5 の傾き {dec:+6.1f} rad/s²"
                  f"  返すトルク 最初 5 点 {np.round(q[:5], 3).tolist()}")
        else:
            sg = np.sign(c[0])
            m = t >= 0.05
            acc = np.polyfit(t[m], v[m], 1)[0] if m.sum() >= 3 else float("nan")
            Japp = (abs(c[0]) - FRICTION) / abs(acc) if acc else float("nan")
            print(f"  {s:20s} {len(t):3d} 点 間隔 {dt*1000:4.1f} ms  指令 {c[0]:+.3f}  返すトルク平均 {q.mean():+.3f}"
                  f"（50 ms 以降 {q[m].mean():+.3f}、÷指令 {q[m].mean()/c[0]:.2f}）  加速度 {acc:+6.1f} rad/s²  終わりの速さ {v[-1]:+6.2f}"
                  f"  見かけの J {Japp:.4f}")
            print(f"      最初 6 点  t {np.round(t[:6], 3).tolist()}\n                 返すトルク {np.round(q[:6], 3).tolist()}\n                 速さ {np.round(v[:6], 2).tolist()}")
        axs[0].step(tm, c, where="post", color="#888888", lw=1)
        axs[0].plot(tm, q, ".-", lw=1, ms=3, color="C0")
        axs[1].plot(tm, v, ".-", lw=1, ms=3, color="C1")
    axs[0].set_ylabel("トルク [N·m]（灰: 指令、青: 返すトルク）"); axs[1].set_ylabel("速さ [rad/s]"); axs[1].set_xlabel("時間 [s]")
    for ax in axs: ax.grid(alpha=0.3)
    axs[0].set_title(Path(path).stem)
    fig.tight_layout(); out = Path(path).with_suffix(".png"); fig.savefig(out, dpi=110); print(f"  グラフ: {out}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
