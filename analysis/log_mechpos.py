#!/usr/bin/env python3
"""
脱力のまま（Enable しない）、出力軸の角度 MechPos（0x7019）と速さ MechVel（0x701A）を読み続けて記録する。
手で出力軸を回してもらい、1 回転で角度がいくつ増えるか・重いところがどの角度かを見る。
指示: docs/Windows作業の指示_予約の値を説明書に合わせる.md の R6。

    (リポジトリ直下から)
    .venv\\Scripts\\python.exe analysis\\log_mechpos.py --port COM4 --id 2 --duration 40 --out data\\...\\hand_turn.csv
読み出しだけ。最後に開始からの角度の変化（rad と回転数）を表示する。
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "handover" / "rs05-motor-identification"))
from robstride_dynamics import Motor, ParameterType as P  # noqa: E402
from robstride_usbcan import RobstrideBusWin  # noqa: E402

M = "m"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM4")
    ap.add_argument("--id", type=int, default=2)
    ap.add_argument("--duration", type=float, default=40.0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model="rs-05")})
    bus.connect()  # ping だけ。Enable はしない
    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["t_s", "MechPos_rad", "MechVel_rad_s"])
            t0 = time.perf_counter()
            pos0 = None
            last_print = -1.0
            print(f"読み始めました（{a.duration:.0f} 秒）。出力軸を手でゆっくり回してください。", flush=True)
            while True:
                t = time.perf_counter() - t0
                if t > a.duration:
                    break
                pos = float(bus.read(M, P.MECHANICAL_POSITION))
                vel = float(bus.read(M, P.MECHANICAL_VELOCITY))
                pos0 = pos if pos0 is None else pos0
                w.writerow([f"{t:.3f}", f"{pos:.5f}", f"{vel:.5f}"])
                if t - last_print >= 1.0:
                    d = pos - pos0
                    print(f"  {t:5.1f} 秒  角度 {pos:+9.3f} rad  開始から {d:+8.3f} rad（{d / (2 * math.pi):+.3f} 回転）  速さ {vel:+.2f}",
                          flush=True)
                    last_print = t
        d = pos - pos0
        print(f"\n開始 {pos0:+.4f} rad → 最後 {pos:+.4f} rad：変化 {d:+.4f} rad = {d / (2 * math.pi):+.4f} 回転（2π で割った値）")
    finally:
        bus.disconnect(disable_torque=False)
    print("記録:", out)


if __name__ == "__main__":
    main()
