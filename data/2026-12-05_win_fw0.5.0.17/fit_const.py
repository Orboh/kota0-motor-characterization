"""check_const_torque の CSV から、一定区間（最初の 30 ms を除く）の加速度を直線当てはめで出す。"""
import csv, sys
import numpy as np

for path in sys.argv[1:]:
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    print("==", path)
    for r in sorted({int(x["Run"]) for x in rows}):
        c = [x for x in rows if int(x["Run"]) == r and x["Phase"] == "const"]
        if not c:
            print(f"run {r}: 一定区間なし（キックで回り出さなかった）")
            continue
        t = np.array([float(x["t_s"]) for x in c])
        v = np.array([float(x["Vel_rad_s"]) for x in c])
        m = t >= t[0] + 0.03
        a = np.polyfit(t[m], v[m], 1)[0] if m.sum() >= 2 else float("nan")
        def mean(col):
            vals = [float(x[col]) for x, k in zip(c, m) if k and x.get(col) not in ("", None)]
            return np.mean(vals) if vals else float("nan")
        print(f"run {r} cmd {c[0]['Level_Nm']:>5s}: n={m.sum():2d} accel={a:6.1f} rad/s2  "
              f"torque(motor)={mean('TorqueMIT_Nm'):.3f} N.m  iqf={mean('Iq_A'):.3f} A")
