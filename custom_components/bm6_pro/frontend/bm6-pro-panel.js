/**
 * BM6 Pro Battery Monitor — Custom Sidebar Panel (Zero-Dependency ES Module)
 * Native Home Assistant theme support, dynamic chemistry-calibrated SVG gauges,
 * 4-level traffic-light advisory, Recorder/LTS voltage history, and 100 Hz cranking archive.
 */

const I18N = {
  en: {
    title: "BM6 Pro",
    subtitle: "12V Battery Telemetry & Diagnostics",
    syncAll: "Sync All",
    sync: "Sync",
    syncing: "Syncing...",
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
    soc: "State of Charge",
    temp: "Temperature",
    state: "State",
    drift: "Trend / Guard",
    lockoutActive: "Post-charge guard",
    noDriftYet: "Calibrating",
    trendTitle: "Voltage History",
    noHistory: "Not enough Recorder statistics for this window yet.",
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
    subtitle: "Telemetria e Diagnostica Batterie 12V",
    syncAll: "Sincronizza Tutti",
    sync: "Sincronizza",
    syncing: "Sync...",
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
    soc: "Carica (SoC)",
    temp: "Temperatura",
    state: "Stato",
    drift: "Deriva / Guardia",
    lockoutActive: "Attesa post-carica",
    noDriftYet: "In calibrazione",
    trendTitle: "Andamento Tensione",
    noHistory: "Statistiche Recorder insufficienti per questa finestra.",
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
      min: "min fa",
      hour: "h fa",
      day: "g fa",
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
  unknown: { fg: "var(--secondary-text-color)", bg: "rgba(128, 128, 128, 0.12)", dot: "#9e9e9e", border: "rgba(128, 128, 128, 0.3)" },
};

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

function fmtRelativeTime(iso, t) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const diffS = Math.max(0, Math.floor((Date.now() - d.getTime()) / 1000));
  if (diffS < 60) return t.ago.justNow;
  if (diffS < 3600) return `${Math.floor(diffS / 60)}${t.ago.min}`;
  if (diffS < 86400) return `${Math.floor(diffS / 3600)}${t.ago.hour}`;
  return `${Math.floor(diffS / 86400)}${t.ago.day}`;
}

function fmtShortDate(tsMs, rangeKey) {
  const d = new Date(tsMs);
  if (Number.isNaN(d.getTime())) return "";
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  const mo = String(d.getMonth() + 1).padStart(2, "0");
  if (rangeKey === "24h") return `${hh}:${mm}`;
  return `${dd}/${mo} ${hh}:00`;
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

class BM6ProPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._narrow = false;
    this._version = "0.7.0";
    this._vehicles = [];
    this._historyByMac = {};
    this._selectedCrankIdx = {};
    this._syncingMacs = new Set();
    this._syncingAll = false;
    this._range = "24h";
    this._loading = true;
    this._error = null;
    this._lastStateSig = "";
    this._refreshTimer = null;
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
    // Lightweight reactivity: if any tracked BM6 entity state changed, throttle a dashboard refresh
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
  }

  disconnectedCallback() {
    clearTimeout(this._refreshTimer);
  }

  _t() {
    const lang = (this._hass?.language || navigator.language || "en").toLowerCase();
    return lang.startsWith("it") ? I18N.it : I18N.en;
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
    this._vehicles = Array.isArray(resp?.vehicles) ? resp.vehicles : [];
    for (const v of this._vehicles) {
      if (!(v.mac in this._selectedCrankIdx)) {
        this._selectedCrankIdx[v.mac] = 0;
      }
    }
    if (reRender) this._render();
  }

  async _loadAllHistories() {
    if (!this._hass || !this._vehicles.length) return;
    const tasks = this._vehicles.map(async (v) => {
      try {
        const res = await this._hass.callWS({
          type: "bm6_pro/history",
          mac: v.mac,
          range: this._range,
        });
        this._historyByMac[v.mac] = Array.isArray(res?.points) ? res.points : [];
      } catch (_err) {
        this._historyByMac[v.mac] = [];
      }
    });
    await Promise.all(tasks);
  }

  async _setRange(rangeKey) {
    if (this._range === rangeKey) return;
    this._range = rangeKey;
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

  _buildGaugeSvg(v) {
    const th = v.thresholds;
    const isLi = v.battery_type === "lithium";
    const vMin = isLi ? 11.8 : 11.5;
    const vMax = isLi ? 14.6 : 14.8;
    const cx = 110;
    const cy = 102;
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
        return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="14" stroke-linecap="butt" opacity="0.92"/>`;
      })
      .join("");

    const liveV = v.live.voltage;
    let needleHtml = "";
    if (liveV !== null && liveV !== undefined) {
      const deg = valToDeg(liveV);
      const tip = polarToCartesian(cx, cy, r - 6, deg);
      const baseL = polarToCartesian(cx, cy, 7, deg - 90);
      const baseR = polarToCartesian(cx, cy, 7, deg + 90);
      needleHtml = `
        <polygon points="${tip.x.toFixed(1)},${tip.y.toFixed(1)} ${baseL.x.toFixed(1)},${baseL.y.toFixed(1)} ${baseR.x.toFixed(1)},${baseR.y.toFixed(1)}" fill="var(--primary-text-color)"/>
        <circle cx="${cx}" cy="${cy}" r="6" fill="var(--primary-text-color)"/>
        <circle cx="${cx}" cy="${cy}" r="2.5" fill="var(--card-background-color)"/>
      `;
    }

    const v25Text = v.live.voltage_25c !== null && v.live.voltage_25c !== undefined
      ? `${fmtNum(v.live.voltage_25c, 2)} V @ 25°C`
      : "";

    return `
      <svg class="gauge-svg" viewBox="0 0 220 132" role="img" aria-label="Voltage gauge">
        ${arcsHtml}
        ${needleHtml}
        <text x="${cx}" y="${cy - 18}" text-anchor="middle" class="gauge-val">${fmtNum(liveV, 2)} V</text>
        <text x="${cx}" y="${cy + 22}" text-anchor="middle" class="gauge-sub">${esc(v25Text)}</text>
        <text x="16" y="${cy + 16}" text-anchor="start" class="gauge-tick">${vMin.toFixed(1)}V</text>
        <text x="204" y="${cy + 16}" text-anchor="end" class="gauge-tick">${vMax.toFixed(1)}V</text>
      </svg>
    `;
  }

  _buildHistorySvg(v, t) {
    const pts = this._historyByMac[v.mac] || [];
    if (pts.length < 2) {
      return `<div class="empty-chart">${esc(t.noHistory)}</div>`;
    }
    const W = 420;
    const H = 132;
    const padL = 40;
    const padR = 10;
    const padT = 12;
    const padB = 22;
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

    const tMin = pts[0].t;
    const tMax = pts[pts.length - 1].t;
    const tSpan = Math.max(1, tMax - tMin);
    const xOf = (ts) => padL + ((ts - tMin) / tSpan) * plotW;
    const yOf = (val) => padT + (1 - (val - yMin) / (yMax - yMin)) * plotH;

    const meanCoords = pts.map((p) => `${xOf(p.t).toFixed(1)},${yOf(p.mean).toFixed(1)}`).join(" ");
    const upperCoords = pts.map((p) => `${xOf(p.t).toFixed(1)},${yOf(p.max).toFixed(1)}`);
    const lowerCoords = [...pts].reverse().map((p) => `${xOf(p.t).toFixed(1)},${yOf(p.min).toFixed(1)}`);
    const bandPath = `M ${upperCoords.join(" L ")} L ${lowerCoords.join(" L ")} Z`;

    const refLine = (val, color, dash) => {
      if (val < yMin || val > yMax) return "";
      const y = yOf(val).toFixed(1);
      return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="${color}" stroke-width="1" stroke-dasharray="${dash}" opacity="0.65"/>`;
    };

    const yMid = (yMin + yMax) / 2;
    const tMid = tMin + tSpan / 2;

    return `
      <div class="chart-wrap" data-chart="history" data-mac="${esc(v.mac)}">
        <svg class="trend-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
          <line x1="${padL}" y1="${padT}" x2="${W - padR}" y2="${padT}" stroke="var(--divider-color)" stroke-width="0.7" opacity="0.5"/>
          <line x1="${padL}" y1="${yOf(yMid).toFixed(1)}" x2="${W - padR}" y2="${yOf(yMid).toFixed(1)}" stroke="var(--divider-color)" stroke-width="0.7" opacity="0.5"/>
          <line x1="${padL}" y1="${H - padB}" x2="${W - padR}" y2="${H - padB}" stroke="var(--divider-color)" stroke-width="0.9"/>
          ${refLine(th.charge, "#fbc02d", "4,3")}
          ${refLine(th.asap, "#ef5350", "4,3")}
          <path d="${bandPath}" fill="var(--primary-color)" opacity="0.16"/>
          <polyline points="${meanCoords}" fill="none" stroke="var(--primary-color)" stroke-width="2" stroke-linejoin="round"/>
          <line class="hover-line" x1="0" y1="${padT}" x2="0" y2="${H - padB}" stroke="var(--secondary-text-color)" stroke-width="1" stroke-dasharray="2,2" style="display:none"/>
          <circle class="hover-dot" cx="0" cy="0" r="3.5" fill="var(--primary-color)" stroke="var(--card-background-color)" stroke-width="1.5" style="display:none"/>
          <text x="${padL - 5}" y="${padT + 4}" text-anchor="end" class="axis-lbl">${yMax.toFixed(1)}V</text>
          <text x="${padL - 5}" y="${(yOf(yMid) + 3).toFixed(1)}" text-anchor="end" class="axis-lbl">${yMid.toFixed(1)}V</text>
          <text x="${padL - 5}" y="${H - padB + 3}" text-anchor="end" class="axis-lbl">${yMin.toFixed(1)}V</text>
          <text x="${padL}" y="${H - 5}" text-anchor="start" class="axis-lbl">${esc(fmtShortDate(tMin, this._range))}</text>
          <text x="${(padL + plotW / 2).toFixed(1)}" y="${H - 5}" text-anchor="middle" class="axis-lbl">${esc(fmtShortDate(tMid, this._range))}</text>
          <text x="${W - padR}" y="${H - 5}" text-anchor="end" class="axis-lbl">${esc(fmtShortDate(tMax, this._range))}</text>
        </svg>
        <div class="tooltip" style="display:none"></div>
      </div>
    `;
  }

  _getSelectedCrank(v) {
    const arch = v.cranking?.recent_archive || [];
    const idx = this._selectedCrankIdx[v.mac] || 0;
    if (arch.length > 0 && arch[idx]) {
      const item = { ...arch[idx] };
      if (idx === 0 && v.cranking?.latest?.computed_status) {
        item.computed_status = v.cranking.latest.computed_status;
      } else {
        item.computed_status = item.status || "unknown";
      }
      return item;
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

  _buildVehicleCard(v, t) {
    const advState = v.advisory?.state || "unknown";
    const advColorKey = v.advisory?.level_color || "unknown";
    const cStyle = COLOR_MAP[advColorKey] || COLOR_MAP.unknown;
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
    if (v.advisory?.estimated_hours_to_charge !== null && v.advisory?.estimated_hours_to_charge !== undefined) {
      etaParts.push(`${t.etaCharge} ~${v.advisory.estimated_hours_to_charge}h`);
    }
    if (v.advisory?.estimated_hours_to_damage !== null && v.advisory?.estimated_hours_to_damage !== undefined) {
      etaParts.push(`${t.etaDamage} ~${v.advisory.estimated_hours_to_damage}h`);
    }
    const advDetail = [...reasonTexts, ...etaParts].join(" · ");

    const socVal = v.live.soc;
    const socPct = socVal !== null && socVal !== undefined ? clamp(Number(socVal), 0, 100) : 0;
    const socColor = socPct >= 75 ? "#43a047" : (socPct >= 45 ? "#fbc02d" : "#ef5350");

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
      <section class="veh-card">
        <div class="veh-header">
          <div class="veh-title-col">
            <div class="veh-title-row">
              ${titleHtml}
              <span class="chem-badge">${esc(BATTERY_LABELS[v.battery_type] || v.battery_type)}</span>
            </div>
            <div class="veh-meta">
              <span class="pill ${presenceClass}">${esc(presenceLabel)}</span>
              <span class="meta-txt">${esc(rssiTxt)}</span>
              <span class="meta-txt">${esc(v.mac)}</span>
            </div>
          </div>
          <button class="btn-sync" data-sync-mac="${esc(v.mac)}" ${isSyncing || !v.live.scanner_online ? "disabled" : ""}>
            ${isSyncing ? esc(t.syncing) : esc(t.sync)}
          </button>
        </div>

        <div class="adv-banner" style="background:${cStyle.bg}; border-color:${cStyle.border}; color:${cStyle.fg}">
          <span class="adv-dot" style="background:${cStyle.dot}"></span>
          <div class="adv-body">
            <div class="adv-title">${esc(advTitle)}</div>
            ${advDetail ? `<div class="adv-sub">${esc(advDetail)}</div>` : ""}
          </div>
        </div>

        <div class="gauge-row">
          <div class="gauge-col">${this._buildGaugeSvg(v)}</div>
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
            <span class="block-title">${esc(t.trendTitle)} (${esc(this._range)})</span>
            <span class="legend">
              <span class="leg-item"><i style="background:#fbc02d"></i>${thLabel(v.thresholds.charge)}</span>
              <span class="leg-item"><i style="background:#ef5350"></i>${thLabel(v.thresholds.asap)}</span>
            </span>
          </div>
          ${this._buildHistorySvg(v, t)}
        </div>

        <div class="block">
          <div class="block-head">
            <span class="block-title">${esc(t.crankTitle)}</span>
            <span class="crank-age">${crank ? esc(fmtRelativeTime(crank.timestamp, t)) : ""}</span>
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

      const padL = 40;
      const padR = 10;
      const padT = 12;
      const padB = 22;
      const W = 420;
      const H = kind === "history" ? 132 : 122;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      const onMove = (ev) => {
        const rect = svg.getBoundingClientRect();
        if (rect.width <= 0) return;
        const relX = ((ev.clientX - rect.left) / rect.width) * W;
        const normX = clamp((relX - padL) / plotW, 0, 1);

        if (kind === "history") {
          const pts = this._historyByMac[mac] || [];
          if (pts.length < 2) return;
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
          const tMin = pts[0].t;
          const tMax = pts[pts.length - 1].t;
          const targetT = tMin + normX * (tMax - tMin);
          let best = pts[0];
          let bestDist = Infinity;
          for (const p of pts) {
            const d = Math.abs(p.t - targetT);
            if (d < bestDist) {
              bestDist = d;
              best = p;
            }
          }
          const sx = padL + ((best.t - tMin) / Math.max(1, tMax - tMin)) * plotW;
          const sy = padT + (1 - (best.mean - yMin) / (yMax - yMin)) * plotH;
          vLine.setAttribute("x1", sx.toFixed(1));
          vLine.setAttribute("x2", sx.toFixed(1));
          dot.setAttribute("cx", sx.toFixed(1));
          dot.setAttribute("cy", sy.toFixed(1));
          vLine.style.display = "";
          dot.style.display = "";
          tip.textContent = `${fmtShortDate(best.t, this._range)} · ${best.mean.toFixed(2)}V (${best.min.toFixed(2)}–${best.max.toFixed(2)}V)`;
          tip.style.display = "block";
          tip.style.left = `${clamp((sx / W) * 100, 18, 82)}%`;
        } else {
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
        }
      };

      const onLeave = () => {
        vLine.style.display = "none";
        dot.style.display = "none";
        tip.style.display = "none";
      };

      svg.addEventListener("mousemove", onMove);
      svg.addEventListener("mouseleave", onLeave);
    }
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
        .topbar {
          position: sticky;
          top: 0;
          z-index: 5;
          height: 56px;
          padding: 0 16px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          background: var(--app-header-background-color, var(--primary-color, #03a9f4));
          color: var(--app-header-text-color, #ffffff);
          box-shadow: 0 2px 4px rgba(0,0,0,0.12);
        }
        .topbar-left {
          display: flex;
          align-items: center;
          gap: 10px;
          min-width: 0;
        }
        .topbar-title {
          font-size: 19px;
          font-weight: 500;
          white-space: nowrap;
        }
        .topbar-ver {
          font-size: 11px;
          opacity: 0.8;
          padding: 2px 7px;
          border-radius: 999px;
          background: rgba(255,255,255,0.18);
        }
        .topbar-actions {
          display: flex;
          align-items: center;
          gap: 8px;
          flex-wrap: wrap;
        }
        .seg-group {
          display: inline-flex;
          border-radius: 8px;
          overflow: hidden;
          border: 1px solid rgba(255,255,255,0.35);
          background: rgba(0,0,0,0.12);
        }
        .seg-btn {
          border: none;
          background: transparent;
          color: inherit;
          padding: 6px 10px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
        }
        .seg-btn.active {
          background: rgba(255,255,255,0.28);
        }
        .hdr-btn {
          border: 1px solid rgba(255,255,255,0.4);
          background: rgba(255,255,255,0.14);
          color: inherit;
          border-radius: 8px;
          padding: 6px 12px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
        }
        .hdr-btn:hover:not(:disabled) { background: rgba(255,255,255,0.25); }
        .hdr-btn:disabled { opacity: 0.55; cursor: wait; }

        .content {
          max-width: 1480px;
          margin: 0 auto;
          padding: 16px;
        }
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
          grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
          gap: 16px;
        }
        .veh-card {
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
          gap: 8px;
          margin-top: 5px;
          flex-wrap: wrap;
        }
        .meta-txt {
          font-size: 11px;
          color: var(--secondary-text-color);
          font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        }
        .pill {
          font-size: 11px;
          font-weight: 600;
          padding: 2px 8px;
          border-radius: 999px;
        }
        .pill-home { background: rgba(67,160,71,0.16); color: #2e7d32; }
        .pill-away { background: rgba(158,158,158,0.18); color: var(--secondary-text-color); }
        .pill-offline { background: rgba(239,83,80,0.18); color: #c62828; }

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
          grid-template-columns: 185px 1fr;
          gap: 12px;
          align-items: center;
        }
        @media (max-width: 460px) {
          .gauge-row { grid-template-columns: 1fr; }
          .cards-grid { grid-template-columns: 1fr; }
        }
        .gauge-svg { width: 100%; max-width: 210px; display: block; margin: 0 auto; }
        .gauge-val { font-size: 23px; font-weight: 700; fill: var(--primary-text-color); }
        .gauge-sub { font-size: 11px; fill: var(--secondary-text-color); }
        .gauge-tick { font-size: 10px; fill: var(--secondary-text-color); }

        .kpi-grid {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 8px;
        }
        .kpi-box {
          padding: 8px 10px;
          border-radius: 8px;
          background: var(--secondary-background-color, rgba(128,128,128,0.08));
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
          grid-template-columns: repeat(4, 1fr);
          gap: 6px;
          margin-bottom: 8px;
        }
        .ck {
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
          <div class="seg-group" role="group" aria-label="History window">
            ${["24h", "7d", "30d"].map((r) => `<button class="seg-btn ${this._range === r ? "active" : ""}" data-range="${r}">${r}</button>`).join("")}
          </div>
          <button class="hdr-btn" id="btn-sync-all" ${this._syncingAll || !this._vehicles.length ? "disabled" : ""}>
            ${this._syncingAll ? esc(t.syncing) : esc(t.syncAll)}
          </button>
          <button class="hdr-btn" id="btn-refresh">${esc(t.refresh)}</button>
        </div>
      </header>

      <main class="content">
        ${mainContent}
      </main>
    `;

    // Wire HA native menu button properties
    const menuBtn = this.shadowRoot.querySelector("ha-menu-button");
    if (menuBtn) {
      menuBtn.hass = this._hass;
      menuBtn.narrow = this._narrow;
    }

    // Wire header actions
    for (const btn of this.shadowRoot.querySelectorAll("[data-range]")) {
      btn.addEventListener("click", () => this._setRange(btn.getAttribute("data-range")));
    }
    this.shadowRoot.getElementById("btn-sync-all")?.addEventListener("click", () => this._syncAll());
    this.shadowRoot.getElementById("btn-refresh")?.addEventListener("click", () => this._loadAll());

    // Wire per-vehicle sync buttons & cranking archive selectors
    for (const btn of this.shadowRoot.querySelectorAll("[data-sync-mac]")) {
      btn.addEventListener("click", () => this._syncVehicle(btn.getAttribute("data-sync-mac")));
    }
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

function thLabel(val) {
  return `${Number(val).toFixed(2)}V`;
}

if (!customElements.get("bm6-pro-panel")) {
  customElements.define("bm6-pro-panel", BM6ProPanel);
}
