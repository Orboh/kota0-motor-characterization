# R2: ID 2 の表（書き換える前、2026-12-06）

MotorStudio 0.0.14L（英語表示）、COM4、ID 2 だけをつないだ。Refresh Para Table で読んだだけ。画像: `before_id2_paratable_p0.jpg`〜`p7.jpg`（先頭から最後 0x3052 まで）。
Export ParaTable は `C:\fw\before_id2_fw0517.xls` に書き出そうとしたが、前回（12/05）と同じく「File is exporting, please wait...」のまま終わらず、ファイルはできなかった。1 回だけ試してやめた。

| コード | 名前（表） | 型（表） | 範囲（表） | 値 |
|---|---|---|---|---|
| 0x1003 | AppCodeVersion | | | 0.5.0.17（Oct 26 2026 16:17:26、Lingzu_motor） |
| 0x2005 | MechOffset | float | −7〜7 | 4.814015 |
| 0x2007 | limit_torque | float | 0〜6 | 5.5 |
| 0x200A | CAN_ID | uint8 | 0〜127 | 2 |
| 0x200B | CAN_MASTER | uint8 | 0〜300 | 253 |
| 0x200C | CAN_TIMEOUT | uint32 | −2000〜2000000 | 20000 |
| **0x200D** | **status2** | **int16** | **0〜1800** | **0** |
| **0x200E** | **fault**（0.5.0.9 では status3） | **uint32** | **0〜10000** | **0** |
| **0x200F** | **status1** | **float** | **1〜64** | **0.000000** |
| **0x2010** | **status6** | **uint8** | **0〜1** | **0** |
| 0x2011 | cur_filt_gain | float | 0〜1 | 0.1 |
| 0x2012 / 0x2013 | cur_kp / cur_ki | float | 0〜200 | 0.125 / 0.0158 |
| 0x2014 / 0x2015 | spd_kp / spd_ki | float | 0〜200 | 1.0 / 0.02 |
| 0x2016 | loc_kp | float | 0〜200 | 30 |
| 0x2019 | limit_cur | float | 0〜11 | 1.0 |
| 0x201D | chasu_angle_offs | float | −7〜7 | 0.790767 |
| 0x2027 | damper | uint8 | 0〜1 | 0 |
| 0x302C | ElecOffset（読むだけ） | float | | −4.815604 |
| 0x303D | Kt_Nm/Amp（読むだけ） | float | | 0.68 |
| 0x303E | Tqcali_Type（読むだけ） | uint8 | | 1 |
| 0x3023〜0x3026 | faultSta / warnSta / drv_fault / drv_temp | | | 0 / 0 / 0 / 0 |

（指示書は Kt を 0x3042・Tqcali_Type を 0x3043 としているが、それは 0.5.0.9 の番号。0.5.0.17 では 0x303D・0x303E に並んでいる）

## 書き換える前に相談すること

- **0.5.0.17 では、0x200E の名前が「fault」、範囲が 0〜10000 になっている。** 説明書の値 20000 は、この表の範囲の外。0.5.0.9（ID 127）では「status3」・1000〜1000000 だった
- 0x200F（status1）の表の範囲は 1〜64 で、今の値 0 は範囲の外（説明書の指摘どおり）
