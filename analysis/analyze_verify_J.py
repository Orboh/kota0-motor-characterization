#!/usr/bin/env python3
"""verify_comp.py（analysis/verify_comp_J.py 経由）の CSV を解析する。
指示: docs/Windows作業の指示_Jを変えて補正式で回す.md の 3.2。

回ごと・区間ごとに:
  加速  最初の 50 ms を除いた速さの直線当てはめの傾き（実際の加速度）・区間の終わりの速さ
  一定  平均の速さ・速さの傾き（ずれ）
  減速  速さの傾き（実際の減速度）
  脱力  |速さ| が 3 rad/s 以上の部分の傾き
  各区間の Cmd_Nm と TorqueMIT_Nm の平均
速さは Vel_rad_s（パラメーターの読み）を使う。逆の向き（--direction neg）でも比べやすいよう、
目標の向き（Wref の符号）をかけて正にそろえた値を出す。目標と実際の速さを重ねたグラフ（PNG）も書く。

    .venv\\Scripts\\python.exe analysis\\analyze_verify_J.py data\\...\\J0095_pos.csv [...]
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np


def fit(t, v):
    return np.polyfit(t, v, 1)[0] if len(t) >= 3 else float("nan")


def main(paths):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Yu Gothic", "Meiryo", "sans-serif"]
    for path in paths:
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        if not rows:
            continue
        print(f"== {path}")
        print("  回 | 加速: 目標 / 実際 [rad/s²]・終わりの速さ | 一定: 平均の速さ・ずれ [rad/s²] | 減速: 目標 / 実際 [rad/s²] | 脱力 [rad/s²]"
              " | 指令の平均 加速/一定/減速 [N·m] | 返すトルクの平均 加速/一定/減速 [N·m]")
        fig, ax = plt.subplots(figsize=(9, 5))
        for trial in sorted({r["Trial"] for r in rows}, key=int):
            R = [r for r in rows if r["Trial"] == trial]
            wr = [float(r["Wref_rad_s"]) for r in R if r["Wref_rad_s"] not in ("", None) and abs(float(r["Wref_rad_s"])) > 0.5]
            s = 1.0 if not wr or wr[0] > 0 else -1.0

            def col(name, ph):
                return np.array([float(r[name]) for r in R if r["Phase"] == ph and r[name] not in ("", None)])

            ta, va = col("t_s", "accel"), col("Vel_rad_s", "accel") * s
            m = ta >= (ta[0] + 0.05) if len(ta) else ta
            acc = fit(ta[m], va[m]) if len(ta) else float("nan")
            v_end = va[-1] if len(va) else float("nan")
            aref = abs(col("Wdot_ref", "accel")[0]) if len(col("Wdot_ref", "accel")) else float("nan")
            th, vh = col("t_s", "hold"), col("Vel_rad_s", "hold") * s
            drift = fit(th, vh)
            td, vd = col("t_s", "decel"), col("Vel_rad_s", "decel") * s
            dec = fit(td, vd)
            tc, vc = col("t_s", "coast"), col("Vel_rad_s", "coast") * s
            mc = vc >= 3.0
            coast = fit(tc[mc], vc[mc]) if mc.sum() >= 3 else float("nan")

            def mean(name, ph):
                x = col(name, ph) * s
                return x.mean() if len(x) else float("nan")

            print(f"  {trial:>2} | {aref:5.1f} / {acc:6.1f}・{v_end:5.2f} | {vh.mean() if len(vh) else float('nan'):5.2f}・{drift:+6.2f} | "
                  f"{-aref:6.1f} / {dec:6.1f} | {coast:6.1f} | {mean('Cmd_Nm', 'accel'):+.3f}/{mean('Cmd_Nm', 'hold'):+.3f}/{mean('Cmd_Nm', 'decel'):+.3f}"
                  f" | {mean('TorqueMIT_Nm', 'accel'):+.3f}/{mean('TorqueMIT_Nm', 'hold'):+.3f}/{mean('TorqueMIT_Nm', 'decel'):+.3f}")
            ph = ("accel", "hold", "decel")
            tt = np.array([float(r["t_s"]) for r in R if r["Phase"] in ph])
            rr = np.array([float(r["Wref_rad_s"]) for r in R if r["Phase"] in ph])
            vv = np.array([float(r["Vel_rad_s"]) for r in R if r["Phase"] in ph])
            ax.plot(tt, rr, color="#888888", ls="--", lw=1, label="目標の速さ" if trial == "1" else None)
            ax.plot(np.concatenate([tt, tc]), np.concatenate([vv, col("Vel_rad_s", "coast")]), lw=1.3, label=f"実際 {trial} 回目")
        ax.set_xlabel("時間 [s]")
        ax.set_ylabel("角速度 [rad/s]")
        ax.set_title(Path(path).stem)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=9)
        fig.tight_layout()
        out = Path(path).with_name(Path(path).stem + "_vs_ref.png")
        fig.savefig(out, dpi=110)
        plt.close(fig)
        print(f"  グラフ: {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
