#!/usr/bin/env python3
r"""
脱力（Disable）したときの減速の形を測る（出力軸は空、MIT モード Kp = Kd = 0）。

ねらい: 回っている間にトルクが抑えられているのか（本当の J は仕様の 0.0007）、
それとも指令どおり出ていて本当の J が 0.009 なのかを見分ける。
  * 脱力で減速が「ほぼ一定」で、0.033 ÷ 減速度 が 0.0007 前後 → 摩擦だけで止まっている = J は小さい
  * 減速度が「速さに比例」して小さくなっていく（指数関数の形） → 巻線を短絡したブレーキの可能性。J は決められない
比べるため、同じ速さから「Enable のまま指令 0」で惰性にする回も取る（--compare-enabled）。

1 回の流れ:
  回す   +τ（--spin-torque、既定 0.2 N·m）を --spin-time 秒（速さが --target を超えたら早めに止める）
  脱力   Disable して、パラメーターの速さ（0x701B）だけを --coast 秒読み続ける
  （--compare-enabled の回は Disable せず、指令 0 を送りながら MIT の返事を読む）
速さの目標ごと・向きごとに繰り返す。

安全: 指令の上限 0.3 N·m・速さ 15 rad/s・温度 60 ℃ で中止（脱力）。終了・中止・Ctrl+C では必ず脱力。
パラメーターは書き換えない。handover/ は書き換えない。

    .venv\Scripts\python.exe analysis\check_disable_coast.py --dry-run
    .venv\Scripts\python.exe analysis\check_disable_coast.py --id 2 --port COM4 --out data\...\coast.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "handover" / "rs05-motor-identification"
sys.path.insert(0, str(HERE))


def floats(s):
    return [float(x) for x in s.split(",") if x.strip()]


def plan(a):
    runs = []
    for tg in a.targets:
        for d in a.directions:
            runs.append((tg, d, "disable"))
            if a.compare_enabled:
                runs.append((tg, d, "enabled0"))
    return runs


def dry_run(a):
    runs = plan(a)
    print(f"回す指令 ±{a.spin_torque} N·m（上限 {a.cmd_limit}）・最長 {a.spin_time} s・速さの中止 {a.speed_abort} rad/s")
    print(f"脱力の後に {a.coast} s 記録。回の間に {a.pause} s 休む。全部で {len(runs)} 回・約 {len(runs) * (a.spin_time + a.coast + a.pause):.0f} s")
    for tg, d, kind in runs:
        t_app = tg / ((a.spin_torque - 0.033) / 0.009)
        print(f"  目標 {d}{tg:g} rad/s で止める → {'Disable' if kind == 'disable' else 'Enable のまま指令 0'}"
              f"  （見かけの J 0.009 なら約 {t_app:.2f} s で届く）")
    print("予想: 摩擦だけで止まるなら、0.0007 で約 47〜60 rad/s²（0.1〜0.2 s で止まる）、0.009 なら約 4 rad/s²")


def run(a):
    from robstride_dynamics import Motor, ParameterType
    from robstride_dynamics import table as rs_table
    from robstride_usbcan import RobstrideBusWin

    rs_table.MODEL_MIT_TORQUE_TABLE[a.model] = 5.5
    vel_scale = 50.0 / 33.0
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    M = "m"
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model=a.model)})
    bus.connect()
    aborted = None
    t_all = time.perf_counter()
    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Time_ms", "Run", "Kind", "Target", "Phase", "t_s", "Cmd_Nm", "Vel_rad_s", "TorqueMIT_Nm", "Temp_C"])
            for i, (tg, d, kind) in enumerate(plan(a), 1):
                sg = 1.0 if d == "+" else -1.0
                cmd = max(-a.cmd_limit, min(a.cmd_limit, sg * a.spin_torque))
                bus.disable(M)
                bus.set_run_mode(M, 0)
                bus.enable(M)
                t0 = time.perf_counter()
                v = 0.0
                temp = 0.0
                while time.perf_counter() - t0 < a.spin_time:
                    bus.write_operation_frame(M, position=0.0, kp=0.0, kd=0.0, velocity=0.0, torque=cmd)
                    _, v_mit, tq, temp = bus.read_operation_frame(M)
                    v = v_mit * vel_scale
                    w.writerow([f"{(time.perf_counter() - t_all) * 1000:.1f}", i, kind, tg, "spin",
                                f"{time.perf_counter() - t0:.4f}", f"{cmd:.4f}", f"{v:.5f}", f"{tq:.4f}", f"{temp:.1f}"])
                    if abs(v) > a.speed_abort:
                        raise RuntimeError(f"速度超過 {v:+.2f} rad/s")
                    if temp > a.temp_abort:
                        raise RuntimeError(f"温度 {temp:.1f}℃")
                    if abs(v) >= tg:
                        break
                v_cut = v
                t1 = time.perf_counter()
                if kind == "disable":
                    bus.disable(M)
                    while time.perf_counter() - t1 < a.coast:
                        vv = bus.read(M, ParameterType.MECHANICAL_VELOCITY)
                        w.writerow([f"{(time.perf_counter() - t_all) * 1000:.1f}", i, kind, tg, "coast",
                                    f"{time.perf_counter() - t1:.4f}", "", f"{vv:.5f}", "", ""])
                else:
                    while time.perf_counter() - t1 < a.coast:
                        bus.write_operation_frame(M, position=0.0, kp=0.0, kd=0.0, velocity=0.0, torque=0.0)
                        _, v_mit, tq, temp = bus.read_operation_frame(M)
                        w.writerow([f"{(time.perf_counter() - t_all) * 1000:.1f}", i, kind, tg, "coast",
                                    f"{time.perf_counter() - t1:.4f}", "0", f"{v_mit * vel_scale:.5f}", f"{tq:.4f}", f"{temp:.1f}"])
                    bus.disable(M)
                f.flush()
                print(f"  {i}: 目標 {d}{tg:g} → {kind}  切った速さ {v_cut:+.2f} rad/s  温度 {temp:.0f}℃", flush=True)
                time.sleep(a.pause)
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        bus.disconnect(disable_torque=True)
    print(f"\n!! 中止: {aborted}  (脱力済み)  ログ: {out}" if aborted else f"\nログ保存: {out}")


def main():
    ap = argparse.ArgumentParser(description="脱力したときの減速の形を測る")
    ap.add_argument("--port", default="COM4")
    ap.add_argument("--id", type=lambda s: int(s, 0), default=2)
    ap.add_argument("--model", default="rs-05")
    ap.add_argument("--targets", type=floats, default=[3.0, 6.0, 10.0], help="脱力する速さ rad/s（カンマ区切り）")
    ap.add_argument("--directions", default="+-", help="'+'・'-'・'+-'")
    ap.add_argument("--spin-torque", type=float, default=0.2)
    ap.add_argument("--spin-time", type=float, default=1.5, help="回す最長の時間 s")
    ap.add_argument("--coast", type=float, default=1.0)
    ap.add_argument("--pause", type=float, default=1.0)
    ap.add_argument("--compare-enabled", action="store_true", help="同じ速さから Enable のまま指令 0 の回も取る")
    ap.add_argument("--cmd-limit", type=float, default=0.3)
    ap.add_argument("--speed-abort", type=float, default=15.0)
    ap.add_argument("--temp-abort", type=float, default=60.0)
    ap.add_argument("--out", default="coast.csv")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd_limit > 0.3 + 1e-9 or a.spin_torque > a.cmd_limit:
        raise SystemExit("指令は 0.3 N·m まで")
    if max(a.targets) >= a.speed_abort:
        raise SystemExit("--targets は --speed-abort より小さく")
    dry_run(a) if a.dry_run else run(a)


if __name__ == "__main__":
    main()
