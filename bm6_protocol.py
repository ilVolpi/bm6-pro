"""BLE protocol handler and AES-128-ECB codec for BM6 sensors."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
from typing import Any

from bleak.backends.device import BLEDevice
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .const import (
    BM6_AES_KEY,
    CRANKING_P3_STEP_SECONDS,
    HISTORY_MAX_RECORDS,
    HISTORY_PROBE_RECORDS,
    HISTORY_STEP_SECONDS,
    UUID_CHAR_NOTIFY,
    UUID_CHAR_WRITE,
)

_LOGGER = logging.getLogger(__name__)

CMD_INFO = bytes.fromhex("d1550100000000000000000000000000")
CMD_PING = bytes.fromhex("d1550200000000000000000000000000")
CMD_CRANKING = bytes.fromhex("d1550300000000000000000000000000")
CMD_LIVE = bytes.fromhex("d1550700000000000000000000000000")

# Verified history event separators (trip stop / event markers)
HISTORY_MARKERS = ("00000001", "00010001")


def _build_history_cmd(record_count: int) -> bytes:
    """Build history dump request frame (count at bytes 7..8, big-endian).

    Verified from HCI captures:
      10 records -> d1550500000000000a00000000000000
      24 records -> d1550500000000001800000000000000
      89 records -> d1550500000000005900000000000000
    Counts > 127 (e.g. 150 = 0x96) are silently ignored by BM6 firmware.
    """
    count = max(1, min(record_count, HISTORY_MAX_RECORDS))
    return b"\xd1\x55\x05\x00\x00\x00\x00" + count.to_bytes(2, "big") + b"\x00" * 7


@dataclass
class CrankingData:
    """Parsed engine cranking event data (d15503)."""

    cranking_voltage: float
    raw_min_voltage: float
    cranking_duration_ms: int
    curve_duration_s: float
    status: str
    sample_count: int
    samples: list[float] = field(default_factory=list)
    timestamp: datetime | None = None
    header_p3: int = 0
    status_code: int = 0
    timestamp_source: str = "unknown"
    pre_crank_voltage: float | None = None
    battery_temp_c: int | None = None
    resting_soc: int | None = None

    @property
    def voltage_drop(self) -> float | None:
        """Return pre-crank to minimum cranking voltage drop in Volts."""
        if self.pre_crank_voltage is None:
            return None
        return round(self.pre_crank_voltage - self.cranking_voltage, 2)

    def signature(self) -> tuple[float, float, int, int, int]:
        """Return a deterministic signature for deduplicating identical cranking curves."""
        return (
            self.cranking_voltage,
            self.raw_min_voltage,
            self.cranking_duration_ms,
            self.sample_count,
            self.status_code,
        )

    def to_storage_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-safe dictionary for persistent storage."""
        return {
            "cranking_voltage": self.cranking_voltage,
            "raw_min_voltage": self.raw_min_voltage,
            "pre_crank_voltage": self.pre_crank_voltage,
            "voltage_drop": self.voltage_drop,
            "cranking_duration_ms": self.cranking_duration_ms,
            "curve_duration_s": self.curve_duration_s,
            "status": self.status,
            "status_code": self.status_code,
            "sample_count": self.sample_count,
            "samples": self.samples,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "header_p3": self.header_p3,
            "timestamp_source": self.timestamp_source,
            "battery_temp_c": self.battery_temp_c,
            "resting_soc": self.resting_soc,
        }

    @classmethod
    def from_storage_dict(cls, data: dict[str, Any]) -> CrankingData | None:
        """Restore CrankingData from persistent storage."""
        try:
            ts_raw = data.get("timestamp")
            ts = datetime.fromisoformat(ts_raw) if isinstance(ts_raw, str) else None
            samples = [float(x) for x in data.get("samples", [])]
            pre_v = data.get("pre_crank_voltage")
            if pre_v is None and samples:
                pre_v = samples[0]
            temp_c = data.get("battery_temp_c")
            soc = data.get("resting_soc")
            return cls(
                cranking_voltage=float(data["cranking_voltage"]),
                raw_min_voltage=float(data.get("raw_min_voltage", data["cranking_voltage"])),
                cranking_duration_ms=int(data.get("cranking_duration_ms", 0)),
                curve_duration_s=float(data.get("curve_duration_s", round(len(samples) * 0.01, 2))),
                status=str(data.get("status", "normal")),
                status_code=int(data.get("status_code", 0)),
                sample_count=int(data.get("sample_count", len(samples))),
                samples=samples,
                timestamp=ts,
                header_p3=int(data.get("header_p3", 0)),
                timestamp_source=str(data.get("timestamp_source", "restored")),
                pre_crank_voltage=float(pre_v) if pre_v is not None else None,
                battery_temp_c=int(temp_c) if temp_c is not None else None,
                resting_soc=int(soc) if soc is not None else None,
            )
        except (KeyError, TypeError, ValueError):
            return None


@dataclass
class HistorySample:
    """Single historical flash record (d15505)."""

    timestamp: datetime
    voltage: float
    soc: int
    temperature: int
    flag: int


@dataclass
class BM6Telemetry:
    """Complete telemetry snapshot read from a BM6 sensor."""

    voltage: float
    soc: int
    temperature: int
    charging_flag: int
    device_flag: int
    cranking: CrankingData | None = None
    history: list[HistorySample] = field(default_factory=list)


def _encrypt_block(plain: bytes) -> bytes:
    cipher = Cipher(algorithms.AES(BM6_AES_KEY), modes.ECB())
    encryptor = cipher.encryptor()
    return encryptor.update(plain) + encryptor.finalize()


def _decrypt_blocks(raw: bytearray | bytes) -> bytes:
    if len(raw) == 0 or len(raw) % 16 != 0:
        return bytes(raw)
    cipher = Cipher(algorithms.AES(BM6_AES_KEY), modes.ECB())
    decryptor = cipher.decryptor()
    return decryptor.update(bytes(raw)) + decryptor.finalize()


def _parse_cranking_hex(hex_stream: str) -> CrankingData | None:
    """Parse header and 12-bit 100 Hz cranking voltage waveform.

    Verified frame format:
      d15503 SS VVVV DDDD PPPP fffffe <12-bit samples (10 mV LSB)> fffefe
    where:
      SS   = status_code (0x01 = normal, 0x02 = low)
      VVVV = header cranking voltage * 100 (matches official BM6 app 1:1)
      DDDD = cranking duration in ms (matches official BM6 app 1:1)
      PPPP = elapsed ticks before download (verified: 1 tick = 120 s / 2 min; 0 = live)
    """
    header_start = hex_stream.find("d15503")
    if header_start > 0:
        hex_stream = hex_stream[header_start:]

    start_marker = hex_stream.find("fffffe")
    end_marker = hex_stream.find("fffefe", start_marker + 6 if start_marker != -1 else 0)
    if start_marker == -1 or end_marker == -1:
        _LOGGER.debug(
            "Cranking parse failed (start=%d, end=%d), raw=%s",
            start_marker,
            end_marker,
            hex_stream[:120],
        )
        return None

    header_hex = hex_stream[:start_marker]
    status_code = 0
    header_v = 0.0
    duration_ms = 0
    p3 = 0
    if len(header_hex) >= 20:
        status_code = int(header_hex[6:8], 16)
        header_v = round(int(header_hex[8:12], 16) / 100.0, 2)
        duration_ms = int(header_hex[12:16], 16)
        p3 = int(header_hex[16:20], 16)

    samples_hex = hex_stream[start_marker + 6 : end_marker]
    usable_len = (len(samples_hex) // 3) * 3
    samples = [
        round(int(samples_hex[i : i + 3], 16) / 100.0, 2)
        for i in range(0, usable_len, 3)
    ]

    if not samples:
        _LOGGER.debug("Cranking parse failed: 0 samples, header=%s", header_hex)
        return None

    raw_min_v = min(samples)
    pre_crank_v = samples[0]
    cranking_v = header_v if header_v > 0 else raw_min_v
    curve_duration_s = round(len(samples) * 0.01, 2)
    if status_code == 0x02:
        status_str = "low"
    elif status_code == 0x01:
        status_str = "normal"
    else:
        status_str = "low" if cranking_v < 9.6 else "normal"

    _LOGGER.debug(
        "Cranking parsed: header=%s status_code=0x%02x (%s) header_v=%.2fV raw_min=%.2fV pre_v=%.2fV dur=%dms p3=0x%04x samples=%d",
        header_hex,
        status_code,
        status_str,
        header_v,
        raw_min_v,
        pre_crank_v,
        duration_ms,
        p3,
        len(samples),
    )

    return CrankingData(
        cranking_voltage=cranking_v,
        raw_min_voltage=raw_min_v,
        pre_crank_voltage=pre_crank_v,
        cranking_duration_ms=duration_ms,
        curve_duration_s=curve_duration_s,
        status=status_str,
        status_code=status_code,
        sample_count=len(samples),
        samples=samples,
        header_p3=p3,
    )


def _parse_history_hex(
    hex_stream: str, reference_time: datetime
) -> tuple[list[HistorySample], datetime | None]:
    """Parse buffered offline history records (1 step = 120s backwards from reference_time).

    Verified flags & markers:
      - 00000000: zero padding
      - 00000001 / 00010001: trip/event separator marker
      - flag == 2: engine start / charging onset
      - flag == 4: engine stop / trip end
    """
    end_marker = hex_stream.find("fffefe")
    payload = hex_stream[:end_marker] if end_marker != -1 else hex_stream
    usable_len = (len(payload) // 8) * 8

    samples: list[HistorySample] = []
    step_index = 0
    last_marker_time: datetime | None = None

    for i in range(0, usable_len, 8):
        word = payload[i : i + 8]
        if word == "00000000":
            continue
        if word in HISTORY_MARKERS:
            # Only explicit 00010001 marks a cranking event; flag==2 also triggers on smart charger pulses
            if word == "00010001" and last_marker_time is None:
                last_marker_time = reference_time - timedelta(
                    seconds=step_index * HISTORY_STEP_SECONDS
                )
            continue

        voltage_raw = int(word[0:3], 16)
        soc = int(word[3:5], 16)
        temp_raw = int(word[5:7], 16)
        flag = int(word[7:8], 16)

        voltage = round(voltage_raw / 100.0, 2)
        if not (5.0 <= voltage <= 18.0 and 0 <= soc <= 100):
            step_index += 1
            continue

        temperature = -(temp_raw & 0x7F) if (temp_raw & 0x80) else temp_raw
        ts = reference_time - timedelta(seconds=step_index * HISTORY_STEP_SECONDS)

        samples.append(
            HistorySample(
                timestamp=ts,
                voltage=voltage,
                soc=soc,
                temperature=temperature,
                flag=flag,
            )
        )
        step_index += 1

    samples.reverse()
    return samples, last_marker_time


def _assign_cranking_timestamp(
    cranking: CrankingData,
    reference_time: datetime,
    crank_ts_from_history: datetime | None,
) -> None:
    """Resolve cranking event timestamp with explicit provenance.

    Calibrated empirically against Kangoo (p3=10 -> 20 min) and Silver Wing (p3=2 -> 4 min):
    1 tick of header_p3 = 120 seconds (2 minutes).
    """
    if cranking.header_p3 == 0:
        cranking.timestamp = reference_time
        cranking.timestamp_source = "live"
    elif cranking.header_p3 > 0:
        cranking.timestamp = reference_time - timedelta(
            seconds=cranking.header_p3 * CRANKING_P3_STEP_SECONDS
        )
        cranking.timestamp_source = "p3_2min"
    elif crank_ts_from_history is not None:
        cranking.timestamp = crank_ts_from_history
        cranking.timestamp_source = "history"
    else:
        cranking.timestamp = reference_time
        cranking.timestamp_source = "download_time"


async def async_poll_bm6(
    ble_device: BLEDevice,
    reference_time: datetime,
    fetch_cranking: bool = True,
    cranking_post_ack_timeout: float = 0.4,
    history_records: int = 0,
    timeout: float = 10.0,
) -> BM6Telemetry:
    """Execute a complete GATT polling session with a BM6 sensor."""
    info_event = asyncio.Event()
    ping_event = asyncio.Event()
    mode_event = asyncio.Event()
    history_event = asyncio.Event()
    crank_ack_event = asyncio.Event()
    crank_started_event = asyncio.Event()
    crank_done_event = asyncio.Event()
    live_event = asyncio.Event()

    device_flag = 0x01
    info_hex = ""
    ping_hex = ""
    mode_hex = ""
    history_hex_parts: list[str] = []
    waiting_history = False
    history_ack_seen = False
    collecting_history = False
    crank_hex_parts: list[str] = []
    collecting_crank = False
    live_packet: bytes | None = None

    def _on_notify(_sender: Any, data: bytearray) -> None:
        nonlocal device_flag, info_hex, ping_hex, mode_hex, history_ack_seen, collecting_history, collecting_crank, live_packet
        plain = _decrypt_blocks(data)
        hex_str = plain.hex()

        if waiting_history:
            _LOGGER.debug(
                "[%s] d15505-rx raw_len=%d mod16=%d collecting=%s head=%s tail=%s",
                ble_device.address,
                len(data),
                len(data) % 16,
                collecting_history,
                hex_str[:32],
                hex_str[-16:] if len(hex_str) > 32 else "",
            )

        if hex_str.startswith("d15501"):
            info_hex = hex_str
            if len(plain) >= 7:
                device_flag = plain[6]
            info_event.set()
        elif hex_str.startswith("d15502"):
            ping_hex = hex_str
            ping_event.set()
        elif hex_str.startswith("d15508"):
            mode_hex = hex_str
            mode_event.set()
        elif waiting_history and hex_str.startswith("d15505"):
            history_ack_seen = True
            collecting_history = True
        elif waiting_history and collecting_history:
            history_hex_parts.append(hex_str)
            if "fffefe" in "".join(history_hex_parts[-2:]):
                collecting_history = False
                history_event.set()
        elif hex_str.startswith("d15503ff"):
            # Verified: d15503ff is strictly a command ACK, NOT an empty-buffer signal.
            # When cranking data is stored, d1550301/02 follows ~25-100 ms later.
            crank_ack_event.set()
        elif hex_str.startswith("d15503"):
            collecting_crank = True
            crank_hex_parts.clear()
            crank_hex_parts.append(hex_str)
            crank_started_event.set()
            if "fffefe" in hex_str:
                collecting_crank = False
                crank_done_event.set()
        elif collecting_crank:
            crank_hex_parts.append(hex_str)
            # Check across the last two chunks: fffefe can span a 16-byte AES block boundary
            if "fffefe" in "".join(crank_hex_parts[-2:]):
                collecting_crank = False
                crank_done_event.set()
        elif hex_str.startswith("d15507ff"):
            pass
        elif hex_str.startswith("d15507") and len(plain) >= 9:
            live_packet = plain
            live_event.set()
        elif hex_str.startswith("d155"):
            _LOGGER.debug("[%s] Unhandled BM6 frame: %s", ble_device.address, hex_str)

    async def _send(client: BleakClientWithServiceCache, cmd: bytes) -> None:
        await client.write_gatt_char(UUID_CHAR_WRITE, _encrypt_block(cmd), response=False)

    async def _fetch_history_once(
        client: BleakClientWithServiceCache, count: int, wait_s: float
    ) -> list[str]:
        nonlocal waiting_history, history_ack_seen, collecting_history
        history_hex_parts.clear()
        history_event.clear()
        history_ack_seen = False
        collecting_history = False
        waiting_history = True
        cmd_hist = _build_history_cmd(count)
        _LOGGER.debug(
            "[%s] d15505-tx count=%d hex=%s",
            ble_device.address,
            count,
            cmd_hist.hex(),
        )
        try:
            await _send(client, cmd_hist)
            await asyncio.wait_for(history_event.wait(), timeout=wait_s)
            return list(history_hex_parts)
        except (asyncio.TimeoutError, TimeoutError):
            _LOGGER.debug(
                "[%s] Timeout reading flash history count=%d (ack=%s, chunks=%d)",
                ble_device.address,
                count,
                history_ack_seen,
                len(history_hex_parts),
            )
            return []
        finally:
            waiting_history = False
            collecting_history = False

    client = await establish_connection(
        BleakClientWithServiceCache,
        ble_device,
        ble_device.address,
        max_attempts=2,
    )

    try:
        await client.start_notify(UUID_CHAR_NOTIFY, _on_notify)
        _LOGGER.debug(
            "[%s] Connected mtu_size=%s",
            ble_device.address,
            getattr(client, "mtu_size", "n/a"),
        )
        await asyncio.sleep(0.08)

        # 1. Info
        await _send(client, CMD_INFO)
        await asyncio.wait_for(info_event.wait(), timeout=2.5)
        _LOGGER.debug(
            "[%s] d15501 raw=%s device_flag=0x%02x",
            ble_device.address,
            info_hex,
            device_flag,
        )

        # 2. Ping (apply Android-matched pacing when fetching history)
        if history_records > 0:
            await asyncio.sleep(0.25)
        await _send(client, CMD_PING)
        await asyncio.wait_for(ping_event.wait(), timeout=2.5)
        if history_records > 0:
            _LOGGER.debug("[%s] d15502 raw=%s", ble_device.address, ping_hex)
            await asyncio.sleep(0.08)

        # 3. Mode ack (verified same sequence as official app: d15508 before d15505/d15503)
        cmd_mode = bytes([0xD1, 0x55, 0x08, device_flag]) + b"\x00" * 12
        await _send(client, cmd_mode)
        try:
            await asyncio.wait_for(mode_event.wait(), timeout=1.5)
            if history_records > 0:
                _LOGGER.debug("[%s] d15508 raw=%s", ble_device.address, mode_hex)
        except (asyncio.TimeoutError, TimeoutError):
            if history_records > 0:
                _LOGGER.debug("[%s] d15508 timeout (no reply)", ble_device.address)

        # 4. Offline flash history (two-step probe 10 -> target <= 80, matching official app)
        history_samples: list[HistorySample] = []
        crank_ts_from_history: datetime | None = None
        if history_records > 0:
            await asyncio.sleep(0.08)
            target_count = max(1, min(history_records, HISTORY_MAX_RECORDS))
            probe_count = min(HISTORY_PROBE_RECORDS, target_count)
            raw_parts = await _fetch_history_once(client, probe_count, wait_s=3.0)
            if raw_parts and target_count > probe_count:
                await asyncio.sleep(0.08)
                ext_parts = await _fetch_history_once(client, target_count, wait_s=5.0)
                if ext_parts:
                    raw_parts = ext_parts

            if raw_parts:
                history_samples, crank_ts_from_history = _parse_history_hex(
                    "".join(raw_parts), reference_time
                )
                _LOGGER.debug(
                    "[%s] d15505 requested=%d parsed=%d crank_ts=%s",
                    ble_device.address,
                    target_count,
                    len(history_samples),
                    crank_ts_from_history.isoformat() if crank_ts_from_history else None,
                )

        # 5. Cranking waveform (lightweight check on every poll; extended wait on return/sync)
        cranking_data: CrankingData | None = None
        if fetch_cranking:
            _LOGGER.debug(
                "[%s] Requesting d15503 (device_flag=0x%02x, post_ack=%.2fs)",
                ble_device.address,
                device_flag,
                cranking_post_ack_timeout,
            )
            await _send(client, CMD_CRANKING)

            try:
                await asyncio.wait_for(crank_ack_event.wait(), timeout=1.5)
            except (asyncio.TimeoutError, TimeoutError):
                pass

            if not crank_started_event.is_set():
                try:
                    await asyncio.wait_for(
                        crank_started_event.wait(), timeout=cranking_post_ack_timeout
                    )
                except (asyncio.TimeoutError, TimeoutError):
                    _LOGGER.debug(
                        "[%s] d15503: no stored cranking curve after ACK (ack=%s)",
                        ble_device.address,
                        crank_ack_event.is_set(),
                    )

            if crank_started_event.is_set():
                try:
                    await asyncio.wait_for(crank_done_event.wait(), timeout=4.5)
                    if crank_hex_parts:
                        cranking_data = _parse_cranking_hex("".join(crank_hex_parts))
                        if cranking_data is not None:
                            _assign_cranking_timestamp(
                                cranking_data, reference_time, crank_ts_from_history
                            )
                except (asyncio.TimeoutError, TimeoutError):
                    collecting_crank = False
                    _LOGGER.debug("[%s] Timeout waiting for cranking fffefe", ble_device.address)

        # 6. Live telemetry (also handle a spontaneous live cranking push if engine starts mid-poll)
        await _send(client, CMD_LIVE)
        try:
            await asyncio.wait_for(live_event.wait(), timeout=timeout)
        except (asyncio.TimeoutError, TimeoutError):
            if crank_started_event.is_set() and not crank_done_event.is_set():
                await asyncio.wait_for(crank_done_event.wait(), timeout=4.5)
            if cranking_data is None and crank_done_event.is_set() and crank_hex_parts:
                cranking_data = _parse_cranking_hex("".join(crank_hex_parts))
                if cranking_data is not None:
                    _assign_cranking_timestamp(cranking_data, reference_time, None)
                await _send(client, CMD_LIVE)
                await asyncio.wait_for(live_event.wait(), timeout=timeout)
            else:
                raise

        if live_packet is None:
            raise TimeoutError("Live telemetry packet not received")

        temp_sign = -1 if live_packet[3] == 0x01 else 1
        temperature = temp_sign * int(live_packet[4])
        charging_flag = int(live_packet[5])
        soc = int(live_packet[6])
        voltage = round(int.from_bytes(live_packet[7:9], "big") / 100.0, 2)

        if cranking_data is not None:
            cranking_data.battery_temp_c = temperature
            cranking_data.resting_soc = soc

        _LOGGER.debug(
            "[%s] d15507 raw=%s V=%.2f SoC=%d%% T=%dC chg_flag=0x%02x dev_flag=0x%02x",
            ble_device.address,
            live_packet.hex(),
            voltage,
            soc,
            temperature,
            charging_flag,
            device_flag,
        )

        return BM6Telemetry(
            voltage=voltage,
            soc=soc,
            temperature=temperature,
            charging_flag=charging_flag,
            device_flag=device_flag,
            cranking=cranking_data,
            history=history_samples,
        )
    finally:
        try:
            await client.stop_notify(UUID_CHAR_NOTIFY)
        except Exception:  # noqa: BLE001
            pass
        try:
            await client.disconnect()
        except Exception:  # noqa: BLE001
            pass
