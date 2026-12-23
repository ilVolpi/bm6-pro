"""Constants for the BM6 Pro Battery Monitor integration by Alessandro Volpi (@ilVolpi)."""

DOMAIN = "bm6_pro"

# Shared BLE semaphore key (shared with zoe_obd when serialized at 1 slot)
SHARED_BLE_SEMAPHORE_KEY = "box_ble_shared_semaphore"

# GATT Service & Characteristics
UUID_SERVICE = "0000fff0-0000-1000-8000-00805f9b34fb"
UUID_CHAR_WRITE = "0000fff3-0000-1000-8000-00805f9b34fb"
UUID_CHAR_NOTIFY = "0000fff4-0000-1000-8000-00805f9b34fb"

# AES-128-ECB Key
BM6_AES_KEY = bytes(
    [108, 101, 97, 103, 101, 110, 100, 255, 254, 48, 49, 48, 48, 48, 48, 57]
)

# Configuration & Options keys
CONF_MAC = "mac"
CONF_NAME = "name"
CONF_BATTERY_TYPE = "battery_type"
CONF_SOC_MODE = "soc_mode"
CONF_CUSTOM_V_100 = "custom_v_100"
CONF_CUSTOM_V_0 = "custom_v_0"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_AWAY_TIMEOUT = "away_timeout"
CONF_OFFLINE_MODE = "offline_mode"
CONF_HISTORY_SYNC = "history_sync"
CONF_MAX_CONCURRENT_BLE = "max_concurrent_ble"
CONF_RAW_HISTORY_DUMP = "raw_history_dump"

# Defaults
DEFAULT_SCAN_INTERVAL = 300  # 5 minutes default to avoid proxy contention
DEFAULT_AWAY_TIMEOUT = 180  # 3 minutes without BLE presence -> away
DEFAULT_HISTORY_SYNC = True
DEFAULT_RAW_HISTORY_DUMP = False  # Opt-in compressed raw d15505 dump archive
DEFAULT_MAX_CONCURRENT_BLE = 1  # Serialized BLE default (shared with zoe_obd on ESP32 proxy)
DEFAULT_CUSTOM_V_100 = 12.89
DEFAULT_CUSTOM_V_0 = 11.90

# Battery types (matching original BM6 app profiles)
BATTERY_TYPE_LEAD_ACID = "lead_acid"
BATTERY_TYPE_AGM = "agm"
BATTERY_TYPE_EFB = "efb"
BATTERY_TYPE_GEL = "gel"
BATTERY_TYPE_LITHIUM = "lithium"
BATTERY_TYPE_CUSTOM = "custom"
DEFAULT_BATTERY_TYPE = BATTERY_TYPE_AGM

# SoC calculation modes (matching original BM6 app radio buttons)
SOC_MODE_DEVICE = "device_algorithm"
SOC_MODE_VOLTAGE = "voltage_curve"
DEFAULT_SOC_MODE = SOC_MODE_DEVICE

# Chemistry voltage tables (100% -> 0% resting voltage) & sulfation/undervoltage thresholds (@ 25 °C)
BATTERY_PROFILES = {
    BATTERY_TYPE_LEAD_ACID: {"v100": 12.70, "v0": 11.80, "sulfation": 12.25, "charging": 13.20, "temp_comp": True},
    BATTERY_TYPE_AGM: {"v100": 12.85, "v0": 11.90, "sulfation": 12.40, "charging": 13.25, "temp_comp": True},
    BATTERY_TYPE_EFB: {"v100": 12.78, "v0": 11.85, "sulfation": 12.30, "charging": 13.22, "temp_comp": True},
    BATTERY_TYPE_GEL: {"v100": 12.85, "v0": 11.90, "sulfation": 12.40, "charging": 13.25, "temp_comp": True},
    BATTERY_TYPE_LITHIUM: {"v100": 13.40, "v0": 12.00, "sulfation": 12.80, "charging": 13.65, "temp_comp": False},
    BATTERY_TYPE_CUSTOM: {"v100": 12.89, "v0": 11.90, "sulfation": 12.35, "charging": 13.25, "temp_comp": True},
}

# Physically accurate 6-cell lead-acid OCV thermal coefficient (~+0.2 mV/°C/cell = +0.0012 V/°C)
# Note: charging voltage compensation (-0.024 V/°C) does NOT apply to resting OCV.
OCV_TEMP_COEFF_V_PER_C = 0.0012

OFFLINE_MODE_HOLD = "hold_last"
OFFLINE_MODE_UNAVAILABLE = "unavailable"
DEFAULT_OFFLINE_MODE = OFFLINE_MODE_HOLD

# Flash history step (verified: 1 sample every 120 seconds -> 30/hour, 720/day)
HISTORY_STEP_SECONDS = 120
HISTORY_PROBE_RECORDS = 10
HISTORY_MANUAL_BUTTON_RECORDS = 80  # Fast (~0.4s) default for the UI Sync Now button
HISTORY_RETURN_MAX_RECORDS = 65535  # Full uint16 cap (~91 days); firmware auto-clamps to actual flash content
HISTORY_PROTOCOL_MAX_RECORDS = 65535  # Full uint16 protocol ceiling (0xFFFF = ~91.02 days)
HISTORY_MAX_RECORDS = HISTORY_RETURN_MAX_RECORDS  # Backward-compatible alias
HISTORY_MIN_GAP_SECONDS = 600  # Skip startup history dump on routine HA restarts (< 10 min gap)
HISTORY_INACTIVITY_TIMEOUT_S = 3.5  # Inter-packet watchdog reset on every received chunk
HISTORY_MAX_TOTAL_TIMEOUT_S = 120.0  # Upper bound for full uint16 dumps even on weak RSSI
HISTORY_MIN_SAMPLES_PER_HOUR = 20  # Require >= 20/30 samples to avoid partial-hour overwrites
HISTORY_MAX_RETRIES = 2  # Retry failed/corrupted automatic backfill up to 2 times

# Confirmed cranking header_p3 time unit: 120 seconds (2 minutes) per tick
CRANKING_P3_STEP_SECONDS = 120

# Persistent cranking archive & presence state (stored outside Recorder in .storage/)
# 1460 curves ~ 2.5 MB JSON (~2 years @ 2 starts/day, ~4 years @ 1 start/day)
STORAGE_VERSION = 1
CRANKING_ARCHIVE_MAX = 1460
PRESENCE_PERSIST_INTERVAL_S = 1800  # Periodic checkpoint every 30 min (plus immediate save on HA stop)
RAW_DUMP_DIR = "bm6_pro_dumps"  # Stored under HA config dir (outside /www/ for privacy)
RAW_DUMP_SCHEMA_VERSION = 1
RAW_DUMP_PERIODIC_INTERVAL_S = 14 * 86400  # Periodic snapshot every 14 days when raw archive is enabled

# Events & Services
EVENT_CRANKING_RECORDED = "bm6_pro_cranking_recorded"
SERVICE_GET_CRANKING_HISTORY = "get_cranking_history"
SERVICE_SYNC_NOW = "sync_now"

# Battery Health Advisory states
ADVISORY_OK = "ok"
ADVISORY_CHARGE_RECOMMENDED = "charge_recommended"
ADVISORY_CHARGE_AND_RETEST = "charge_and_retest"
ADVISORY_BATTERY_DEGRADED = "battery_degraded"
ADVISORY_UNKNOWN = "unknown"
ADVISORY_OPTIONS = [
    ADVISORY_OK,
    ADVISORY_CHARGE_RECOMMENDED,
    ADVISORY_CHARGE_AND_RETEST,
    ADVISORY_BATTERY_DEGRADED,
    ADVISORY_UNKNOWN,
]
