#!/usr/bin/env python3
"""
handover/rs05-motor-identification/verify_comp.py を、補正式の J を変えて動かす呼び出し口。
指示: docs/Windows作業の指示_Jを変えて補正式で回す.md の 3.1。

verify_comp.py は `from ident import MOTOR1, MOTOR2` で ident の辞書をそのまま使うので、
先に ident を import して MOTOR1["J"]・MOTOR2["J"] を --J に書き換えてから、verify_comp.py を runpy で実行する。
それ以外（指令の上限 0.3 N·m・速さの中止・温度の中止・記録の列）は verify_comp.py のまま。handover/ は書き換えない。
verify_comp.py の --analyze は J = 0.0007 を決め打ちしているので使わない（解析は analysis/analyze_verify_J.py）。

    (リポジトリ直下から)
    .venv\\Scripts\\python.exe analysis\\verify_comp_J.py --J 0.0095 -- --motor 2 --id 2 --port COM4 --dry-run
（-- の後ろは verify_comp.py の引数）
"""
from __future__ import annotations

import argparse
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "handover" / "rs05-motor-identification"
sys.path.insert(0, str(HERE))

import ident  # noqa: E402  verify_comp.py と同じモジュール（sys.modules に入る）


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--J", type=float, required=True, help="補正式に入れる J [kg·m²]")
    ap.add_argument("--J-decel", type=float, help="減速しているとき（目標の加速度が回る向きと逆）だけ使う J。省くと --J と同じ")
    ap.add_argument("rest", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    rest = a.rest[1:] if a.rest and a.rest[0] == "--" else a.rest
    for v in (a.J, a.J_decel if a.J_decel is not None else a.J):
        if not (0.0001 <= v <= 0.05):
            raise SystemExit("--J・--J-decel は 0.0001〜0.05 kg·m² の範囲で")
    old = (ident.MOTOR1["J"], ident.MOTOR2["J"])
    ident.MOTOR1["J"] = a.J
    ident.MOTOR2["J"] = a.J
    print(f"補正式の J: MOTOR1 {old[0]} → {ident.MOTOR1['J']}、MOTOR2 {old[1]} → {ident.MOTOR2['J']}", flush=True)
    if a.J_decel is not None:
        # verify_comp.py は `from ident import corrected_command` で関数を取り込むので、先に差し替えておく
        orig = ident.corrected_command
        jd = a.J_decel

        def corrected_command_split(tau_in, w, w_dot, a=None, b=None, tauc=None, J=None, tau_s=None, **kw):
            if w * w_dot < 0:  # 回る向きと逆の加速度 = 減速
                J = jd
            return orig(tau_in, w, w_dot, a=a, b=b, tauc=tauc, J=J, tau_s=tau_s, **kw)

        ident.corrected_command = corrected_command_split
        print(f"減速のときだけ J = {jd}", flush=True)
    sys.argv = [str(HERE / "verify_comp.py")] + rest
    runpy.run_path(str(HERE / "verify_comp.py"), run_name="__main__")


if __name__ == "__main__":
    main()
