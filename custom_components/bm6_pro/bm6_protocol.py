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

from .const import BM6_AES_KEY, HISTORY_STEP_SECONDS, UUID_CHAR_NOTIFY, UUID_CHAR_WRITE

_LOGGER = logging.getLogger(__name__)

CMD_INFO = bytes.fromhex("d1550100000000000000000000000000")
CMD_PING = bytes.fromhex("d1550200000000000000000000000000")
CMD_CRANKING = bytes.fromhex("d1550300000000000000000000000000")
CMD_LIVE = bytes.fromhex("d1550700000000000000000000000000")


def _build_history_cmd(record_count: int) -> bytes:
    """Build history dump request frame."""
    count = max(1, min(record_count, 500))
    return b"\xd1\x55\x05\x00\x00\x00\x00\x00" + count.to_bytes(2, "big") + b"\x00" * 6


@dataclass
class CrankingData:
    """Parsed engine cranking event data."""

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


@dataclass
class HistorySample:
    """Single historical flash record."""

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
    """Parse header and 12-bit 100 Hz cranking voltage waveform."""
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
    cranking_v = header_v if header_v > 0 else raw_min_v
    curve_duration_s = round(len(samples) * 0.01, 2)
    status_str = "low" if status_code == 0x02 else "normal"

    _LOGGER.debug(
        "Cranking parsed: header=%s status_code=0x%02x (%s) header_v=%.2fV raw_min=%.2fV dur=%dms p3=0x%04x samples=%d",
        header_hex,
        status_code,
        status_str,
        header_v,
        raw_min_v,
        duration_ms,
        p3,
        len(samples),
    )

    return CrankingData(
        cranking_voltage=cranking_v,
        raw_min_voltage=raw_min_v,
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
    """Parse buffered offline history records (1 step = 120s backwards from reference_time)."""
    end_marker = hex_stream.find("fffefe")
    payload = hex_stream[:end_marker] if end_marker != -1 else hex_stream
    usable_len = (len(payload) // 8) * 8

    samples: list[HistorySample] = []
    step_index = 0
    last_crank_time: datetime | None = None

    for i in range(0, usable_len, 8):
        word = payload[i : i + 8]
        if word == "00000000":
            continue
        if word == "00010001":
            if last_crank_time is None:
                last_crank_time = reference_time - timedelta(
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
    return samples, last_crank_time


async def async_poll_bm6(
    ble_device: BLEDevice,
    reference_time: datetime,
    fetch_cranking: bool = False,
    history_records: int = 0,
    timeout: float = 10.0,
) -> BM6Telemetry:
    """Execute a complete GATT polling session with a BM6 sensor."""
    info_event = asyncio.Event()
    ping_event = asyncio.Event()
    mode_event = asyncio.Event()
    history_event = asyncio.Event()
    crank_event = asyncio.Event()
    live_event = asyncio.Event()

    device_flag = 0x01
    info_hex = ""
    history_hex_parts: list[str] = []
    collecting_history = False
    crank_hex_parts: list[str] = []
    collecting_crank = False
    crank_empty = False
    live_packet: bytes | None = None

    def _on_notify(_sender: Any, data: bytearray) -> None:
        nonlocal device_flag, info_hex, collecting_history, collecting_crank, crank_empty, live_packet
        plain = _decrypt_blocks(data)
        hex_str = plain.hex()

        if hex_str.startswith("d15501"):
            info_hex = hex_str
            if len(plain) >= 7:
                device_flag = plain[6]
            info_event.set()
        elif hex_str.startswith("d15502"):
            ping_event.set()
        elif hex_str.startswith("d15508"):
            mode_event.set()
        elif hex_str.startswith("d15505"):
            collecting_history = True
        elif collecting_history:
            history_hex_parts.append(hex_str)
            if "fffefe" in hex_str:
                collecting_history = False
                history_event.set()
        elif hex_str.startswith("d15503ff"):
            crank_empty = True
            crank_event.set()
        elif hex_str.startswith("d15503"):
            collecting_crank = True
            crank_hex_parts.append(hex_str)
            if "fffefe" in hex_str:
                collecting_crank = False
                crank_event.set()
        elif collecting_crank:
            crank_hex_parts.append(hex_str)
            if "fffefe" in hex_str:
                collecting_crank = False
                crank_event.set()
        elif hex_str.startswith("d15507ff"):
            pass
        elif hex_str.startswith("d15507") and len(plain) >= 9:
            live_packet = plain
            live_event.set()
        elif hex_str.startswith("d155"):
            _LOGGER.debug("[%s] Unhandled BM6 frame: %s", ble_device.address, hex_str)

    async def _send(client: BleakClientWithServiceCache, cmd: bytes) -> None:
        await client.write_gatt_char(UUID_CHAR_WRITE, _encrypt_block(cmd), response=False)

    client = await establish_connection(
        BleakClientWithServiceCache,
        ble_device,
        ble_device.address,
        max_attempts=2,
    )

    try:
        await client.start_notify(UUID_CHAR_NOTIFY, _on_notify)
        await asyncio.sleep(0.08)

        # 1. Info & buffer flags
        await _send(client, CMD_INFO)
        await asyncio.wait_for(info_event.wait(), timeout=2.5)
        _LOGGER.debug(
            "[%s] d15501 raw=%s device_flag=0x%02x",
            ble_device.address,
            info_hex,
            device_flag,
        )

        # 2. Ping
        await _send(client, CMD_PING)
        await asyncio.wait_for(ping_event.wait(), timeout=2.5)

        # 3. Mode ack
        cmd_mode = bytes([0xD1, 0x55, 0x08, device_flag]) + b"\x00" * 12
        await _send(client, cmd_mode)
        try:
            await asyncio.wait_for(mode_event.wait(), timeout=1.5)
        except TimeoutError:
            pass

        # 4. Offline flash history (only when requested, e.g. on return or background startup)
        history_samples: list[HistorySample] = []
        crank_ts_from_history: datetime | None = None
        if history_records > 0:
            await _send(client, _build_history_cmd(history_records))
            try:
                await asyncio.wait_for(history_event.wait(), timeout=5.0)
                if history_hex_parts:
                    history_samples, crank_ts_from_history = _parse_history_hex(
                        "".join(history_hex_parts), reference_time
                    )
            except TimeoutError:
                collecting_history = False
                _LOGGER.debug("[%s] Timeout reading flash history", ble_device.address)

        # 5. Cranking waveform when forced or device_flag == 0x02
        cranking_data: CrankingData | None = None
        if fetch_cranking or device_flag == 0x02:
            _LOGGER.debug(
                "[%s] Requesting d15503 (fetch_cranking=%s, device_flag=0x%02x)",
                ble_device.address,
                fetch_cranking,
                device_flag,
            )
            await _send(client, CMD_CRANKING)
            try:
                await asyncio.wait_for(crank_event.wait(), timeout=3.5)
                if crank_empty:
                    _LOGGER.debug("[%s] d15503 reply: empty (d15503ff)", ble_device.address)
                elif crank_hex_parts:
                    cranking_data = _parse_cranking_hex("".join(crank_hex_parts))
                    if cranking_data is not None:
                        cranking_data.timestamp = crank_ts_from_history
            except TimeoutError:
                collecting_crank = False
                _LOGGER.debug("[%s] Timeout reading cranking curve", ble_device.address)
        else:
            _LOGGER.debug(
                "[%s] Skipping d15503 (fetch_cranking=False, device_flag=0x%02x)",
                ble_device.address,
                device_flag,
            )

        # 6. Live telemetry
        await _send(client, CMD_LIVE)
        await asyncio.wait_for(live_event.wait(), timeout=timeout)

        if live_packet is None:
            raise TimeoutError("Live telemetry packet not received")

        temp_sign = -1 if live_packet[3] == 0x01 else 1
        temperature = temp_sign * int(live_packet[4])
        charging_flag = int(live_packet[5])
        soc = int(live_packet[6])
        voltage = round(int.from_bytes(live_packet[7:9], "big") / 100.0, 2)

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
        await client.disconnect()
