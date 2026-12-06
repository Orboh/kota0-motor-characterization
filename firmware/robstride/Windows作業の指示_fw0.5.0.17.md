# Windows 側の Claude への指示: RS05 を fw 0.5.0.17 に上げて、回転中のトルクを測り直す

作成: 2026-12-05（上田の Mac の Claude）。この指示どおりに進め、迷ったら止めて上田に聞くこと。返事は日本語。

## 1. 背景（ここまでに分かっていること）

- RS05 を 2 台持っている（CAN ID **2** と **127**）。今のファームウェアは **0.5.0.9**
- 回っている間、MIT モードと電流モードで、**トルクが指令の約 1/10 しか出ない**。止まっているとき（外部トルクセンサーで a ≈ 1.0）と速度モードでは正常
  - 例: 無負荷・MIT・kp = kd = 0・指令 0.5 N·m で加速度 59 rad/s²。J = 0.0007 kg·m²（出力側。RobStride が Discord で確認済み）なら約 660 rad/s² のはず
  - 詳しくは `data/2026-12-02_mac/README.md`
- RobStride（Discord #tech-support の yang）に聞いたら「新しいファームウェアに上げて」と `rs05_0.5.0.17.bin` が送られてきた（2026-12-04）。何を直したかの説明はない
- 入手先とハッシュ値は `firmware/robstride/README.md`

## 2. 守ること

- **モーターのフラッシュに保存するコマンドを送らない。** パラメーターを書き換えるなら RAM だけにし、終わったら元に戻して読み戻す。書き換えは上田の了承を得てから
- **CAN ID を変えない**
- **出力軸には何も付けない**（トルクセンサー・カップリングを外した無負荷で回す）。回す前に、周りに当たる物がないか上田に確かめてもらう
- 書き込みは **ID 2 の 1 台だけ**。2 台目（ID 127）は、ID 2 で直ったと分かり、上田が了承してから
- 書き込みに失敗したら、**繰り返し試さない**。画面の文言をそのまま写して上田に知らせ、止まる
- Discord・RobStride への連絡はしない（送るのは上田）
- ファイルのダウンロードは、名前・入手先・大きさを伝えて上田の了承を得てから
- `main` に直接 push しない。ブランチ `ueda/TSK-176-mac-diagnosis` に足す（下書き PR #2 https://github.com/Orboh/kota0-motor-characterization/pull/2）
- `.bin` は git に入れない（公開リポジトリ・再配布しない。`.gitignore` 済み）
- 数値には出典（CSV のファイル名かコマンド）を添える

## 3. 準備

1. リポジトリを最新にする
   ```
   git fetch && git switch ueda/TSK-176-mac-diagnosis && git pull
   ```
2. `.bin` を `firmware/robstride/rs05_0.5.0.17.bin` に置く。git には入っていないので、上田に USB・AirDrop・Google ドライブなどで渡してもらう（または上田の了承を得て Discord の添付から取る）。置いたらハッシュ値を確かめる。**合わなければ書き込まない**
   ```
   certutil -hashfile firmware\robstride\rs05_0.5.0.17.bin SHA256
   ```
   正しい値: `20a72fc80ab5c6da70ca684a76557b4e207c06f18a84eb119c4377981beb68ed`（98,996 バイト）
3. USB-CAN アダプタの COM 番号を確かめる（インターンの既定は COM8。デバイスマネージャーで見る）。電源は 24 V
4. 2 台がつながっているか確かめる
   ```
   cd handover\rs05-motor-identification
   python robstride_demo.py scan --port COMx
   python robstride_demo.py status --port COMx --id 2
   ```

## 4. 書き込む前の記録（ID 2 と ID 127 の両方）

- MotorStudio（RobStride の PC ソフト）で、各モーターの**ファームウェアの版**と**パラメーターの一覧**を開き、画面を保存する（`data/2026-12-0X_win_fw0.5.0.17/before_id2_*.png` など）
- できれば Python でも読み出して CSV に残す（読むだけ）。少なくとも次の値: MODE・CURRENT_KP・CURRENT_KI・CURRENT_FILTER_GAIN・CURRENT_LIMIT・TORQUE_LIMIT・VELOCITY_LIMIT・VELOCITY_KP・VELOCITY_KI・VELOCITY_FILTER_GAIN・POSITION_KP・CAN_TIMEOUT。MotorStudio にある damper（ダンピング）の設定も
- Mac で 12/2 に読んだ ID 2 の値: CURRENT_KP 0.125・CURRENT_KI 0.0158・CURRENT_FILTER_GAIN 0.1・CURRENT_LIMIT 1.0・TORQUE_LIMIT 5.5・VELOCITY_LIMIT 10.0・VELOCITY_FILTER_GAIN 0.05・VELOCITY_KP 1.0・VELOCITY_KI 0.02・POSITION_KP 30・CAN_TIMEOUT 20000・MODE 0（`data/2026-12-02_mac/README.md`）

## 5. 書き込み前の試験（比べるための基準。ID 2）

Windows でも同じ症状が出ることを、同じコマンドで残す。

```
cd handover\rs05-motor-identification
python check_const_torque.py --port COMx --id 2 --ctrl mit --levels 0,0.1,0.2,0.3,0.5 --repeat 1 --log-iq --out ..\..\data\2026-12-0X_win_fw0.5.0.17\ctq_id2_fw0509_mit.csv
python check_const_torque.py --analyze ..\..\data\2026-12-0X_win_fw0.5.0.17\ctq_id2_fw0509_mit.csv
```

（`2026-12-0X` は作業した日に置き換える。フォルダは先に作る）

## 6. 書き込み（ID 2 だけ）

- MotorStudio のファームウェア更新（「固件升级」「Firmware upgrade」などの名前）で `rs05_0.5.0.17.bin` を ID 2 に書き込む。手順が分からなければ、MotorStudio の説明書か画面を上田と一緒に見て決める。推測で進めない
- 書き込み中に電源・USB を抜かない
- 終わったら、電源を入れ直してから次を確かめる
  - 版が **0.5.0.17** になっているか（MotorStudio）
  - CAN ID が 2 のままか（`robstride_demo.py scan`）
  - パラメーターが変わっていないか（4 の記録と比べる。変わっていたら、何が変わったかを書き残し、元に戻す前に上田に聞く）

## 7. 書き込み後の試験（ID 2）

1. MIT モード（5 と同じ条件）
   ```
   python check_const_torque.py --port COMx --id 2 --ctrl mit --levels 0,0.1,0.2,0.3,0.5 --repeat 1 --log-iq --out ..\..\data\2026-12-0X_win_fw0.5.0.17\ctq_id2_fw0517_mit.csv
   ```
2. 電流モード
   ```
   python check_const_torque.py --port COMx --id 2 --ctrl current --levels 0,0.1,0.2,0.3,0.5 --repeat 1 --log-iq --out ..\..\data\2026-12-0X_win_fw0.5.0.17\ctq_id2_fw0517_cur.csv
   ```
3. 速度モード（比べるため）
   ```
   cd ..\..
   set PYTHONPATH=handover\rs05-motor-identification
   python analysis\check_speed_mode.py --port COMx --id 2 --out data\2026-12-0X_win_fw0.5.0.17\spd_id2_fw0517.csv
   ```
4. それぞれ `--analyze` で解析し、グラフ（PNG）も同じフォルダに置く

### 直ったかの見方

一定の指令の区間（最初の 30 ms を除く）の平均の加速度と、モーターが返すトルク・iqf を、書き込み前と並べる。

| 指令 [N·m] | 書き込み前（Mac 12/2） | 直っていれば（目安） |
|---|---|---|
| 0.1 | 8.5 rad/s² | 約 90 rad/s² |
| 0.2 | 21.5 | 約 235 |
| 0.3 | 34.2 | 約 380 |
| 0.5 | 59.4 | 約 660 |

目安は (指令 − 摩擦 約 0.035 N·m) ÷ 0.0007。モーターが返すトルクが指令とほぼ同じになっていれば直っている。速いので 14 rad/s で打ち切られる。加速の区間が短いときは、`--levels` に 0.05 などの小さい指令を足してよい。

## 8. 結果の残し方

- `data/2026-12-0X_win_fw0.5.0.17/README.md` に、条件（PC・COM・電源の電圧・温度・ファームウェアの版）・ファイルの一覧・上の表を埋めた結果・分かったこと・まだ分からないことを書く（書き方は `data/2026-12-02_mac/README.md` に合わせる）
- `firmware/robstride/README.md` の「書き込むときの手順（予定）」に、実際にやったことと日付を足す
- コミットして `ueda/TSK-176-mac-diagnosis` に push。末尾に `Co-Authored-By` を付ける
- 上田に、直ったか・直らなかったかを数字つきで 3 行ほどで知らせる。**2 台目（ID 127）に進むかは上田が決める**

## 9. 直らなかったとき

- 書き込み前後の CSV と、MotorStudio のオシロスコープの画面（電流モード 0.2 A で回したときの cmdIq・iq・速さ）を残して止まる
- 元の版（0.5.0.9）に戻すファイルは持っていない。戻そうとしない
