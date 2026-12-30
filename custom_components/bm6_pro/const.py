"""Constants for the BM6 Pro Battery Monitor integration by Alessandro Volpi (@ilVolpi)."""

DOMAIN = "bm6_pro"

# Shared BLE semaphore key (coordinates serialized access across local BLE integrations on the same proxy)
SHARED_BLE_SEMAPHORE_KEY = "box_ble_shared_semaphore"

# Adaptive post-poll cooldowns inside the BLE semaphore (gives ESPHome Bluedroid time to finish teardown)
BLE_POST_POLL_COOLDOWN_S = 0.5
BLE_POST_ERROR_COOLDOWN_S = 2.0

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
CONF_HISTORY_SYNC = "history_sync"
CONF_HISTORY_RECONCILE_HOURS = "history_reconcile_hours"
CONF_MAX_CONCURRENT_BLE = "max_concurrent_ble"
CONF_RAW_HISTORY_DUMP = "raw_history_dump"
CONF_ALERTS_ENABLED = "alerts_enabled"
CONF_ALERT_ADVISORY_LEVEL = "alert_advisory_level"
CONF_ALERT_CRANKING = "alert_cranking"
CONF_ALERT_BLE_HEALTH = "alert_ble_health"
CONF_ALERT_COOLDOWN_HOURS = "alert_cooldown_hours"
CONF_ALERT_NOTIFY_SERVICE = "alert_notify_service"

# Defaults
DEFAULT_SCAN_INTERVAL = 300  # 5 minutes default to avoid proxy contention
DEFAULT_AWAY_TIMEOUT = 180  # 3 minutes without BLE presence -> away
DEFAULT_HISTORY_SYNC = True
DEFAULT_HISTORY_RECONCILE_HOURS = 0  # 0 = disabled; 1..24 = periodic flash LTS reconciliation (hours)
DEFAULT_RAW_HISTORY_DUMP = False  # Opt-in compressed raw d15505 dump archive
DEFAULT_MAX_CONCURRENT_BLE = 1  # Serialized BLE default to prevent ESP32 Bluetooth Proxy contention
DEFAULT_CUSTOM_V_100 = 12.89
DEFAULT_CUSTOM_V_0 = 11.90
DEFAULT_ALERTS_ENABLED = True
ALERT_ADVISORY_OFF = "off"
ALERT_ADVISORY_ASAP_DAMAGE = "asap_and_damage"
ALERT_ADVISORY_ALL = "all_warnings"
ALERT_ADVISORY_LEVEL_OPTIONS = [
    ALERT_ADVISORY_OFF,
    ALERT_ADVISORY_ASAP_DAMAGE,
    ALERT_ADVISORY_ALL,
]
DEFAULT_ALERT_ADVISORY_LEVEL = ALERT_ADVISORY_ASAP_DAMAGE
DEFAULT_ALERT_CRANKING = True
DEFAULT_ALERT_BLE_HEALTH = True
DEFAULT_ALERT_COOLDOWN_HOURS = 24
DEFAULT_ALERT_NOTIFY_SERVICE = ""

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

# Chemistry voltage tables (@ 25 °C resting OCV) for 4-level traffic-light Battery Advisory:
# charge = Yellow (Charge Recommended)
# asap = Red (Charge ASAP — margin before irreversible damage)
# damage = Purple (Damage Risk — sulfation for lead-acid / deep discharge for LiFePO4)
BATTERY_PROFILES = {
    BATTERY_TYPE_LEAD_ACID: {
        "v100": 12.70,
        "v0": 11.80,
        "charge": 12.40,
        "asap": 12.25,
        "damage": 12.10,
        "charging": 13.20,
        "temp_comp": True,
        "sulfates": True,
    },
    BATTERY_TYPE_AGM: {
        "v100": 12.85,
        "v0": 11.90,
        "charge": 12.50,
        "asap": 12.35,
        "damage": 12.15,
        "charging": 13.25,
        "temp_comp": True,
        "sulfates": True,
    },
    BATTERY_TYPE_EFB: {
        "v100": 12.78,
        "v0": 11.85,
        "charge": 12.45,
        "asap": 12.30,
        "damage": 12.15,
        "charging": 13.22,
        "temp_comp": True,
        "sulfates": True,
    },
    BATTERY_TYPE_GEL: {
        "v100": 12.85,
        "v0": 11.90,
        "charge": 12.50,
        "asap": 12.35,
        "damage": 12.15,
        "charging": 13.25,
        "temp_comp": True,
        "sulfates": True,
    },
    BATTERY_TYPE_LITHIUM: {
        "v100": 13.40,
        "v0": 12.00,
        "charge": 12.90,
        "asap": 12.70,
        "damage": 12.40,
        "charging": 13.65,
        "temp_comp": False,
        "sulfates": False,
    },
    BATTERY_TYPE_CUSTOM: {
        "v100": 12.89,
        "v0": 11.90,
        "charge": 12.44,
        "asap": 12.28,
        "damage": 12.12,
        "charging": 13.25,
        "temp_comp": True,
        "sulfates": True,
    },
}

# Physically accurate 6-cell lead-acid OCV thermal coefficient (~+0.2 mV/°C/cell = +0.0012 V/°C)
# Note: charging voltage compensation (-0.024 V/°C) does NOT apply to resting OCV.
OCV_TEMP_COEFF_V_PER_C = 0.0012

# Flash history step (verified: 1 sample every 120 seconds -> 30/hour, 720/day)
HISTORY_STEP_SECONDS = 120
HISTORY_PROBE_RECORDS = 10
HISTORY_MANUAL_BUTTON_RECORDS = 80  # Fast (~0.4s) default for the UI Sync Now button
HISTORY_RETURN_MAX_RECORDS = 65535  # Full uint16 cap (~91 days); firmware auto-clamps to actual flash content
HISTORY_PROTOCOL_MAX_RECORDS = 65535  # Full uint16 protocol ceiling (0xFFFF = ~91.02 days)
HISTORY_MIN_GAP_SECONDS = 600  # Skip startup history dump on routine HA restarts (< 10 min gap)
HISTORY_INACTIVITY_TIMEOUT_S = 3.5  # Inter-packet watchdog reset on every received chunk
HISTORY_MAX_TOTAL_TIMEOUT_S = 120.0  # Upper bound for full uint16 dumps even on weak RSSI
HISTORY_MIN_SAMPLES_PER_HOUR = 20  # Require >= 20/30 samples to avoid partial-hour overwrites
HISTORY_MAX_RETRIES = 2  # Retry failed/corrupted automatic backfill up to 2 times
UNFILLED_GAP_MIN_SECONDS = 900  # Minimum uncovered absence (>= 15 min) recorded as a data gap
UNFILLED_GAP_RETENTION_DAYS = 35  # Retain gap markers across the 30-day dashboard window
UNFILLED_GAP_MAX_ENTRIES = 100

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
LIVE_CSV_DIR = "bm6_pro_live"  # Stored under HA config dir for high-frequency Live NOW CSV logs
LIVE_SESSION_SAMPLE_INTERVAL_S = 2.0

# Events & Services
EVENT_CRANKING_RECORDED = "bm6_pro_cranking_recorded"
EVENT_ALERT = "bm6_pro_alert"
SERVICE_GET_CRANKING_HISTORY = "get_cranking_history"
SERVICE_SYNC_NOW = "sync_now"

# Priority BLE queue safety bound (seconds a routine poll waits for priority waiters)
BLE_PRIORITY_YIELD_TIMEOUT_S = 30.0
BLE_CONSECUTIVE_ERRORS_ALERT_THRESHOLD = 3

# Visual Traffic Light RGB presets (0..255) for garage RGB LEDs (e.g. WS2812B)
TRAFFIC_LIGHT_RGB = {
    "off": [0, 0, 0],
    "charging": [0, 110, 255],
    "ok": [0, 220, 40],
    "charge_recommended": [255, 170, 0],
    "charge_asap": [255, 20, 0],
    "damage_risk": [180, 0, 255],
    "unknown": [80, 80, 80],
}

# 4-Level Traffic-Light Battery Advisory states (strictly charge/damage urgency, separate from SoH/Cranking)
ADVISORY_OK = "ok"  # Green: Normal
ADVISORY_CHARGE_RECOMMENDED = "charge_recommended"  # Yellow: Put on charger (or ETA <= 24h)
ADVISORY_CHARGE_ASAP = "charge_asap"  # Red: Charge ASAP (still has margin before damage)
ADVISORY_DAMAGE_RISK = "damage_risk"  # Purple: Critical low / Sulfation or deep-discharge risk
ADVISORY_UNKNOWN = "unknown"
ADVISORY_OPTIONS = [
    ADVISORY_OK,
    ADVISORY_CHARGE_RECOMMENDED,
    ADVISORY_CHARGE_ASAP,
    ADVISORY_DAMAGE_RISK,
    ADVISORY_UNKNOWN,
]
ADVISORY_COLORS = {
    ADVISORY_OK: "green",
    ADVISORY_CHARGE_RECOMMENDED: "yellow",
    ADVISORY_CHARGE_ASAP: "red",
    ADVISORY_DAMAGE_RISK: "purple",
    ADVISORY_UNKNOWN: "unknown",
}

# Advisory hysteresis & time-in-state escalation
ADVISORY_HYSTERESIS_V = 0.05  # Must rise >= threshold + 0.05 V to recover a color level
ADVISORY_YELLOW_TO_RED_HOURS = 48.0  # Continuous Yellow >= 48 h -> escalate to Red
ADVISORY_RED_TO_PURPLE_HOURS = 24.0  # Continuous Red >= 24 h -> escalate to Purple
ADVISORY_PROACTIVE_YELLOW_ETA_H = 24.0  # Pre-warning: <= 24 h to Yellow (slow drift or fast discharge)
ADVISORY_PROACTIVE_RED_ETA_H = 12.0  # Urgent pre-warning: active discharge <= 12 h to Purple

# Active Discharging detector (fast OLS on v25 over 30-60 min resting window)
DISCHARGE_FAST_WINDOW_S = 3900  # Keep up to 65 min of resting samples
DISCHARGE_FAST_MIN_SPAN_S = 1500  # Require >= 25 min span
DISCHARGE_FAST_MIN_SAMPLES = 4  # Require >= 4 samples
DISCHARGE_FAST_SLOPE_V_PER_H = -0.06  # Trigger at <= -0.06 V/h
DISCHARGE_FAST_MIN_DROP_V = -0.04  # Net drop >= 4x BM6 ADC LSB (0.01 V)
DISCHARGE_POST_CHARGE_LOCKOUT_S = 5400  # 90 min surface-charge relaxation guard after charging

# Slow Standby Drift estimator (hourly OLS on resting v25 over 1-7 days)
DRIFT_SLOW_WINDOW_S = 7 * 86400  # Keep up to 7 days of hourly resting samples
DRIFT_SLOW_BUCKET_S = 3600  # 1 sample per hour
DRIFT_SLOW_MIN_SPAN_S = 24 * 3600  # Require >= 24 h of clean resting history
DRIFT_SLOW_MIN_SAMPLES = 8  # Require >= 8 hourly points
DRIFT_SLOW_MIN_DROP_V = -0.03  # Require >= 30 mV cumulative drop
DRIFT_SLOW_MAX_SLOPE_V_PER_H = -0.0002  # Minimum negative slope (~ -5 mV/day)

# Cranking Status states (separate from charge traffic light)
CRANKING_STATUS_OPTIONS = ["normal", "low", "degraded", "unknown"]

# Custom Sidebar Panel constants
PANEL_URL_PATH = "bm6-pro"
PANEL_TITLE = "BM6 Pro"
PANEL_ICON = "mdi:car-battery"
STATIC_URL_PATH = "/bm6_pro_static"
