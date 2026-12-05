#!/usr/bin/env python3
"""
試験 B: 止まった状態から、一定のトルクをいきなりかけて回し始める（MIT・kp = kd = 0・無負荷）。
どの速さで「止まっているときの正常なトルク」から「回っているときの約 1/8」に切り替わるかを見る。
指示: docs/Windows作業の指示_ジグなし試験.md の 4。キック（0.1 N·m で 4 rad/s まで）は使わない。

1 回の流れ:
  pre   トルク 0 の MIT フレームを送りながら、|速さ| < --still が --still-time 続くのを待つ（最大 3 秒）
  drive 指令 c をいきなりかけて保つ。|速さ| > --stop-vel か --drive-time 秒たったら終わり
  stop  トルク 0 にして、止まるまで（|速さ| < --still、最低 1 秒、最大 3 秒）待つ
指令は --levels の各値を、正と負の両方の向きで --repeat 回（向きは交互）。
速さ・返すトルクは MIT の返事から（SDK の速度の換算範囲 33 → 実際は 50 rad/s なので 50/33 倍）。
--log-iq のときは iqf も読む（間隔が長くなる）。

    (リポジトリ直下から)
    .venv\\Scripts\\python.exe analysis\\check_start_from_rest.py --port COM4 --id 2 --out data\\...\\startB_id2.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "handover" / "rs05-motor-identification"))
from robstride_dynamics import Motor, ParameterType as P  # noqa: E402
from robstride_dynamics import table as rs_table  # noqa: E402
from robstride_usbcan import RobstrideBusWin  # noqa: E402

M = "m"
VEL_FIX = 50.0 / 33.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM4")
    ap.add_argument("--id", type=int, default=2)
    ap.add_argument("--levels", default="0.1,0.2,0.3,0.5")
    ap.add_argument("--repeat", type=int, default=10)
    ap.add_argument("--stop-vel", type=float, default=6.0)
    ap.add_argument("--drive-time", type=float, default=0.5)
    ap.add_argument("--still", type=float, default=0.05, help="止まっているとみなす速さ rad/s")
    ap.add_argument("--still-time", type=float, default=0.2)
    ap.add_argument("--abort", type=float, default=12.0)
    ap.add_argument("--temp-abort", type=float, default=60.0)
    ap.add_argument("--log-iq", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    rs_table.MODEL_MIT_TORQUE_TABLE["rs-05"] = 5.5
    levels = [float(x) for x in a.levels.split(",")]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model="rs-05")})
    bus.connect()
    aborted = None
    temp = 0.0

    def step(cmd):
        bus.write_operation_frame(M, position=0.0, kp=0.0, kd=0.0, velocity=0.0, torque=cmd)
        _, v, tq, tmp = bus.read_operation_frame(M)
        iq = f"{float(bus.read(M, P.IQ_FILTERED)):.4f}" if a.log_iq else ""
        return v * VEL_FIX, tq, tmp, iq

    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Run", "Level_Nm", "Sign", "Rep", "Phase", "t_s", "dt_ms", "Cmd_Nm", "Vel_rad_s",
                        "TorqueMIT_Nm", "Iq_A", "Temp_C"])
            run = 0
            for c in levels:
                for rep in range(1, a.repeat + 1):
                    for sign in (+1, -1):
                        run += 1
                        cmd_c = sign * c
                        bus.disable(M)
                        bus.set_run_mode(M, 0)
                        bus.enable(M)
                        t0 = last = time.perf_counter()
                        still_since = None
                        phase = "pre"
                        moved = False
                        while True:
                            now = time.perf_counter()
                            if phase == "pre":
                                cmd = 0.0
                            elif phase == "drive":
                                cmd = cmd_c
                            else:
                                cmd = 0.0
                            v, tq, temp, iq = step(cmd)
                            now = time.perf_counter()
                            w.writerow([run, c, sign, rep, phase, f"{now - t0:.4f}", f"{(now - last) * 1000:.1f}",
                                        f"{cmd:.4f}", f"{v:.5f}", f"{tq:.4f}", iq, f"{temp:.1f}"])
                            last = now
                            if abs(v) > a.abort:
                                raise RuntimeError(f"速度超過 {v:.2f}")
                            if temp > a.temp_abort:
                                raise RuntimeError(f"温度超過 {temp:.1f}")
                            if phase == "pre":
                                if abs(v) < a.still:
                                    still_since = still_since or now
                                    if now - still_since >= a.still_time:
                                        phase, t_ph = "drive", now
                                else:
                                    still_since = None
                                if now - t0 > 3.0 and phase == "pre":
                                    phase, t_ph = "drive", now  # 止まりきらなくても始める（記録に残る）
                            elif phase == "drive":
                                if abs(v) > 0.3:
                                    moved = True
                                if abs(v) > a.stop_vel or now - t_ph > a.drive_time:
                                    phase, t_ph = "stop", now
                            else:
                                if (now - t_ph > 1.0 and abs(v) < a.still) or now - t_ph > 3.0:
                                    break
                        bus.disable(M)
                        f.flush()
                        print(f"  {run:3d}: 指令 {cmd_c:+.2f} N·m 回目 {rep}  回り出した {'はい' if moved else 'いいえ'}  温度 {temp:.0f}℃",
                              flush=True)
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        bus.disconnect(disable_torque=True)
    print(f"\n{'!! 中止: ' + aborted if aborted else 'ログ保存'}: {out}")


if __name__ == "__main__":
    main()
