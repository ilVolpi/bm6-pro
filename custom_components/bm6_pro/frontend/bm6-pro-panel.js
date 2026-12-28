/**
 * BM6 Pro Battery Monitor — Custom Sidebar Panel (Zero-Dependency ES Module)
 * Native Home Assistant Light/Dark theme support, mobile-safe responsive header,
 * adaptive 1h/12h/24h/7d/30d/All/Custom history ranges, gap-segmented SVG charts,
 * arc-mounted chemistry-calibrated gauges, radial in-place poll countdown rings,
 * 4-level traffic-light advisory, and 100 Hz cranking archive viewer.
 */

const I18N = {
  en: {
    title: "BM6 Pro",
    syncAll: "Sync All",
    sync: "Sync",
    syncing: "Syncing...",
    fullHistoryBtn: "Full History",
    fhTitle: "Full Flash History Report",
    fhDownloading: "Downloading full BM6 flash history (~35–40 s)...",
    fhApplying: "Applying changes to Home Assistant Recorder...",
    fhSamples: "Valid samples",
    fhCoverage: "Coverage",
    fhMissing: "Missing in HA",
    fhMatching: "Matching",
    fhDiffering: "Differing",
    fhDiffListTitle: "Top differing hours (BM6 vs HA Recorder)",
    fhDiffColHour: "Hour (UTC)",
    fhDiffColBm6: "BM6",
    fhDiffColHa: "HA",
    fhDiffColDelta: "Delta",
    fhSaveRaw: "Also archive raw .json.gz dump",
    fhMerge: "Merge Missing",
    fhOverwrite: "Overwrite Differing",
    fhDiscard: "Discard",
    fhClose: "Close",
    fhNoteRecorder: "Updates Home Assistant Long-Term Statistics (hourly buckets). Raw 1h states are not modified.",
    fhErrIntegrity: "Flash integrity check failed — transfer incomplete or corrupted.",
    fhErrOffline: "Vehicle is unreachable (Away or BLE Proxy offline).",
    liveNowBtn: "Live NOW",
    liveStopBtn: "Stop Live",
    liveTitle: "Dedicated Live NOW Stream",
    liveDuration: "Session duration",
    liveStart: "Start Live Stream",
    liveSamples: "Samples",
    liveCsvBtn: "Download CSV",
    liveFullscreenBtn: "Fullscreen",
    liveFollowBtn: "Follow Live",
    liveDragHint: "Drag left/right to pan",
    liveWarning: "Holds 1 BLE GATT slot open for the selected duration. HA Recorder continues logging at your normal polling interval; all high-frequency samples are saved to CSV.",
    refresh: "Refresh",
    noVehicles: "No BM6 Pro vehicles configured yet.",
    addHint: "Add a BM6 sensor in Settings → Devices & Services → BM6 Pro Battery Monitor.",
    fleetVehicles: "Vehicles",
    fleetInRange: "In Range",
    fleetCharging: "Charging",
    fleetAttention: "Attention",
    presenceHome: "In Range",
    presenceAway: "Away",
    proxyOffline: "Proxy Offline",
    liveBadge: "Live",
    cachedBadge: "Cached",
    staleAway: "Cached (Away)",
    staleProxy: "Cached (Proxy Offline)",
    staleError: "Read Error",
    staleOutdated: "Stale Data",
    noData: "No Data",
    lastReadingPrefix: "Last reading",
    nextPollIn: "Next poll in",
    pollQueued: "BLE queue",
    pollActive: "Polling BLE",
    pollDue: "Due",
    soc: "State of Charge",
    temp: "Temperature",
    state: "State",
    drift: "Trend / Guard",
    lockoutActive: "Post-charge guard",
    noDriftYet: "Calibrating",
    trendTitle: "Voltage History",
    noHistory: "Not enough Recorder data for this window yet.",
    noLiveGap: "No live data",
    noDataGap: "No data",
    rangeAll: "All",
    rangeCustom: "Custom",
    customQuick: "Last",
    customMin: "min",
    customHours: "hours",
    customDays: "days",
    customFrom: "From",
    customTo: "To",
    customApply: "Apply",
    customErr: "Start time must be before end time (min 1 min).",
    crankTitle: "100 Hz Cranking Waveform",
    noCrank: "No cranking event captured yet.",
    crankV: "Min Voltage",
    crankDur: "Duration",
    crankDrop: "Drop",
    crankStatus: "Status",
    archiveLabel: "Archived start",
    openDevice: "Open Device Settings",
    etaCharge: "Est. Yellow in",
    etaDamage: "Est. Critical in",
    states: {
      charging: "Charging",
      resting: "Resting",
      discharging: "Discharging",
      low: "Low",
      away: "Away",
      unknown: "Unknown",
    },
    advisory: {
      ok: "OK — Battery Healthy",
      charge_recommended: "Charge Recommended",
      charge_asap: "Charge ASAP",
      damage_risk: "Damage Risk (Sulfation / Deep Discharge)",
      unknown: "Waiting for Telemetry",
    },
    crankingStatus: {
      normal: "Normal",
      low: "Low",
      degraded: "Degraded CCA",
      unknown: "Unknown",
    },
    reasons: {
      charging_active: "Charger or alternator active",
      low_resting_voltage: "Resting voltage below Yellow threshold",
      very_low_resting_voltage: "Resting voltage below Red threshold",
      critical_resting_voltage: "Critical resting voltage",
      active_discharge_eta_under_24h: "Active drain detected (ETA < 24h)",
      active_discharge_eta_under_12h: "Rapid drain detected (ETA < 12h)",
      projected_charge_within_24h: "Standby drift projected below threshold within 24h",
      prolonged_low_charge_48h: "Low charge sustained > 48h",
      prolonged_critical_low_24h: "Red alert sustained > 24h",
      sulfation_damage_risk: "Lead-acid sulfation damage risk",
      deep_discharge_damage_risk: "LiFePO4 deep discharge damage risk",
    },
    ago: {
      justNow: "just now",
      min: "m ago",
      hour: "h ago",
      day: "d ago",
    },
  },
  it: {
    title: "BM6 Pro",
    syncAll: "Sync Tutti",
    sync: "Sincronizza",
    syncing: "Sync...",
    fullHistoryBtn: "Storico",
    fhTitle: "Report Storico Completo Flash",
    fhDownloading: "Scaricamento storico completo dal BM6 (~35–40 s)...",
    fhApplying: "Applicazione su Home Assistant Recorder...",
    fhSamples: "Campioni validi",
    fhCoverage: "Copertura",
    fhMissing: "Mancanti in HA",
    fhMatching: "Coincidenti",
    fhDiffering: "Divergenti",
    fhDiffListTitle: "Principali ore divergenti (BM6 vs HA Recorder)",
    fhDiffColHour: "Ora (UTC)",
    fhDiffColBm6: "BM6",
    fhDiffColHa: "HA",
    fhDiffColDelta: "Delta",
    fhSaveRaw: "Archivia anche dump raw .json.gz",
    fhMerge: "Unisci Mancanti",
    fhOverwrite: "Sovrascrivi Divergenti",
    fhDiscard: "Scarta",
    fhClose: "Chiudi",
    fhNoteRecorder: "Aggiorna le Long-Term Statistics orarie di Home Assistant. Gli stati grezzi <= 6h non vengono modificati.",
    fhErrIntegrity: "Verifica integrità fallita — trasferimento incompleto o corrotto.",
    fhErrOffline: "Veicolo non raggiungibile (Fuori portata o Proxy BLE offline).",
    liveNowBtn: "Live NOW",
    liveStopBtn: "Stop Live",
    liveTitle: "Stream Live NOW Dedicato",
    liveDuration: "Durata sessione",
    liveStart: "Avvia Stream Live",
    liveSamples: "Campioni",
    liveCsvBtn: "Scarica CSV",
    liveFullscreenBtn: "Schermo intero",
    liveFollowBtn: "Torna Live",
    liveDragHint: "Trascina dx/sx per scorrere",
    liveWarning: "Mantiene occupato 1 slot GATT BLE per la durata scelta. Il Recorder di HA continua al normale intervallo di polling; tutti i campioni ad alta frequenza vanno nel CSV.",
    refresh: "Aggiorna",
    noVehicles: "Nessun veicolo BM6 Pro configurato.",
    addHint: "Aggiungi un sensore BM6 in Impostazioni → Dispositivi e servizi → BM6 Pro Battery Monitor.",
    fleetVehicles: "Veicoli",
    fleetInRange: "In Portata",
    fleetCharging: "In Carica",
    fleetAttention: "Attenzione",
    presenceHome: "In Portata",
    presenceAway: "Fuori Portata",
    proxyOffline: "Proxy Offline",
    liveBadge: "Live",
    cachedBadge: "Storico",
    staleAway: "Dato storico (Fuori portata)",
    staleProxy: "Dato storico (Proxy offline)",
    staleError: "Errore lettura",
    staleOutdated: "Dato non recente",
    noData: "Nessun dato",
    lastReadingPrefix: "Ultimo dato",
    nextPollIn: "Prossimo poll tra",
    pollQueued: "In coda BLE",
    pollActive: "Lettura BLE",
    pollDue: "In corso",
    soc: "Carica (SoC)",
    temp: "Temperatura",
    state: "Stato",
    drift: "Deriva / Guardia",
    lockoutActive: "Attesa post-carica",
    noDriftYet: "In calibrazione",
    trendTitle: "Andamento Tensione",
    noHistory: "Dati Recorder insufficienti per questa finestra.",
    noLiveGap: "Nessun dato live",
    noDataGap: "Nessun dato",
    rangeAll: "Tutti",
    rangeCustom: "Custom",
    customQuick: "Ultimi",
    customMin: "min",
    customHours: "ore",
    customDays: "giorni",
    customFrom: "Da",
    customTo: "A",
    customApply: "Applica",
    customErr: "L'inizio deve precedere la fine (almeno 1 min).",
    crankTitle: "Curva Avviamento 100 Hz",
    noCrank: "Nessun avviamento ancora acquisito.",
    crankV: "Tensione Min",
    crankDur: "Durata",
    crankDrop: "Caduta",
    crankStatus: "Esito",
    archiveLabel: "Avviamento archiviato",
    openDevice: "Apri scheda dispositivo",
    etaCharge: "Stima Giallo tra",
    etaDamage: "Stima Critico tra",
    states: {
      charging: "In Carica",
      resting: "Riposo",
      discharging: "In Scarica",
      low: "Bassa",
      away: "Fuori portata",
      unknown: "Sconosciuto",
    },
    advisory: {
      ok: "OK — Batteria Regolare",
      charge_recommended: "Metti in Carica",
      charge_asap: "Carica il Prima Possibile",
      damage_risk: "Rischio Danno (Solfatazione / Scarica Profonda)",
      unknown: "In attesa di telemetria",
    },
    crankingStatus: {
      normal: "Normale",
      low: "Basso",
      degraded: "Degradata (CCA)",
      unknown: "Sconosciuto",
    },
    reasons: {
      charging_active: "Caricabatterie o alternatore attivo",
      low_resting_voltage: "Tensione a riposo sotto soglia Gialla",
      very_low_resting_voltage: "Tensione a riposo sotto soglia Rossa",
      critical_resting_voltage: "Tensione a riposo critica",
      active_discharge_eta_under_24h: "Scarica attiva rilevata (ETA < 24h)",
      active_discharge_eta_under_12h: "Scarica rapida rilevata (ETA < 12h)",
      projected_charge_within_24h: "Deriva standby verso soglia entro 24h",
      prolonged_low_charge_48h: "Carica bassa continuativa > 48h",
      prolonged_critical_low_24h: "Allarme Rosso continuativo > 24h",
      sulfation_damage_risk: "Rischio danno da solfatazione",
      deep_discharge_damage_risk: "Rischio scarica profonda LiFePO4",
    },
    ago: {
      justNow: "adesso",
      min: " min fa",
      hour: " h fa",
      day: " g fa",
    },
  },
};

const BATTERY_LABELS = {
  lead_acid: "Lead-Acid",
  agm: "AGM",
  efb: "EFB",
  gel: "GEL",
  lithium: "LiFePO4",
  custom: "Custom",
};

const COLOR_MAP = {
  green: { fg: "#2e7d32", bg: "rgba(46, 125, 50, 0.14)", dot: "#4caf50", border: "rgba(76, 175, 80, 0.40)" },
  yellow: { fg: "#b28704", bg: "rgba(251, 192, 45, 0.18)", dot: "#fbc02d", border: "rgba(251, 192, 45, 0.50)" },
  red: { fg: "#c62828", bg: "rgba(239, 83, 80, 0.16)", dot: "#ef5350", border: "rgba(239, 83, 80, 0.45)" },
  purple: { fg: "#7b1fa2", bg: "rgba(171, 71, 188, 0.18)", dot: "#ab47bc", border: "rgba(171, 71, 188, 0.50)" },
  unknown: { fg: "var(--secondary-text-color)", bg: "rgba(128, 128, 128, 0.12)", dot: "#9e9e9e", border: "rgba(128, 128, 128, 0.30)" },
};

const RING_R = 6.5;
const RING_C = 2 * Math.PI * RING_R;

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

function fmtNum(val, decimals = 2, fallback = "—") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return fallback;
  return Number(val).toFixed(decimals);
}

function fmtRelativeTime(iso, t, nowMs = Date.now()) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const diffS = Math.max(0, Math.floor((nowMs - d.getTime()) / 1000));
  if (diffS < 60) return t.ago.justNow;
  if (diffS < 3600) return `${Math.floor(diffS / 60)}${t.ago.min}`;
  if (diffS < 86400) return `${Math.floor(diffS / 3600)}${t.ago.hour}`;
  return `${Math.floor(diffS / 86400)}${t.ago.day}`;
}

function fmtCountdown(sec) {
  const s = Math.max(0, Math.ceil(sec));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${String(rem).padStart(2, "0")}`;
}

function fmtAxisDate(tsMs, spanMs) {
  const d = new Date(tsMs);
  if (Number.isNaN(d.getTime())) return "";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  const mo = String(d.getMonth() + 1).padStart(2, "0");
  const yy = String(d.getFullYear()).slice(-2);
  if (spanMs <= 36 * 3600 * 1000) return `${hh}:${mm}`;
  if (spanMs <= 45 * 86400 * 1000) return `${dd}/${mo} ${hh}:00`;
  return `${dd}/${mo}/${yy}`;
}

function fmtTooltipDate(tsMs, spanMs, isRaw) {
  const d = new Date(tsMs);
  if (Number.isNaN(d.getTime())) return "";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  const mo = String(d.getMonth() + 1).padStart(2, "0");
  const yy = String(d.getFullYear()).slice(-2);
  if (isRaw && spanMs <= 36 * 3600 * 1000) return `${hh}:${mm}:${ss}`;
  if (spanMs <= 36 * 3600 * 1000) return `${hh}:${mm}`;
  if (spanMs <= 45 * 86400 * 1000) return `${dd}/${mo} ${hh}:${mm}`;
  return `${dd}/${mo}/${yy}`;
}

function fmtFullDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function toDatetimeLocalValue(dateObj) {
  const d = new Date(dateObj.getTime() - dateObj.getTimezoneOffset() * 60000);
  return d.toISOString().slice(0, 16);
}

function polarToCartesian(cx, cy, r, angleDeg) {
  const rad = (angleDeg * Math.PI) / 180.0;
  return { x: cx + r * Math.cos(rad), y: cy + r * Math.sin(rad) };
}

function describeArc(cx, cy, r, startDeg, endDeg) {
  const start = polarToCartesian(cx, cy, r, startDeg);
  const end = polarToCartesian(cx, cy, r, endDeg);
  const largeArc = Math.abs(endDeg - startDeg) > 180 ? 1 : 0;
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`;
}

function thLabel(val) {
  return `${Number(val).toFixed(2)}V`;
}

class BM6ProPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._narrow = false;
    this._version = "0.8.4";
    this._vehicles = [];
    this._historyByMac = {};
    this._selectedCrankIdx = {};
    this._syncingMacs = new Set();
    this._syncingAll = false;
    this._fhModal = null;
    this._liveModal = null;
    this._liveFullscreenMac = null;
    this._liveScaleByMac = {};
    this._liveWinByMac = {};
    this._livePanMsByMac = {};
    this._isDraggingLive = false;
    this._histFullscreenMac = null;
    this._histZoomByMac = {};
    this._histPanMsByMac = {};
    this._isDraggingHist = false;
    this._activeDrag = null;
    this._dragRaf = 0;
    this._range = "24h";
    this._customOpen = false;
    this._customRelVal = 30;
    this._customRelUnit = "min";
    const nowInit = new Date();
    this._customFromLocal = toDatetimeLocalValue(new Date(nowInit.getTime() - 6 * 3600 * 1000));
    this._customToLocal = toDatetimeLocalValue(nowInit);
    this._customStartIso = null;
    this._customEndIso = null;
    this._customLabel = "";
    this._customError = "";
    this._loading = true;
    this._error = null;
    this._lastStateSig = "";
    this._refreshTimer = null;
    this._tickTimer = null;
    this._tickCount = 0;
    this._clockOffsetMs = 0;
    this._lastDueFetchMs = 0;
    this._renderedOnce = false;
  }

  set narrow(val) {
    this._narrow = Boolean(val);
    const btn = this.shadowRoot?.querySelector("ha-menu-button");
    if (btn) btn.narrow = this._narrow;
  }

  get narrow() {
    return this._narrow;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    const btn = this.shadowRoot?.querySelector("ha-menu-button");
    if (btn) {
      btn.hass = hass;
      btn.narrow = this._narrow;
    }
    if (first) {
      this._loadAll();
      return;
    }
    if (this._vehicles.length > 0 && hass?.states) {
      let sig = "";
      for (const v of this._vehicles) {
        const e = v.entities || {};
        sig += [
          hass.states[e.voltage]?.state,
          hass.states[e.state]?.state,
          hass.states[e.battery_advisory]?.state,
          hass.states[e.in_box]?.state,
          hass.states[e.cranking_timestamp]?.state,
        ].join("|") + ";";
      }
      if (sig !== this._lastStateSig) {
        this._lastStateSig = sig;
        clearTimeout(this._refreshTimer);
        this._refreshTimer = setTimeout(() => this._loadDashboardOnly(), 600);
      }
    }
  }

  connectedCallback() {
    if (this._hass && !this._renderedOnce) {
      this._loadAll();
    }
    clearInterval(this._tickTimer);
    this._tickTimer = setInterval(() => this._tickInPlace(), 1000);
  }

  disconnectedCallback() {
    clearTimeout(this._refreshTimer);
    clearInterval(this._tickTimer);
  }

  _t() {
    const lang = (this._hass?.language || navigator.language || "en").toLowerCase();
    return lang.startsWith("it") ? I18N.it : I18N.en;
  }

  _nowMs() {
    return Date.now() + this._clockOffsetMs;
  }

  async _loadAll() {
    if (!this._hass) return;
    this._loading = true;
    this._error = null;
    this._render();
    try {
      await this._loadDashboardOnly(false);
      await this._loadAllHistories();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._loading = false;
      this._render();
    }
  }

  async _loadDashboardOnly(reRender = true) {
    if (!this._hass) return;
    const resp = await this._hass.callWS({ type: "bm6_pro/dashboard" });
    this._version = resp?.version || this._version;
    if (resp?.server_now) {
      const srvMs = Date.parse(resp.server_now);
      if (!Number.isNaN(srvMs)) {
        this._clockOffsetMs = srvMs - Date.now();
      }
    }
    this._vehicles = Array.isArray(resp?.vehicles) ? resp.vehicles : [];
    for (const v of this._vehicles) {
      if (!(v.mac in this._selectedCrankIdx)) {
        this._selectedCrankIdx[v.mac] = 0;
      }
    }
    if (reRender) {
      const focusedInCustom = Boolean(this.shadowRoot?.activeElement?.closest?.(".custom-panel"));
      if (!focusedInCustom && !this._isDraggingLive) {
        this._render();
      } else {
        this._updateCountdownsInPlace();
      }
    }
  }

  async _loadAllHistories() {
    if (!this._hass || !this._vehicles.length) return;
    const tasks = this._vehicles.map(async (v) => {
      try {
        const payload = {
          type: "bm6_pro/history",
          mac: v.mac,
          range: this._range,
        };
        if (this._range === "custom" && this._customStartIso) {
          payload.start = this._customStartIso;
          if (this._customEndIso) payload.end = this._customEndIso;
        }
        const res = await this._hass.callWS(payload);
        this._historyByMac[v.mac] = {
          points: Array.isArray(res?.points) ? res.points : [],
          period: res?.period ?? "hour",
          period_ms: res?.period_ms ?? null,
          window_start_ms: res?.window_start_ms ?? null,
          window_end_ms: res?.window_end_ms ?? null,
          cutoff_ms: res?.cutoff_ms ?? null,
          is_live: res?.is_live ?? true,
          stale_reason: res?.stale_reason ?? null,
          gaps: Array.isArray(res?.gaps) ? res.gaps : [],
        };
      } catch (_err) {
        this._historyByMac[v.mac] = {
          points: [],
          period: "hour",
          period_ms: null,
          window_start_ms: null,
          window_end_ms: null,
          cutoff_ms: null,
          is_live: true,
          stale_reason: null,
          gaps: [],
        };
      }
    });
    await Promise.all(tasks);
  }

  async _setRange(rangeKey) {
    if (rangeKey === "custom") {
      this._customOpen = !this._customOpen;
      this._customError = "";
      this._render();
      return;
    }
    this._customOpen = false;
    this._customError = "";
    if (this._range === rangeKey) return;
    this._range = rangeKey;
    this._render();
    await this._loadAllHistories();
    this._render();
  }

  async _applyQuickCustom() {
    const t = this._t();
    const val = Math.max(1, Number(this._customRelVal) || 30);
    const mult = this._customRelUnit === "min" ? 60000 : (this._customRelUnit === "hours" ? 3600000 : 86400000);
    const endDt = new Date(this._nowMs());
    const startDt = new Date(endDt.getTime() - val * mult);
    this._customStartIso = startDt.toISOString();
    this._customEndIso = endDt.toISOString();
    this._customFromLocal = toDatetimeLocalValue(startDt);
    this._customToLocal = toDatetimeLocalValue(endDt);
    const unitLbl = this._customRelUnit === "min" ? t.customMin : (this._customRelUnit === "hours" ? t.customHours : t.customDays);
    this._customLabel = `${val} ${unitLbl}`;
    this._customError = "";
    this._range = "custom";
    this._customOpen = false;
    this._render();
    await this._loadAllHistories();
    this._render();
  }

  async _applyAbsoluteCustom() {
    const t = this._t();
    const fromDt = new Date(this._customFromLocal);
    const toDt = this._customToLocal ? new Date(this._customToLocal) : new Date(this._nowMs());
    if (Number.isNaN(fromDt.getTime()) || Number.isNaN(toDt.getTime()) || (toDt.getTime() - fromDt.getTime()) < 60000) {
      this._customError = t.customErr;
      this._render();
      return;
    }
    this._customStartIso = fromDt.toISOString();
    this._customEndIso = toDt.toISOString();
    const spanMs = toDt.getTime() - fromDt.getTime();
    this._customLabel = `${fmtAxisDate(fromDt.getTime(), spanMs)} – ${fmtAxisDate(toDt.getTime(), spanMs)}`;
    this._customError = "";
    this._range = "custom";
    this._customOpen = false;
    this._render();
    await this._loadAllHistories();
    this._render();
  }

  async _syncVehicle(mac) {
    if (!this._hass || this._syncingMacs.has(mac)) return;
    this._syncingMacs.add(mac);
    this._render();
    try {
      await this._hass.callService("bm6_pro", "sync_now", {
        mac,
        history_records: 80,
        import_to_recorder: true,
        overwrite_existing: false,
      });
      await this._loadDashboardOnly(false);
      await this._loadAllHistories();
    } catch (err) {
      console.error("BM6 Pro sync failed:", err);
    } finally {
      this._syncingMacs.delete(mac);
      this._render();
    }
  }

  async _syncAll() {
    if (!this._hass || this._syncingAll) return;
    this._syncingAll = true;
    this._render();
    try {
      await this._hass.callService("bm6_pro", "sync_now", {
        history_records: 80,
        import_to_recorder: true,
        overwrite_existing: false,
      });
      await this._loadDashboardOnly(false);
      await this._loadAllHistories();
    } catch (err) {
      console.error("BM6 Pro sync all failed:", err);
    } finally {
      this._syncingAll = false;
      this._render();
    }
  }

  async _openFullHistory(mac) {
    if (!this._hass || !mac) return;
    const veh = this._vehicles.find((v) => v.mac === mac);
    this._fhModal = {
      mac,
      vehicleName: veh ? veh.vehicle_name : mac,
      phase: "loading",
      report: null,
      error: null,
      saveRaw: false,
    };
    this._render();
    try {
      const res = await this._hass.callWS({
        type: "bm6_pro/history_preview",
        mac,
      });
      if (!this._fhModal || this._fhModal.mac !== mac) return;
      if (!res || !res.ok) {
        const t = this._t();
        let errTxt = res?.error || "Unknown error";
        if (errTxt === "integrity_failed") errTxt = t.fhErrIntegrity;
        else if (errTxt === "away" || errTxt === "proxy_offline" || errTxt === "not_reachable") errTxt = t.fhErrOffline;
        this._fhModal.phase = "error";
        this._fhModal.error = errTxt;
      } else {
        this._fhModal.phase = "report";
        this._fhModal.report = res;
      }
    } catch (err) {
      if (!this._fhModal || this._fhModal.mac !== mac) return;
      this._fhModal.phase = "error";
      this._fhModal.error = err?.message || String(err);
    }
    this._render();
  }

  async _applyFullHistory(mode) {
    if (!this._hass || !this._fhModal) return;
    const { mac, saveRaw } = this._fhModal;
    if (mode === "discard") {
      this._fhModal = null;
      this._render();
      try {
        await this._hass.callWS({ type: "bm6_pro/history_apply", mac, mode: "discard" });
      } catch (_err) {}
      return;
    }
    this._fhModal.phase = "applying";
    this._render();
    try {
      await this._hass.callWS({
        type: "bm6_pro/history_apply",
        mac,
        mode,
        save_raw_dump: Boolean(saveRaw),
      });
      this._fhModal = null;
      await this._loadDashboardOnly(false);
      await this._loadAllHistories();
    } catch (err) {
      if (this._fhModal) {
        this._fhModal.phase = "error";
        this._fhModal.error = err?.message || String(err);
      }
    }
    this._render();
  }

  _openLiveModal(mac) {
    const veh = this._vehicles.find((v) => v.mac === mac);
    this._liveModal = {
      mac,
      vehicleName: veh ? veh.vehicle_name : mac,
      durationMin: 15,
    };
    this._render();
  }

  async _startLiveSession() {
    if (!this._hass || !this._liveModal) return;
    const { mac, durationMin } = this._liveModal;
    this._liveModal = null;
    this._render();
    try {
      await this._hass.callWS({
        type: "bm6_pro/live_start",
        mac,
        duration_minutes: Number(durationMin) || 15,
      });
      await this._loadDashboardOnly(false);
    } catch (err) {
      console.error("BM6 Pro Live NOW start failed:", err);
    }
  }

  async _extendLiveSession(mac, addMinutes) {
    if (!this._hass || !mac) return;
    try {
      await this._hass.callWS({
        type: "bm6_pro/live_extend",
        mac,
        add_minutes: Number(addMinutes) || 5,
      });
      await this._loadDashboardOnly(true);
    } catch (err) {
      console.error("BM6 Pro Live NOW extend failed:", err);
    }
  }

  async _stopLiveSession(mac) {
    if (!this._hass || !mac) return;
    try {
      await this._hass.callWS({ type: "bm6_pro/live_stop", mac });
      await this._loadDashboardOnly(false);
    } catch (err) {
      console.error("BM6 Pro Live NOW stop failed:", err);
    }
  }

  async _downloadLiveCsv(mac) {
    if (!this._hass || !mac) return;
    try {
      const res = await this._hass.callWS({ type: "bm6_pro/live_csv", mac });
      if (!res || !res.ok || !res.csv_text) return;
      const blob = new Blob([res.csv_text], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = res.filename || "bm6_live.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("BM6 Pro CSV download failed:", err);
    }
  }

  _tickInPlace() {
    if (!this._renderedOnce || !this._vehicles.length) return;
    this._tickCount += 1;
    const anyDue = this._updateCountdownsInPlace();
    const anyLiveSession = this._vehicles.some((v) => v.live_session?.active);

    if (this._tickCount % 15 === 0) {
      this._updateRelativeTimesInPlace();
    }

    if (
      (anyDue && (Date.now() - this._lastDueFetchMs) >= 5000) ||
      (anyLiveSession && this._tickCount % 2 === 0 && !this._isDraggingLive)
    ) {
      this._lastDueFetchMs = Date.now();
      this._loadDashboardOnly(true).catch(() => {});
    }
  }

  _computeCountdownState(v, t) {
    const poll = v.poll || {};
    const phase = poll.poll_phase || (v.live?.scanner_online && v.live?.in_box ? "countdown" : "paused");
    const intervalS = Math.max(15, Number(poll.scan_interval_s) || 300);

    if (phase === "paused" || !v.live?.scanner_online || !v.live?.in_box) {
      return { visible: false, phase: "paused", offset: RING_C, text: "", title: "", due: false };
    }
    if (this._syncingMacs.has(v.mac) || this._syncingAll || phase === "polling") {
      return {
        visible: true,
        phase: "polling",
        offset: RING_C * 0.65,
        text: "BLE",
        title: t.pollActive,
        due: true,
      };
    }
    if (phase === "queued") {
      return {
        visible: true,
        phase: "queued",
        offset: RING_C * 0.75,
        text: "...",
        title: t.pollQueued,
        due: true,
      };
    }

    const nextMs = poll.next_poll_at ? Date.parse(poll.next_poll_at) : NaN;
    if (Number.isNaN(nextMs)) {
      return { visible: false, phase: "paused", offset: RING_C, text: "", title: "", due: false };
    }
    const remS = (nextMs - this._nowMs()) / 1000.0;
    if (remS <= 0) {
      return {
        visible: true,
        phase: "queued",
        offset: RING_C * 0.75,
        text: "0:00",
        title: t.pollDue,
        due: true,
      };
    }
    const frac = clamp(remS / intervalS, 0, 1);
    const offset = RING_C * (1 - frac);
    const txt = fmtCountdown(remS);
    return {
      visible: true,
      phase: "countdown",
      offset,
      text: txt,
      title: `${t.nextPollIn} ${txt}`,
      due: false,
    };
  }

  _updateCountdownsInPlace() {
    const t = this._t();
    let anyDue = false;
    for (const v of this._vehicles) {
      const node = this.shadowRoot?.querySelector(`[data-countdown-mac="${CSS.escape(v.mac)}"]`);
      if (!node) continue;
      const st = this._computeCountdownState(v, t);
      if (!st.visible) {
        node.style.display = "none";
        continue;
      }
      node.style.display = "inline-flex";
      node.title = st.title;
      node.classList.toggle("cd-queued", st.phase === "queued");
      node.classList.toggle("cd-polling", st.phase === "polling");
      const arc = node.querySelector(".cd-arc");
      if (arc) arc.setAttribute("stroke-dashoffset", st.offset.toFixed(2));
      const lbl = node.querySelector(".cd-txt");
      if (lbl && lbl.textContent !== st.text) lbl.textContent = st.text;
      if (st.due) anyDue = true;
    }
    return anyDue;
  }

  _updateRelativeTimesInPlace() {
    const t = this._t();
    const nowMs = this._nowMs();
    for (const el of this.shadowRoot?.querySelectorAll("[data-rel-ts]") || []) {
      const iso = el.getAttribute("data-rel-ts");
      const prefix = el.getAttribute("data-rel-prefix") || "";
      if (!iso) continue;
      const rel = fmtRelativeTime(iso, t, nowMs);
      const nextTxt = prefix ? `${prefix} · ${rel}` : rel;
      if (el.textContent !== nextTxt) el.textContent = nextTxt;
    }
  }

  _buildCountdownHtml(v, t) {
    const st = this._computeCountdownState(v, t);
    const cls = st.phase === "polling" ? "cd-polling" : (st.phase === "queued" ? "cd-queued" : "");
    const disp = st.visible ? "inline-flex" : "none";
    return `
      <span class="cd-pill ${cls}" data-countdown-mac="${esc(v.mac)}" style="display:${disp}" title="${esc(st.title)}">
        <svg class="cd-svg" viewBox="0 0 18 18" aria-hidden="true">
          <circle class="cd-track" cx="9" cy="9" r="${RING_R}" fill="none" stroke-width="2"/>
          <circle class="cd-arc" cx="9" cy="9" r="${RING_R}" fill="none" stroke-width="2"
            stroke-dasharray="${RING_C.toFixed(2)}" stroke-dashoffset="${st.offset.toFixed(2)}"
            stroke-linecap="round" transform="rotate(-90 9 9)"/>
        </svg>
        <span class="cd-txt">${esc(st.text)}</span>
      </span>
    `;
  }

  _getFreshnessMeta(v, t) {
    const isLive = Boolean(v.live?.is_live);
    const reason = v.live?.stale_reason || null;
    const dataIso = v.live?.data_timestamp || null;
    const ageStr = dataIso ? fmtRelativeTime(dataIso, t, this._nowMs()) : null;

    if (isLive) {
      return {
        isLive: true,
        isStale: false,
        pillClass: "pill-live",
        prefix: t.liveBadge,
        dataIso,
        pillText: ageStr ? `${t.liveBadge} · ${ageStr}` : t.liveBadge,
        ageStr,
        shortLabel: t.liveBadge,
      };
    }

    let label = t.cachedBadge;
    if (reason === "no_data") label = t.noData;
    else if (reason === "proxy_offline") label = t.staleProxy;
    else if (reason === "read_error") label = t.staleError;
    else if (reason === "away") label = t.staleAway;
    else if (reason === "outdated") label = t.staleOutdated;

    const pillClass = (reason === "proxy_offline" || reason === "read_error") ? "pill-stale-err" : "pill-stale";
    return {
      isLive: false,
      isStale: true,
      pillClass,
      prefix: label,
      dataIso,
      pillText: ageStr ? `${label} · ${ageStr}` : label,
      ageStr,
      shortLabel: label,
    };
  }

  _buildGaugeSvg(v, freshness, t) {
    const th = v.thresholds;
    const isLi = v.battery_type === "lithium";
    const vMin = isLi ? 11.8 : 11.5;
    const vMax = isLi ? 14.6 : 14.8;
    const cx = 110;
    const cy = 104;
    const r = 82;

    const valToDeg = (val) => {
      const ratio = clamp((val - vMin) / (vMax - vMin), 0, 1);
      return 180 + ratio * 180;
    };

    const segs = [
      { from: vMin, to: th.damage, color: "#ab47bc" },
      { from: th.damage, to: th.asap, color: "#ef5350" },
      { from: th.asap, to: th.charge, color: "#fbc02d" },
      { from: th.charge, to: th.charging, color: "#43a047" },
      { from: th.charging, to: vMax, color: "#1e88e5" },
    ];

    const arcsHtml = segs
      .filter((s) => s.to > s.from)
      .map((s) => {
        const d = describeArc(cx, cy, r, valToDeg(s.from), valToDeg(s.to));
        return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="15" stroke-linecap="butt"/>`;
      })
      .join("");

    const liveV = v.live.voltage;
    let pointerHtml = "";
    if (liveV !== null && liveV !== undefined) {
      const deg = valToDeg(liveV);
      const innerTip = polarToCartesian(cx, cy, r - 14, deg);
      const outerMid = polarToCartesian(cx, cy, r + 10, deg);
      const outerL = polarToCartesian(cx, cy, r + 9, deg - 4.2);
      const outerR = polarToCartesian(cx, cy, r + 9, deg + 4.2);
      const bandIn = polarToCartesian(cx, cy, r - 7, deg);
      const bandOut = polarToCartesian(cx, cy, r + 7, deg);
      pointerHtml = `
        <line x1="${bandIn.x.toFixed(1)}" y1="${bandIn.y.toFixed(1)}" x2="${bandOut.x.toFixed(1)}" y2="${bandOut.y.toFixed(1)}" stroke="var(--card-background-color)" stroke-width="5" stroke-linecap="round"/>
        <polygon points="${innerTip.x.toFixed(1)},${innerTip.y.toFixed(1)} ${outerL.x.toFixed(1)},${outerL.y.toFixed(1)} ${outerMid.x.toFixed(1)},${outerMid.y.toFixed(1)} ${outerR.x.toFixed(1)},${outerR.y.toFixed(1)}" fill="var(--primary-text-color)" stroke="var(--card-background-color)" stroke-width="2" stroke-linejoin="round"/>
      `;
    }

    const v25Text = v.live.voltage_25c !== null && v.live.voltage_25c !== undefined
      ? `${fmtNum(v.live.voltage_25c, 2)} V @ 25°C`
      : "";
    const subLine = freshness.isStale && freshness.ageStr
      ? `${t.lastReadingPrefix} · ${freshness.ageStr}`
      : v25Text;
    const staleCls = freshness.isStale ? "gauge-stale" : "";

    return `
      <svg class="gauge-svg ${staleCls}" viewBox="0 0 220 132" role="img" aria-label="Voltage gauge">
        <g class="gauge-arcs">${arcsHtml}</g>
        ${pointerHtml}
        <text x="${cx}" y="${cy - 18}" text-anchor="middle" class="gauge-val">${fmtNum(liveV, 2)} V</text>
        <text x="${cx}" y="${cy + 1}" text-anchor="middle" class="gauge-sub">${esc(v25Text)}</text>
        ${freshness.isStale && freshness.ageStr ? `<text x="${cx}" y="${cy + 17}" text-anchor="middle" class="gauge-stale-lbl" data-rel-ts="${esc(freshness.dataIso || "")}" data-rel-prefix="${esc(t.lastReadingPrefix)}">${esc(subLine)}</text>` : ""}
        <text x="14" y="${cy + 17}" text-anchor="start" class="gauge-tick">${vMin.toFixed(1)}V</text>
        <text x="206" y="${cy + 17}" text-anchor="end" class="gauge-tick">${vMax.toFixed(1)}V</text>
      </svg>
    `;
  }

  _computeHistorySegmentsAndGaps(v, hist) {
    const pts = Array.isArray(hist.points) ? hist.points : [];
    const isRaw = hist.period === "raw";
    const periodMs = hist.period_ms || (this._range === "24h" || this._range === "12h" ? 300000 : 3600000);
    const gapBreakMs = Math.max(periodMs * 2.5, 15 * 60 * 1000);
    const explicitGaps = Array.isArray(hist.gaps) ? hist.gaps : [];
    const minOverlapMs = isRaw ? 60000 : periodMs;

    const segments = [];
    const visualGaps = [];

    const lastPt = pts.length > 0 ? pts[pts.length - 1] : null;
    const fullTMin = pts.length > 0
      ? (hist.window_start_ms ? Math.min(hist.window_start_ms, pts[0].t) : pts[0].t)
      : (hist.window_start_ms || 0);
    const fullTMax = pts.length > 0
      ? (hist.window_end_ms ? Math.max(hist.window_end_ms, lastPt.t) : lastPt.t)
      : (hist.window_end_ms || 0);
    const fullSpan = Math.max(1, fullTMax - fullTMin);
    const zoom = Number(this._histZoomByMac[v.mac] || 1);
    let panMs = Number(this._histPanMsByMac[v.mac] || 0);
    const winMs = zoom > 1 ? fullSpan / zoom : fullSpan;
    let tMin = fullTMin;
    let tMax = fullTMax;
    if (zoom > 1 && fullSpan > 1) {
      const minPan = -(fullSpan - winMs);
      panMs = clamp(panMs, minPan, 0);
      this._histPanMsByMac[v.mac] = panMs;
      tMax = fullTMax + panMs;
      tMin = tMax - winMs;
    } else {
      panMs = 0;
      this._histPanMsByMac[v.mac] = 0;
    }

    // Leading gap when an explicit gap covers the start of the window before the first point
    if (pts.length > 0 && (pts[0].t - fullTMin) >= minOverlapMs) {
      const coversLeft = explicitGaps.some(
        (g) => (Math.min(g.end_ms, pts[0].t) - Math.max(g.start_ms, fullTMin)) >= minOverlapMs
      );
      if (coversLeft) {
        visualGaps.push({ start: fullTMin, end: pts[0].t, kind: "leading" });
      }
    }

    if (pts.length > 0) {
      let cur = [pts[0]];
      for (let i = 1; i < pts.length; i++) {
        const prev = pts[i - 1];
        const p = pts[i];
        const dt = p.t - prev.t;
        // Exact intersection duration prevents double-break artifacts on partial boundary buckets
        const crossesExplicit = explicitGaps.some(
          (g) => (Math.min(g.end_ms, p.t) - Math.max(g.start_ms, prev.t)) >= minOverlapMs
        );
        const timeGap = !isRaw && dt > gapBreakMs;
        if (timeGap || crossesExplicit) {
          segments.push(cur);
          visualGaps.push({ start: prev.t, end: p.t, kind: "internal" });
          cur = [p];
        } else {
          cur.push(p);
        }
      }
      segments.push(cur);
    }

    // Trailing gap only when cutoff falls inside the requested window (avoids false gaps on past custom windows)
    const hasTrailingCutoff = hist.cutoff_ms !== null && hist.cutoff_ms !== undefined && hist.cutoff_ms < fullTMax;
    if (
      lastPt
      && (!hist.is_live || !v.live?.is_live)
      && hasTrailingCutoff
      && (fullTMax - lastPt.t) > Math.max(isRaw ? 60000 : periodMs, 5 * 60 * 1000)
    ) {
      visualGaps.push({ start: lastPt.t, end: fullTMax, kind: "trailing" });
    }

    return { pts, segments, visualGaps, periodMs, isRaw, tMin, tMax, zoom, panMs, winMs };
  }

  _getFsBox() {
    const vw = typeof window !== "undefined" ? window.innerWidth : 1280;
    const vh = typeof window !== "undefined" ? window.innerHeight : 800;
    const W = Math.max(320, Math.min(1720, Math.round(vw * 0.90)));
    const H = Math.max(260, Math.min(900, Math.round(vh * 0.64)));
    return { W, H };
  }

  _buildHistorySvg(v, t, isFullscreen = false) {
    const hist = this._historyByMac[v.mac] || { points: [] };
    const { pts, segments, visualGaps, tMin, tMax, zoom } = this._computeHistorySegmentsAndGaps(v, hist);
    if (pts.length < 1) {
      return `<div class="empty-chart">${esc(t.noHistory)}</div>`;
    }
    const fsBox = isFullscreen ? this._getFsBox() : null;
    const W = fsBox ? fsBox.W : 420;
    const H = fsBox ? fsBox.H : 132;
    const padL = isFullscreen ? 52 : 40;
    const padR = isFullscreen ? 14 : 10;
    const padT = isFullscreen ? 16 : 12;
    const padB = isFullscreen ? 26 : 22;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const th = v.thresholds;
    const mins = pts.map((p) => p.min);
    const maxs = pts.map((p) => p.max);
    let yMin = Math.min(...mins, th.asap - 0.1);
    let yMax = Math.max(...maxs, th.charge + 0.15);
    if (yMax - yMin < 0.4) {
      const mid = (yMax + yMin) / 2;
      yMin = mid - 0.25;
      yMax = mid + 0.25;
    } else {
      yMin = Math.floor((yMin - 0.08) * 10) / 10;
      yMax = Math.ceil((yMax + 0.08) * 10) / 10;
    }

    const tSpan = Math.max(1, tMax - tMin);
    const xOf = (ts) => padL + ((ts - tMin) / tSpan) * plotW;
    const yOf = (val) => padT + (1 - (val - yMin) / (yMax - yMin)) * plotH;

    const refLine = (val, color, dash) => {
      if (val < yMin || val > yMax) return "";
      const y = yOf(val).toFixed(1);
      return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="${color}" stroke-width="1" stroke-dasharray="${dash}" opacity="0.65"/>`;
    };

    const yMid = (yMin + yMax) / 2;
    const tMid = tMin + tSpan / 2;

    const gapsHtml = visualGaps.map((g) => {
      const gx1 = xOf(g.start);
      const gx2 = xOf(g.end);
      const gw = Math.max(0, gx2 - gx1);
      if (gw < 2) return "";
      const lblTxt = g.kind === "trailing" ? t.noLiveGap : t.noDataGap;
      const gapLbl = gw >= 46
        ? `<text x="${(gx1 + gw / 2).toFixed(1)}" y="${(padT + plotH / 2 + 3).toFixed(1)}" text-anchor="middle" class="gap-lbl">${esc(lblTxt)}</text>`
        : "";
      const leftLine = g.kind !== "leading"
        ? `<line x1="${gx1.toFixed(1)}" y1="${padT}" x2="${gx1.toFixed(1)}" y2="${H - padB}" stroke="var(--secondary-text-color)" stroke-width="1" stroke-dasharray="3,3" opacity="0.65"/>`
        : "";
      const rightLine = g.kind !== "trailing"
        ? `<line x1="${gx2.toFixed(1)}" y1="${padT}" x2="${gx2.toFixed(1)}" y2="${H - padB}" stroke="var(--secondary-text-color)" stroke-width="1" stroke-dasharray="3,3" opacity="0.65"/>`
        : "";
      return `
        <rect x="${gx1.toFixed(1)}" y="${padT}" width="${gw.toFixed(1)}" height="${plotH}" fill="var(--secondary-text-color)" opacity="0.10"/>
        ${leftLine}
        ${rightLine}
        ${gapLbl}
      `;
    }).join("");

    const hasLeading = visualGaps.some((g) => g.kind === "leading");
    const hasTrailing = visualGaps.some((g) => g.kind === "trailing");
    const segmentsHtml = segments.map((seg, idx) => {
      if (seg.length === 1) {
        const p = seg[0];
        return `<circle cx="${xOf(p.t).toFixed(1)}" cy="${yOf(p.mean).toFixed(1)}" r="3" fill="var(--primary-color)" stroke="var(--card-background-color)" stroke-width="1.2"/>`;
      }
      const meanCoords = seg.map((p) => `${xOf(p.t).toFixed(1)},${yOf(p.mean).toFixed(1)}`).join(" ");
      const hasBand = seg.some((p) => p.max !== p.min);
      let bandHtml = "";
      if (hasBand) {
        const upperCoords = seg.map((p) => `${xOf(p.t).toFixed(1)},${yOf(p.max).toFixed(1)}`);
        const lowerCoords = [...seg].reverse().map((p) => `${xOf(p.t).toFixed(1)},${yOf(p.min).toFixed(1)}`);
        bandHtml = `<path d="M ${upperCoords.join(" L ")} L ${lowerCoords.join(" L ")} Z" fill="var(--primary-color)" opacity="0.16"/>`;
      }
      const endDots = [];
      if (idx > 0 || (idx === 0 && hasLeading)) {
        const p0 = seg[0];
        endDots.push(`<circle cx="${xOf(p0.t).toFixed(1)}" cy="${yOf(p0.mean).toFixed(1)}" r="2.6" fill="var(--primary-color)" stroke="var(--card-background-color)" stroke-width="1.1"/>`);
      }
      if (idx < segments.length - 1 || (idx === segments.length - 1 && hasTrailing)) {
        const pLast = seg[seg.length - 1];
        endDots.push(`<circle cx="${xOf(pLast.t).toFixed(1)}" cy="${yOf(pLast.mean).toFixed(1)}" r="2.6" fill="var(--primary-color)" stroke="var(--card-background-color)" stroke-width="1.1"/>`);
      }
      return `
        ${bandHtml}
        <polyline points="${meanCoords}" fill="none" stroke="var(--primary-color)" stroke-width="2" stroke-linejoin="round"/>
        ${endDots.join("")}
      `;
    }).join("");

    const clipId = `hist-clip-${v.mac.replace(/:/g, "")}-${isFullscreen ? "fs" : "c"}`;
    const xGridFracs = isFullscreen ? [0.25, 0.5, 0.75] : [0.5];
    const yGridFracs = isFullscreen ? [0.25, 0.5, 0.75] : [0.5];
    const gridHtml = [
      ...yGridFracs.map((f) => {
        const gy = (padT + plotH * f).toFixed(1);
        return `<line x1="${padL}" y1="${gy}" x2="${W - padR}" y2="${gy}" stroke="var(--divider-color)" stroke-width="0.7" stroke-dasharray="2,3" opacity="0.45"/>`;
      }),
      ...xGridFracs.map((f) => {
        const gx = (padL + plotW * f).toFixed(1);
        return `<line x1="${gx}" y1="${padT}" x2="${gx}" y2="${H - padB}" stroke="var(--divider-color)" stroke-width="0.7" stroke-dasharray="2,3" opacity="0.45"/>`;
      }),
    ].join("");
    return `
      <div class="chart-wrap ${isFullscreen ? "fs-chart-wrap" : ""} ${zoom > 1 ? "live-drag-wrap" : ""}" data-chart="history" data-mac="${esc(v.mac)}" data-fs="${isFullscreen ? "1" : "0"}">
        <svg class="trend-svg ${isFullscreen ? "live-fs-svg" : ""}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="${isFullscreen ? "xMidYMid meet" : "none"}">
          <defs><clipPath id="${clipId}"><rect x="${padL}" y="${padT}" width="${plotW}" height="${plotH}"/></clipPath></defs>
          <line x1="${padL}" y1="${padT}" x2="${W - padR}" y2="${padT}" stroke="var(--divider-color)" stroke-width="0.7" opacity="0.5"/>
          <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="var(--divider-color)" stroke-width="0.9"/>
          ${gridHtml}
          ${refLine(th.charge, "#fbc02d", "4,3")}
          ${refLine(th.asap, "#ef5350", "4,3")}
          <g clip-path="url(#${clipId})">
            ${gapsHtml}
            ${segmentsHtml}
          </g>
          <line class="hover-line" x1="0" y1="${padT}" x2="0" y2="${H - padB}" stroke="var(--secondary-text-color)" stroke-width="1" stroke-dasharray="2,2" style="display:none"/>
          <circle class="hover-dot" cx="0" cy="0" r="3.5" fill="var(--primary-color)" stroke="var(--card-background-color)" stroke-width="1.5" style="display:none"/>
          <text x="${padL - 5}" y="${padT + 4}" text-anchor="end" class="axis-lbl">${yMax.toFixed(1)}V</text>
          <text x="${padL - 5}" y="${(yOf(yMid) + 3).toFixed(1)}" text-anchor="end" class="axis-lbl">${yMid.toFixed(1)}V</text>
          <text x="${padL - 5}" y="${H - padB + 3}" text-anchor="end" class="axis-lbl">${yMin.toFixed(1)}V</text>
          <text x="${padL}" y="${H - 5}" text-anchor="start" class="axis-lbl">${esc(fmtAxisDate(tMin, tSpan))}</text>
          <text x="${(padL + plotW / 2).toFixed(1)}" y="${H - 5}" text-anchor="middle" class="axis-lbl">${esc(fmtAxisDate(tMid, tSpan))}</text>
          <text x="${W - padR}" y="${H - 5}" text-anchor="end" class="axis-lbl">${esc(fmtAxisDate(tMax, tSpan))}</text>
        </svg>
        <div class="tooltip" style="display:none"></div>
      </div>
    `;
  }

  _getSelectedCrank(v) {
    const arch = v.cranking?.recent_archive || [];
    const idx = this._selectedCrankIdx[v.mac] || 0;
    if (arch.length > 0 && arch[idx]) {
      return arch[idx];
    }
    return v.cranking?.latest || null;
  }

  _buildCrankingSvg(v, crank, t) {
    const samples = Array.isArray(crank?.samples) ? crank.samples : [];
    if (samples.length < 2) {
      return `<div class="empty-chart">${esc(t.noCrank)}</div>`;
    }
    const W = 420;
    const H = 122;
    const padL = 40;
    const padR = 10;
    const padT = 12;
    const padB = 22;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    let minVal = Infinity;
    let minIdx = 0;
    let maxVal = -Infinity;
    for (let i = 0; i < samples.length; i++) {
      if (samples[i] < minVal) {
        minVal = samples[i];
        minIdx = i;
      }
      if (samples[i] > maxVal) maxVal = samples[i];
    }

    const yMin = Math.max(5.0, Math.floor((Math.min(minVal, 9.2) - 0.4) * 2) / 2);
    const yMax = Math.ceil((Math.max(maxVal, 13.0) + 0.3) * 2) / 2;
    const xOf = (i) => padL + (i / (samples.length - 1)) * plotW;
    const yOf = (val) => padT + (1 - (val - yMin) / (yMax - yMin)) * plotH;

    const linePts = samples.map((val, i) => `${xOf(i).toFixed(1)},${yOf(val).toFixed(1)}`).join(" ");
    const dipX = xOf(minIdx).toFixed(1);
    const dipY = yOf(minVal).toFixed(1);
    const ref96Y = yOf(9.6).toFixed(1);
    const totalMs = (samples.length - 1) * 10;
    const curveColor = crank.computed_status === "normal" ? "#2e7d32" : (crank.computed_status === "degraded" ? "#d32f2f" : "#f57c00");

    return `
      <div class="chart-wrap" data-chart="crank" data-mac="${esc(v.mac)}">
        <svg class="trend-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
          <line x1="${padL}" y1="${padT}" x2="${W - padR}" y2="${padT}" stroke="var(--divider-color)" stroke-width="0.7" opacity="0.5"/>
          <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="var(--divider-color)" stroke-width="0.9"/>
          ${9.6 >= yMin && 9.6 <= yMax ? `<line x1="${padL}" y1="${ref96Y}" x2="${W - padR}" y2="${ref96Y}" stroke="#ef5350" stroke-width="1" stroke-dasharray="4,3" opacity="0.7"/>` : ""}
          <polyline points="${linePts}" fill="none" stroke="${curveColor}" stroke-width="2" stroke-linejoin="round"/>
          <circle cx="${dipX}" cy="${dipY}" r="3.5" fill="#ef5350" stroke="var(--card-background-color)" stroke-width="1.5"/>
          <line class="hover-line" x1="0" y1="${padT}" x2="0" y2="${H - padB}" stroke="var(--secondary-text-color)" stroke-width="1" stroke-dasharray="2,2" style="display:none"/>
          <circle class="hover-dot" cx="0" cy="0" r="3.5" fill="${curveColor}" stroke="var(--card-background-color)" stroke-width="1.5" style="display:none"/>
          <text x="${padL - 5}" y="${padT + 4}" text-anchor="end" class="axis-lbl">${yMax.toFixed(1)}V</text>
          <text x="${padL - 5}" y="${(Number(ref96Y) + 3).toFixed(1)}" text-anchor="end" class="axis-lbl" fill="#ef5350">9.6V</text>
          <text x="${padL - 5}" y="${H - padB + 3}" text-anchor="end" class="axis-lbl">${yMin.toFixed(1)}V</text>
          <text x="${padL}" y="${H - 5}" text-anchor="start" class="axis-lbl">0 ms</text>
          <text x="${(padL + plotW / 2).toFixed(1)}" y="${H - 5}" text-anchor="middle" class="axis-lbl">${Math.round(totalMs / 2)} ms</text>
          <text x="${W - padR}" y="${H - 5}" text-anchor="end" class="axis-lbl">${totalMs} ms</text>
        </svg>
        <div class="tooltip" style="display:none"></div>
      </div>
    `;
  }

  _activeRangeLabel(t) {
    if (this._range === "all") return t.rangeAll;
    if (this._range === "custom") return this._customLabel || t.rangeCustom;
    return this._range;
  }

  _buildVehicleCard(v, t) {
    const freshness = this._getFreshnessMeta(v, t);
    const advState = v.advisory?.state || "unknown";
    const advColorKey = v.advisory?.level_color || "unknown";
    const cStyle = freshness.isStale ? COLOR_MAP.unknown : (COLOR_MAP[advColorKey] || COLOR_MAP.unknown);
    const isSyncing = this._syncingMacs.has(v.mac) || this._syncingAll;

    let presenceClass = "pill-away";
    let presenceLabel = t.presenceAway;
    if (!v.live.scanner_online) {
      presenceClass = "pill-offline";
      presenceLabel = t.proxyOffline;
    } else if (v.live.in_box) {
      presenceClass = "pill-home";
      presenceLabel = t.presenceHome;
    }

    const rssiTxt = v.live.in_box && v.live.rssi !== null && v.live.rssi !== undefined
      ? `${v.live.rssi} dBm`
      : "—";

    const advTitle = t.advisory[advState] || advState;
    const reasonTexts = (v.advisory?.reasons || [])
      .map((r) => t.reasons[r] || r)
      .slice(0, 2);

    const etaParts = [];
    if (freshness.isLive) {
      if (v.advisory?.estimated_hours_to_charge !== null && v.advisory?.estimated_hours_to_charge !== undefined) {
        etaParts.push(`${t.etaCharge} ~${v.advisory.estimated_hours_to_charge}h`);
      }
      if (v.advisory?.estimated_hours_to_damage !== null && v.advisory?.estimated_hours_to_damage !== undefined) {
        etaParts.push(`${t.etaDamage} ~${v.advisory.estimated_hours_to_damage}h`);
      }
    }
    const staleNote = freshness.isStale ? [freshness.pillText] : [];
    const advDetail = [...staleNote, ...reasonTexts, ...etaParts].join(" · ");

    const socVal = v.live.soc;
    const socPct = socVal !== null && socVal !== undefined ? clamp(Number(socVal), 0, 100) : 0;
    const socColor = freshness.isStale
      ? "#9e9e9e"
      : (socPct >= 75 ? "#43a047" : (socPct >= 45 ? "#fbc02d" : "#ef5350"));

    let driftText = t.noDriftYet;
    if (v.advisory?.post_charge_lockout) {
      driftText = t.lockoutActive;
    } else if (v.advisory?.fast_slope_v_per_h !== null && v.advisory?.fast_slope_v_per_h !== undefined && v.live.state === "discharging") {
      driftText = `${v.advisory.fast_slope_v_per_h > 0 ? "+" : ""}${v.advisory.fast_slope_v_per_h.toFixed(2)} V/h`;
    } else if (v.advisory?.daily_drift_v !== null && v.advisory?.daily_drift_v !== undefined) {
      driftText = `${v.advisory.daily_drift_v > 0 ? "+" : ""}${v.advisory.daily_drift_v.toFixed(3)} V/d`;
    }

    const crank = this._getSelectedCrank(v);
    const arch = v.cranking?.recent_archive || [];
    const selIdx = this._selectedCrankIdx[v.mac] || 0;
    const crankStatusKey = crank?.computed_status || "unknown";
    const crankStatusCls = crankStatusKey === "normal" ? "cs-ok" : (crankStatusKey === "degraded" ? "cs-deg" : (crankStatusKey === "low" ? "cs-low" : "cs-unk"));

    const archiveSelectHtml = arch.length > 1
      ? `<select class="crank-select" data-mac="${esc(v.mac)}" aria-label="${esc(t.archiveLabel)}">
          ${arch.map((ev, i) => `<option value="${i}" ${i === selIdx ? "selected" : ""}>#${arch.length - i} · ${esc(fmtFullDate(ev.timestamp))} (${fmtNum(ev.cranking_voltage, 2)}V)</option>`).join("")}
         </select>`
      : "";

    const deviceHref = v.device_id ? `/config/devices/device/${encodeURIComponent(v.device_id)}` : "";
    const titleHtml = deviceHref
      ? `<a class="veh-name" href="${deviceHref}" title="${esc(t.openDevice)}">${esc(v.vehicle_name)}</a>`
      : `<span class="veh-name">${esc(v.vehicle_name)}</span>`;

    return `
      <section class="veh-card ${freshness.isStale ? "card-stale" : ""}">
        <div class="veh-header">
          <div class="veh-title-col">
            <div class="veh-title-row">
              ${titleHtml}
              <span class="chem-badge">${esc(BATTERY_LABELS[v.battery_type] || v.battery_type)}</span>
            </div>
            <div class="veh-meta">
              <span class="pill ${presenceClass}">${esc(presenceLabel)}</span>
              <span class="pill ${freshness.pillClass}">
                <span class="pill-dot"></span><span data-rel-ts="${esc(freshness.dataIso || "")}" data-rel-prefix="${esc(freshness.prefix)}">${esc(freshness.pillText)}</span>
              </span>
              ${this._buildCountdownHtml(v, t)}
              <span class="meta-txt">${esc(rssiTxt)}</span>
              <span class="meta-txt">${esc(v.mac)}</span>
            </div>
          </div>
          <div class="veh-actions">
            ${v.live_session?.active
              ? `<button class="btn-sync btn-live-stop" data-live-stop="${esc(v.mac)}">${esc(t.liveStopBtn)}</button>`
              : `<button class="btn-sync btn-fh" data-live-mac="${esc(v.mac)}" ${isSyncing || !v.live.scanner_online || !v.live.in_box ? "disabled" : ""}>${esc(t.liveNowBtn)}</button>`}
            <button class="btn-sync btn-fh" data-fh-mac="${esc(v.mac)}" ${isSyncing || !v.live.scanner_online || !v.live.in_box ? "disabled" : ""}>
              ${esc(t.fullHistoryBtn)}
            </button>
            <button class="btn-sync" data-sync-mac="${esc(v.mac)}" ${isSyncing || !v.live.scanner_online ? "disabled" : ""}>
              ${isSyncing ? esc(t.syncing) : esc(t.sync)}
            </button>
          </div>
        </div>
        ${this._buildLiveSessionStripHtml(v, t)}

        <div class="adv-banner ${freshness.isStale ? "adv-stale" : ""}" style="background:${cStyle.bg}; border-color:${cStyle.border}; color:${cStyle.fg}">
          <span class="adv-dot" style="background:${cStyle.dot}"></span>
          <div class="adv-body">
            <div class="adv-title">${esc(advTitle)}</div>
            ${advDetail ? `<div class="adv-sub">${esc(advDetail)}</div>` : ""}
          </div>
        </div>

        <div class="gauge-row ${freshness.isStale ? "kpi-muted" : ""}">
          <div class="gauge-col">${this._buildGaugeSvg(v, freshness, t)}</div>
          <div class="kpi-grid">
            <div class="kpi-box">
              <div class="kpi-lbl">${esc(t.soc)}</div>
              <div class="kpi-val">${socVal !== null && socVal !== undefined ? `${socVal}%` : "—"}</div>
              <div class="soc-track"><div class="soc-fill" style="width:${socPct}%;background:${socColor}"></div></div>
            </div>
            <div class="kpi-box">
              <div class="kpi-lbl">${esc(t.temp)}</div>
              <div class="kpi-val">${v.live.temperature !== null && v.live.temperature !== undefined ? `${v.live.temperature} °C` : "—"}</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-lbl">${esc(t.state)}</div>
              <div class="kpi-val state-${esc(v.live.state)}">${esc(t.states[v.live.state] || v.live.state)}</div>
            </div>
            <div class="kpi-box">
              <div class="kpi-lbl">${esc(t.drift)}</div>
              <div class="kpi-val kpi-sm">${esc(driftText)}</div>
            </div>
          </div>
        </div>

        <div class="block">
          <div class="block-head">
            <span class="block-title">${esc(t.trendTitle)} (${esc(this._activeRangeLabel(t))})</span>
            <span class="legend">
              <span class="leg-item"><i style="background:#fbc02d"></i>${thLabel(v.thresholds.charge)}</span>
              <span class="leg-item"><i style="background:#ef5350"></i>${thLabel(v.thresholds.asap)}</span>
              <button class="live-chip" data-hist-fs="${esc(v.mac)}" title="${esc(t.liveFullscreenBtn)}">⛶</button>
            </span>
          </div>
          ${this._buildHistorySvg(v, t, false)}
        </div>

        <div class="block">
          <div class="block-head">
            <span class="block-title">${esc(t.crankTitle)}</span>
            <span class="crank-age" data-rel-ts="${esc(crank?.timestamp || "")}">${crank ? esc(fmtRelativeTime(crank.timestamp, t, this._nowMs())) : ""}</span>
          </div>
          ${crank ? `
            <div class="crank-kpis">
              <div class="ck"><span>${esc(t.crankV)}</span><strong>${fmtNum(crank.cranking_voltage, 2)} V</strong></div>
              <div class="ck"><span>${esc(t.crankDur)}</span><strong>${crank.cranking_duration_ms ?? "—"} ms</strong></div>
              <div class="ck"><span>${esc(t.crankDrop)}</span><strong>${crank.voltage_drop !== null && crank.voltage_drop !== undefined ? `-${fmtNum(crank.voltage_drop, 2)} V` : "—"}</strong></div>
              <div class="ck"><span>${esc(t.crankStatus)}</span><strong class="cs-badge ${crankStatusCls}">${esc(t.crankingStatus[crankStatusKey] || crankStatusKey)}</strong></div>
            </div>
            ${archiveSelectHtml}
            ${this._buildCrankingSvg(v, crank, t)}
          ` : `<div class="empty-chart">${esc(t.noCrank)}</div>`}
        </div>
      </section>
    `;
  }

  _bindInteractiveCharts() {
    const wraps = this.shadowRoot.querySelectorAll(".chart-wrap");
    for (const wrap of wraps) {
      const svg = wrap.querySelector("svg");
      const tip = wrap.querySelector(".tooltip");
      const vLine = wrap.querySelector(".hover-line");
      const dot = wrap.querySelector(".hover-dot");
      if (!svg || !tip || !vLine || !dot) continue;

      const kind = wrap.getAttribute("data-chart");
      const mac = wrap.getAttribute("data-mac");
      const vehicle = this._vehicles.find((x) => x.mac === mac);
      if (!vehicle) continue;

      const isFs = wrap.getAttribute("data-fs") === "1";
      const fsBox = isFs ? this._getFsBox() : null;
      const padL = isFs ? (kind === "live" ? 54 : 52) : (kind === "live" ? 44 : 40);
      const padR = isFs ? 14 : (kind === "live" ? 12 : 10);
      const padT = isFs ? 16 : (kind === "live" ? 14 : 12);
      const padB = isFs ? 26 : (kind === "live" ? 24 : 22);
      const W = fsBox ? fsBox.W : 420;
      const H = fsBox ? fsBox.H : (kind === "history" ? 132 : 122);
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      const onMove = (ev) => {
        const rect = svg.getBoundingClientRect();
        if (rect.width <= 0) return;
        const clientX = ev.touches ? ev.touches[0].clientX : ev.clientX;
        const relX = ((clientX - rect.left) / rect.width) * W;
        const normX = clamp((relX - padL) / plotW, 0, 1);

        if (kind === "history") {
          const hist = this._historyByMac[mac] || { points: [] };
          const { pts, visualGaps, periodMs, isRaw, tMin, tMax } = this._computeHistorySegmentsAndGaps(vehicle, hist);
          if (pts.length < 1) return;
          const th = vehicle.thresholds;
          let yMin = Math.min(...pts.map((p) => p.min), th.asap - 0.1);
          let yMax = Math.max(...pts.map((p) => p.max), th.charge + 0.15);
          if (yMax - yMin < 0.4) {
            const mid = (yMax + yMin) / 2;
            yMin = mid - 0.25;
            yMax = mid + 0.25;
          } else {
            yMin = Math.floor((yMin - 0.08) * 10) / 10;
            yMax = Math.ceil((yMax + 0.08) * 10) / 10;
          }
          const tSpan = Math.max(1, tMax - tMin);
          const targetT = tMin + normX * tSpan;
          const marginMs = Math.min(periodMs * 0.35, 10 * 60 * 1000);
          const hitGap = visualGaps.find((g) => {
            if (g.kind === "trailing") return targetT > g.start + marginMs;
            if (g.kind === "leading") return targetT < g.end - marginMs;
            return targetT > g.start + marginMs && targetT < g.end - marginMs;
          });
          if (hitGap) {
            const gx = padL + normX * plotW;
            vLine.setAttribute("x1", gx.toFixed(1));
            vLine.setAttribute("x2", gx.toFixed(1));
            vLine.style.display = "";
            dot.style.display = "none";
            const gapText = hitGap.kind === "trailing" ? this._t().noLiveGap : this._t().noDataGap;
            tip.textContent = `${fmtTooltipDate(targetT, tSpan, isRaw)} · ${gapText}`;
            tip.style.display = "block";
            tip.style.left = `${clamp((gx / W) * 100, 18, 82)}%`;
            return;
          }
          let best = pts[0];
          let bestDist = Infinity;
          for (const p of pts) {
            const d = Math.abs(p.t - targetT);
            if (d < bestDist) {
              bestDist = d;
              best = p;
            }
          }
          const sx = padL + ((best.t - tMin) / tSpan) * plotW;
          const sy = padT + (1 - (best.mean - yMin) / (yMax - yMin)) * plotH;
          vLine.setAttribute("x1", sx.toFixed(1));
          vLine.setAttribute("x2", sx.toFixed(1));
          dot.setAttribute("cx", sx.toFixed(1));
          dot.setAttribute("cy", sy.toFixed(1));
          vLine.style.display = "";
          dot.style.display = "";
          const rangeTxt = best.min !== best.max
            ? ` (${best.min.toFixed(2)}–${best.max.toFixed(2)}V)`
            : "";
          tip.textContent = `${fmtTooltipDate(best.t, tSpan, isRaw)} · ${best.mean.toFixed(2)}V${rangeTxt}`;
          tip.style.display = "block";
          tip.style.left = `${clamp((sx / W) * 100, 18, 82)}%`;
        } else if (kind === "crank") {
          const crank = this._getSelectedCrank(vehicle);
          const samples = crank?.samples || [];
          if (samples.length < 2) return;
          const idx = Math.round(normX * (samples.length - 1));
          const val = samples[idx];
          const minVal = Math.min(...samples);
          const maxVal = Math.max(...samples);
          const yMin = Math.max(5.0, Math.floor((Math.min(minVal, 9.2) - 0.4) * 2) / 2);
          const yMax = Math.ceil((Math.max(maxVal, 13.0) + 0.3) * 2) / 2;
          const sx = padL + (idx / (samples.length - 1)) * plotW;
          const sy = padT + (1 - (val - yMin) / (yMax - yMin)) * plotH;
          vLine.setAttribute("x1", sx.toFixed(1));
          vLine.setAttribute("x2", sx.toFixed(1));
          dot.setAttribute("cx", sx.toFixed(1));
          dot.setAttribute("cy", sy.toFixed(1));
          vLine.style.display = "";
          dot.style.display = "";
          tip.textContent = `${idx * 10} ms · ${val.toFixed(2)} V`;
          tip.style.display = "block";
          tip.style.left = `${clamp((sx / W) * 100, 18, 82)}%`;
        } else if (kind === "live") {
          const { pts, yMin, yMax, tMin, tMax } = this._computeLiveChartData(vehicle);
          if (pts.length < 2) return;
          const tSpan = Math.max(1, tMax - tMin);
          const targetT = tMin + normX * tSpan;
          let best = pts[0];
          let bestDist = Infinity;
          for (const p of pts) {
            const d = Math.abs(p.t - targetT);
            if (d < bestDist) {
              bestDist = d;
              best = p;
            }
          }
          const sx = padL + ((best.t - tMin) / tSpan) * plotW;
          const sy = padT + (1 - (best.v - yMin) / Math.max(0.01, yMax - yMin)) * plotH;
          vLine.setAttribute("x1", sx.toFixed(1));
          vLine.setAttribute("x2", sx.toFixed(1));
          dot.setAttribute("cx", sx.toFixed(1));
          dot.setAttribute("cy", sy.toFixed(1));
          vLine.style.display = "";
          dot.style.display = "";
          const dt = new Date(best.t);
          const hms = `${String(dt.getHours()).padStart(2, "0")}:${String(dt.getMinutes()).padStart(2, "0")}:${String(dt.getSeconds()).padStart(2, "0")}`;
          tip.textContent = `${hms} · ${best.v.toFixed(2)}V · ${best.temp}°C · ${best.soc}%`;
          tip.style.display = "block";
          tip.style.left = `${clamp((sx / W) * 100, 18, 82)}%`;
        }
      };

      const onLeave = () => {
        vLine.style.display = "none";
        dot.style.display = "none";
        tip.style.display = "none";
      };

      svg.addEventListener("mousemove", onMove);
      svg.addEventListener("mouseleave", onLeave);

      if (kind === "live" || (kind === "history" && Number(this._histZoomByMac[mac] || 1) > 1)) {
        const panMap = kind === "live" ? this._livePanMsByMac : this._histPanMsByMac;
        const onDown = (ev) => {
          const clientX = ev.touches ? ev.touches[0].clientX : ev.clientX;
          const rect = svg.getBoundingClientRect();
          if (rect.width <= 0) return;
          const dataInfo = kind === "live"
            ? this._computeLiveChartData(vehicle)
            : this._computeHistorySegmentsAndGaps(vehicle, this._historyByMac[mac] || { points: [] });
          this._activeDrag = {
            kind,
            mac,
            startX: clientX,
            startPanMs: Number(panMap[mac] || 0),
            pxWidth: rect.width * (plotW / W),
            winMs: dataInfo.winMs,
          };
          if (kind === "live") this._isDraggingLive = true;
          else this._isDraggingHist = true;

          const onDragMove = (mv) => {
            const d = this._activeDrag;
            if (!d) return;
            const curX = mv.touches ? mv.touches[0].clientX : mv.clientX;
            const dxPx = curX - d.startX;
            if (Math.abs(dxPx) < 3) return;
            const targetMap = d.kind === "live" ? this._livePanMsByMac : this._histPanMsByMac;
            targetMap[d.mac] = d.startPanMs - (dxPx / Math.max(1, d.pxWidth)) * d.winMs;
            if (!this._dragRaf) {
              this._dragRaf = requestAnimationFrame(() => {
                this._dragRaf = 0;
                this._render();
              });
            }
          };
          const onUp = () => {
            window.removeEventListener("mousemove", onDragMove);
            window.removeEventListener("touchmove", onDragMove);
            window.removeEventListener("mouseup", onUp);
            window.removeEventListener("touchend", onUp);
            if (this._activeDrag) {
              this._activeDrag = null;
              this._isDraggingLive = false;
              this._isDraggingHist = false;
              this._render();
            }
          };
          window.addEventListener("mousemove", onDragMove);
          window.addEventListener("touchmove", onDragMove, { passive: true });
          window.addEventListener("mouseup", onUp);
          window.addEventListener("touchend", onUp);
        };
        svg.addEventListener("mousedown", onDown);
        svg.addEventListener("touchstart", onDown, { passive: true });
      }
    }
  }

  _buildRangeBarHtml(t) {
    const items = [
      { key: "1h", label: "1h" },
      { key: "2h", label: "2h" },
      { key: "6h", label: "6h" },
      { key: "12h", label: "12h" },
      { key: "24h", label: "24h" },
      { key: "7d", label: "7d" },
      { key: "30d", label: "30d" },
      { key: "all", label: t.rangeAll },
      { key: "custom", label: t.rangeCustom },
    ];
    const customPanelHtml = this._customOpen
      ? `
        <div class="custom-panel">
          <div class="custom-row">
            <label class="custom-lbl">${esc(t.customQuick)}</label>
            <input class="custom-num" id="custom-rel-val" type="number" min="1" max="999" value="${esc(this._customRelVal)}"/>
            <select class="custom-sel" id="custom-rel-unit">
              <option value="min" ${this._customRelUnit === "min" ? "selected" : ""}>${esc(t.customMin)}</option>
              <option value="hours" ${this._customRelUnit === "hours" ? "selected" : ""}>${esc(t.customHours)}</option>
              <option value="days" ${this._customRelUnit === "days" ? "selected" : ""}>${esc(t.customDays)}</option>
            </select>
            <button class="custom-apply" id="btn-custom-quick">${esc(t.customApply)}</button>
          </div>
          <div class="custom-row">
            <label class="custom-lbl">${esc(t.customFrom)}</label>
            <input class="custom-dt" id="custom-from" type="datetime-local" value="${esc(this._customFromLocal)}"/>
            <label class="custom-lbl">${esc(t.customTo)}</label>
            <input class="custom-dt" id="custom-to" type="datetime-local" value="${esc(this._customToLocal)}"/>
            <button class="custom-apply" id="btn-custom-abs">${esc(t.customApply)}</button>
          </div>
          ${this._customError ? `<div class="custom-err">${esc(this._customError)}</div>` : ""}
        </div>
      `
      : "";

    return `
      <div class="range-bar-wrap">
        <div class="range-bar" role="group" aria-label="History window">
          ${items.map((it) => {
            const isActive = this._range === it.key;
            const isOpen = it.key === "custom" && this._customOpen && !isActive;
            return `<button class="range-btn ${isActive ? "active" : ""} ${isOpen ? "open" : ""}" data-range="${it.key}">${esc(it.label)}</button>`;
          }).join("")}
        </div>
        ${customPanelHtml}
      </div>
    `;
  }

  _computeLiveChartData(v) {
    const ls = v.live_session || {};
    const allPts = ls.recent_samples || [];
    const winKey = this._liveWinByMac[v.mac] || "5m";
    const scaleKey = this._liveScaleByMac[v.mac] || "auto";
    let panMs = Number(this._livePanMsByMac[v.mac] || 0);
    if (allPts.length < 2) {
      return { pts: allPts, winKey, scaleKey, panMs: 0, winMs: 300_000, yMin: 11.5, yMax: 15.0, tMin: 0, tMax: 1 };
    }
    const firstT = allPts[0].t;
    const lastT = allPts[allPts.length - 1].t;
    const totalSpan = Math.max(1, lastT - firstT);
    const winMs = winKey === "1m" ? 60_000 : (winKey === "5m" ? 300_000 : (winKey === "15m" ? 900_000 : totalSpan));
    let pts = allPts;
    let tMin = firstT;
    let tMax = lastT;
    if (winKey !== "all" && totalSpan > winMs) {
      const minPan = -(totalSpan - winMs);
      panMs = clamp(panMs, minPan, 0);
      this._livePanMsByMac[v.mac] = panMs;
      tMax = lastT + panMs;
      tMin = tMax - winMs;
      const filtered = allPts.filter((p) => p.t >= tMin && p.t <= tMax);
      if (filtered.length >= 2) {
        pts = filtered;
      }
    } else {
      panMs = 0;
      this._livePanMsByMac[v.mac] = 0;
    }
    const vals = pts.map((p) => p.v);
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const mid = (lo + hi) / 2;
    let yMin = lo - 0.03;
    let yMax = hi + 0.03;
    if (scaleKey === "0.1") {
      yMin = mid - 0.1;
      yMax = mid + 0.1;
    } else if (scaleKey === "0.5") {
      yMin = mid - 0.5;
      yMax = mid + 0.5;
    } else if (scaleKey === "full") {
      yMin = 11.5;
      yMax = 15.0;
    } else if (yMax - yMin < 0.06) {
      yMin = mid - 0.03;
      yMax = mid + 0.03;
    }
    return { pts, winKey, scaleKey, panMs, winMs, yMin, yMax, tMin, tMax };
  }

  _buildLiveSvgHtml(v, t, isFullscreen = false) {
    const ls = v.live_session || {};
    const { pts, winKey, panMs, yMin, yMax, tMin, tMax } = this._computeLiveChartData(v);
    const fsBox = isFullscreen ? this._getFsBox() : null;
    const W = fsBox ? fsBox.W : 420;
    const H = fsBox ? fsBox.H : 122;
    const padL = isFullscreen ? 54 : 44;
    const padR = isFullscreen ? 14 : 12;
    const padT = isFullscreen ? 16 : 14;
    const padB = isFullscreen ? 26 : 24;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const yMid = (yMin + yMax) / 2;
    const tSpan = Math.max(1, tMax - tMin);

    let chartHtml = `<div class="empty-chart">${esc(t.liveSamples)}: ${esc(ls.samples_count || 0)}</div>`;
    if (pts.length >= 2) {
      const xOf = (ts) => padL + ((ts - tMin) / tSpan) * plotW;
      const yOf = (val) => padT + (1 - (val - yMin) / Math.max(0.01, yMax - yMin)) * plotH;
      const poly = pts.map((p) => `${xOf(p.t).toFixed(1)},${yOf(p.v).toFixed(1)}`).join(" ");
      const fmtHms = (ms) => {
        const d = new Date(ms);
        return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}:${String(d.getSeconds()).padStart(2, "0")}`;
      };
      const xGridFracs = isFullscreen ? [0.25, 0.5, 0.75] : [0.5];
      const yGridFracs = isFullscreen ? [0.25, 0.5, 0.75] : [0.5];
      const gridHtml = [
        ...yGridFracs.map((f) => {
          const gy = (padT + plotH * f).toFixed(1);
          return `<line x1="${padL}" y1="${gy}" x2="${W - padR}" y2="${gy}" stroke="var(--divider-color)" stroke-width="0.7" stroke-dasharray="2,3" opacity="0.45"/>`;
        }),
        ...xGridFracs.map((f) => {
          const gx = (padL + plotW * f).toFixed(1);
          return `<line x1="${gx}" y1="${padT}" x2="${gx}" y2="${H - padB}" stroke="var(--divider-color)" stroke-width="0.7" stroke-dasharray="2,3" opacity="0.45"/>`;
        }),
      ].join("");
      chartHtml = `
        <div class="chart-wrap live-drag-wrap ${isFullscreen ? "fs-chart-wrap" : ""}" data-chart="live" data-mac="${esc(v.mac)}" data-fs="${isFullscreen ? "1" : "0"}">
          <svg class="trend-svg ${isFullscreen ? "live-fs-svg" : ""}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="${isFullscreen ? "xMidYMid meet" : "none"}">
            <line x1="${padL}" y1="${padT}" x2="${W - padR}" y2="${padT}" stroke="var(--divider-color)" stroke-width="0.7" opacity="0.5"/>
            <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="var(--divider-color)" stroke-width="0.9"/>
            ${gridHtml}
            <polyline points="${poly}" fill="none" stroke="#03a9f4" stroke-width="2" stroke-linejoin="round"/>
            <line class="hover-line" x1="0" y1="${padT}" x2="0" y2="${H - padB}" stroke="var(--secondary-text-color)" stroke-width="1" stroke-dasharray="2,2" style="display:none"/>
            <circle class="hover-dot" cx="0" cy="0" r="3.5" fill="#03a9f4" stroke="var(--card-background-color)" stroke-width="1.5" style="display:none"/>
            <text x="${padL - 6}" y="${padT + 4}" text-anchor="end" class="axis-lbl">${yMax.toFixed(2)}V</text>
            <text x="${padL - 6}" y="${(padT + plotH / 2 + 3).toFixed(1)}" text-anchor="end" class="axis-lbl">${yMid.toFixed(2)}V</text>
            <text x="${padL - 6}" y="${H - padB + 3}" text-anchor="end" class="axis-lbl">${yMin.toFixed(2)}V</text>
            <text x="${padL}" y="${H - 6}" text-anchor="start" class="axis-lbl">${fmtHms(tMin)}</text>
            <text x="${(padL + plotW / 2).toFixed(1)}" y="${H - 6}" text-anchor="middle" class="axis-lbl">${fmtHms((tMin + tMax) / 2)}</text>
            <text x="${W - padR}" y="${H - 6}" text-anchor="end" class="axis-lbl">${fmtHms(tMax)}</text>
          </svg>
          <div class="tooltip" style="display:none"></div>
        </div>
      `;
    }
    const winBtns = [["1m", "1m"], ["5m", "5m"], ["15m", "15m"], ["all", t.rangeAll]];
    const controlsHtml = `
      <div class="live-controls">
        <div class="live-ctrl-grp">
          ${winBtns.map(([k, lbl]) => `<button class="live-chip ${winKey === k ? "active" : ""}" data-live-win="${k}" data-mac="${esc(v.mac)}">${esc(lbl)}</button>`).join("")}
          ${panMs < 0 ? `<button class="live-chip active" data-live-follow="${esc(v.mac)}">${esc(t.liveFollowBtn)}</button>` : ""}
        </div>
      </div>
    `;
    return { chartHtml, controlsHtml };
  }

  _buildLiveSessionStripHtml(v, t) {
    const ls = v.live_session;
    if (!ls || (!ls.active && !(ls.samples_count > 0 && ls.csv_filename))) return "";
    const { chartHtml, controlsHtml } = this._buildLiveSvgHtml(v, t, false);
    const latestTxt = ls.latest
      ? `${fmtNum(ls.latest.voltage, 2)}V · ${ls.latest.temperature}°C · ${ls.latest.soc}%`
      : "—";
    const remS = ls.active && ls.ends_at
      ? Math.max(0, Math.floor((new Date(ls.ends_at).getTime() - Date.now()) / 1000))
      : 0;
    return `
      <div class="live-strip">
        <div class="live-strip-head">
          <div class="live-strip-info">
            <strong>${ls.active ? `● ${esc(t.liveNowBtn)} (${fmtCountdown(remS)})` : esc(t.liveNowBtn)}</strong>
            <span>${esc(latestTxt)} · ${esc(t.liveSamples)}: ${esc(ls.samples_count)}</span>
          </div>
          <div class="live-strip-btns">
            <button class="btn-sync btn-fh" data-live-fs="${esc(v.mac)}" title="${esc(t.liveFullscreenBtn)}">⛶</button>
            ${ls.active ? `<button class="btn-sync btn-fh" data-live-ext="5" data-mac="${esc(v.mac)}">+5m</button>` : ""}
            ${ls.active ? `<button class="btn-sync btn-fh" data-live-ext="15" data-mac="${esc(v.mac)}">+15m</button>` : ""}
            ${ls.csv_filename ? `<button class="btn-sync btn-fh" data-live-csv="${esc(v.mac)}">${esc(t.liveCsvBtn)}</button>` : ""}
            ${ls.active ? `<button class="btn-sync btn-live-stop" data-live-stop="${esc(v.mac)}">${esc(t.liveStopBtn)}</button>` : ""}
          </div>
        </div>
        ${controlsHtml}
        ${chartHtml}
      </div>
    `;
  }

  _buildLiveFullscreenModalHtml(t) {
    if (!this._liveFullscreenMac) return "";
    const v = this._vehicles.find((x) => x.mac === this._liveFullscreenMac);
    if (!v || !v.live_session) return "";
    const ls = v.live_session;
    const { chartHtml, controlsHtml } = this._buildLiveSvgHtml(v, t, true);
    const latestTxt = ls.latest
      ? `${fmtNum(ls.latest.voltage, 2)}V · ${ls.latest.temperature}°C · ${ls.latest.soc}%`
      : "—";
    const remS = ls.active && ls.ends_at
      ? Math.max(0, Math.floor((new Date(ls.ends_at).getTime() - Date.now()) / 1000))
      : 0;
    return `
      <div class="fh-backdrop" role="dialog" aria-modal="true">
        <div class="fh-modal live-fs-modal">
          <div class="fh-head">
            <div>
              <div class="fh-title">${esc(v.vehicle_name)} — ${ls.active ? `● ${esc(t.liveNowBtn)} (${fmtCountdown(remS)})` : esc(t.liveNowBtn)}</div>
              <div class="fh-sub">${esc(latestTxt)} · ${esc(t.liveSamples)}: ${esc(ls.samples_count)} · ${esc(t.liveDragHint)}</div>
            </div>
            <button class="fh-btn-sec" id="live-fs-close">✕</button>
          </div>
          ${controlsHtml}
          ${chartHtml}
          <div class="fh-actions">
            ${ls.active ? `<button class="fh-btn-sec" data-live-ext="5" data-mac="${esc(v.mac)}">+5m</button>` : ""}
            ${ls.active ? `<button class="fh-btn-sec" data-live-ext="15" data-mac="${esc(v.mac)}">+15m</button>` : ""}
            ${ls.csv_filename ? `<button class="fh-btn-sec" data-live-csv="${esc(v.mac)}">${esc(t.liveCsvBtn)}</button>` : ""}
            ${ls.active ? `<button class="fh-btn-warn" data-live-stop="${esc(v.mac)}">${esc(t.liveStopBtn)}</button>` : ""}
          </div>
        </div>
      </div>
    `;
  }

  _buildLiveModalHtml(t) {
    const m = this._liveModal;
    if (!m) return "";
    const opts = [
      [5, "5 min"], [10, "10 min"], [15, "15 min"], [30, "30 min"],
      [60, "1h"], [120, "2h"], [360, "6h"], [720, "12h"], [1440, "24h"],
    ];
    return `
      <div class="fh-backdrop" role="dialog" aria-modal="true">
        <div class="fh-modal">
          <div class="fh-head">
            <div>
              <div class="fh-title">${esc(t.liveTitle)}</div>
              <div class="fh-sub">${esc(m.vehicleName)} (${esc(m.mac)})</div>
            </div>
            <button class="fh-btn-sec" id="live-modal-close">✕</button>
          </div>
          <div class="fh-sub">${esc(t.liveDuration)}</div>
          <div class="live-dur-grid">
            ${opts.map(([val, lbl]) => `
              <button class="range-btn ${m.durationMin === val ? "active" : ""}" data-live-dur="${val}">${esc(lbl)}</button>
            `).join("")}
          </div>
          <div class="fh-sub">${esc(t.liveWarning)}</div>
          <div class="fh-actions">
            <button class="fh-btn-sec" id="live-modal-cancel">${esc(t.fhDiscard)}</button>
            <button class="fh-btn-primary" id="live-modal-start">${esc(t.liveStart)}</button>
          </div>
        </div>
      </div>
    `;
  }

  _buildHistFullscreenModalHtml(t) {
    if (!this._histFullscreenMac) return "";
    const v = this._vehicles.find((x) => x.mac === this._histFullscreenMac);
    if (!v) return "";
    const zoom = Number(this._histZoomByMac[v.mac] || 1);
    const panMs = Number(this._histPanMsByMac[v.mac] || 0);
    return `
      <div class="fh-backdrop" role="dialog" aria-modal="true">
        <div class="fh-modal live-fs-modal">
          <div class="fh-head">
            <div>
              <div class="fh-title">${esc(v.vehicle_name)} — ${esc(t.trendTitle)} (${esc(this._activeRangeLabel(t))})</div>
              <div class="fh-sub">${zoom > 1 ? esc(t.liveDragHint) : `${thLabel(v.thresholds.charge)} / ${thLabel(v.thresholds.asap)}`}</div>
            </div>
            <button class="fh-btn-sec" id="hist-fs-close">✕</button>
          </div>
          <div class="live-controls">
            <div class="live-ctrl-grp">
              ${[1, 2, 4].map((z) => `<button class="live-chip ${zoom === z ? "active" : ""}" data-hist-zoom="${z}" data-mac="${esc(v.mac)}">${z === 1 ? esc(t.rangeAll) : `${z}x`}</button>`).join("")}
              ${panMs < 0 ? `<button class="live-chip active" data-hist-follow="${esc(v.mac)}">${esc(t.liveFollowBtn)}</button>` : ""}
            </div>
            <span class="legend">
              <span class="leg-item"><i style="background:#fbc02d"></i>${thLabel(v.thresholds.charge)}</span>
              <span class="leg-item"><i style="background:#ef5350"></i>${thLabel(v.thresholds.asap)}</span>
            </span>
          </div>
          ${this._buildHistorySvg(v, t, true)}
        </div>
      </div>
    `;
  }

  _buildFullHistoryModalHtml(t) {
    const m = this._fhModal;
    if (!m) return "";
    let body = "";
    if (m.phase === "loading") {
      body = `<div class="fh-sub">${esc(t.fhDownloading)}</div>`;
    } else if (m.phase === "applying") {
      body = `<div class="fh-sub">${esc(t.fhApplying)}</div>`;
    } else if (m.phase === "error") {
      body = `
        <div class="custom-err">${esc(m.error)}</div>
        <div class="fh-actions">
          <button class="fh-btn-sec" data-fh-apply="discard">${esc(t.fhClose)}</button>
        </div>
      `;
    } else if (m.phase === "report" && m.report) {
      const r = m.report;
      const stats = r.history_stats || {};
      const diffs = r.diffs || [];
      const diffTableHtml = diffs.length > 0
        ? `
          <div class="fh-sub" style="font-weight:600">${esc(t.fhDiffListTitle)}</div>
          <table class="fh-table">
            <thead><tr><th>${esc(t.fhDiffColHour)}</th><th>${esc(t.fhDiffColBm6)}</th><th>${esc(t.fhDiffColHa)}</th><th>${esc(t.fhDiffColDelta)}</th></tr></thead>
            <tbody>
              ${diffs.slice(0, 10).map((d) => `
                <tr>
                  <td>${esc(fmtFullDate(d.hour))}</td>
                  <td>${fmtNum(d.bm6_mean, 2)}V</td>
                  <td>${fmtNum(d.ha_mean, 2)}V</td>
                  <td>${d.delta > 0 ? "+" : ""}${fmtNum(d.delta, 3)}V</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        `
        : "";
      body = `
        <div class="fh-sub">${esc(t.fhSamples)}: <strong>${esc(stats.parsed_samples ?? 0)}</strong> · ${esc(t.fhCoverage)}: ${esc(fmtFullDate(r.oldest_timestamp))} → ${esc(fmtFullDate(r.newest_timestamp))}</div>
        <div class="fh-stats">
          <div class="fh-stat"><span>${esc(t.fhMissing)}</span><strong>${esc(r.missing_hours)}h</strong></div>
          <div class="fh-stat"><span>${esc(t.fhMatching)}</span><strong>${esc(r.matching_hours)}h</strong></div>
          <div class="fh-stat"><span>${esc(t.fhDiffering)}</span><strong>${esc(r.differing_hours)}h</strong></div>
        </div>
        ${diffTableHtml}
        <label class="fh-sub" style="display:flex;align-items:center;gap:6px;cursor:pointer">
          <input type="checkbox" id="fh-save-raw" ${m.saveRaw ? "checked" : ""}/>
          ${esc(t.fhSaveRaw)}
        </label>
        <div class="fh-sub">${esc(t.fhNoteRecorder)}</div>
        <div class="fh-actions">
          <button class="fh-btn-sec" data-fh-apply="discard">${esc(t.fhDiscard)}</button>
          <button class="fh-btn-primary" data-fh-apply="merge" ${r.missing_hours === 0 ? "disabled" : ""}>${esc(t.fhMerge)} (${esc(r.missing_hours)}h)</button>
          <button class="fh-btn-warn" data-fh-apply="overwrite" ${r.completed_hours === 0 ? "disabled" : ""}>${esc(t.fhOverwrite)}</button>
        </div>
      `;
    }
    return `
      <div class="fh-backdrop" role="dialog" aria-modal="true">
        <div class="fh-modal">
          <div class="fh-head">
            <div>
              <div class="fh-title">${esc(t.fhTitle)}</div>
              <div class="fh-sub">${esc(m.vehicleName)} (${esc(m.mac)})</div>
            </div>
            ${m.phase !== "loading" && m.phase !== "applying" ? `<button class="fh-btn-sec" data-fh-apply="discard">✕</button>` : ""}
          </div>
          ${body}
        </div>
      </div>
    `;
  }

  _render() {
    this._renderedOnce = true;
    const t = this._t();

    const total = this._vehicles.length;
    const inRange = this._vehicles.filter((v) => v.live.scanner_online && v.live.in_box).length;
    const charging = this._vehicles.filter((v) => v.live.state === "charging").length;
    const attention = this._vehicles.filter(
      (v) => v.advisory?.state && v.advisory.state !== "ok" && v.advisory.state !== "unknown"
    ).length;

    let mainContent = "";
    if (this._loading && !this._vehicles.length) {
      mainContent = `<div class="center-msg">Loading BM6 Pro telemetry...</div>`;
    } else if (this._error) {
      mainContent = `<div class="center-msg err">${esc(this._error)}</div>`;
    } else if (!this._vehicles.length) {
      mainContent = `
        <div class="center-msg">
          <div class="empty-title">${esc(t.noVehicles)}</div>
          <div class="empty-sub">${esc(t.addHint)}</div>
        </div>
      `;
    } else {
      mainContent = `
        ${this._buildRangeBarHtml(t)}
        <div class="fleet-bar">
          <div class="fleet-chip"><span>${esc(t.fleetVehicles)}</span><strong>${total}</strong></div>
          <div class="fleet-chip"><span>${esc(t.fleetInRange)}</span><strong>${inRange}/${total}</strong></div>
          <div class="fleet-chip"><span>${esc(t.fleetCharging)}</span><strong>${charging}</strong></div>
          <div class="fleet-chip ${attention > 0 ? "fleet-warn" : ""}"><span>${esc(t.fleetAttention)}</span><strong>${attention}</strong></div>
        </div>
        <div class="cards-grid">
          ${this._vehicles.map((v) => this._buildVehicleCard(v, t)).join("")}
        </div>
      `;
    }

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          min-height: 100vh;
          background: var(--primary-background-color, #fafafa);
          color: var(--primary-text-color, #212121);
          font-family: var(--paper-font-body1_-_font-family, Roboto, system-ui, -apple-system, sans-serif);
          box-sizing: border-box;
        }
        *, *::before, *::after { box-sizing: border-box; }
        @keyframes bm6-spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
        .topbar {
          position: sticky;
          top: 0;
          z-index: 5;
          min-height: 56px;
          padding: max(8px, env(safe-area-inset-top)) 14px 8px 14px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          background: var(--app-header-background-color, var(--primary-color, #03a9f4));
          color: var(--app-header-text-color, #ffffff);
          border-bottom: 1px solid var(--divider-color, rgba(0,0,0,0.12));
        }
        .topbar-left {
          display: flex;
          align-items: center;
          gap: 8px;
          min-width: 0;
          flex: 1 1 auto;
        }
        .topbar-title {
          font-size: 18px;
          font-weight: 500;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }
        .topbar-ver {
          font-size: 10.5px;
          font-weight: 600;
          padding: 2px 7px;
          border-radius: 999px;
          border: 1px solid color-mix(in srgb, currentColor 26%, transparent);
          background: color-mix(in srgb, currentColor 8%, transparent);
          white-space: nowrap;
          flex-shrink: 0;
        }
        .topbar-actions {
          display: flex;
          align-items: center;
          gap: 6px;
          flex-shrink: 0;
        }
        .hdr-btn {
          border: 1px solid color-mix(in srgb, currentColor 26%, transparent);
          background: color-mix(in srgb, currentColor 7%, transparent);
          color: inherit;
          border-radius: 8px;
          padding: 6px 10px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
          white-space: nowrap;
        }
        .hdr-btn:hover:not(:disabled) {
          background: color-mix(in srgb, currentColor 15%, transparent);
        }
        .hdr-btn:disabled { opacity: 0.45; cursor: wait; }

        .content {
          max-width: 1480px;
          margin: 0 auto;
          padding: 14px 16px max(40px, calc(20px + env(safe-area-inset-bottom))) 16px;
        }

        .range-bar-wrap {
          margin-bottom: 12px;
          display: flex;
          flex-direction: column;
          gap: 8px;
        }
        .range-bar {
          display: inline-flex;
          align-items: center;
          max-width: 100%;
          overflow-x: auto;
          -webkit-overflow-scrolling: touch;
          scrollbar-width: none;
          border-radius: 10px;
          background: var(--card-background-color, #ffffff);
          border: 1px solid var(--ha-card-border-color, var(--divider-color, rgba(0,0,0,0.12)));
          padding: 3px;
          gap: 3px;
          align-self: flex-start;
        }
        .range-bar::-webkit-scrollbar { display: none; }
        .range-btn {
          border: none;
          background: transparent;
          color: var(--primary-text-color);
          padding: 6px 11px;
          border-radius: 7px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
          white-space: nowrap;
          flex-shrink: 0;
        }
        .range-btn:hover:not(.active) {
          background: var(--secondary-background-color, rgba(128,128,128,0.12));
        }
        .range-btn.active {
          background: var(--primary-color, #03a9f4);
          color: #ffffff;
        }
        .range-btn.open {
          background: color-mix(in srgb, var(--primary-color, #03a9f4) 14%, transparent);
          color: var(--primary-color, #03a9f4);
          box-shadow: inset 0 0 0 1px var(--primary-color, #03a9f4);
        }
        .custom-panel {
          padding: 12px;
          border-radius: 10px;
          background: var(--card-background-color, #ffffff);
          border: 1px solid var(--ha-card-border-color, var(--divider-color, rgba(0,0,0,0.12)));
          display: flex;
          flex-direction: column;
          gap: 10px;
        }
        .custom-row {
          display: flex;
          align-items: center;
          gap: 8px;
          flex-wrap: wrap;
        }
        .custom-lbl {
          font-size: 12px;
          font-weight: 600;
          color: var(--secondary-text-color);
        }
        .custom-num, .custom-sel, .custom-dt {
          padding: 5px 8px;
          border-radius: 7px;
          border: 1px solid var(--divider-color, rgba(128,128,128,0.3));
          background: var(--primary-background-color, transparent);
          color: var(--primary-text-color);
          font-size: 12.5px;
          font-family: inherit;
        }
        .custom-num { width: 72px; }
        .custom-apply {
          border: none;
          background: var(--primary-color, #03a9f4);
          color: #ffffff;
          border-radius: 7px;
          padding: 6px 12px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
        }
        .custom-apply:hover { opacity: 0.9; }
        .custom-err { font-size: 12px; color: #ef5350; font-weight: 600; }

        .fleet-bar {
          display: flex;
          flex-wrap: wrap;
          gap: 10px;
          margin-bottom: 16px;
        }
        .fleet-chip {
          display: flex;
          align-items: center;
          gap: 8px;
          padding: 8px 14px;
          border-radius: 10px;
          background: var(--card-background-color, #ffffff);
          border: 1px solid var(--ha-card-border-color, var(--divider-color, rgba(0,0,0,0.1)));
          font-size: 13px;
        }
        .fleet-chip span { color: var(--secondary-text-color); }
        .fleet-chip strong { font-size: 15px; }
        .fleet-warn { border-color: rgba(239, 83, 80, 0.5); }
        .fleet-warn strong { color: #ef5350; }

        .cards-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr));
          gap: 16px;
        }
        .veh-card {
          min-width: 0;
          container-type: inline-size;
          background: var(--card-background-color, #ffffff);
          border: 1px solid var(--ha-card-border-color, var(--divider-color, rgba(0,0,0,0.12)));
          border-radius: var(--ha-card-border-radius, 12px);
          padding: 16px;
          display: flex;
          flex-direction: column;
          gap: 12px;
          box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(0,0,0,0.06));
        }
        .veh-header {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          gap: 10px;
        }
        .veh-actions {
          display: flex;
          align-items: center;
          gap: 6px;
          flex-shrink: 0;
        }
        .btn-fh {
          background: transparent;
          color: var(--primary-text-color);
          border-color: var(--divider-color, rgba(0,0,0,0.22));
        }
        .btn-sync.btn-live-stop {
          background: #d32f2f;
          border-color: #d32f2f;
          color: #ffffff;
        }
        .live-strip {
          display: flex;
          flex-direction: column;
          gap: 8px;
          padding: 10px;
          border-radius: 9px;
          border: 1px solid rgba(3, 169, 244, 0.35);
          background: rgba(3, 169, 244, 0.08);
        }
        .live-strip-head {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          flex-wrap: wrap;
        }
        .live-controls {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 6px;
          flex-wrap: wrap;
        }
        .live-ctrl-grp {
          display: flex;
          gap: 4px;
          flex-wrap: wrap;
        }
        .live-chip {
          border: 1px solid var(--divider-color, rgba(0,0,0,0.2));
          background: var(--card-background-color, #ffffff);
          color: var(--primary-text-color);
          border-radius: 6px;
          padding: 2px 7px;
          font-size: 11px;
          font-weight: 600;
          cursor: pointer;
        }
        .live-chip.active {
          background: var(--primary-color, #03a9f4);
          border-color: var(--primary-color, #03a9f4);
          color: #ffffff;
        }
        .live-strip-info {
          display: flex;
          flex-direction: column;
          gap: 2px;
          font-size: 11.5px;
        }
        .live-strip-btns {
          display: flex;
          gap: 6px;
        }
        .live-dur-grid {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
        }
        .fh-modal.live-fs-modal {
          width: 96vw;
          max-width: 1800px;
          height: 92vh;
          max-height: 92vh;
          display: flex;
          flex-direction: column;
        }
        .chart-wrap.fs-chart-wrap {
          flex: 1 1 auto;
          min-height: 260px;
          display: flex;
          flex-direction: column;
        }
        .trend-svg.live-fs-svg {
          flex: 1 1 auto;
          width: 100%;
          height: 100%;
          min-height: 260px;
        }
        .live-drag-wrap svg {
          cursor: grab;
          touch-action: pan-y;
        }
        .live-drag-wrap svg:active {
          cursor: grabbing;
        }
        .fh-backdrop {
          position: fixed;
          inset: 0;
          z-index: 50;
          background: rgba(0,0,0,0.52);
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 16px;
        }
        .fh-modal {
          width: min(560px, 100%);
          max-height: 90vh;
          overflow-y: auto;
          background: var(--card-background-color, #ffffff);
          color: var(--primary-text-color, #212121);
          border-radius: 14px;
          border: 1px solid var(--divider-color, rgba(0,0,0,0.16));
          padding: 18px;
          box-shadow: 0 12px 32px rgba(0,0,0,0.28);
          display: flex;
          flex-direction: column;
          gap: 12px;
        }
        .fh-head {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
        }
        .fh-title { font-size: 16px; font-weight: 600; }
        .fh-sub { font-size: 12px; color: var(--secondary-text-color); }
        .fh-stats {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 8px;
        }
        .fh-stat {
          padding: 8px 10px;
          border-radius: 8px;
          background: var(--secondary-background-color, rgba(128,128,128,0.08));
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .fh-stat span { font-size: 11px; color: var(--secondary-text-color); }
        .fh-stat strong { font-size: 16px; }
        .fh-table {
          width: 100%;
          border-collapse: collapse;
          font-size: 11.5px;
        }
        .fh-table th, .fh-table td {
          text-align: left;
          padding: 5px 6px;
          border-bottom: 1px solid var(--divider-color, rgba(0,0,0,0.08));
        }
        .fh-table th { color: var(--secondary-text-color); font-weight: 600; }
        .fh-actions {
          display: flex;
          flex-wrap: wrap;
          justify-content: flex-end;
          gap: 8px;
          margin-top: 4px;
        }
        .fh-btn-primary {
          background: var(--primary-color, #03a9f4);
          color: #ffffff;
          border: none;
          border-radius: 8px;
          padding: 8px 12px;
          font-size: 12.5px;
          font-weight: 600;
          cursor: pointer;
        }
        .fh-btn-warn {
          background: #d32f2f;
          color: #ffffff;
          border: none;
          border-radius: 8px;
          padding: 8px 12px;
          font-size: 12.5px;
          font-weight: 600;
          cursor: pointer;
        }
        .fh-btn-sec {
          background: transparent;
          color: var(--primary-text-color);
          border: 1px solid var(--divider-color, rgba(0,0,0,0.22));
          border-radius: 8px;
          padding: 8px 12px;
          font-size: 12.5px;
          font-weight: 600;
          cursor: pointer;
        }
        .fh-btn-primary:disabled, .fh-btn-warn:disabled { opacity: 0.45; cursor: not-allowed; }
        .veh-title-col { min-width: 0; }
        .veh-title-row {
          display: flex;
          align-items: center;
          gap: 8px;
          flex-wrap: wrap;
        }
        .veh-name {
          font-size: 18px;
          font-weight: 600;
          color: var(--primary-text-color);
          text-decoration: none;
        }
        .veh-name:hover { text-decoration: underline; }
        .chem-badge {
          font-size: 11px;
          font-weight: 600;
          padding: 2px 7px;
          border-radius: 6px;
          background: var(--secondary-background-color, rgba(128,128,128,0.14));
          color: var(--secondary-text-color);
        }
        .veh-meta {
          display: flex;
          align-items: center;
          gap: 6px;
          margin-top: 5px;
          flex-wrap: wrap;
        }
        .meta-txt {
          font-size: 11px;
          color: var(--secondary-text-color);
          font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        }
        .pill {
          display: inline-flex;
          align-items: center;
          gap: 5px;
          font-size: 11px;
          font-weight: 600;
          padding: 2px 8px;
          border-radius: 999px;
        }
        .pill-dot {
          width: 6px;
          height: 6px;
          border-radius: 50%;
          background: currentColor;
        }
        .pill-home { background: rgba(67,160,71,0.15); color: #2e7d32; }
        .pill-away { background: rgba(158,158,158,0.18); color: var(--secondary-text-color); }
        .pill-offline { background: rgba(239,83,80,0.18); color: #c62828; }
        .pill-live { background: rgba(3,169,244,0.12); color: var(--primary-color, #0288d1); }
        .pill-stale { background: rgba(128,128,128,0.16); color: var(--secondary-text-color); border: 1px dashed rgba(128,128,128,0.45); }
        .pill-stale-err { background: rgba(245,124,0,0.16); color: #e65100; border: 1px dashed rgba(245,124,0,0.5); }

        .cd-pill {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          padding: 1px 7px 1px 4px;
          border-radius: 999px;
          background: var(--secondary-background-color, rgba(128,128,128,0.12));
          color: var(--secondary-text-color);
          font-size: 10.5px;
          font-weight: 600;
          font-variant-numeric: tabular-nums;
        }
        .cd-svg { width: 15px; height: 15px; flex-shrink: 0; }
        .cd-track { stroke: rgba(128,128,128,0.28); }
        .cd-arc { stroke: var(--primary-color, #03a9f4); transition: stroke-dashoffset 0.35s linear; }
        .cd-pill.cd-queued { color: #f57c00; }
        .cd-pill.cd-queued .cd-arc { stroke: #f57c00; }
        .cd-pill.cd-queued .cd-svg,
        .cd-pill.cd-polling .cd-svg { animation: bm6-spin 1.4s linear infinite; }
        .cd-pill.cd-polling { color: var(--primary-color, #03a9f4); }

        .btn-sync {
          border: 1px solid var(--divider-color, rgba(0,0,0,0.18));
          background: transparent;
          color: var(--primary-color, #03a9f4);
          border-radius: 8px;
          padding: 6px 12px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
          white-space: nowrap;
          flex-shrink: 0;
        }
        .btn-sync:hover:not(:disabled) { background: rgba(3, 169, 244, 0.1); }
        .btn-sync:disabled { opacity: 0.45; cursor: not-allowed; }

        .adv-banner {
          display: flex;
          align-items: center;
          gap: 10px;
          padding: 10px 12px;
          border-radius: 10px;
          border: 1px solid transparent;
        }
        .adv-banner.adv-stale {
          border-style: dashed;
          opacity: 0.85;
        }
        .adv-dot {
          width: 12px;
          height: 12px;
          border-radius: 50%;
          flex-shrink: 0;
          box-shadow: 0 0 0 3px rgba(255,255,255,0.22);
        }
        .adv-title { font-size: 13px; font-weight: 700; line-height: 1.25; }
        .adv-sub { font-size: 11.5px; opacity: 0.9; margin-top: 2px; }

        .gauge-row {
          display: grid;
          grid-template-columns: 192px minmax(0, 1fr);
          gap: 12px;
          align-items: center;
        }
        .gauge-col { min-width: 0; }
        @container (max-width: 410px) {
          .gauge-row { grid-template-columns: 1fr; }
        }
        @container (max-width: 340px) {
          .crank-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        }
        @media (max-width: 480px) {
          .topbar { padding: max(6px, env(safe-area-inset-top)) 10px 6px 8px; gap: 6px; }
          .topbar-title { font-size: 16px; }
          .hdr-btn { padding: 5px 8px; font-size: 11.5px; }
          .content { padding: 12px 10px max(48px, calc(24px + env(safe-area-inset-bottom))) 10px; }
          .gauge-row { grid-template-columns: 1fr; }
          .cards-grid { grid-template-columns: 1fr; }
        }
        .gauge-svg { width: 100%; max-width: 215px; display: block; margin: 0 auto; }
        .gauge-svg.gauge-stale .gauge-arcs {
          filter: grayscale(100%);
          opacity: 0.48;
        }
        .gauge-svg.gauge-stale .gauge-val {
          fill: var(--secondary-text-color);
        }
        .gauge-val { font-size: 23px; font-weight: 700; fill: var(--primary-text-color); }
        .gauge-sub { font-size: 11px; fill: var(--secondary-text-color); }
        .gauge-stale-lbl { font-size: 10px; font-weight: 600; fill: var(--secondary-text-color); }
        .gauge-tick { font-size: 10px; fill: var(--secondary-text-color); }

        .kpi-grid {
          display: grid;
          grid-template-columns: repeat(2, minmax(0, 1fr));
          gap: 8px;
          min-width: 0;
        }
        .kpi-muted .kpi-box {
          opacity: 0.78;
        }
        .kpi-box {
          min-width: 0;
          padding: 8px 10px;
          border-radius: 8px;
          background: var(--secondary-background-color, rgba(128,128,128,0.08));
          overflow-wrap: break-word;
        }
        .kpi-lbl { font-size: 10.5px; color: var(--secondary-text-color); text-transform: uppercase; letter-spacing: 0.3px; }
        .kpi-val { font-size: 15px; font-weight: 600; margin-top: 3px; }
        .kpi-sm { font-size: 12.5px; }
        .state-charging { color: #1e88e5; }
        .state-resting { color: #2e7d32; }
        .state-discharging { color: #ef5350; }
        .state-low { color: #c62828; }
        .soc-track {
          height: 4px;
          border-radius: 4px;
          background: rgba(128,128,128,0.22);
          margin-top: 5px;
          overflow: hidden;
        }
        .soc-fill { height: 100%; border-radius: 4px; }

        .block {
          border-top: 1px solid var(--divider-color, rgba(0,0,0,0.08));
          padding-top: 10px;
        }
        .block-head {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          margin-bottom: 6px;
        }
        .block-title { font-size: 12.5px; font-weight: 600; color: var(--secondary-text-color); }
        .crank-age { font-size: 11.5px; color: var(--secondary-text-color); }
        .legend { display: flex; gap: 10px; font-size: 11px; color: var(--secondary-text-color); }
        .leg-item { display: inline-flex; align-items: center; gap: 4px; }
        .leg-item i { display: inline-block; width: 10px; height: 2px; }

        .chart-wrap { position: relative; width: 100%; }
        .trend-svg { width: 100%; height: 132px; display: block; cursor: crosshair; }
        .axis-lbl { font-size: 9.5px; fill: var(--secondary-text-color); }
        .gap-lbl { font-size: 9px; font-weight: 600; fill: var(--secondary-text-color); opacity: 0.85; }
        .tooltip {
          position: absolute;
          top: 4px;
          transform: translateX(-50%);
          padding: 3px 8px;
          border-radius: 6px;
          background: var(--primary-text-color);
          color: var(--card-background-color);
          font-size: 11px;
          font-weight: 600;
          white-space: nowrap;
          pointer-events: none;
          box-shadow: 0 2px 6px rgba(0,0,0,0.25);
        }
        .empty-chart {
          padding: 16px;
          text-align: center;
          font-size: 12px;
          color: var(--secondary-text-color);
          background: var(--secondary-background-color, rgba(128,128,128,0.06));
          border-radius: 8px;
        }

        .crank-kpis {
          display: grid;
          grid-template-columns: repeat(4, minmax(0, 1fr));
          gap: 6px;
          margin-bottom: 8px;
        }
        .ck {
          min-width: 0;
          padding: 6px 8px;
          border-radius: 7px;
          background: var(--secondary-background-color, rgba(128,128,128,0.08));
          display: flex;
          flex-direction: column;
          gap: 2px;
        }
        .ck span { font-size: 10px; color: var(--secondary-text-color); }
        .ck strong { font-size: 12.5px; }
        .cs-ok { color: #2e7d32; }
        .cs-low { color: #f57c00; }
        .cs-deg { color: #c62828; }
        .cs-unk { color: var(--secondary-text-color); }

        .crank-select {
          width: 100%;
          margin-bottom: 8px;
          padding: 6px 8px;
          border-radius: 7px;
          border: 1px solid var(--divider-color, rgba(0,0,0,0.18));
          background: var(--card-background-color, #ffffff);
          color: var(--primary-text-color);
          font-size: 12px;
        }

        .center-msg {
          text-align: center;
          padding: 48px 16px;
          color: var(--secondary-text-color);
        }
        .center-msg.err { color: #c62828; }
        .empty-title { font-size: 17px; font-weight: 600; color: var(--primary-text-color); margin-bottom: 6px; }
        .empty-sub { font-size: 13px; }
      </style>

      <header class="topbar">
        <div class="topbar-left">
          <ha-menu-button></ha-menu-button>
          <span class="topbar-title">${esc(t.title)}</span>
          <span class="topbar-ver">v${esc(this._version)}</span>
        </div>
        <div class="topbar-actions">
          <button class="hdr-btn" id="btn-sync-all" ${this._syncingAll || !this._vehicles.length ? "disabled" : ""}>
            ${this._syncingAll ? esc(t.syncing) : esc(t.syncAll)}
          </button>
          <button class="hdr-btn" id="btn-refresh">${esc(t.refresh)}</button>
        </div>
      </header>

      <main class="content">
        ${mainContent}
      </main>
      ${this._buildFullHistoryModalHtml(t)}
      ${this._buildLiveModalHtml(t)}
      ${this._buildLiveFullscreenModalHtml(t)}
      ${this._buildHistFullscreenModalHtml(t)}
    `;

    const menuBtn = this.shadowRoot.querySelector("ha-menu-button");
    if (menuBtn) {
      menuBtn.hass = this._hass;
      menuBtn.narrow = this._narrow;
    }

    for (const btn of this.shadowRoot.querySelectorAll("[data-range]")) {
      btn.addEventListener("click", () => this._setRange(btn.getAttribute("data-range")));
    }
    this.shadowRoot.getElementById("btn-sync-all")?.addEventListener("click", () => this._syncAll());
    this.shadowRoot.getElementById("btn-refresh")?.addEventListener("click", () => this._loadAll());

    const relValEl = this.shadowRoot.getElementById("custom-rel-val");
    const relUnitEl = this.shadowRoot.getElementById("custom-rel-unit");
    const fromEl = this.shadowRoot.getElementById("custom-from");
    const toEl = this.shadowRoot.getElementById("custom-to");
    relValEl?.addEventListener("input", (ev) => { this._customRelVal = ev.target.value; });
    relUnitEl?.addEventListener("change", (ev) => { this._customRelUnit = ev.target.value; });
    fromEl?.addEventListener("change", (ev) => { this._customFromLocal = ev.target.value; });
    toEl?.addEventListener("change", (ev) => { this._customToLocal = ev.target.value; });
    this.shadowRoot.getElementById("btn-custom-quick")?.addEventListener("click", () => this._applyQuickCustom());
    this.shadowRoot.getElementById("btn-custom-abs")?.addEventListener("click", () => this._applyAbsoluteCustom());

    for (const btn of this.shadowRoot.querySelectorAll("[data-sync-mac]")) {
      btn.addEventListener("click", () => this._syncVehicle(btn.getAttribute("data-sync-mac")));
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-fh-mac]")) {
      btn.addEventListener("click", () => this._openFullHistory(btn.getAttribute("data-fh-mac")));
    }
    this.shadowRoot.getElementById("fh-save-raw")?.addEventListener("change", (ev) => {
      if (this._fhModal) this._fhModal.saveRaw = Boolean(ev.target.checked);
    });
    for (const btn of this.shadowRoot.querySelectorAll("[data-fh-apply]")) {
      btn.addEventListener("click", () => this._applyFullHistory(btn.getAttribute("data-fh-apply")));
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-mac]")) {
      btn.addEventListener("click", () => this._openLiveModal(btn.getAttribute("data-live-mac")));
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-stop]")) {
      btn.addEventListener("click", () => this._stopLiveSession(btn.getAttribute("data-live-stop")));
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-ext]")) {
      btn.addEventListener("click", () => this._extendLiveSession(btn.getAttribute("data-mac"), btn.getAttribute("data-live-ext")));
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-csv]")) {
      btn.addEventListener("click", () => this._downloadLiveCsv(btn.getAttribute("data-live-csv")));
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-dur]")) {
      btn.addEventListener("click", () => {
        if (this._liveModal) {
          this._liveModal.durationMin = Number(btn.getAttribute("data-live-dur")) || 15;
          this._render();
        }
      });
    }
    this.shadowRoot.getElementById("live-modal-close")?.addEventListener("click", () => { this._liveModal = null; this._render(); });
    this.shadowRoot.getElementById("live-modal-cancel")?.addEventListener("click", () => { this._liveModal = null; this._render(); });
    this.shadowRoot.getElementById("live-modal-start")?.addEventListener("click", () => this._startLiveSession());
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-win]")) {
      btn.addEventListener("click", () => {
        const mac = btn.getAttribute("data-mac");
        this._liveWinByMac[mac] = btn.getAttribute("data-live-win");
        this._render();
      });
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-scale]")) {
      btn.addEventListener("click", () => {
        const mac = btn.getAttribute("data-mac");
        this._liveScaleByMac[mac] = btn.getAttribute("data-live-scale");
        this._render();
      });
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-fs]")) {
      btn.addEventListener("click", () => {
        this._liveFullscreenMac = btn.getAttribute("data-live-fs");
        this._render();
      });
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-live-follow]")) {
      btn.addEventListener("click", () => {
        const mac = btn.getAttribute("data-live-follow");
        this._livePanMsByMac[mac] = 0;
        this._render();
      });
    }
    this.shadowRoot.getElementById("live-fs-close")?.addEventListener("click", () => {
      this._liveFullscreenMac = null;
      this._render();
    });
    for (const btn of this.shadowRoot.querySelectorAll("[data-hist-fs]")) {
      btn.addEventListener("click", () => {
        this._histFullscreenMac = btn.getAttribute("data-hist-fs");
        this._render();
      });
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-hist-zoom]")) {
      btn.addEventListener("click", () => {
        const mac = btn.getAttribute("data-mac");
        this._histZoomByMac[mac] = Number(btn.getAttribute("data-hist-zoom")) || 1;
        if (this._histZoomByMac[mac] === 1) this._histPanMsByMac[mac] = 0;
        this._render();
      });
    }
    for (const btn of this.shadowRoot.querySelectorAll("[data-hist-follow]")) {
      btn.addEventListener("click", () => {
        const mac = btn.getAttribute("data-hist-follow");
        this._histPanMsByMac[mac] = 0;
        this._render();
      });
    }
    this.shadowRoot.getElementById("hist-fs-close")?.addEventListener("click", () => {
      this._histFullscreenMac = null;
      this._render();
    });
    for (const sel of this.shadowRoot.querySelectorAll(".crank-select")) {
      sel.addEventListener("change", (ev) => {
        const mac = sel.getAttribute("data-mac");
        this._selectedCrankIdx[mac] = Number(ev.target.value) || 0;
        this._render();
      });
    }

    this._bindInteractiveCharts();
  }
}

if (!customElements.get("bm6-pro-panel")) {
  customElements.define("bm6-pro-panel", BM6ProPanel);
}
