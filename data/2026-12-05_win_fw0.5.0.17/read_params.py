"""RS05 のパラメーターを読むだけで CSV に残す（書き込み・有効化はしない）。
使い方（リポジトリ直下から）:
  set PYTHONPATH=handover\rs05-motor-identification
  python data\2026-12-05_win_fw0.5.0.17\read_params.py --port COM4 --id 2 --out xxx.csv
"""
import argparse, csv
from datetime import datetime
from pathlib import Path

from robstride_dynamics import Motor, ParameterType as P
from robstride_usbcan import RobstrideBusWin

NAMES = ["MODE", "CURRENT_KP", "CURRENT_KI", "CURRENT_FILTER_GAIN", "CURRENT_LIMIT",
         "TORQUE_LIMIT", "VELOCITY_LIMIT", "VELOCITY_KP", "VELOCITY_KI",
         "VELOCITY_FILTER_GAIN", "POSITION_KP", "CAN_TIMEOUT", "ZERO_STATE",
         "EPSCAN_TIME", "MECHANICAL_OFFSET", "MECHANICAL_POSITION", "MECHANICAL_VELOCITY",
         "IQ_FILTERED", "VBUS"]

ap = argparse.ArgumentParser()
ap.add_argument("--port", required=True)
ap.add_argument("--id", type=int, required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()

bus = RobstrideBusWin(a.port, {"m": Motor(id=a.id, model="rs-05")})
bus.connect()
rows = []
try:
    for n in NAMES:
        try:
            v = bus.read("m", getattr(P, n))
            v = float(v)
        except Exception as e:  # 読めない項目は空欄にして続ける
            v = f"ERROR: {e}"
        rows.append((n, v))
        print(f"{n:22s} {v}")
finally:
    bus.disconnect(disable_torque=False)

out = Path(a.out)
out.parent.mkdir(parents=True, exist_ok=True)
with out.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["read_at", datetime.now().isoformat(timespec="seconds"), "port", a.port, "id", a.id])
    w.writerow(["parameter", "value"])
    w.writerows(rows)
print("saved:", out)
