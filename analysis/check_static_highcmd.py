#!/usr/bin/env python3
"""
試験 C（大きい指令）: 出力軸を固定し、MIT（kp = kd = 0）で 1.0〜5.5 N·m（ピーク）をかけて、
DYN-200 の実測・モーターが返すトルクと比べる。
handover/rs05-motor-identification/ident_part2.py と同じ測り方（同じ CSV の列）で、次だけ変えた:
  * 上限を定格 1.6 → --max-limit（既定 5.5 = ピーク）にした
  * 熱を抑えるため、保持を短く（既定 1.0 秒、後半 0.5 秒を平均）、段の間の休みを長く（既定 2.0 秒）
  * センサーの実測が --sensor-limit（既定 6.0 N·m、DYN-200 は 10 N·m 用）を超えたら中止
  * センサーの回転数の読みは当てにならない（2026-12-05 に空回りで 1805 rpm と出た）ので、止める判断にはモーターの速さだけを使う
安全: 軸が --pos-abort rad 動く・|速さ| > --vel-abort・温度 > --temp-abort で、0 N·m を送って脱力して中止。

    (リポジトリ直下から)
    .venv\\Scripts\\python.exe analysis\\check_static_highcmd.py --motor-port COM4 --sensor-port COM5 --id 2 --out data\\...\\partC_high.csv
解析は ident_part2.py の --analyze をそのまま使える（--avg 0.5 を付ける）。
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1] / "handover" / "rs05-motor-identification"
sys.path.insert(0, str(HERE))
from robstride_dynamics import Motor  # noqa: E402
from robstride_dynamics import table as rs_table  # noqa: E402
from robstride_usbcan import RobstrideBusWin  # noqa: E402
from dyn200_logger import Dyn200, ModbusError, regs_to_value  # noqa: E402
import ident_part2  # noqa: E402

PEAK_NM = 5.5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--motor-port", default="COM4")
    ap.add_argument("--sensor-port", default="COM5")
    ap.add_argument("--sensor-baud", type=int, default=19200)
    ap.add_argument("--id", type=int, default=2)
    ap.add_argument("--levels", default="1.0,1.5,2.0,2.5,3.0,3.5,4.0,4.5,5.0,5.5")
    ap.add_argument("--max-limit", type=float, default=PEAK_NM)
    ap.add_argument("--hold", type=float, default=1.0)
    ap.add_argument("--avg", type=float, default=0.5)
    ap.add_argument("--rest", type=float, default=2.0)
    ap.add_argument("--pos-abort", type=float, default=0.3)
    ap.add_argument("--vel-abort", type=float, default=1.5)
    ap.add_argument("--temp-abort", type=float, default=60.0)
    ap.add_argument("--sensor-limit", type=float, default=6.0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    levels = [float(x) for x in a.levels.split(",")]
    if max(abs(x) for x in levels) > min(a.max_limit, PEAK_NM):
        raise SystemExit(f"指令が上限 {min(a.max_limit, PEAK_NM)} N·m を超えています")
    rs_table.MODEL_MIT_TORQUE_TABLE["rs-05"] = 5.5
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    M = "m"

    sensor = Dyn200(a.sensor_port, a.sensor_baud, 1)

    def read_sensor():
        regs = sensor.read_regs(0x0000, 4)
        return regs_to_value(regs[0:2], "i32", "big") * 0.001, regs_to_value(regs[2:4], "i32", "big")

    zeros = []
    for _ in range(20):
        try:
            zeros.append(read_sensor()[0])
        except ModbusError:
            pass
    sensor_zero = float(np.mean(zeros)) if zeros else 0.0
    print(f"センサー無負荷値 (平均 {len(zeros)} 点): {sensor_zero:+.4f} N·m", flush=True)

    bus = RobstrideBusWin(a.motor_port, {M: Motor(id=a.id, model="rs-05")})
    bus.connect()
    aborted = None
    pos0 = [None]
    t0 = time.perf_counter()
    fails = 0
    max_temp = [0.0]

    def send(cmd):
        bus.write_operation_frame(M, position=0.0, kp=0.0, kd=0.0, velocity=0.0, torque=cmd)
        return bus.read_operation_frame(M)

    try:
        bus.disable(M)
        bus.set_run_mode(M, 0)
        bus.enable(M)
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Time_ms", "Step", "CmdTorque_Nm", "Pos_rad", "Vel_rad_s", "Torque_Nm",
                        "Temp_C", "Sensor_Nm", "Sensor_rpm", "Phase"])

            def segment(cmd, dur, step_idx, phase):
                nonlocal fails
                end = time.perf_counter() + dur
                while time.perf_counter() < end:
                    try:
                        pos, vel, tq, temp = send(cmd)
                        s_nm, s_rpm = read_sensor()
                        fails = 0
                    except (RuntimeError, AssertionError, ModbusError) as e:
                        fails += 1
                        if fails >= 10:
                            raise RuntimeError(f"通信が続けて失敗: {e}")
                        continue
                    w.writerow([f"{(time.perf_counter() - t0) * 1000:.1f}", step_idx, f"{cmd:.4f}",
                                f"{pos:.5f}", f"{vel:.5f}", f"{tq:.5f}", f"{temp:.1f}",
                                f"{s_nm:.4f}", s_rpm, phase])
                    max_temp[0] = max(max_temp[0], temp)
                    if pos0[0] is None:
                        pos0[0] = pos
                    if abs(pos - pos0[0]) > a.pos_abort:
                        raise RuntimeError(f"出力軸が開始位置から {pos - pos0[0]:+.3f} rad 動きました。固定を確認してください")
                    if abs(vel) > a.vel_abort:
                        raise RuntimeError(f"出力軸が回っています (vel={vel:+.3f} rad/s)。固定を確認してください")
                    if abs(s_nm - sensor_zero) > a.sensor_limit:
                        raise RuntimeError(f"実測トルク {s_nm:+.3f} N·m が上限 {a.sensor_limit} N·m を超えました")
                    if temp > a.temp_abort:
                        raise RuntimeError(f"温度 {temp:.1f}℃ が上限 {a.temp_abort}℃ を超えました")

            segment(0.0, 1.0, 0, "zero")
            for k, cmd in enumerate(levels, 1):
                print(f"  [{k:2d}/{len(levels)}] 指令 {cmd:+.2f} N·m  （ここまでの最高温度 {max_temp[0]:.0f}℃）", flush=True)
                segment(cmd, a.hold, k, "hold")
                segment(0.0, a.rest, k, "rest")
                f.flush()
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        try:
            for _ in range(5):
                bus.write_operation_frame(M, 0.0, 0.0, 0.0, 0.0, 0.0)
                time.sleep(0.01)
        finally:
            bus.disconnect(disable_torque=True)
            sensor.close()

    print(f"最高温度 {max_temp[0]:.1f}℃")
    if aborted:
        print(f"\n!! 中止: {aborted}  (0 N·m を送って脱力済み)  ログ: {out}")
    else:
        print(f"\nログ保存: {out}")
    ident_part2.analyze([str(out)], a.avg, sensor_zero_override=None)


if __name__ == "__main__":
    main()
