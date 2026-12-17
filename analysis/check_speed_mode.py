#!/usr/bin/env python3
"""
速度モード（run_mode 2）で、回っているときにモーターが電流を流せるかを確かめる（無負荷）。

MIT モード・電流モードでは、回っている間、モーターが指令より小さいトルク・電流しか出さない
（data/2026-12-02_mac/README.md）。速度モードで大きい加速を指令し、iqf が指令のトルク相当まで
上がるかを見る。上がるなら、電流の制御そのものは回っていても動く。

    .venv/bin/python tools/run_mac.py ../../analysis/check_speed_mode.py --port /dev/cu.wchusbserial110 --id 2
（tools/run_mac.py は handover のフォルダを基準に探すので、相対パスで渡す）
"""
from __future__ import annotations

import argparse
import csv
import time
from datetime import datetime

from robstride_dynamics import Motor, ParameterType as P
from robstride_usbcan import RobstrideBusWin


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="/dev/cu.wchusbserial110")
    ap.add_argument("--id", type=int, default=2)
    ap.add_argument("--speed", type=float, default=10.0, help="目標の速さ rad/s（上限 10）")
    ap.add_argument("--accs", default="10,50,100", help="加速度の設定 rad/s²（カンマ区切り）")
    ap.add_argument("--cur-limit", type=float, default=1.0, help="limit_cur A")
    ap.add_argument("--out", default=datetime.now().strftime("spd_%Y%m%d_%H%M%S.csv"))
    a = ap.parse_args()
    speed = min(a.speed, 10.0)

    bus = RobstrideBusWin(a.port, {"m": Motor(id=a.id, model="rs-05")})
    bus.connect()
    try:
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Run", "Acc_set", "Phase", "t_s", "Vel_rad_s", "Iq_A"])
            for run, acc in enumerate(float(x) for x in a.accs.split(",")):
                bus.disable("m")
                bus.write("m", P.MODE, 2)
                bus.enable("m")
                bus.write("m", P.CURRENT_LIMIT, a.cur_limit)
                bus.write("m", P.VEL_ACCELERATION_TARGET, acc)
                t0 = time.perf_counter()
                bus.write("m", P.VELOCITY_TARGET, speed)
                phase = "up"
                while True:
                    now = time.perf_counter() - t0
                    if phase == "up" and now > max(1.5, speed / acc + 0.8):
                        bus.write("m", P.VELOCITY_TARGET, 0.0)
                        phase, t_dn = "down", now
                    if phase == "down" and now - t_dn > max(1.5, speed / acc + 0.8):
                        break
                    v = bus.read("m", P.MECHANICAL_VELOCITY)
                    iq = bus.read("m", P.IQ_FILTERED)
                    w.writerow([run + 1, acc, phase, f"{time.perf_counter() - t0:.4f}", f"{v:.5f}", f"{iq:.4f}"])
                    if abs(v) > 16:
                        raise RuntimeError(f"速度超過 {v:.2f}")
                bus.disable("m")
                print(f"  {run + 1}: 加速度の設定 {acc} rad/s² 終了", flush=True)
                time.sleep(1.0)
    finally:
        bus.disconnect(disable_torque=True)
    print("記録:", a.out)


if __name__ == "__main__":
    main()
