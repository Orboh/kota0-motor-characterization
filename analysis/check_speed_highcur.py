#!/usr/bin/env python3
"""
試験 A: 速度モード（run_mode 2）で大きい電流を流し、回っている間も 1 N·m 前後を出せるかを確かめる（無負荷）。
指示: docs/Windows作業の指示_ジグなし試験.md の 3。

流れ（加速度の設定ごと）:
  1. 元の MODE・CURRENT_LIMIT・VEL_ACCELERATION_TARGET を読んで記録する（読めなければその旨）
  2. Disable → MODE 2 → Enable → CURRENT_LIMIT を --cur-limit に（RAM だけ）→ 加速度の設定を書く
  3. 速さの目標を 0 → +S → −S → +S → 0（各 --seg 秒）と切り替え、速さと iqf をできるだけ速く記録する
  4. |速さ| が --abort を超えたら、目標 0 にして Disable（中止）
最後に（途中で止まっても）Disable し、CURRENT_LIMIT・MODE を元の値に戻して読み戻す。
VEL_ACCELERATION_TARGET は書き込み専用で元の値が読めないことがあるので、そのときは --acc-restore（説明書の既定 20）に戻す。
フラッシュには保存しない（電源を入れ直せば RAM の値は消える）。

    (リポジトリ直下から)
    .venv\\Scripts\\python.exe analysis\\check_speed_highcur.py --port COM4 --id 2 --out data\\...\\spdA_id2.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "handover" / "rs05-motor-identification"))
from robstride_dynamics import Motor, ParameterType as P  # noqa: E402
from robstride_usbcan import RobstrideBusWin  # noqa: E402

M = "m"


def try_read(bus, ptype):
    try:
        return float(bus.read(M, ptype))
    except Exception as e:  # 読めない（書き込み専用など）
        return f"読めず: {e}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM4")
    ap.add_argument("--id", type=int, default=2)
    ap.add_argument("--cur-limit", type=float, default=2.0, help="試験中の CURRENT_LIMIT A（RAM だけ）")
    ap.add_argument("--accs", default="500,2000", help="加速度の設定 rad/s²（カンマ区切り）")
    ap.add_argument("--speed", type=float, default=8.0, help="速さの目標 rad/s")
    ap.add_argument("--seg", type=float, default=0.6, help="各目標を保つ秒数")
    ap.add_argument("--abort", type=float, default=12.0, help="この速さ rad/s を超えたら中止")
    ap.add_argument("--acc-restore", type=float, default=20.0, help="元の加速度の設定が読めないときに戻す値")
    ap.add_argument("--no-iq", action="store_true", help="iqf を読まない（速さだけ、間隔が短くなる）")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.speed >= a.abort:
        raise SystemExit("--speed は --abort より小さくすること")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    bus = RobstrideBusWin(a.port, {M: Motor(id=a.id, model="rs-05")})
    bus.connect()
    orig = {
        "MODE": try_read(bus, P.MODE),
        "CURRENT_LIMIT": try_read(bus, P.CURRENT_LIMIT),
        "VEL_ACCELERATION_TARGET": try_read(bus, P.VEL_ACCELERATION_TARGET),
        "VELOCITY_LIMIT": try_read(bus, P.VELOCITY_LIMIT),
    }
    print("元の値:", orig, flush=True)
    log = []  # (key, value) をあとで別ファイルに残す
    log += [(f"orig_{k}", v) for k, v in orig.items()]
    aborted = None
    try:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Run", "Acc_set", "Seg", "Target_rad_s", "t_s", "dt_ms", "Vel_rad_s", "Iq_A"])
            targets = [0.0, a.speed, -a.speed, a.speed, 0.0]
            for run, acc in enumerate((float(x) for x in a.accs.split(",")), 1):
                bus.disable(M)
                bus.write(M, P.MODE, 2)
                bus.enable(M)
                bus.write(M, P.CURRENT_LIMIT, a.cur_limit)
                try:
                    bus.write(M, P.VEL_ACCELERATION_TARGET, acc)
                    acc_note = "ok"
                except Exception as e:
                    acc_note = f"書き込み失敗: {e}"
                log += [(f"run{run}_acc_set", acc), (f"run{run}_acc_write", acc_note),
                        (f"run{run}_cur_limit_readback", try_read(bus, P.CURRENT_LIMIT))]
                t0 = time.perf_counter()
                last = t0
                for seg, tgt in enumerate(targets, 1):
                    bus.write(M, P.VELOCITY_TARGET, tgt)
                    t_seg = time.perf_counter()
                    while time.perf_counter() - t_seg < a.seg:
                        v = float(bus.read(M, P.MECHANICAL_VELOCITY))
                        iq = "" if a.no_iq else f"{float(bus.read(M, P.IQ_FILTERED)):.4f}"
                        now = time.perf_counter()
                        w.writerow([run, acc, seg, tgt, f"{now - t0:.4f}", f"{(now - last) * 1000:.1f}", f"{v:.5f}", iq])
                        last = now
                        if abs(v) > a.abort:
                            raise RuntimeError(f"速度超過 {v:.2f} rad/s")
                bus.write(M, P.VELOCITY_TARGET, 0.0)
                time.sleep(0.5)
                bus.disable(M)
                f.flush()
                print(f"  {run}: 加速度の設定 {acc} rad/s² 終了（{acc_note}）", flush=True)
                time.sleep(1.0)
    except KeyboardInterrupt:
        aborted = "Ctrl+C"
    except RuntimeError as e:
        aborted = str(e)
    finally:
        try:
            bus.write(M, P.VELOCITY_TARGET, 0.0)
        except Exception:
            pass
        bus.disable(M)
        # 元に戻す（RAM だけ）
        if isinstance(orig["CURRENT_LIMIT"], float):
            bus.write(M, P.CURRENT_LIMIT, orig["CURRENT_LIMIT"])
        acc_back = orig["VEL_ACCELERATION_TARGET"] if isinstance(orig["VEL_ACCELERATION_TARGET"], float) else a.acc_restore
        try:
            bus.write(M, P.VEL_ACCELERATION_TARGET, acc_back)
        except Exception as e:
            log.append(("restore_acc_error", str(e)))
        if isinstance(orig["MODE"], float):
            bus.write(M, P.MODE, int(orig["MODE"]))
        log += [("restored_acc_to", acc_back),
                ("readback_MODE", try_read(bus, P.MODE)),
                ("readback_CURRENT_LIMIT", try_read(bus, P.CURRENT_LIMIT)),
                ("readback_VEL_ACCELERATION_TARGET", try_read(bus, P.VEL_ACCELERATION_TARGET)),
                ("aborted", aborted or "")]
        bus.disconnect(disable_torque=False)
        with out.with_name(out.stem + "_params.csv").open("w", newline="", encoding="utf-8") as g:
            csv.writer(g).writerows([("key", "value")] + log)
        for k, v in log:
            print(f"  {k}: {v}")
    print(("!! 中止: " + aborted + " / ") if aborted else "", "記録:", out)


if __name__ == "__main__":
    main()
