# BM6 BLE Protocol & Flash Reverse-Engineering Notes

Technical reference compiled from Android HCI packet captures (`BT-BM6.pcapng`) and controlled live experiments across 4 BM6 units via an ESP32-S3 ESPHome Bluetooth Proxy (`Home Assistant 2026.12`, `ESPHome 2026.12`).

Each finding is explicitly tagged as **[Verified]** (directly observed in captures/logs and reproduced) or **[Open / Hypothesis]** (inferred or not yet exhaustively proved).

---

## 1. GATT Layer & Encryption **[Verified]**

- **Service UUID:** `0000fff0-0000-1000-8000-00805f9b34fb`
- **Write Characteristic (`0xFFF3`, handle `0x0029` / `41`):** Write Without Response (`response=False`)
- **Notify Characteristic (`0xFFF4`, handle `0x002C` / `44`, CCCD `0x002D` / `45`):** Notifications enabled (`0x0100`)
- **ATT MTU:** Negotiated up to `247` bytes; multi-block payloads (`d15503`, `d15505`) arrive in `160`-byte encrypted notifications (`10 × 16`-byte AES blocks = `40` four-byte history records per notification).
- **Cipher:** AES-128-ECB, no IV, applied independently to each 16-byte block.
- **Static Key (16 bytes):**
  ```text
  ASCII/hex: 6c 65 61 67 65 6e 64 ff fe 30 31 30 30 30 30 39
  Decimal:   [108, 101, 97, 103, 101, 110, 100, 255, 254, 48, 49, 48, 48, 48, 48, 57]
  ```

---

## 2. Session Handshake & Critical Command Pacing **[Verified]**

All commands are 16-byte plaintext frames padded with `0x00`, encrypted with AES-128-ECB.

| Step | Command (TX) | Expected Reply (RX) | Notes |
| :--- | :--- | :--- | :--- |
| 1. Info | `d15501 00...` | `d15501 01 08 00 <dev_flag> 00...` | `plain[6]` = `device_flag` (`0x01` or `0x02` observed across units) |
| 2. Ping | `d15502 00...` | `d15502 00...` | **Must wait `~250 ms` after `d15501` reply** when requesting `d15505` |
| 3. Mode ACK | `d15508 <dev_flag> 00...` | `d15508 00...` | **Must wait `~80 ms` after `d15502` reply** when requesting `d15505` |
| 4. History *(optional)* | `d15505 00000000 <NNNN> 00...` | ACK `d15505 <AAAA>...` + `160 B` chunks + `fffefe <BBBBBB>` | Two-step probe (`10` → target) matches official Android app |
| 5. Cranking *(optional)* | `d15503 00...` | ACK `d15503ff...` [+ waveform if stored] | Read-once slot on BM6 firmware |
| 6. Live | `d15507 00...` | `d15507ff...` + `d15507 <TS> <T> <CHG> <SOC> <VVVV>...` | Instantaneous snapshot |

### Critical Finding: Why `d15505` Fails Without Pacing **[Verified]**
Sending `d15501 → d15502 → d15508 → d15505` back-to-back (`0 ms` delay) causes the BM6 firmware to **silently drop `d15505`** (not even the 16-byte ACK is emitted), while `d15503` and `d15507` still work normally in the same connection. Adding Android-matched inter-command pauses (`250 ms` after `d15501`, `80 ms` after `d15502`, `80 ms` after `d15508`) unlocked `d15505` with 100% reliability on ESPHome `bluetooth_proxy` without needing DLE (`LE Set Data Length 251`) or post-`d15501` MTU renegotiation.

---

## 3. Live Telemetry (`d15507`) **[Verified]**

Plaintext reply (16 bytes):
```text
d1 55 07 [TS] [TT] [CHG] [SOC] [VV_H] [VV_L] 00 00 00 00 02 [XX] [YY]
```
- `TS` (`plain[3]`): temperature sign (`0x00` = positive, `0x01` = negative)
- `TT` (`plain[4]`): temperature magnitude in `°C`
- `CHG` (`plain[5]`): charging flag (`0x00` = resting/discharging, `0x02` = charging detected)
- `SOC` (`plain[6]`): device-computed State of Charge (`0–100%`)
- `VV_H VV_L` (`plain[7:9]`, big-endian `uint16`): voltage × `100` (e.g., `0x0513 = 1299 → 12.99 V`)

---

## 4. Engine Cranking Waveform (`d15503`) **[Verified]**

- **Command ACK vs Data:** Upon receiving `d15503`, the BM6 always replies with `d15503ff0000...` (**command ACK, NOT an empty-buffer signal**). If a cranking event is stored, the actual payload frame (`d1550301...` or `d1550302...`) follows ~`25–100 ms` later.
- **Read-Once Buffer:** The BM6 holds only a single cranking curve slot; once downloaded, subsequent `d15503` requests return only `d15503ff`.
- **Frame Structure:**
  ```text
  d15503 [SS] [VVVV] [DDDD] [PPPP] fffffe <12-bit samples> fffefe ...
  ```
  - `SS`: status code (`0x01` = `normal`, `0x02` = `low`)
  - `VVVV` (`uint16` BE): cranking voltage × `100` (matches official BM6 app 1:1)
  - `DDDD` (`uint16` BE): cranking duration in `ms` (matches official BM6 app 1:1)
  - `PPPP` (`uint16` BE): age ticks elapsed between engine start and download. **Empirically calibrated to `120 s` (2 minutes) per tick** (`0` = live push during connection).
  - Samples between `fffffe` and `fffefe`: packed 12-bit unsigned integers (3 hex nibbles per sample = `voltage × 100`, 10 mV LSB) sampled at **100 Hz** (`10 ms/sample`).
  - Note: `fffefe` can span a 16-byte AES block boundary; parsers must scan across the concatenation of the last two decrypted chunks.

---

## 5. Offline Flash History (`d15505`) **[Verified]**

### Request & ACK
- **TX:** `d15505 00000000 [NN_H] [NN_L] 00000000000000`
  - `NNNN` (`uint16` BE, bytes `7..8`): number of 4-byte records requested (`1..65535`, unsigned — `0xFFFF` accepted cleanly with no `int16` sign bug).
- **RX ACK:** `d15505 [AA_H] [AA_L] 00...`
  - `AAAA` (`uint16` BE, bytes `3..4`): firmware-clamped record count.
  - On partially filled flash (e.g. battery disconnected 19 days earlier), `AAAA` equals the exact number of records written (`13,722`).
  - On saturated flash (> 72 days continuous uptime), `AAAA` clamps to **`51,792`** (`0xCA50`, ~`71.93` days).

### Record Stream & Trailer
- Records are streamed **newest-first** in `160`-byte notifications (`40` × 4-byte words each).
- Each 4-byte word (`8` hex chars):
  - `00000000`:
    - At end of the final `160`-byte chunk (past `trailer_bytes - 9`): **BLE chunk padding** (`0..39` words).
    - Inside the stream (before `trailer_bytes - 9`): **zero-duration event separator** (observed immediately after `flag == 4` charging/maintainer cycle stops). Verified over a `14 h 15 m 04 s` (`427.5` × 2-min steps) overnight delta on a vehicle with an OptiMate maintainer: `+427` valid samples + `+16` internal `00000000` words were added (`+443` total words), proving internal `00000000` words do **not** advance the 2-minute clock.
  - `00000001` / `00010001`: trip / cranking event separator markers (zero-duration).
  - Regular sample word `[VVV][SS][TT][F]`:
    - `VVV` (12-bit): voltage × `100`
    - `SS` (8-bit): SoC (`0–100%`)
    - `TT` (8-bit): temperature (`°C`, bit 7 = sign bit: `-(TT & 0x7F)` if `TT & 0x80` else `TT`)
    - `F` (4-bit flag): `0` = normal sample, `2` = charging onset (engine start **or** smart battery maintainer pulse), `4` = charging/trip stop.
- **Terminator Frame:** `fffefe [BB_H] [BB_M] [BB_L] 00...`
  - `BBBBBB` (`uint24` BE): declared transfer size = **`actual_records_sent * 4 + 9`**.
  - On partially filled flash, `actual_records_sent == ack_count`.
  - On saturated flash, `ack_count` stays fixed at `51,792` while `actual_records_sent` stops below `ack_count` (observed growing `50,239 → 50,251 → 50,694` over 15 hours with a fixed `oldest_timestamp`) and `fffefe` reports the exact byte count actually transmitted (`50,694 * 4 + 9 = 202,785 B`).
- **Transport Integrity Rule:** Because BLE notifications are padded to multiples of `160 B`, a lossless transfer satisfies:
  ```text
  0 <= payload_bytes - (trailer_declared_bytes - 9) < 160
  ```
  Any dropped or duplicated 160-byte chunk immediately violates this invariant.
- **Measured Throughput over ESP32-S3 ESPHome Proxy:** `5.4–5.6 KB/s` (`~28–29 ms` per 160-byte chunk) consistently from `-62 dBm` down to `-87 dBm` (`202 KB` / `1,269` chunks in `36.4 s` with 0 packet loss).

---

## 6. Open Questions & Unverified Hypotheses **[Open / Hypothesis]**

1. **NOR Flash Sector-Erase Boundary Above `51,792` Records:**
   - *Hypothesis:* The circular flash partition is ~`200 KB` (`51,792` slots max ≈ `72` days) managed on NOR flash with block/sector erasure (`4 KB` = `1,024` records or `8 KB` = `2,048` records). While writing into the current sector, `trailer_records` grows by +1 every 2 minutes with a stationary `oldest_timestamp`; once it hits `51,792`, erasing the oldest sector should drop `trailer_records` by one sector size and jump `oldest_timestamp` forward discreetly.
   - *Pending verification:* Re-run `full_history: true` on the saturated unit after ~36 hours (once `50,694` crosses `51,792`) to confirm the exact sector size and verify no wrap-around occurs.
2. **Bytes `3..6` of `d15505` TX (`00000000`):**
   - Always `0x00000000` in Android captures. Unverified whether they accept a start offset / pagination cursor or are unused/reserved.
3. **Device Flag (`d15501` byte 6) & Trailing Bytes of `d15507` (bytes `14..15`):**
   - Observed `device_flag = 0x01` on 3 units and `0x02` on 1 unit; `d15507` ends in `020000` on some units and `02ffff` on others (independent of `device_flag`). Meaning (hardware revision, calibration, or alarm flag) is not yet determined.
4. **Transient Empty-Probe Frame (`fefefe...` + `fffefe00000c`) During Live Flash Write [Observed once]:**
   - Observed during a back-to-back full-history probe (`count=10`) on a saturated unit (`50,800 -> 50,801` records): the probe received `fefefe0000...` followed by `fffefe00000c` (`12` bytes), while the subsequent `65,535`-record request `80 ms` later succeeded losslessly (`50,801` records, `integrity_ok=True`). Likely caused by concurrent internal flash write/commit during the 2-minute sampling tick.
5. **Occasional `invalid_words` in Multi-Week History Dumps:**
   - Small counts (`2–16` words out of `13,700–50,700`) fail `5.0 <= V <= 18.0` / `0 <= SoC <= 100`. Likely firmware metadata/event words not yet catalogued.
