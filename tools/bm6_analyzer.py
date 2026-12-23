#!/usr/bin/env python3
"""Standalone BM6 Pro raw flash dump analyzer, multi-month stitcher & community exporter.

Pure Python 3.10+ standard library (zero external dependencies).

Subcommands:
  stitch    Align and deduplicate overlapping .json.gz dumps (>70 days continuous timeline)
            using exact hex-block matching, and optionally export a 2-minute CSV.
  episodes  Extract charging / candidate engine-start episodes with diagnostic metrics
            (duration, V min/mean/max/std/max_step, delta-T, flags, zeros, markers, period)
            to test alternator vs smart-maintainer classification hypotheses.
  export    Build a shareable .json.gz research bundle. Always strips vehicle names and
            raw BLE MAC addresses, replacing the MAC with a stable HMAC-SHA256 vehicle_id
            keyed by a local secret salt (~/.bm6_pro_salt, never exported). Optionally
            attaches a strictly validated GitHub handle (--contributor @username) or omits
            it for anonymous data donations.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import statistics
import sys
from typing import Any

HISTORY_STEP_SECONDS = 120
HISTORY_MARKERS = ("00000001", "00010001")
DEFAULT_SALT_FILE = Path.home() / ".bm6_pro_salt"

# Official GitHub username syntax (1-39 chars, alphanumeric or single hyphens, no leading/trailing hyphen)
_GITHUB_HANDLE_RE = re.compile(r"^@?([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)$")


@dataclass
class DecodedRecord:
    """Single decoded 2-minute sample preserving raw word & event context."""

    timestamp: datetime
    voltage: float
    soc: int
    temperature: int
    flag: int
    raw_hex: str
    preceded_by_zero: bool = False
    preceded_by_marker: str = ""
    source_dump: str = ""


def load_dump_file(path: Path) -> dict[str, Any]:
    """Load a single .json or .json.gz raw dump (or a multi-dump export bundle)."""
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    return json.loads(path.read_text(encoding="utf-8"))


def collect_dumps(inputs: list[str]) -> list[tuple[Path, dict[str, Any]]]:
    """Expand files/directories into individual chronological raw dumps."""
    paths: list[Path] = []
    for raw_in in inputs:
        p = Path(raw_in)
        if p.is_dir():
            paths.extend(sorted(p.rglob("*.json.gz")))
            paths.extend(sorted(p.rglob("*.json")))
        elif p.is_file():
            paths.append(p)
        else:
            print(f"Warning: path not found: {p}", file=sys.stderr)

    dumps: list[tuple[Path, dict[str, Any]]] = []
    seen_paths: set[Path] = set()
    for p in paths:
        rp = p.resolve()
        if rp in seen_paths:
            continue
        seen_paths.add(rp)
        try:
            obj = load_dump_file(p)
        except Exception as err:
            print(f"Warning: skipping unreadable file {p}: {err}", file=sys.stderr)
            continue
        if isinstance(obj, dict) and "dumps" in obj and isinstance(obj["dumps"], list):
            for idx, sub in enumerate(obj["dumps"]):
                if isinstance(sub, dict) and "raw_payload_hex" in sub:
                    dumps.append((p.with_name(f"{p.name}#{idx}"), sub))
        elif isinstance(obj, dict) and "raw_payload_hex" in obj:
            dumps.append((p, obj))

    dumps.sort(key=lambda item: item[1].get("captured_at_utc", ""))
    return dumps


def decode_dump(
    dump: dict[str, Any],
    source_name: str = "",
) -> tuple[list[DecodedRecord], dict[str, Any]]:
    """Decode raw_payload_hex (newest-first) into chronological DecodedRecord list."""
    hex_payload: str = str(dump.get("raw_payload_hex", "")).lower()
    ref_time = datetime.fromisoformat(dump["captured_at_utc"]).astimezone(timezone.utc)
    usable_len = (len(hex_payload) // 8) * 8

    records_rev: list[DecodedRecord] = []
    invalid_words: list[tuple[int, str]] = []
    zero_count = 0
    ff_count = 0
    marker_counts: Counter[str] = Counter()

    step_index = 0
    saw_zero_after = False
    saw_marker_after = ""

    for i in range(0, usable_len, 8):
        word = hex_payload[i : i + 8]
        if word == "00000000":
            zero_count += 1
            saw_zero_after = True
            continue
        if word == "ffffffff":
            ff_count += 1
            continue
        if word in HISTORY_MARKERS:
            marker_counts[word] += 1
            saw_marker_after = word
            continue

        voltage_raw = int(word[0:3], 16)
        soc = int(word[3:5], 16)
        temp_raw = int(word[5:7], 16)
        flag = int(word[7:8], 16)
        voltage = round(voltage_raw / 100.0, 2)

        if not (5.0 <= voltage <= 18.0 and 0 <= soc <= 100):
            invalid_words.append((step_index, word))
            step_index += 1
            saw_zero_after = False
            saw_marker_after = ""
            continue

        temperature = -(temp_raw & 0x7F) if (temp_raw & 0x80) else temp_raw
        ts = ref_time - timedelta(seconds=step_index * HISTORY_STEP_SECONDS)
        records_rev.append(
            DecodedRecord(
                timestamp=ts,
                voltage=voltage,
                soc=soc,
                temperature=temperature,
                flag=flag,
                raw_hex=word,
                preceded_by_zero=saw_zero_after,
                preceded_by_marker=saw_marker_after,
                source_dump=source_name,
            )
        )
        step_index += 1
        saw_zero_after = False
        saw_marker_after = ""

    records_rev.reverse()
    summary = {
        "valid": len(records_rev),
        "zeros": zero_count,
        "ff": ff_count,
        "markers": dict(marker_counts),
        "invalid_count": len(invalid_words),
        "invalid_samples": invalid_words[:20],
    }
    return records_rev, summary


def stitch_dumps(
    dumps: list[tuple[Path, dict[str, Any]]],
) -> tuple[list[DecodedRecord], list[dict[str, Any]]]:
    """Stitch multiple chronological dumps into one deduplicated continuous timeline.

    Uses exact hex-word block matching in the overlap region (removing +-120s clock jitter
    between consecutive dumps) and falls back to timestamp de-duplication on flat plateaus.
    """
    if not dumps:
        return [], []

    per_dump_meta: list[dict[str, Any]] = []
    combined: list[DecodedRecord] = []

    for path, dump in dumps:
        recs, meta = decode_dump(dump, source_name=path.name)
        meta["file"] = path.name
        meta["captured_at_utc"] = dump.get("captured_at_utc")
        meta["method"] = "base" if not combined else "append"
        per_dump_meta.append(meta)

        if not recs:
            continue
        if not combined:
            combined = list(recs)
            continue

        if recs[0].timestamp > combined[-1].timestamp + timedelta(seconds=HISTORY_STEP_SECONDS * 2):
            combined.extend(recs)
            meta["method"] = "disjoint_append"
            continue

        matched_idx_in_new: int | None = None
        window = 15
        tail_len = min(len(combined), 2500)
        tail_words = [r.raw_hex for r in combined[-tail_len:]]
        new_words = [r.raw_hex for r in recs]

        if len(tail_words) >= window and len(new_words) >= window:
            for anchor_back in range(0, len(tail_words) - window + 1, 5):
                start_t = len(tail_words) - window - anchor_back
                block = tail_words[start_t : start_t + window]
                if len(set(block)) < 3:
                    continue
                anchor_ts = combined[len(combined) - tail_len + start_t].timestamp
                for j in range(0, len(new_words) - window + 1):
                    if new_words[j] != block[0]:
                        continue
                    if abs((recs[j].timestamp - anchor_ts).total_seconds()) > 900:
                        continue
                    if new_words[j : j + window] == block:
                        offset_to_end = len(tail_words) - start_t
                        candidate_cut = j + offset_to_end
                        if 0 <= candidate_cut <= len(recs):
                            matched_idx_in_new = candidate_cut
                            meta["method"] = f"hex_aligned(overlap={candidate_cut})"
                            break
                if matched_idx_in_new is not None:
                    break

        if matched_idx_in_new is not None:
            combined.extend(recs[matched_idx_in_new:])
        else:
            cutoff = combined[-1].timestamp + timedelta(seconds=60)
            added = [r for r in recs if r.timestamp > cutoff]
            combined.extend(added)
            meta["method"] = f"timestamp_cutoff(added={len(added)})"

    return combined, per_dump_meta


def extract_charging_episodes(
    records: list[DecodedRecord],
    charge_v_threshold: float = 13.30,
    min_samples: int = 2,
) -> list[dict[str, Any]]:
    """Extract contiguous charging episodes with statistical & thermal features.

    Heuristic labels are explicitly marked as EXPERIMENTAL hypotheses to be validated
    against user ground truth (do not treat as verified ground truth).
    """
    episodes: list[dict[str, Any]] = []
    n = len(records)
    i = 0

    while i < n:
        r = records[i]
        is_chg = (r.flag == 2) or (r.voltage >= charge_v_threshold)
        if not is_chg:
            i += 1
            continue

        start_idx = i
        j = i + 1
        while j < n:
            rj = records[j]
            if rj.voltage >= charge_v_threshold or rj.flag in (2, 4):
                j += 1
                if rj.flag == 4:
                    break
            elif (
                j + 1 < n
                and (records[j + 1].voltage >= charge_v_threshold or records[j + 1].flag == 2)
                and (records[j + 1].timestamp - rj.timestamp).total_seconds() <= 300
            ):
                j += 1
            else:
                break

        seg = records[start_idx:j]
        i = j

        if len(seg) < min_samples:
            continue

        volts = [x.voltage for x in seg]
        temps = [x.temperature for x in seg]
        steps = [abs(volts[k] - volts[k - 1]) for k in range(1, len(volts))]
        v_pre = records[start_idx - 1].voltage if start_idx > 0 else None
        t_pre = records[start_idx - 1].temperature if start_idx > 0 else None
        duration_min = round(
            max(2.0, (seg[-1].timestamp - seg[0].timestamp).total_seconds() / 60.0 + 2.0),
            1,
        )
        v_std = round(statistics.pstdev(volts), 4) if len(volts) > 1 else 0.0
        v_max_step = round(max(steps), 3) if steps else 0.0
        delta_t = max(temps) - min(temps)
        has_flag2 = any(x.flag == 2 for x in seg)
        has_flag4 = any(x.flag == 4 for x in seg)
        zeros_in_seg = sum(1 for x in seg if x.preceded_by_zero)
        markers_in_seg = sum(1 for x in seg if x.preceded_by_marker)
        gap_prev_min = (
            round(
                (seg[0].timestamp - datetime.fromisoformat(episodes[-1]["end_utc"])).total_seconds()
                / 60.0,
                1,
            )
            if episodes
            else None
        )

        if max(volts) >= 13.85 and (delta_t >= 3 or v_std >= 0.12):
            tag = "exp_likely_alternator_drive"
        elif max(volts) <= 13.70 and delta_t <= 2 and (has_flag4 or zeros_in_seg > 0):
            tag = "exp_likely_maintainer_cycle"
        else:
            tag = "exp_ambiguous"

        episodes.append(
            {
                "episode_id": len(episodes) + 1,
                "start_utc": seg[0].timestamp.isoformat(),
                "end_utc": seg[-1].timestamp.isoformat(),
                "duration_min": duration_min,
                "samples": len(seg),
                "gap_from_prev_min": gap_prev_min,
                "v_pre": v_pre,
                "v_min": min(volts),
                "v_mean": round(sum(volts) / len(volts), 3),
                "v_max": max(volts),
                "v_std": v_std,
                "v_max_step": v_max_step,
                "t_pre": t_pre,
                "t_min": min(temps),
                "t_max": max(temps),
                "delta_t": delta_t,
                "has_flag2": has_flag2,
                "has_flag4": has_flag4,
                "internal_zeros": zeros_in_seg,
                "markers": markers_in_seg,
                "heuristic_tag": tag,
            }
        )

    return episodes


def validate_github_handle(raw: str | None) -> str | None:
    """Validate and normalize an optional GitHub handle (strictly rejecting emails/spaces)."""
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if "@" in cleaned[1:] or "." in cleaned or " " in cleaned:
        raise ValueError(
            "Invalid --contributor value: email addresses, domains, and spaces are not allowed. "
            "Provide a GitHub handle (e.g. @username) or omit --contributor for an anonymous donation."
        )
    m = _GITHUB_HANDLE_RE.match(cleaned)
    if not m or "--" in m.group(1):
        raise ValueError(
            "Invalid --contributor value: expected a valid GitHub handle (1-39 alphanumeric/single-hyphen chars, e.g. @username)."
        )
    return f"@{m.group(1)}"


def load_or_create_local_salt(salt_file: Path = DEFAULT_SALT_FILE) -> tuple[bytes, bool]:
    """Load persistent local 128-bit secret salt, creating it securely on first use.

    Returns (salt_bytes, created_new). The salt file stays strictly local and is NEVER
    written into exported bundles, preventing offline OUI brute-force reversal of BLE MACs.
    """
    path = salt_file.expanduser()
    if path.exists():
        raw_txt = path.read_text(encoding="utf-8").strip()
        if len(raw_txt) >= 32:
            try:
                return bytes.fromhex(raw_txt), False
            except ValueError:
                return raw_txt.encode("utf-8"), False

    salt_bytes = secrets.token_bytes(16)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(salt_bytes.hex() + "\n", encoding="utf-8")
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    tmp_path.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return salt_bytes, True


def pseudonymize_mac_hmac(
    mac: str,
    local_salt: bytes,
    keep_oui: bool = False,
) -> str:
    """Derive a stable, irreversible vehicle_id from a BLE MAC using HMAC-SHA256."""
    norm = mac.strip().upper()
    digest = hmac.new(local_salt, norm.encode("utf-8"), hashlib.sha256).hexdigest()[:12]
    if keep_oui and len(norm) >= 8:
        oui = norm[:8].replace(":", "")
        return f"bm6_{oui}_{digest[:8]}"
    return f"bm6_{digest}"


def build_export_bundle(
    dumps: list[tuple[Path, dict[str, Any]]],
    local_salt: bytes,
    keep_oui: bool = False,
    contributor: str | None = None,
    vehicle_type: str | None = None,
    charger: str | None = None,
    alternator: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Package raw dumps into a shareable research bundle (always pseudonymized, no vehicle_name)."""
    normalized_contributor = validate_github_handle(contributor)
    out_dumps: list[dict[str, Any]] = []
    for _, raw in dumps:
        item = dict(raw)
        existing_vid = item.get("vehicle_id")
        orig_mac = item.pop("mac", None)
        item.pop("vehicle_name", None)
        if isinstance(orig_mac, str) and orig_mac.strip():
            item["vehicle_id"] = pseudonymize_mac_hmac(
                orig_mac, local_salt=local_salt, keep_oui=keep_oui
            )
        elif isinstance(existing_vid, str) and existing_vid.strip():
            item["vehicle_id"] = existing_vid.strip()
        else:
            item["vehicle_id"] = "bm6_unknown"
        out_dumps.append(item)

    return {
        "bundle_schema_version": 2,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "pseudonymization": "hmac-sha256-local-salt",
        "privacy_notice": (
            "Vehicle name and raw BLE MAC are stripped; vehicle_id is derived via HMAC-SHA256 "
            "using a local secret salt not included in this file. Absolute UTC timestamps and "
            "in_box presence flags are retained for protocol/charging analysis."
        ),
        "contributor": normalized_contributor,
        "ground_truth_metadata": {
            "vehicle_type": vehicle_type or None,
            "charger": charger or None,
            "alternator": alternator or None,
            "notes": notes or None,
        },
        "dump_count": len(out_dumps),
        "dumps": out_dumps,
    }


def _cmd_stitch(args: argparse.Namespace) -> int:
    dumps = collect_dumps(args.inputs)
    if not dumps:
        print("No valid raw dumps found.", file=sys.stderr)
        return 1

    records, metas = stitch_dumps(dumps)
    print(f"Loaded {len(dumps)} dump(s) -> {len(records)} stitched unique 2-min samples")
    for m in metas:
        print(
            f"  - {m['file']}: valid={m['valid']} zeros={m['zeros']} "
            f"markers={m['markers']} invalid={m['invalid_count']} [{m['method']}]"
        )
    if records:
        span_days = (records[-1].timestamp - records[0].timestamp).total_seconds() / 86400.0
        print(
            f"Timeline: {records[0].timestamp.isoformat()} -> {records[-1].timestamp.isoformat()} "
            f"({span_days:.2f} days)"
        )

    if args.csv:
        out_p = Path(args.csv)
        with out_p.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                [
                    "timestamp_utc",
                    "voltage",
                    "soc",
                    "temperature",
                    "flag",
                    "raw_hex",
                    "preceded_by_zero",
                    "preceded_by_marker",
                ]
            )
            for r in records:
                writer.writerow(
                    [
                        r.timestamp.isoformat(),
                        f"{r.voltage:.2f}",
                        r.soc,
                        r.temperature,
                        r.flag,
                        r.raw_hex,
                        int(r.preceded_by_zero),
                        r.preceded_by_marker,
                    ]
                )
        print(f"Wrote stitched CSV: {out_p}")
    return 0


def _cmd_episodes(args: argparse.Namespace) -> int:
    dumps = collect_dumps(args.inputs)
    if not dumps:
        print("No valid raw dumps found.", file=sys.stderr)
        return 1

    records, _ = stitch_dumps(dumps)
    episodes = extract_charging_episodes(
        records,
        charge_v_threshold=args.threshold,
        min_samples=args.min_samples,
    )
    tag_counts = Counter(e["heuristic_tag"] for e in episodes)
    print(f"Extracted {len(episodes)} charging episode(s) (threshold >= {args.threshold:.2f}V)")
    for tag, cnt in sorted(tag_counts.items()):
        print(f"  - {tag}: {cnt}")

    if args.csv:
        out_p = Path(args.csv)
        if episodes:
            fieldnames = list(episodes[0].keys())
            with out_p.open("w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(episodes)
            print(f"Wrote episodes CSV: {out_p}")
    else:
        for ep in episodes[-20:]:
            print(
                f"  #{ep['episode_id']:3d} {ep['start_utc'][:16]} ({ep['duration_min']:5.1f}m) "
                f"V={ep['v_min']:.2f}-{ep['v_max']:.2f} (std={ep['v_std']:.3f}, step={ep['v_max_step']:.2f}) "
                f"dT={ep['delta_t']:+d}C f2={int(ep['has_flag2'])} f4={int(ep['has_flag4'])} "
                f"z={ep['internal_zeros']} m={ep['markers']} [{ep['heuristic_tag']}]"
            )
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    try:
        normalized_contributor = validate_github_handle(args.contributor)
    except ValueError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2

    dumps = collect_dumps(args.inputs)
    if not dumps:
        print("No valid raw dumps found.", file=sys.stderr)
        return 1

    salt_path = Path(args.salt_file) if args.salt_file else DEFAULT_SALT_FILE
    local_salt, created_new = load_or_create_local_salt(salt_path)
    if created_new:
        print(
            f"Created local secret salt at {salt_path.expanduser()} (keep private; never share this file).",
            file=sys.stderr,
        )

    bundle = build_export_bundle(
        dumps,
        local_salt=local_salt,
        keep_oui=args.keep_oui,
        contributor=normalized_contributor,
        vehicle_type=args.vehicle_type,
        charger=args.charger,
        alternator=args.alternator,
        notes=args.notes,
    )
    out_p = Path(args.output)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if out_p.suffix == ".gz":
        with gzip.open(out_p, "wt", encoding="utf-8", compresslevel=6) as fh:
            json.dump(bundle, fh, separators=(",", ":"))
    else:
        out_p.write_text(json.dumps(bundle, indent=2), encoding="utf-8")

    vids = sorted({d.get("vehicle_id", "") for d in bundle["dumps"]})
    print(
        f"Exported {bundle['dump_count']} dump(s) to {out_p} "
        f"(vehicle_id={','.join(vids)}, contributor={normalized_contributor or 'anonymous'})"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="BM6 Pro raw flash history stitcher, episode analyzer, and pseudonymized share-bundle exporter."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_st = sub.add_parser("stitch", help="Stitch overlapping raw dumps into a continuous timeline.")
    p_st.add_argument("inputs", nargs="+", help="Dump files (.json.gz/.json) or directories.")
    p_st.add_argument("--csv", help="Optional output CSV path for the stitched 2-minute timeline.")
    p_st.set_defaults(func=_cmd_stitch)

    p_ep = sub.add_parser("episodes", help="Extract charging episodes & experimental alternator/charger metrics.")
    p_ep.add_argument("inputs", nargs="+", help="Dump files (.json.gz/.json) or directories.")
    p_ep.add_argument("--threshold", type=float, default=13.30, help="Charging voltage threshold in V (default 13.30).")
    p_ep.add_argument("--min-samples", type=int, default=2, help="Minimum samples per episode (default 2).")
    p_ep.add_argument("--csv", help="Optional output CSV path for extracted episodes.")
    p_ep.set_defaults(func=_cmd_episodes)

    p_ex = sub.add_parser(
        "export",
        help=(
            "Create a shareable .json.gz bundle (always removes vehicle_name and raw MAC; "
            "pseudonymizes MAC with a local secret HMAC-SHA256 salt)."
        ),
    )
    p_ex.add_argument("inputs", nargs="+", help="Dump files (.json.gz/.json) or directories.")
    p_ex.add_argument("-o", "--output", required=True, help="Output bundle path (.json.gz recommended).")
    p_ex.add_argument(
        "--salt-file",
        help=f"Optional path to local secret salt file (default: {DEFAULT_SALT_FILE}; created automatically on first run).",
    )
    p_ex.add_argument(
        "--keep-oui",
        action="store_true",
        help="Optionally include the 3-byte BLE manufacturer OUI prefix in vehicle_id.",
    )
    p_ex.add_argument(
        "--contributor",
        help="Optional GitHub handle (e.g. @username). Omit for anonymous data donations. Email addresses are rejected.",
    )
    p_ex.add_argument("--vehicle-type", choices=["car", "motorcycle", "scooter", "camper", "boat", "other"])
    p_ex.add_argument("--charger", help="Optional maintainer/charger model (e.g. 'none', 'OptiMate 4', 'CTEK').")
    p_ex.add_argument("--alternator", choices=["standard", "smart_bms", "unknown"], default="unknown")
    p_ex.add_argument("--notes", help="Optional ground-truth notes (e.g. known start/charge timestamps).")
    p_ex.set_defaults(func=_cmd_export)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
