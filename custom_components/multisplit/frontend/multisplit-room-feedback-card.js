/*
 * Multi-split room feedback card.
 *
 * Which rooms hold their heat and which do not, from the telemetry. Rooms are
 * ranked by how long each takes to lose about two thirds of its lead over the
 * outdoor temperature -- the one figure that compares rooms fairly, because
 * the weather has been divided out of it. Tap a room for the rest: time in
 * its comfort band, share of the time heating, how fast it warms up and cools
 * down, time unserved and time with a window open.
 *
 *   type: custom:multisplit-room-feedback-card
 *   days: 7              # optional; the range the card opens on
 *   rooms:               # optional; every room when left out
 *     - office
 *   title: Room feedback # optional
 *
 * The figures come from the multisplit.room_report service and nowhere else:
 * this card does no arithmetic of its own beyond comparing one room's figure
 * with another's. It reads and changes nothing, and it has no opinion on who
 * may see it -- put it on a dashboard or a view that Home Assistant shows to
 * the people who should.
 *
 * Served by the integration itself and loaded on every dashboard, so there is
 * nothing to install and no resource to add.
 */

const RANGES = [
  { days: 7, label: "7 days" },
  { days: 30, label: "30 days" },
  { days: null, label: "Everything" },
];

const escapeHtml = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const has = (v) => v !== null && v !== undefined && !Number.isNaN(v);
const fixed = (v, digits) => (has(v) ? Number(v).toFixed(digits) : null);
const hours = (v) => (has(v) ? `${v >= 10 ? Math.round(v) : Number(v).toFixed(1)} h` : "–");
const percent = (v) => (has(v) ? `${Math.round(v)}%` : "–");
const rate = (v, signed) =>
  has(v) ? `${signed && v > 0 ? "+" : ""}${Number(v).toFixed(2)} °C/h` : "–";

/* "2×", "1.4×" -- how much faster one room loses heat than another. */
function times(ratio) {
  const rounded = Math.round(ratio * 10) / 10;
  return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(1)}×`;
}

function day(iso) {
  if (!iso) return null;
  const at = new Date(iso);
  return Number.isNaN(at.getTime())
    ? null
    : at.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

class MultisplitRoomFeedbackCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    if (this._config.rooms !== undefined && !Array.isArray(this._config.rooms)) {
      throw new Error("rooms must be a list of room keys");
    }
    const days = this._config.days;
    if (days !== undefined && days !== null && !(Number(days) > 0)) {
      throw new Error("days must be a number above zero");
    }
    this._days = days === undefined ? RANGES[0].days : days === null ? null : Number(days);
    this._report = null;
    this._error = null;
    this._loading = false;
    this._open = null; // the room shown in full, or null
    this._asked = null; // the range the report on screen was asked for
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    if (this._hass) this._load();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  static getStubConfig() {
    return { days: 7 };
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    // Home Assistant sets hass on every state change anywhere in the house.
    // Nothing here follows a state: the report is asked for once, and again
    // when someone changes the range or presses refresh.
    if (first) this._load();
  }

  connectedCallback() {
    if (this._hass && this.shadowRoot && !this._report && !this._loading) this._load();
  }

  async _load() {
    if (!this._hass || this._loading) return;
    this._loading = true;
    this._error = null;
    const asked = this._days;
    this._render();
    try {
      const answer = await this._hass.callWS({
        type: "call_service",
        domain: "multisplit",
        service: "room_report",
        service_data: asked === null ? {} : { days: asked },
        return_response: true,
      });
      // Someone may have picked another range while this one was on its way.
      if (asked !== this._days) return;
      this._report = (answer && answer.response) || { rooms: [], notes: [] };
      this._asked = asked;
    } catch (error) {
      if (asked !== this._days) return;
      this._report = null;
      this._error = (error && error.message) || String(error);
    } finally {
      this._loading = false;
      if (asked !== this._days) this._load();
      else this._render();
    }
  }

  /* The rooms to show, the ones with a figure first and best first. */
  _rooms() {
    const wanted = this._config.rooms;
    const rooms = ((this._report && this._report.rooms) || []).filter(
      (room) => !wanted || wanted.includes(room.room)
    );
    const ranked = rooms
      .filter((room) => has(room.time_constant_hours))
      .sort((a, b) => b.time_constant_hours - a.time_constant_hours);
    const rest = rooms.filter((room) => !has(room.time_constant_hours));
    return { ranked, rest };
  }

  _notesFor(room) {
    const prefix = `${room.room}: `;
    return ((this._report && this._report.notes) || [])
      .filter((note) => note.startsWith(prefix))
      .map((note) => note.slice(prefix.length))
      .map((note) => note.charAt(0).toUpperCase() + note.slice(1));
  }

  _generalNotes() {
    const keys = ((this._report && this._report.rooms) || []).map((room) => `${room.room}: `);
    return ((this._report && this._report.notes) || []).filter(
      (note) => !keys.some((key) => note.startsWith(key))
    );
  }

  _render() {
    const title = escapeHtml(this._config.title || "Room feedback");
    const chips = RANGES.map(
      (range) => `<button class="chip${range.days === this._days ? " on" : ""}"
        data-days="${range.days === null ? "" : range.days}"
        aria-pressed="${range.days === this._days}">${range.label}</button>`
    ).join("");
    const custom =
      RANGES.some((range) => range.days === this._days) || this._days === null
        ? ""
        : `<button class="chip on" aria-pressed="true" disabled>${escapeHtml(this._days)} days</button>`;

    this.shadowRoot.innerHTML = `${STYLE}<ha-card>
      <div class="head">
        <h2>${title}</h2>
        <button class="refresh" aria-label="Refresh" title="Refresh" ${this._loading ? "disabled" : ""}>
          <ha-icon icon="mdi:refresh"></ha-icon>
        </button>
      </div>
      <div class="chips" role="group" aria-label="Range">${custom}${chips}</div>
      ${this._body()}
    </ha-card>`;

    this.shadowRoot.querySelectorAll(".chip[data-days]").forEach((chip) =>
      chip.addEventListener("click", () => {
        const picked = chip.dataset.days === "" ? null : Number(chip.dataset.days);
        if (picked === this._days) return;
        this._days = picked;
        this._load();
      })
    );
    this.shadowRoot.querySelector(".refresh").addEventListener("click", () => this._load());
    this.shadowRoot.querySelectorAll(".room[data-room]").forEach((row) => {
      const toggle = (event) => {
        // The detail is for reading and selecting from, not a second button.
        if (event.target.closest(".detail")) return;
        const key = row.dataset.room;
        this._open = this._open === key ? null : key;
        this._render();
        const again = this.shadowRoot.querySelector(`.room[data-room="${CSS.escape(key)}"]`);
        if (again) again.focus();
      };
      row.addEventListener("click", toggle);
      row.addEventListener("keydown", (event) => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        toggle(event);
      });
    });
  }

  _body() {
    if (this._error) {
      return `<p class="problem" role="alert">${escapeHtml(this._error)}</p>`;
    }
    if (!this._report) {
      return `<p class="quiet">${this._loading ? "Reading the telemetry…" : ""}</p>`;
    }

    const { ranked, rest } = this._rooms();
    const general = this._generalNotes();
    if (!ranked.length && !rest.length) {
      const why = general.length
        ? general.map((note) => `<p class="quiet">${escapeHtml(note)}</p>`).join("")
        : `<p class="quiet">No rooms in this range.</p>`;
      return why;
    }

    const best = ranked[0];
    const longest = best ? best.time_constant_hours : 0;
    const needed = this._report.resting_hours_needed;
    const stale = this._loading ? " stale" : "";

    const rows = [
      ...ranked.map((room) => this._ranked(room, best, longest)),
      ...rest.map((room) => this._learning(room, needed)),
    ].join("");

    const from = day(this._report.from);
    const to = day(this._report.to);
    const covers =
      from && to
        ? `${from === to ? from : `${from} to ${to}`} · ${this._report.records} records`
        : "";

    return `
      ${ranked.length ? `<p class="legend">Holds its heat for <span>longer is better</span></p>` : ""}
      <div class="rooms${stale}">${rows}</div>
      ${general.map((note) => `<p class="note">${escapeHtml(note)}</p>`).join("")}
      <p class="foot">${escapeHtml(covers)}</p>`;
  }

  _ranked(room, best, longest) {
    const width = longest > 0 ? Math.max(4, Math.round((100 * room.time_constant_hours) / longest)) : 0;
    let compared = "";
    if (room === best) {
      compared = "Holds its heat best.";
    } else if (has(room.cool_down_per_degree) && has(best.cool_down_per_degree) && best.cool_down_per_degree > 0) {
      const ratio = room.cool_down_per_degree / best.cool_down_per_degree;
      compared =
        Math.round(ratio * 10) / 10 <= 1
          ? `Holds its heat as well as ${escapeHtml(best.name)}.`
          : `Loses heat ${times(ratio)} as fast as ${escapeHtml(best.name)}.`;
    }
    return this._row(
      room,
      `<span class="figure">${hours(room.time_constant_hours)}</span>`,
      `<div class="bar"><div style="width:${width}%"></div></div>
       <p class="compared">${compared}</p>`
    );
  }

  _learning(room, needed) {
    const seen = has(room.resting_hours) ? room.resting_hours : 0;
    const progress =
      has(needed) && needed > 0
        ? `Learning · ${fixed(seen, 1)} of ${fixed(needed, needed % 1 ? 1 : 0)} h resting`
        : "No figure yet";
    const width = has(needed) && needed > 0 ? Math.min(100, Math.round((100 * seen) / needed)) : 0;
    return this._row(
      room,
      `<span class="figure quiet">${escapeHtml(progress)}</span>`,
      `<div class="bar learning"><div style="width:${width}%"></div></div>`
    );
  }

  _row(room, figure, below) {
    const open = this._open === room.room;
    return `<div class="room${open ? " open" : ""}" data-room="${escapeHtml(room.room)}"
        role="button" tabindex="0" aria-expanded="${open}">
      <div class="line"><span class="name">${escapeHtml(room.name || room.room)}</span>${figure}</div>
      ${below}
      ${open ? this._detail(room) : ""}
    </div>`;
  }

  _detail(room) {
    const cell = (label, value, means) =>
      `<div class="cell" title="${escapeHtml(means)}"><span>${label}</span><strong>${value}</strong></div>`;
    const behind = [];
    if (has(room.resting_hours) && room.resting_hours > 0) {
      behind.push(`Cool-down from ${hours(room.resting_hours)} with the unit off.`);
    }
    if (has(room.mean_outdoor)) behind.push(`Outdoors averaged ${fixed(room.mean_outdoor, 1)}°.`);
    if (room.measured_from && room.measured_from.length) {
      behind.push(`Read from ${escapeHtml(room.measured_from.join(", "))}.`);
    }
    const notes = this._notesFor(room)
      .map((note) => `<p class="note">${escapeHtml(note)}</p>`)
      .join("");
    return `<div class="detail">
      <div class="grid">
        ${cell("In its band", percent(room.in_band_percent), "Share of the time the room was inside the comfort band it had been asked for.")}
        ${cell("Heating", percent(room.heating_percent), "Share of the time its unit was heating.")}
        ${cell("Warm-up", rate(room.warm_up_per_hour, true), "Degrees gained per hour while heating.")}
        ${cell("Cool-down", rate(room.cool_down_per_hour, false), "Degrees lost per hour with the unit off and the window shut.")}
        ${cell("Past target", percent(room.past_target_percent), "Of its heating time, the share when the room was already above the temperature it was heating to.")}
        ${cell("Unserved", hours(room.unserved_hours), "Time it wanted one mode while its outdoor unit was in the other. Normally zero while every room wants heat.")}
        ${cell("Window open", hours(room.window_hours), "Time its window or door sensor read open.")}
        ${cell("On record", hours(room.hours), "Hours of telemetry these figures cover in this range.")}
      </div>
      ${behind.length ? `<p class="behind">${behind.join(" ")}</p>` : ""}
      ${notes}
    </div>`;
  }
}

const STYLE = `<style>
  :host { display: block; -webkit-tap-highlight-color: transparent; }
  ha-card { padding: 16px; overflow: hidden; }
  .head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  h2 { margin: 0; font-size: 1.35em; font-weight: 500; letter-spacing: -0.01em; }
  .refresh {
    font: inherit; padding: 6px; border-radius: 50%; cursor: pointer; line-height: 0;
    border: none; background: none; color: var(--secondary-text-color);
  }
  .refresh:disabled { opacity: 0.4; cursor: default; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; margin: 12px 0 14px; }
  .chip {
    font: inherit; font-size: 0.9em; padding: 6px 12px; border-radius: 16px; cursor: pointer;
    border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color);
  }
  .chip.on { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .chip:disabled { cursor: default; }
  .legend { margin: 0 0 8px; font-size: 0.88em; color: var(--primary-text-color); }
  .legend span { color: var(--secondary-text-color); margin-left: 0.4em; }
  .rooms.stale { opacity: 0.5; }
  .room { padding: 10px 0; border-top: 1px solid var(--divider-color); cursor: pointer; }
  .room:first-child { border-top: none; }
  .room:focus-visible, .chip:focus-visible, .refresh:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px;
  }
  .line { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
  .name { font-weight: 500; }
  .figure { font-variant-numeric: tabular-nums; white-space: nowrap; }
  .quiet { color: var(--secondary-text-color); }
  .figure.quiet { font-size: 0.88em; }
  .bar { height: 6px; border-radius: 3px; margin-top: 6px; background: var(--divider-color); overflow: hidden; }
  .bar div { height: 100%; border-radius: 3px; background: var(--primary-color); }
  .bar.learning div { background: var(--secondary-text-color); opacity: 0.5; }
  .compared { margin: 6px 0 0; font-size: 0.88em; color: var(--secondary-text-color); }
  .detail { margin-top: 12px; cursor: default; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; }
  .cell {
    display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; border-radius: 8px;
    background: color-mix(in srgb, var(--primary-text-color) 5%, transparent);
  }
  .cell span { font-size: 0.8em; color: var(--secondary-text-color); }
  .cell strong { font-weight: 500; font-size: 1.1em; font-variant-numeric: tabular-nums; }
  .behind, .note, .foot { margin: 10px 0 0; font-size: 0.85em; color: var(--secondary-text-color); }
  .note { padding-left: 10px; border-left: 2px solid var(--warning-color, #ff9800); }
  .problem { margin: 0; color: var(--error-color, #db4437); }
  p.quiet { margin: 0; }
</style>`;

/* This file can run twice on one page. Home Assistant pushes a newly added
 * card URL to pages that are already open, and the URL carries the version,
 * so a tab left open across an upgrade is handed the new file while the old
 * one is still loaded. Defining an element twice throws; the open page keeps
 * the card it has until it is refreshed. */
if (!customElements.get("multisplit-room-feedback-card")) {
  customElements.define("multisplit-room-feedback-card", MultisplitRoomFeedbackCard);
}
window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "multisplit-room-feedback-card")) window.customCards.push({
  type: "multisplit-room-feedback-card",
  name: "Multi-split room feedback",
  description: "Which rooms hold their heat, and how each was kept: comfort, effort and heat loss.",
  preview: false,
});
