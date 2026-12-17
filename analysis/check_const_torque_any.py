#!/usr/bin/env python3
"""
handover/rs05-motor-identification/check_const_torque.py を、RS05 以外の型（RS03 など）でも使うための呼び出し口。

check_const_torque.py は run() の中で MIT のトルクの換算範囲を 5.5 N·m（RS05 の値）に上書きする
（l.40）。RS03（±60 N·m）でそのまま使うと、送るトルクが約 11 倍になる。このスクリプトは:
  * MIT のトルク・速度の換算範囲を --mit-torque-range・--mit-vel-range に固定する（5.5 への上書きを無視する）
  * キックのトルク --kick（RS05 は 0.10 N·m）を変えられるようにする
それ以外（安全の打ち切り・記録・解析）は check_const_torque.py のまま。handover/ は書き換えない。

    (リポジトリ直下から)
    .venv\\Scripts\\python.exe analysis\\check_const_torque_any.py --mit-torque-range 60 --mit-vel-range 20 --kick 0.5 -- \\
        --port COM4 --id 127 --model rs-03 --levels 0,0.5,1,2,3 --repeat 2 --log-iq --out data\\...\\rs03.csv
（-- の後ろは check_const_torque.py の引数）
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "handover" / "rs05-motor-identification"
sys.path.insert(0, str(HERE))

from robstride_dynamics import table as rs_table  # noqa: E402
import check_const_torque as cct  # noqa: E402


class FixedRange(dict):
    """決めた型の値だけ、書き換えを無視する dict。"""

    def __init__(self, base, fixed):
        super().__init__(base)
        self._fixed = fixed
        super().update(fixed)

    def __setitem__(self, key, value):
        if key in self._fixed:
            return  # check_const_torque.py の 5.5 への上書きを無視
        super().__setitem__(key, value)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mit-torque-range", type=float, required=True)
    ap.add_argument("--mit-vel-range", type=float, required=True)
    ap.add_argument("--kick", type=float, default=0.10)
    ap.add_argument("rest", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    rest = a.rest[1:] if a.rest and a.rest[0] == "--" else a.rest
    if "--model" not in rest:
        raise SystemExit("-- の後ろに --model（例 rs-03）を必ず付けること")
    model = rest[rest.index("--model") + 1]

    rs_table.MODEL_MIT_TORQUE_TABLE = FixedRange(rs_table.MODEL_MIT_TORQUE_TABLE, {model: a.mit_torque_range})
    rs_table.MODEL_MIT_VELOCITY_TABLE = FixedRange(rs_table.MODEL_MIT_VELOCITY_TABLE, {model: a.mit_vel_range})
    # SDK の bus.py は table から名前を直接 import しているので、そちらも差し替える
    import robstride_dynamics.bus as bus
    bus.MODEL_MIT_TORQUE_TABLE = rs_table.MODEL_MIT_TORQUE_TABLE
    bus.MODEL_MIT_VELOCITY_TABLE = rs_table.MODEL_MIT_VELOCITY_TABLE
    cct.KICK = a.kick
    print(f"MIT 換算範囲 {model}: トルク ±{bus.MODEL_MIT_TORQUE_TABLE[model]} N·m・速度 ±{bus.MODEL_MIT_VELOCITY_TABLE[model]} rad/s、"
          f"キック {cct.KICK} N·m", flush=True)
    sys.argv = ["check_const_torque.py"] + rest
    cct.main()


if __name__ == "__main__":
    main()
