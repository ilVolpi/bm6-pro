"""BLE protocol handler and AES-128-ECB codec for BM6 sensors."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .const import (
    BM6_AES_KEY,
    CRANKING_P3_STEP_SECONDS,
    HISTORY_INACTIVITY_TIMEOUT_S,
    HISTORY_MAX_TOTAL_TIMEOUT_S,
    HISTORY_PROBE_RECORDS,
    HISTORY_PROTOCOL_MAX_RECORDS,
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
      80 records -> d1550500000000005000000000000000
      89 records -> d1550500000000005900000000000000
    """
    count = max(1, min(record_count, HISTORY_PROTOCOL_MAX_RECORDS))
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
class HistoryTransferStats:
    """Transfer integrity and diagnostic summary for a d15505 flash history read."""

    requested: int
    ack_count: int | None = None
    trailer_records: int | None = None
    chunks: int = 0
    payload_bytes: int = 0
    trailer_declared_bytes: int | None = None
    expected_declared_bytes: int = 0
    parsed_samples: int = 0
    zero_words: int = 0
    ff_words: int = 0
    invalid_words: int = 0
    marker_words: int = 0
    first_ff_record: int | None = None
    wrap_detected_at_record: int | None = None
    elapsed_ms: int = 0
    complete: bool = False
    integrity_ok: bool = False
    oldest_timestamp: str | None = None
    newest_timestamp: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize stats to a compact JSON-safe dict."""
        return {
            "requested": self.requested,
            "ack_count": self.ack_count,
            "trailer_records": self.trailer_records,
            "chunks": self.chunks,
            "payload_bytes": self.payload_bytes,
            "trailer_declared_bytes": self.trailer_declared_bytes,
            "expected_declared_bytes": self.expected_declared_bytes,
            "parsed_samples": self.parsed_samples,
            "zero_words": self.zero_words,
            "ff_words": self.ff_words,
            "invalid_words": self.invalid_words,
            "marker_words": self.marker_words,
            "first_ff_record": self.first_ff_record,
            "wrap_detected_at_record": self.wrap_detected_at_record,
            "elapsed_ms": self.elapsed_ms,
            "complete": self.complete,
            "integrity_ok": self.integrity_ok,
            "oldest_timestamp": self.oldest_timestamp,
            "newest_timestamp": self.newest_timestamp,
        }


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
    history_stats: HistoryTransferStats | None = None
    raw_history_hex: str | None = None


_BM6_AES_CIPHER = Cipher(algorithms.AES(BM6_AES_KEY), modes.ECB())


def _encrypt_block(plain: bytes) -> bytes:
    encryptor = _BM6_AES_CIPHER.encryptor()
    return encryptor.update(plain) + encryptor.finalize()


def _decrypt_blocks(raw: bytearray | bytes) -> bytes:
    if len(raw) == 0 or len(raw) % 16 != 0:
        return bytes(raw)
    decryptor = _BM6_AES_CIPHER.decryptor()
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


def _detect_ring_wrap(payload_hex: str) -> int | None:
    """Detect circular flash wrap-around by locating a repeated high-entropy block
    and confirming full-overlap equality from the start of the dump.

    Returns the ring buffer period in 4-byte records if a genuine wrap-around is detected,
    else None. Guards against both flat resting plateaus and periodic smart-charger cycles.
    """
    total_words = len(payload_hex) // 8
    window_words = 60
    min_period_words = 3600  # >= 5 days (avoids 24h / OptiMate cycle false positives)
    if total_words < min_period_words + window_words:
        return None

    max_anchor = min(total_words - min_period_words - window_words, 4000)
    for anchor in range(0, max_anchor + 1, 20):
        start_c = anchor * 8
        block = payload_hex[start_c : start_c + window_words * 8]
        distinct = {
            block[j : j + 8]
            for j in range(0, len(block), 8)
            if block[j : j + 8] not in ("00000000", "ffffffff")
        }
        if len(distinct) < 4:
            continue

        search_from = (anchor + min_period_words) * 8
        while True:
            pos = payload_hex.find(block, search_from)
            if pos == -1:
                break
            if pos % 8 == 0:
                period = (pos // 8) - anchor
                # Verify that the wrapped tail matches the start of the buffer (>= 98% over up to 240 words)
                overlap = min(total_words - period, 240)
                if overlap >= window_words:
                    matches = sum(
                        1
                        for k in range(overlap)
                        if payload_hex[k * 8 : (k + 1) * 8]
                        == payload_hex[(period + k) * 8 : (period + k + 1) * 8]
                    )
                    if matches / overlap >= 0.98:
                        return period
            search_from = pos + 8
        # Checked a high-entropy anchor across the entire buffer without confirming a ring wrap
        return None

    return None


def _parse_history_hex(
    hex_stream: str, reference_time: datetime
) -> tuple[list[HistorySample], datetime | None, dict[str, int | None]]:
    """Parse buffered offline history records (1 step = 120s backwards from reference_time).

    Verified flags & markers:
      - 00000000: zero padding / event gap
      - ffffffff: erased / unwritten flash word
      - 00000001 / 00010001: trip/event separator marker
      - flag == 2: charging onset (engine or smart maintainer)
      - flag == 4: charging/trip stop
      - fffefe <uint24_be total_bytes>: transfer terminator (total_bytes == count*4 + 9)
    """
    end_marker = hex_stream.find("fffefe")
    trailer_declared_bytes: int | None = None
    if end_marker != -1:
        payload = hex_stream[:end_marker]
        trailer_slice = hex_stream[end_marker + 6 : end_marker + 12]
        if len(trailer_slice) == 6:
            try:
                trailer_declared_bytes = int(trailer_slice, 16)
            except ValueError:
                trailer_declared_bytes = None
    else:
        payload = hex_stream

    usable_len = (len(payload) // 8) * 8
    raw_payload_bytes = len(payload) // 2

    # Detect erased flash boundary (4+ consecutive 0xFFFFFFFF words, 4-byte word aligned) & ring-buffer wrap-around
    first_ff_record: int | None = None
    ff_marker = "ffffffff" * 4
    ff_search_pos = 0
    while True:
        ff_run_pos = payload.find(ff_marker, ff_search_pos)
        if ff_run_pos == -1:
            break
        if ff_run_pos % 8 == 0:
            first_ff_record = ff_run_pos // 8
            break
        ff_search_pos = ff_run_pos + 1

    parse_limit_len = usable_len
    if (
        trailer_declared_bytes is not None
        and trailer_declared_bytes >= 13
        and (trailer_declared_bytes - 9) % 4 == 0
    ):
        trailer_payload_bytes = trailer_declared_bytes - 9
        if trailer_payload_bytes <= raw_payload_bytes:
            # Exclude 160-byte BLE chunk padding past the firmware-declared payload end
            parse_limit_len = min(parse_limit_len, trailer_payload_bytes * 2)

    wrap_detected_at = _detect_ring_wrap(payload[:parse_limit_len])
    if wrap_detected_at is not None:
        parse_limit_len = min(parse_limit_len, wrap_detected_at * 8)

    samples: list[HistorySample] = []
    step_index = 0
    last_marker_time: datetime | None = None
    zero_words = 0
    ff_words = 0
    invalid_words = 0
    marker_words = 0

    for i in range(0, parse_limit_len, 8):
        word = payload[i : i + 8]
        if word == "00000000":
            zero_words += 1
            continue
        if word == "ffffffff":
            ff_words += 1
            continue
        if word in HISTORY_MARKERS:
            marker_words += 1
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
            invalid_words += 1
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
    parse_meta: dict[str, int | None] = {
        "payload_bytes": raw_payload_bytes,
        "trailer_declared_bytes": trailer_declared_bytes,
        "zero_words": zero_words,
        "ff_words": ff_words,
        "invalid_words": invalid_words,
        "marker_words": marker_words,
        "first_ff_record": first_ff_record,
        "wrap_detected_at_record": wrap_detected_at,
    }
    return samples, last_marker_time, parse_meta


def _assign_cranking_timestamp(
    cranking: CrankingData,
    reference_time: datetime,
    crank_ts_from_history: datetime | None,
) -> None:
    """Resolve cranking event timestamp with explicit provenance.

    Calibrated empirically across multiple BM6 units (p3=10 -> 20 min, p3=2 -> 4 min):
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
    device_label: str | None = None,
    keep_raw_history: bool = False,
    ble_device_callback: Callable[[], BLEDevice | None] | None = None,
) -> BM6Telemetry:
    """Execute a complete GATT polling session with a BM6 sensor."""
    label = device_label or ble_device.address
    disconnected_event = asyncio.Event()
    info_event = asyncio.Event()
    ping_event = asyncio.Event()
    mode_event = asyncio.Event()
    history_event = asyncio.Event()
    history_chunk_event = asyncio.Event()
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
    history_ack_count: int | None = None
    collecting_history = False
    crank_hex_parts: list[str] = []
    collecting_crank = False
    live_packet: bytes | None = None

    def _on_disconnect(_client: Any) -> None:
        disconnected_event.set()

    async def _wait_event(event: asyncio.Event, wait_timeout: float) -> None:
        """Wait for an event while failing fast if the BLE link drops mid-session."""
        if event.is_set():
            return
        if disconnected_event.is_set():
            raise BleakError(f"[{label}] Disconnected mid-session")

        ev_task = asyncio.create_task(event.wait())
        disc_task = asyncio.create_task(disconnected_event.wait())
        try:
            done, pending = await asyncio.wait(
                (ev_task, disc_task),
                timeout=wait_timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

            if event.is_set():
                return
            if disconnected_event.is_set():
                raise BleakError(f"[{label}] Disconnected mid-session")
            if not done:
                raise TimeoutError()
        except BaseException:
            for task in (ev_task, disc_task):
                if not task.done():
                    task.cancel()
            await asyncio.gather(ev_task, disc_task, return_exceptions=True)
            raise

    def _on_notify(_sender: Any, data: bytearray) -> None:
        nonlocal device_flag, info_hex, ping_hex, mode_hex
        nonlocal history_ack_seen, history_ack_count, collecting_history
        nonlocal collecting_crank, live_packet
        plain = _decrypt_blocks(data)
        hex_str = plain.hex()

        if waiting_history:
            history_chunk_event.set()
            chunk_no = len(history_hex_parts)
            is_trailer = "fffefe" in hex_str or (
                collecting_history
                and history_hex_parts
                and "fffefe" in (history_hex_parts[-1] + hex_str)
            )
            if (
                not collecting_history
                or chunk_no < 3
                or chunk_no % 50 == 0
                or is_trailer
                or (len(data) % 16 != 0)
            ):
                _LOGGER.debug(
                    "[%s] d15505-rx chunk=%d raw_len=%d mod16=%d collecting=%s head=%s tail=%s",
                    label,
                    chunk_no,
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
            if len(plain) >= 5:
                history_ack_count = int.from_bytes(plain[3:5], "big")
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
            _LOGGER.debug("[%s] Unhandled BM6 frame: %s", label, hex_str)

    async def _send(client: BleakClientWithServiceCache, cmd: bytes) -> None:
        if disconnected_event.is_set():
            raise BleakError(f"[{label}] Disconnected before write")
        await client.write_gatt_char(UUID_CHAR_WRITE, _encrypt_block(cmd), response=False)

    async def _fetch_history_once(
        client: BleakClientWithServiceCache,
        count: int,
        inactivity_s: float = HISTORY_INACTIVITY_TIMEOUT_S,
        max_total_s: float = HISTORY_MAX_TOTAL_TIMEOUT_S,
    ) -> tuple[list[str], int | None, bool, int]:
        """Request `count` flash records using an inter-packet inactivity watchdog."""
        nonlocal waiting_history, history_ack_seen, history_ack_count, collecting_history
        history_hex_parts.clear()
        history_event.clear()
        history_chunk_event.clear()
        history_ack_seen = False
        history_ack_count = None
        collecting_history = False
        waiting_history = True
        cmd_hist = _build_history_cmd(count)
        t_start = time.monotonic()
        deadline = t_start + max_total_s
        _LOGGER.debug(
            "[%s] d15505-tx count=%d hex=%s",
            label,
            count,
            cmd_hist.hex(),
        )
        try:
            await _send(client, cmd_hist)
            while not history_event.is_set():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"exceeded max total timeout ({max_total_s:.0f}s)")
                await _wait_event(
                    history_chunk_event,
                    min(inactivity_s, remaining),
                )
                history_chunk_event.clear()
            elapsed_ms = round((time.monotonic() - t_start) * 1000)
            return list(history_hex_parts), history_ack_count, True, elapsed_ms
        except BleakError:
            elapsed_ms = round((time.monotonic() - t_start) * 1000)
            _LOGGER.debug(
                "[%s] Disconnected reading flash history count=%d after %dms (ack=%s ack_count=%s chunks=%d)",
                label,
                count,
                elapsed_ms,
                history_ack_seen,
                history_ack_count,
                len(history_hex_parts),
            )
            raise
        except (asyncio.TimeoutError, TimeoutError):
            elapsed_ms = round((time.monotonic() - t_start) * 1000)
            _LOGGER.debug(
                "[%s] Timeout reading flash history count=%d after %dms (ack=%s ack_count=%s chunks=%d)",
                label,
                count,
                elapsed_ms,
                history_ack_seen,
                history_ack_count,
                len(history_hex_parts),
            )
            return list(history_hex_parts), history_ack_count, False, elapsed_ms
        finally:
            waiting_history = False
            collecting_history = False

    client = await establish_connection(
        BleakClientWithServiceCache,
        ble_device,
        ble_device.address,
        disconnected_callback=_on_disconnect,
        max_attempts=2,
        ble_device_callback=ble_device_callback,
    )

    try:
        await client.start_notify(UUID_CHAR_NOTIFY, _on_notify)
        _LOGGER.debug(
            "[%s] Connected mtu_size=%s",
            label,
            getattr(client, "mtu_size", "n/a"),
        )
        await asyncio.sleep(0.08)

        # 1. Info
        await _send(client, CMD_INFO)
        await _wait_event(info_event, 2.5)
        _LOGGER.debug(
            "[%s] d15501 raw=%s device_flag=0x%02x",
            label,
            info_hex,
            device_flag,
        )

        # 2. Ping (Android-matched pacing when fetching flash history)
        if history_records > 0:
            await asyncio.sleep(0.25)
        await _send(client, CMD_PING)
        await _wait_event(ping_event, 2.5)
        if history_records > 0:
            _LOGGER.debug("[%s] d15502 raw=%s", label, ping_hex)
            await asyncio.sleep(0.08)

        # 3. Mode ack (verified same sequence as official app: d15508 before d15505/d15503)
        cmd_mode = bytes([0xD1, 0x55, 0x08, device_flag]) + b"\x00" * 12
        await _send(client, cmd_mode)
        try:
            await _wait_event(mode_event, 1.5)
            if history_records > 0:
                _LOGGER.debug("[%s] d15508 raw=%s", label, mode_hex)
        except (asyncio.TimeoutError, TimeoutError):
            if history_records > 0:
                _LOGGER.debug("[%s] d15508 timeout (no reply)", label)

        # 4. Offline flash history (probe 10 -> target count, with inter-packet watchdog & integrity check)
        history_samples: list[HistorySample] = []
        history_stats: HistoryTransferStats | None = None
        raw_history_hex: str | None = None
        crank_ts_from_history: datetime | None = None
        if history_records > 0:
            await asyncio.sleep(0.08)
            target_count = max(1, min(history_records, HISTORY_PROTOCOL_MAX_RECORDS))
            probe_count = min(HISTORY_PROBE_RECORDS, target_count)
            raw_parts, ack_cnt, complete, elapsed_ms = await _fetch_history_once(
                client,
                probe_count,
                inactivity_s=HISTORY_INACTIVITY_TIMEOUT_S,
                max_total_s=10.0,
            )
            final_requested = probe_count
            if complete and raw_parts and target_count > probe_count:
                await asyncio.sleep(0.08)
                ext_parts, ext_ack, ext_complete, ext_ms = await _fetch_history_once(
                    client,
                    target_count,
                    inactivity_s=HISTORY_INACTIVITY_TIMEOUT_S,
                    max_total_s=HISTORY_MAX_TOTAL_TIMEOUT_S,
                )
                if ext_parts or ext_ack is not None:
                    raw_parts = ext_parts
                    ack_cnt = ext_ack
                    complete = ext_complete
                    elapsed_ms = ext_ms
                    final_requested = target_count
                else:
                    # Target request got no response at all: report failure accurately without hiding it
                    final_requested = target_count
                    ack_cnt = ext_ack
                    complete = False
                    elapsed_ms = ext_ms
                    raw_parts = []

            effective_count = ack_cnt if (ack_cnt is not None and ack_cnt > 0) else final_requested
            expected_declared = effective_count * 4 + 9

            if raw_parts:
                full_hist_hex = "".join(raw_parts)
                history_samples, crank_ts_from_history, pmeta = _parse_history_hex(
                    full_hist_hex, reference_time
                )
                payload_bytes = int(pmeta["payload_bytes"] or 0)
                trailer_bytes = pmeta["trailer_declared_bytes"]
                trailer_payload = (
                    (trailer_bytes - 9) if trailer_bytes is not None else -1
                )
                trailer_records = (
                    (trailer_payload // 4)
                    if (trailer_payload >= 4 and trailer_payload % 4 == 0)
                    else None
                )
                # Validate received payload against the BM6 firmware's own fffefe trailer count.
                # At full circular flash, BM6 ACKs max capacity (e.g. 51792) while transmitting up
                # to the oldest intact NOR sector (~50251) and writing that exact byte count + 9
                # into fffefe. Requiring 0 <= (payload_bytes - trailer_payload) < 160 allows valid
                # 160-byte BLE chunk padding (0..156 B) while catching any dropped/duplicated chunk.
                integrity_ok = (
                    complete
                    and trailer_records is not None
                    and (ack_cnt is None or ack_cnt <= 0 or trailer_records <= ack_cnt)
                    and 0 <= (payload_bytes - trailer_payload) < 160
                )
                if keep_raw_history:
                    end_pos = full_hist_hex.find("fffefe")
                    payload_only = full_hist_hex[:end_pos] if end_pos != -1 else full_hist_hex
                    if trailer_records is not None and trailer_payload <= payload_bytes:
                        raw_history_hex = payload_only[: trailer_payload * 2]
                    else:
                        raw_history_hex = payload_only[: (len(payload_only) // 8) * 8]

                history_stats = HistoryTransferStats(
                    requested=final_requested,
                    ack_count=ack_cnt,
                    trailer_records=trailer_records,
                    chunks=len(raw_parts),
                    payload_bytes=payload_bytes,
                    trailer_declared_bytes=trailer_bytes,
                    expected_declared_bytes=expected_declared,
                    parsed_samples=len(history_samples),
                    zero_words=int(pmeta["zero_words"] or 0),
                    ff_words=int(pmeta["ff_words"] or 0),
                    invalid_words=int(pmeta["invalid_words"] or 0),
                    marker_words=int(pmeta["marker_words"] or 0),
                    first_ff_record=pmeta["first_ff_record"],
                    wrap_detected_at_record=pmeta["wrap_detected_at_record"],
                    elapsed_ms=elapsed_ms,
                    complete=complete,
                    integrity_ok=integrity_ok,
                    oldest_timestamp=history_samples[0].timestamp.isoformat() if history_samples else None,
                    newest_timestamp=history_samples[-1].timestamp.isoformat() if history_samples else None,
                )
                _LOGGER.debug(
                    "[%s] d15505 requested=%d ack=%s trailer_recs=%s parsed=%d chunks=%d bytes=%d trailer=%s/%d zeros=%d ff=%d first_ff=%s wrap_at=%s complete=%s integrity_ok=%s elapsed=%dms",
                    label,
                    history_stats.requested,
                    history_stats.ack_count,
                    history_stats.trailer_records,
                    history_stats.parsed_samples,
                    history_stats.chunks,
                    history_stats.payload_bytes,
                    history_stats.trailer_declared_bytes,
                    history_stats.expected_declared_bytes,
                    history_stats.zero_words,
                    history_stats.ff_words,
                    history_stats.first_ff_record,
                    history_stats.wrap_detected_at_record,
                    history_stats.complete,
                    history_stats.integrity_ok,
                    history_stats.elapsed_ms,
                )
            else:
                history_stats = HistoryTransferStats(
                    requested=final_requested,
                    ack_count=ack_cnt,
                    expected_declared_bytes=expected_declared,
                    elapsed_ms=elapsed_ms,
                    complete=False,
                    integrity_ok=False,
                )

        # 5. Cranking waveform (lightweight check on every poll; extended wait on return/sync)
        cranking_data: CrankingData | None = None
        if fetch_cranking:
            _LOGGER.debug(
                "[%s] Requesting d15503 (device_flag=0x%02x, post_ack=%.2fs)",
                label,
                device_flag,
                cranking_post_ack_timeout,
            )
            await _send(client, CMD_CRANKING)

            try:
                await _wait_event(crank_ack_event, 1.5)
            except (asyncio.TimeoutError, TimeoutError):
                pass

            if not crank_started_event.is_set():
                try:
                    await _wait_event(crank_started_event, cranking_post_ack_timeout)
                except (asyncio.TimeoutError, TimeoutError):
                    _LOGGER.debug(
                        "[%s] d15503: no stored cranking curve after ACK (ack=%s)",
                        label,
                        crank_ack_event.is_set(),
                    )

            if crank_started_event.is_set():
                try:
                    await _wait_event(crank_done_event, 4.5)
                    if crank_hex_parts:
                        cranking_data = _parse_cranking_hex("".join(crank_hex_parts))
                        if cranking_data is not None:
                            _assign_cranking_timestamp(
                                cranking_data, reference_time, crank_ts_from_history
                            )
                except (asyncio.TimeoutError, TimeoutError):
                    collecting_crank = False
                    _LOGGER.debug("[%s] Timeout waiting for cranking fffefe", label)

        # 6. Live telemetry (also handle a spontaneous live cranking push if engine starts mid-poll)
        await _send(client, CMD_LIVE)
        try:
            await _wait_event(live_event, timeout)
        except (asyncio.TimeoutError, TimeoutError):
            if crank_started_event.is_set() and not crank_done_event.is_set():
                await _wait_event(crank_done_event, 4.5)
                if cranking_data is None and crank_done_event.is_set() and crank_hex_parts:
                    cranking_data = _parse_cranking_hex("".join(crank_hex_parts))
                    if cranking_data is not None:
                        _assign_cranking_timestamp(cranking_data, reference_time, None)
                await _send(client, CMD_LIVE)
                await _wait_event(live_event, timeout)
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
            label,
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
            history_stats=history_stats,
            raw_history_hex=raw_history_hex,
        )
    finally:
        if getattr(client, "is_connected", False) and not disconnected_event.is_set():
            try:
                await asyncio.wait_for(
                    client.stop_notify(UUID_CHAR_NOTIFY), timeout=2.0
                )
            except Exception:  # noqa: BLE001
                pass
        try:
            await asyncio.wait_for(client.disconnect(), timeout=5.0)
        except Exception:  # noqa: BLE001
            pass


async def async_run_live_session(
    ble_device: BLEDevice,
    stop_event: asyncio.Event,
    duration_s: float,
    on_sample: Callable[[BM6Telemetry], Any],
    sample_interval_s: float = 2.0,
    timeout: float = 8.0,
    device_label: str | None = None,
    ble_device_callback: Callable[[], BLEDevice | None] | None = None,
    end_mono_getter: Callable[[], float] | None = None,
) -> None:
    """Maintain a dedicated GATT connection and stream live d15507 telemetry until stopped or expired."""
    label = device_label or ble_device.address
    disconnected_event = asyncio.Event()
    info_event = asyncio.Event()
    ping_event = asyncio.Event()
    mode_event = asyncio.Event()
    live_event = asyncio.Event()

    device_flag = 0x01
    live_packet: bytes | None = None

    def _on_disconnect(_client: Any) -> None:
        disconnected_event.set()

    async def _wait_or_stop(event: asyncio.Event, wait_timeout: float) -> None:
        if event.is_set():
            return
        if stop_event.is_set():
            return
        if disconnected_event.is_set():
            raise BleakError(f"[{label}] Disconnected mid-session")

        ev_task = asyncio.create_task(event.wait())
        disc_task = asyncio.create_task(disconnected_event.wait())
        stop_task = asyncio.create_task(stop_event.wait())
        try:
            done, pending = await asyncio.wait(
                (ev_task, disc_task, stop_task),
                timeout=wait_timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

            if stop_event.is_set() or event.is_set():
                return
            if disconnected_event.is_set():
                raise BleakError(f"[{label}] Disconnected mid-session")
            if not done:
                raise TimeoutError()
        except BaseException:
            for task in (ev_task, disc_task, stop_task):
                if not task.done():
                    task.cancel()
            await asyncio.gather(ev_task, disc_task, stop_task, return_exceptions=True)
            raise

    def _on_notify(_sender: Any, data: bytearray) -> None:
        nonlocal device_flag, live_packet
        plain = _decrypt_blocks(data)
        hex_str = plain.hex()
        if hex_str.startswith("d15501"):
            if len(plain) >= 7:
                device_flag = plain[6]
            info_event.set()
        elif hex_str.startswith("d15502"):
            ping_event.set()
        elif hex_str.startswith("d15508"):
            mode_event.set()
        elif hex_str.startswith("d15507") and len(plain) >= 9 and not hex_str.startswith("d15507ff"):
            live_packet = plain
            live_event.set()

    client = await establish_connection(
        BleakClientWithServiceCache,
        ble_device,
        ble_device.address,
        disconnected_callback=_on_disconnect,
        max_attempts=2,
        ble_device_callback=ble_device_callback,
    )

    try:
        await client.start_notify(UUID_CHAR_NOTIFY, _on_notify)
        await asyncio.sleep(0.08)

        async def _send_cmd(cmd: bytes) -> None:
            if disconnected_event.is_set():
                raise BleakError(f"[{label}] Disconnected before write")
            await client.write_gatt_char(UUID_CHAR_WRITE, _encrypt_block(cmd), response=False)

        await _send_cmd(CMD_INFO)
        await _wait_or_stop(info_event, 2.5)
        if stop_event.is_set():
            return

        await _send_cmd(CMD_PING)
        await _wait_or_stop(ping_event, 2.5)
        if stop_event.is_set():
            return

        cmd_mode = bytes([0xD1, 0x55, 0x08, device_flag]) + b"\x00" * 12
        await _send_cmd(cmd_mode)
        try:
            await _wait_or_stop(mode_event, 1.5)
        except (asyncio.TimeoutError, TimeoutError):
            pass

        default_end_mono = time.monotonic() + max(1.0, duration_s)
        while not stop_event.is_set() and time.monotonic() < (
            end_mono_getter() if end_mono_getter is not None else default_end_mono
        ):
            live_packet = None
            live_event.clear()
            await _send_cmd(CMD_LIVE)
            await _wait_or_stop(live_event, timeout)
            if stop_event.is_set():
                break
            if live_packet is None:
                raise TimeoutError("Live telemetry packet not received")

            temp_sign = -1 if live_packet[3] == 0x01 else 1
            temperature = temp_sign * int(live_packet[4])
            charging_flag = int(live_packet[5])
            soc = int(live_packet[6])
            voltage = round(int.from_bytes(live_packet[7:9], "big") / 100.0, 2)

            res = on_sample(
                BM6Telemetry(
                    voltage=voltage,
                    soc=soc,
                    temperature=temperature,
                    charging_flag=charging_flag,
                    device_flag=device_flag,
                )
            )
            if asyncio.iscoroutine(res):
                await res

            cur_end = end_mono_getter() if end_mono_getter is not None else default_end_mono
            remaining = cur_end - time.monotonic()
            if remaining <= 0:
                break
            try:
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=min(sample_interval_s, remaining),
                )
                break
            except (asyncio.TimeoutError, TimeoutError):
                pass
    finally:
        if getattr(client, "is_connected", False) and not disconnected_event.is_set():
            try:
                await asyncio.wait_for(
                    client.stop_notify(UUID_CHAR_NOTIFY), timeout=2.0
                )
            except Exception:  # noqa: BLE001
                pass
        try:
            await asyncio.wait_for(client.disconnect(), timeout=5.0)
        except Exception:  # noqa: BLE001
            pass
