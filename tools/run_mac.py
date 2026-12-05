#!/usr/bin/env python3
"""
インターンのプログラム（handover/rs05-motor-identification/）を、書き換えずに Mac で動かす入口。

    .venv/bin/python tools/run_mac.py robstride_demo.py status --port /dev/cu.wchusbserial110 --id 2
    .venv/bin/python tools/run_mac.py check_const_torque.py --port /dev/cu.wchusbserial110 --id 2 --log-iq

なぜ要るか（2026-12-02 上田の Mac で確かめた）:
  robstride_usbcan.py は受信のたびに pyserial の timeout を変える。Mac（WCH のドライバー
  /dev/cu.wchusbserial*）では timeout を変えるたびにポートの設定がやり直され、モーターの返事を
  取りこぼす。そのため ID を全部探しても見つからなかった。生のフレームを送ると ID 2 は返事をした。
  timeout を変えずに in_waiting を見て読む版に差し替えると、読み出しは約 730 回/秒で通った。

ファイルの出力（CSV・PNG）は、今いるフォルダに出る。
"""
from __future__ import annotations

import runpy
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "handover" / "rs05-motor-identification"
sys.path.insert(0, str(SRC))

import robstride_usbcan as U  # noqa: E402


def _recv_internal(self, timeout):
    deadline = None if timeout is None else time.perf_counter() + timeout
    while True:
        if self._pending:
            return self._pending.pop(0), False
        self._pending.extend(U.decode_frames(self._buf))
        if self._pending:
            continue
        if deadline is not None and time.perf_counter() >= deadline:
            return None, False
        n = self.ser.in_waiting
        if n:
            self._buf.extend(self.ser.read(n))
        else:
            time.sleep(0.0005)


U.RobStrideUsbCanBus._recv_internal = _recv_internal


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    script = SRC / sys.argv[1]
    sys.argv = [str(script)] + sys.argv[2:]
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
