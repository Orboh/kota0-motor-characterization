#!/usr/bin/env python3
"""
正弦波とステップの指令で、回っている間のトルクの抑えられ方を見る（出力軸は空、MIT モード Kp = Kd = 0）。

--mode
  torque-sine : トルク指令そのものを正弦波にする（補正式なし）。τ = 振幅 × 包絡 × sin(2πft)
                周波数ごとに、指令と返すトルク・動きの比と遅れを見る
  comp-sine   : 目標の「速さ」を正弦波にして、補正式（ident.corrected_command、J は見かけの値）で指令を作る
                ω_ref = 速さの振幅 × 包絡 × sin(2πft)。速さの振幅は --vel-amp と「--acc-amp ÷ 2πf」の小さい方。往復の動き（加速と減速が交互）が目標どおりになるかを見る
  step        : トルクのステップ。+τ を --step-time 秒 → 0 を --settle 秒（Enable のまま）→ 脱力 → −τ → 0（向きを交互にして戻す）

包絡: 各周波数の最初の 1 周期で 0 → 1、最後の 1 周期で 1 → 0 に滑らかに変える（始まりの段差と、片側への流れを抑える）。

安全:
  * 指令は ±--cmd-limit（既定 0.3 N·m）で頭打ち
  * 実速度が --speed-abort（既定 15 rad/s）を超えたら脱力して中止。温度 --temp-abort（既定 60 ℃）超で中止
  * 終了・中止・Ctrl+C では必ず脱力
  * パラメーターは書き換えない（MIT モードで指令を送るだけ）。handover/ は書き換えない

速さは Vel_rad_s（パラメーター 0x701B の読み）。--no-param-read のときは読まずに、MIT の返事の速さを
50/33 倍して使う（SDK の換算範囲 33 と RS05 の正しい範囲 50 の違いを直す）。読まない分、記録の間隔が短くなる。

    (リポジトリ直下から)
    .venv\\Scripts\\python.exe analysis\\check_sine_step.py --mode torque-sine --dry-run
    .venv\\Scripts\\python.exe analysis\\check_sine_step.py --mode comp-sine --dry-run
    .venv\\Scripts\\python.exe analysis\\check_sine_step.py --mode step --dry-run
    .venv\\Scripts\\python.exe analysis\\check_sine_step.py --mode torque-sine --id 2 --port COM4 --out data\\...\\sine.csv
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "handover" / "rs05-motor-identification"
sys.path.insert(0, str(HERE))

import ident  # noqa: E402

PARAMS = {1: ident.MOTOR1, 2: ident.MOTOR2}
J_SPEC = 0.0007      # 仕様書の J（出力軸側）
J_APPARENT = 0.0090  # 回っている間の見かけの J（data/2026-12-06_win_Jcomp）
FRICTION = 0.033     # 回っているときの摩擦の目安 [N·m]


def floats(s):
    return [float(x) for x in s.split(",") if x.strip()]


def envelope(t, f, cycles):
    """0〜1。最初の 1 周期で上がり、最後の 1 周期で下がる（余弦の形）。"""
    T = cycles / f
    r = 1.0 / f
    if t < 0 or t > T:
        return 0.0
    if t < r:
        return 0.5 - 0.5 * math.cos(math.pi * t / r)
    if t > T - r:
        return 0.5 - 0.5 * math.cos(math.pi * (T - t) / r)
    return 1.0


def vel_amp_at(a, f):
    """comp-sine の速さの振幅。加速度の振幅（W × 2πf）が --acc-amp を超えないように小さくする。"""
    return min(a.vel_amp, a.acc_amp / (2 * math.pi * f))


# ------------------------------------------------------------------ 予定（区間の並び）
def segments(a):
    """(名前, 長さ s, 関数 t→(指令, ω_ref, ω̇_ref)) の並び。"""
    p = PARAMS[a.motor]
    segs = []
    if a.mode == "torque-sine":
        for f in a.freqs:
            def fn(t, f=f):
                return a.amp * envelope(t, f, a.cycles) * math.sin(2 * math.pi * f * t), "", ""
            segs.append((f"sine_{f:g}Hz", a.cycles / f, fn))
    elif a.mode == "comp-sine":
        jd = a.J_decel if a.J_decel is not None else a.J
        for f in a.freqs:
            W = vel_amp_at(a, f)

            def wref(t, f=f, W=W):
                return W * envelope(t, f, a.cycles) * math.sin(2 * math.pi * f * t)

            def fn(t, f=f, wref=wref):
                h = 1e-4
                w = wref(t)
                wd = (wref(t + h) - wref(t - h)) / (2 * h)   # 目標の速さの微分（測った加速度は使わない）
                J = jd if w * wd < 0 else a.J
                q = dict(p, J=J)
                return ident.corrected_command(0.0, w, wd, **q, limit=1e9), w, wd
            segs.append((f"comp_{f:g}Hz", a.cycles / f, fn))
    elif a.mode == "step":
        for lv in a.steps:
            for sg, nm in ((1.0, "pos"), (-1.0, "neg")):
                segs.append((f"step_{lv:g}_{nm}", a.step_time, lambda t, v=sg * lv: (v, "", "")))
                segs.append((f"step_{lv:g}_{nm}_zero", a.settle, lambda t: (0.0, "", "")))
    return segs


def estimate(a):
    """動きの大きさの見積もり（摩擦は引かない＝大きめ）。指令どおりに出る場合と、見かけの J で抑えられる場合。"""
    lines = []
    if a.mode == "torque-sine":
        for f in a.freqs:
            w = 2 * math.pi * f
            lines.append(f"  {f:g} Hz: 速さの振幅  指令どおりなら ≤ {a.amp / (J_SPEC * w):5.1f} rad/s"
                         f"・抑えられたら ≈ {max(a.amp - FRICTION, 0) / (J_APPARENT * w):4.1f} rad/s"
                         f"（片道の回転 ≈ {2 * max(a.amp - FRICTION, 0) / (J_APPARENT * w * w):.2f} rad）")
    elif a.mode == "comp-sine":
        for f in a.freqs:
            W = vel_amp_at(a, f)
            lines.append(f"  {f:g} Hz: 目標の速さの振幅 {W:4.2f} rad/s・加速度の振幅 {W * 2 * math.pi * f:5.1f} rad/s²"
                         f"・片道の回転 {2 * W / (2 * math.pi * f):.2f} rad")
    elif a.mode == "step":
        for lv in a.steps:
            lines.append(f"  ±{lv:g} N·m × {a.step_time:g} s: 終わりの速さ  指令どおりなら ≤ {lv / J_SPEC * a.step_time:5.1f} rad/s"
                         f"・抑えられたら ≈ {max(lv - FRICTION, 0) / J_APPARENT * a.step_time:4.1f} rad/s")
    return lines


def dry_run(a):
    p = PARAMS[a.motor]
    segs = segments(a)
    total = sum(d for _, d, _ in segs) + a.pause * len(segs)
    print(f"モード {a.mode}  モーター{a.motor} の値 {p}")
    if a.mode == "comp-sine":
        print(f"  補正式の J: 加速 {a.J}・減速 {a.J_decel if a.J_decel is not None else a.J}")
    print(f"指令の上限 ±{a.cmd_limit} N·m・速さの中止 {a.speed_abort} rad/s・温度の中止 {a.temp_abort} ℃・"
          f"全体 約 {total:.1f} s（区間の間の脱力を含む）")
    worst = 0.0
    clipped = 0
    for name, dur, fn in segs:
        n = max(int(dur / 0.001), 1)
        cmds = [fn(i * dur / n)[0] for i in range(n + 1)]
        mx, mn = max(cmds), min(cmds)
        worst = max(worst, abs(mx), abs(mn))
        clipped += sum(abs(c) > a.cmd_limit for c in cmds)
        print(f"  {name:22s} {dur:5.2f} s  指令 {mn:+.3f} 〜 {mx:+.3f} N·m")
        if a.verbose:
            step = max(dur / 20, 0.01)
            t = 0.0
            while t <= dur + 1e-9:
                c, w, wd = fn(t)
                extra = f"  ω_ref {w:+6.2f}  ω̇_ref {wd:+7.1f}" if w != "" else ""
                print(f"      t={t:5.2f}  指令 {c:+.4f}{extra}")
                t += step
    print(f"指令の最大 |{worst:.3f}| N·m → " + ("上限の内側" if worst <= a.cmd_limit else
                                            f"上限 {a.cmd_limit} を超える点があり、頭打ちになる（{clipped} 点 / 1 ms 刻み）"))
    print("動きの見積もり（摩擦を引かない上限と、見かけの J 0.0090・摩擦 0.033 で抑えられた場合）:")
    for ln in estimate(a):
        print(ln)
    print("※ 速さの見積もりが中止の値を超える区間は、指令どおりにトルクが出ると途中で脱力して止まる（それ自体が結果になる）")


# ------------------------------------------------------------------ 実験
def run(a):
    from robstride_dynamics import Motor, ParameterType
    from robstride_dynamics import table as rs_table
    from robstride_usbcan import RobstrideBusWin

    rs_table.MODEL_MIT_TORQUE_TABLE[a.model] = 5.5     # RS05 の正しい換算範囲
    vel_scale = 50.0 / 33.0
    segs = segments(a)
    out = Path(a.out or datetime.now().strftime(f"{a.mode}_%Y%m%d_%H%M%S.csv"))
    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"モード {a.mode}  ID {a.id}  → {out}", flush=True)

    M = "m"
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model=a.model)})
    bus.connect()
    aborted = None
    t_all = time.perf_counter()
    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Time_ms", "Segment", "t_s", "Cmd_Nm", "Wref_rad_s", "Wdot_ref",
                        "Vel_rad_s", "VelMIT_rad_s", "PosMIT_rad", "TorqueMIT_Nm", "Iq_A", "Temp_C"])
            for name, dur, fn in segs:
                if not name.endswith("_zero"):   # step の「0 にする区間」は Enable のまま続ける（脱力の切れ目を入れない）
                    bus.disable(M)
                    bus.set_run_mode(M, 0)          # MIT モード
                    bus.enable(M)
                t0 = time.perf_counter()
                temp = 0.0
                while True:
                    t = time.perf_counter() - t0
                    if t > dur:
                        break
                    cmd, wr, wd = fn(t)
                    cmd = max(-a.cmd_limit, min(a.cmd_limit, cmd))
                    bus.write_operation_frame(M, position=0.0, kp=0.0, kd=0.0, velocity=0.0, torque=cmd)
                    pos, v_mit, tq_mit, temp = bus.read_operation_frame(M)
                    if a.no_param_read:
                        v = v_mit * vel_scale
                        iq = ""
                    else:
                        v = bus.read(M, ParameterType.MECHANICAL_VELOCITY)
                        iq = bus.read(M, ParameterType.IQ_FILTERED) if a.log_iq else ""
                    w.writerow([f"{(time.perf_counter() - t_all) * 1000:.1f}", name, f"{t:.4f}", f"{cmd:.5f}",
                                "" if wr == "" else f"{wr:.4f}", "" if wd == "" else f"{wd:.2f}",
                                f"{v:.5f}", f"{v_mit:.4f}", f"{pos:.4f}", f"{tq_mit:.4f}",
                                "" if iq == "" else f"{iq:.4f}", f"{temp:.1f}"])
                    if abs(v) > a.speed_abort:
                        raise RuntimeError(f"{name}: 速度超過 {v:+.2f} rad/s")
                    if temp > a.temp_abort:
                        raise RuntimeError(f"{name}: 温度 {temp:.1f}℃ が上限を超えました")
                if not name.endswith("_zero"):
                    print(f"  {name} 終了  温度 {temp:.0f}℃", flush=True)
                if a.mode != "step" or name.endswith("_zero"):
                    bus.disable(M)
                    time.sleep(a.pause)
                f.flush()
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        bus.disconnect(disable_torque=True)
    print(f"\n!! 中止: {aborted}  (脱力済み)  ログ: {out}" if aborted else f"\nログ保存: {out}")


def main():
    ap = argparse.ArgumentParser(description="正弦波・ステップの指令で、回っている間のトルクを見る（出力軸は空）")
    ap.add_argument("--mode", required=True, choices=["torque-sine", "comp-sine", "step"])
    ap.add_argument("--port", default="COM4")
    ap.add_argument("--id", type=lambda s: int(s, 0), default=2)
    ap.add_argument("--motor", type=int, choices=[1, 2], default=2, help="補正式に使う同定値（comp-sine）")
    ap.add_argument("--model", default="rs-05")
    ap.add_argument("--freqs", type=floats, default=[0.5, 1.0, 2.0, 4.0], help="周波数 Hz（カンマ区切り）")
    ap.add_argument("--cycles", type=int, default=5, help="周波数ごとの周期の数（最初と最後の 1 周期は包絡で上げ下げ）")
    ap.add_argument("--amp", type=float, default=0.1, help="torque-sine のトルクの振幅 N·m")
    ap.add_argument("--vel-amp", type=float, default=5.0, help="comp-sine の目標の速さの振幅 rad/s")
    ap.add_argument("--acc-amp", type=float, default=25.0,
                    help="comp-sine の目標の加速度の振幅の上限 rad/s²（速さの振幅をこれに合わせて小さくする）")
    ap.add_argument("--J", type=float, default=J_APPARENT, help="comp-sine の補正式の J（加速）")
    ap.add_argument("--J-decel", type=float, default=0.0083, help="comp-sine の補正式の J（減速）")
    ap.add_argument("--steps", type=floats, default=[0.1, 0.2], help="step のトルク N·m（カンマ区切り。それぞれ +→−）")
    ap.add_argument("--step-time", type=float, default=0.3, help="step でトルクをかける時間 s")
    ap.add_argument("--settle", type=float, default=1.0, help="step の後に指令 0 で記録する時間 s")
    ap.add_argument("--pause", type=float, default=1.0, help="区間の間に脱力する時間 s（sine）")
    ap.add_argument("--cmd-limit", type=float, default=0.3, help="指令の上限 N·m")
    ap.add_argument("--speed-abort", type=float, default=15.0, help="この速さを超えたら脱力して中止 rad/s")
    ap.add_argument("--temp-abort", type=float, default=60.0)
    ap.add_argument("--log-iq", action="store_true", help="iqf（0x701A）も読む（記録の間隔は長くなる）")
    ap.add_argument("--no-param-read", action="store_true", help="パラメーターの速さを読まず、MIT の返事だけで記録")
    ap.add_argument("--out")
    ap.add_argument("--dry-run", action="store_true", help="指令の予定だけ表示（モーターにつながない）")
    ap.add_argument("-v", "--verbose", action="store_true", help="dry-run で時刻ごとの指令も表示")
    a = ap.parse_args()
    if a.cmd_limit > 0.3 + 1e-9:
        raise SystemExit("指令の上限は 0.3 N·m まで（上げるときは上田さんに確認してから、このチェックを外す）")
    for j in (a.J, a.J_decel):
        if not (0.0001 <= j <= 0.05):
            raise SystemExit("--J・--J-decel は 0.0001〜0.05 kg·m² の範囲で")
    if a.speed_abort > 20.0:
        raise SystemExit("--speed-abort は 20 rad/s 以下で")
    if a.dry_run:
        dry_run(a)
    else:
        run(a)


if __name__ == "__main__":
    main()
