#!/usr/bin/env python3
r"""check_sine_step.py --mode torque-sine / comp-sine の CSV を解析する。

区間（周波数）ごとに、包絡の上げ下げの周期（最初と最後の 1 周期）を除いた部分で、
指令・返すトルク・速さ（・目標の速さ）を A sin + B cos + C で当てはめて、振幅と位相（指令に対する遅れ）を出す。
加速度は、速さの当てはめ（基本波）を微分したもの（振幅 × 2πf、位相 +90°）。
さらに、返すトルクを「k × 指令 + m × 加速度 + n × sign(速さ)」で回帰する
（m が −0.008 前後なら「指令 − 見かけの慣性 × 加速度」の仮説と合う）。グラフ（PNG）も書く。

    .venv\Scripts\python.exe analysis\analyze_sine.py data\...\torque_sine.csv [...]
"""
from __future__ import annotations
import csv, math, sys
from pathlib import Path
import numpy as np


def fit(t, x, f):
    w = 2 * math.pi * f
    X = np.column_stack([np.sin(w * t), np.cos(w * t), np.ones_like(t)])
    (a, b, c), *_ = np.linalg.lstsq(X, x, rcond=None)
    return math.hypot(a, b), math.atan2(b, a), c, X @ np.array([a, b, c])


def main(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    segs = list(dict.fromkeys(r["Segment"] for r in rows))
    print(f"== {path}")
    fig, axs = plt.subplots(len(segs), 2, figsize=(12, 2.6 * len(segs)))
    for i, s in enumerate(segs):
        f = float(s.split("_")[1].replace("Hz", ""))
        R = [r for r in rows if r["Segment"] == s]
        t = np.array([float(r["t_s"]) for r in R])
        T = t[-1]
        m = (t >= 1 / f) & (t <= T - 1 / f)
        g = lambda n: np.array([float(r[n]) for r in R])
        c, q, v = g("Cmd_Nm"), g("TorqueMIT_Nm"), g("Vel_rad_s")
        ac, pc, _, _ = fit(t[m], c[m], f)
        aq, pq, cq, _ = fit(t[m], q[m], f)
        av, pv, cv, vfit = fit(t[m], v[m], f)
        w = 2 * math.pi * f
        acc = np.gradient(vfit, t[m]) if m.sum() > 3 else vfit
        # 基本波の加速度（解析的）
        accf = av * w * np.cos(w * t[m] + pv)
        lag = lambda p: (math.degrees(pc - p) + 180) % 360 - 180
        line = (f"  {s:12s} {m.sum():3d} 点 | 指令 {ac:.3f} | 返すトルク {aq:.3f}（÷指令 {aq / ac:.2f}、遅れ {lag(pq):+5.0f}°）"
                f" | 速さ {av:5.2f} rad/s（遅れ {lag(pv):+5.0f}°、平均 {cv:+.2f}） | 加速度 {av * w:6.1f} rad/s²")
        if R[0]["Wref_rad_s"]:
            wr = g("Wref_rad_s")
            ar, pr, _, _ = fit(t[m], wr[m], f)
            line += f" | 目標の速さ {ar:5.2f}（実際 ÷ 目標 {av / ar:.2f}、遅れ {(math.degrees(pr - pv) + 180) % 360 - 180:+4.0f}°）"
        print(line)
        sg = np.sign(vfit)
        X = np.column_stack([c[m], accf, sg])
        (k, mm, n), *_ = np.linalg.lstsq(X, q[m], rcond=None)
        X2 = np.column_stack([accf, sg])
        (Jc, fc), *_ = np.linalg.lstsq(X2, c[m], rcond=None)
        (Jq, fq), *_ = np.linalg.lstsq(X2, q[m], rcond=None)
        print(f"      返すトルク ≈ {k:.2f}×指令 {mm:+.4f}×加速度 {n:+.3f}×sign(速さ)"
              f" | 指令 ≈ {Jc:.4f}×加速度 {fc:+.3f}×sign | 返すトルク ≈ {Jq:.4f}×加速度 {fq:+.3f}×sign")
        ax = axs[i, 0]
        ax.plot(t, c, color="#888888", lw=1, label="指令"); ax.plot(t, q, ".-", ms=2, lw=0.8, label="返すトルク")
        ax.set_ylabel("N·m"); ax.set_title(s, fontsize=9); ax.grid(alpha=0.3)
        ax = axs[i, 1]
        if R[0]["Wref_rad_s"]:
            ax.plot(t, g("Wref_rad_s"), "--", color="#888888", lw=1, label="目標の速さ")
        ax.plot(t, v, ".-", ms=2, lw=0.8, color="C1", label="速さ"); ax.set_ylabel("rad/s"); ax.grid(alpha=0.3)
        if i == 0:
            axs[i, 0].legend(fontsize=8); axs[i, 1].legend(fontsize=8)
    axs[-1, 0].set_xlabel("時間 [s]"); axs[-1, 1].set_xlabel("時間 [s]")
    fig.tight_layout(); out = Path(path).with_suffix(".png"); fig.savefig(out, dpi=100); print(f"  グラフ: {out}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
