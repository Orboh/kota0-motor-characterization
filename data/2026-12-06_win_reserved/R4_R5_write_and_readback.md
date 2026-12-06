# R4・R5: ID 2 の予約の値を書き換えて、電源を入れ直して読み直した（2026-12-06）

## 上田の判断（R4 の前）

- 0.5.0.17 では 0x200E の名前が「fault」、表の範囲が 0〜10000 で、説明書の 20000 は範囲の外。**0x200E は書かない**（上田）。書き換えるのは 0x200D・0x200F・0x2010 の 3 つ
- 書き換え前の「手で 1 回転」（R6 の前の確かめ）は、指示書で「できれば」なので省いた

## R4: 押した操作（MotorStudio 0.0.14L、英語表示）

1. MotorStudio を開き直して（前回の Export の固まりを消すため）、COM4 → Detection Devices → Refresh Para Table
2. 表の CurrentValue の欄をダブルクリック → Ctrl+A → 値を入力 → Enter、を 3 回
   - 0x200D: 0 → 800（画面の表示「modify writable parameters 0X200d:800」）
   - 0x200F: 0 → 7.75（「modify writable parameters 0X200F:7.750000」）
   - 0x2010: 0 → 1（「modify writable parameters 0X2010:1」）
   - 入力した値は赤字になった。この時点では COM send Data が変わらず、モーターには送られていない
3. **Write Para** を 1 回押した → 「**All parameters saved successfully!**」と出て、赤字が黒字に戻った。別の保存ボタンは出てこなかった
4. Factory Reset は押していない

画像: `R4_edited_before_write.jpg`（入力後・書き込み前、赤字）、`R4_after_write_para.jpg`（Write Para の後）

## R5: 電源を入れ直して読み直し

上田がモーターの電源を切り、10 秒おいて入れ直した。Detection Devices → Refresh Para Table。画像: `after_id2_paratable_p0.jpg`〜`p7.jpg`（先頭から最後 0x3052 まで）。

**変わった行**（R2 の `before_id2_paratable_p*.jpg` と比べた）:

| コード | 名前 | R2（前） | R5（後） |
|---|---|---|---|
| 0x200D | status2 | 0 | **800** |
| 0x200F | status1 | 0.000000 | **7.750000** |
| 0x2010 | status6 | 0 | **1** |

**変わっていないことを確かめた主な行**: AppCodeVersion 0.5.0.17、MechOffset 4.814015、limit_torque 5.5、CAN_ID 2、CAN_MASTER 253、CAN_TIMEOUT 20000、0x200E（fault）0、cur_filt_gain 0.1、cur_kp 0.125、cur_ki 0.0158、spd_kp 1.0、spd_ki 0.02、loc_kp 30、spd_filt_gain 0.05、limit_spd 10、limit_cur 1.0、loc_ref_filt_gain 0.04、chasu_angle_offs 0.790767、vel_max 10、acc_set 10、zero_sta 0、add_offset 0、alveolous_open 0、iq_test 0、acc_stutus 0、damper 0、ElecOffset −4.815604、Kt_Nm/Amp 0.68、Tqcali_Type 1、adcOffset 2060 / 2048（前 2059 / 2051。電源を入れるたびに測り直す値）、faultSta・warnSta・drv_fault 0

**3 つとも、電源を入れ直しても新しい値で残った（保存できている）。CAN_ID・MechOffset・Kt などは変わっていない。**
