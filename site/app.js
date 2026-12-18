/* Greece Economy Monitor: static site, data from data/*.json (built by scripts/build_site.py). */
(function () {
  "use strict";

  const state = { page: null, range: 5, when: "upcoming", filter: "tracked", q: "", data: null, cal: null, meta: null, charts: [] };
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  // ---------- formatting ----------
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const nf = (d) => new Intl.NumberFormat("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
  function fmt(v, unit) {
    if (v == null) return "–";
    if (unit === "jobs") return nf(0).format(v);
    if (unit === "index") return nf(1).format(v);
    return nf(1).format(v);
  }
  function signed(v, unit) {
    if (v == null) return "–";
    const s = fmt(Math.abs(v), unit);
    return (v > 0 ? "+" : v < 0 ? "−" : "±") + s;
  }
  function parseDate(iso) { const [y, m, d] = iso.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); }
  function fmtDate(iso) { const d = parseDate(iso); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`; }
  function periodLabel(key) {
    if (key.includes("Q")) { const [y, q] = key.split("-Q"); return `Q${q} ${y}`; }
    const [y, m] = key.split("-"); return `${MONTHS[Number(m) - 1]} ${y}`;
  }
  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function athensToday() {
    const p = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Athens", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    return p.slice(0, 10);
  }
  function daysBetween(a, b) { return Math.round((parseDate(b) - parseDate(a)) / 86400000); }
  function relDay(iso, today) {
    const n = daysBetween(today, iso);
    if (n === 0) return "Today";
    if (n === 1) return "Tomorrow";
    if (n === -1) return "Yesterday";
    return n > 0 ? `in ${n} days` : `${-n} days ago`;
  }

  // ---------- theme ----------
  function initTheme() {
    const saved = localStorage.getItem("theme");
    if (saved) document.documentElement.dataset.theme = saved;
    $("#theme").addEventListener("click", () => {
      const dark = document.documentElement.dataset.theme
        ? document.documentElement.dataset.theme === "dark"
        : matchMedia("(prefers-color-scheme: dark)").matches;
      const next = dark ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      localStorage.setItem("theme", next);
      renderIndicators();
    });
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
      if (!document.documentElement.dataset.theme) renderIndicators();
    });
  }

  // ---------- tabs ----------
  function route() {
    const [tab, sub] = (location.hash || "#economy/headline").slice(1).split("/");
    if (tab === "calendar") return { tab: "calendar" };
    const pages = state.data ? state.data.pages.map((p) => p.id) : ["headline"];
    return { tab: "economy", page: pages.includes(sub) ? sub : pages[0] };
  }

  function showTab() {
    const r = route();
    $$(".tab").forEach((s) => (s.hidden = s.id !== `tab-${r.tab}`));
    $$(".tabs a").forEach((a) => a.setAttribute("aria-selected", String(a.dataset.tab === r.tab)));
    if (r.tab === "economy" && state.data) {
      $$("#subtabs a").forEach((a) => a.setAttribute("aria-selected", String(a.dataset.page === r.page)));
      if (state.page !== r.page) { state.page = r.page; renderIndicators(); }
      else state.charts.forEach((c) => c.resize());
    }
  }

  // ---------- indicators ----------
  function deltaHtml(ind) {
    if (ind.change == null) return "";
    const unit = ind.change_kind === "yoy_level" ? "jobs" : ind.unit;
    const suffix = { pp: " pp", pts: " pts", yoy_level: "" }[ind.change_kind] ?? "";
    const dir = ind.change > 0 ? 1 : ind.change < 0 ? -1 : 0;
    const tone = ind.polarity === 0 || dir === 0 ? "" : dir * ind.polarity > 0 ? "good" : "bad";
    const arrow = dir > 0 ? "▲" : dir < 0 ? "▼" : "■";
    const word = tone === "good" ? "better" : tone === "bad" ? "worse" : "";
    return `<span class="delta ${tone}" title="${word ? "Change is " + word : ""}"><span class="arrow" aria-hidden="true">${arrow}</span>` +
      `${signed(ind.change, unit)}${suffix} <span class="vs">vs ${esc(ind.compare)}</span></span>`;
  }

  function extrasHtml(ind) {
    if (!ind.extras.length) return "";
    return `<div class="extras">` + ind.extras.map((e) => {
      let s = `<span class="extra">${esc(e.label)} <b>${fmt(e.value, e.unit)}${e.unit === "jobs" ? "" : "%"}</b>`;
      if (e.yoy != null) s += ` (${signed(e.yoy)}% y/y)`;
      return s + "</span>";
    }).join("") + `</div>`;
  }

  function releaseHtml(ind) {
    const r = ind.release || {};
    let last = "–", next = "–";
    if (r.last) {
      last = r.last.date ? fmtDate(r.last.date) : (r.last.month ? `${MONTHS[Number(r.last.month.slice(5)) - 1]} ${r.last.month.slice(0, 4)}` : "–");
      if (r.last.ref) last += ` <span class="vs">(${esc(r.last.ref)})</span>`;
    }
    if (r.next) next = r.next.date ? `${fmtDate(r.next.date)} <span class="vs">(${esc(r.next.ref)})</span>` : "No fixed date";
    if (!r.last && !r.next) {
      return `<div><span class="k">Frequency</span><span class="v">Monthly average</span></div>` +
        `<div><span class="k">Release</span><span class="v">No fixed calendar</span></div>`;
    }
    const lastKey = ind.id === "ergani" ? "Last report" : "Last release";
    let html = `<div><span class="k">${lastKey}</span><span class="v">${last}</span></div>` +
      `<div><span class="k">Next release</span><span class="v">${next}</span></div>`;
    if (r.pending) {
      html += `<div class="pending">${esc(r.pending.ref)} released ${fmtDate(r.pending.date)}; pending in Eurostat</div>`;
    }
    return html;
  }

  function card(ind) {
    const unitSmall = ind.unit === "jobs" ? "" : ind.unit === "index" ? "" : ind.unit.startsWith("%") ? `<small>${esc(ind.unit)}</small>` : "";
    const valLabel = ind.headline_label ? `<div class="value-label">${esc(ind.headline_label)}, ${esc(ind.period_label)}</div>` : "";
    const legend = ind.series.length > 1
      ? `<div class="legend">${ind.series.map((s, i) => `<span><i style="background:var(--series-${i + 1})"></i>${esc(s.label)}</span>`).join("")}</div>`
      : "";
    const value = ind.unit === "jobs" ? signed(ind.value, "jobs") : fmt(ind.value, ind.unit);
    return `<article class="card${ind.wide ? " wide" : ""}" id="card-${ind.id}">
      <div class="card-head"><h3 class="card-title">${esc(ind.title)}</h3><span class="card-period">${esc(ind.period_label)}</span></div>
      <div class="figure"><span class="value">${value}${unitSmall}</span>${deltaHtml(ind)}${valLabel}</div>
      ${extrasHtml(ind)}
      ${legend}
      <div class="chart" role="img" aria-label="${esc(ind.title)} chart"></div>
      <div class="card-foot">
        ${releaseHtml(ind)}
        <details><summary>About this indicator</summary><p>${esc(ind.note)}</p></details>
        <div class="src">Source: ${esc(ind.source)}</div>
      </div>
      <div class="card-actions"><button type="button" data-act="table">Show data</button><button type="button" data-act="csv">Download CSV</button></div>
      <div class="table-view" hidden></div>
    </article>`;
  }

  function cutoff(points) {
    if (!state.range || !points.length) return points;
    const lastYear = Number(points[points.length - 1][0].slice(0, 4));
    const last = points[points.length - 1][0];
    const startKey = `${lastYear - state.range}${last.slice(4)}`;
    return points.filter((p) => p[0] > startKey);
  }

  function chartOption(ind) {
    const text2 = css("--text-secondary"), text3 = css("--text-tertiary"), grid = css("--grid"), surface = css("--surface-1");
    const colors = [css("--series-1"), css("--series-2"), css("--series-3")];
    const isBar = ind.chart === "bar";
    const anyBar = isBar || ind.series.some((s) => s.kind === "bar");
    const unit = ind.unit;
    const keys = cutoff(ind.series[0].points).map((p) => p[0]);
    const startKey = keys[0];
    const series = [];
    ind.series.forEach((s, i) => {
      const pts = s.points.filter((p) => p[0] >= startKey);
      if (s.smooth) {
        series.push({ name: `${s.label} (monthly)`, type: "line", data: pts.map((p) => p[1]), showSymbol: false,
          lineStyle: { width: 1, color: colors[i], opacity: 0.3 }, itemStyle: { color: colors[i] }, z: 1, emphasis: { disabled: true } });
        const sm = new Map(s.smooth.map((p) => [p[0], p[1]]));
        series.push({ name: "3-month average", type: "line", data: keys.map((k) => sm.get(k) ?? null), showSymbol: false,
          symbol: "circle", symbolSize: 8, lineStyle: { width: 2, color: colors[i] }, itemStyle: { color: colors[i], borderColor: surface, borderWidth: 2 }, z: 2 });
      } else if (isBar || s.kind === "bar") {
        const m = new Map(pts.map((p) => [p[0], p[1]]));
        series.push({ name: s.label, type: "bar", data: keys.map((k) => m.get(k) ?? null), barMaxWidth: 14, barCategoryGap: "25%",
          itemStyle: { color: colors[i], borderRadius: [4, 4, 4, 4] }, z: 0 });
      } else {
        const m = new Map(pts.map((p) => [p[0], p[1]]));
        series.push({ name: s.label, type: "line", data: keys.map((k) => m.get(k) ?? null), showSymbol: false,
          symbol: "circle", symbolSize: 8, lineStyle: { width: 2, color: colors[i] }, itemStyle: { color: colors[i], borderColor: surface, borderWidth: 2 } });
      }
    });
    const ref = ind.ref_line != null ? ind.ref_line : ind.show === "yoy" ? 0 : null;
    if (ref != null && series.length) {
      series[series.length - 1].markLine = { silent: true, symbol: "none", label: { show: false },
        lineStyle: { color: css("--ref"), type: ref === 0 ? "solid" : "dashed", width: 1 }, data: [{ yAxis: ref }] };
    }
    const tipUnit = unit === "jobs" ? "" : unit === "index" ? "" : unit.startsWith("%") ? "%" : "";
    return {
      animation: false,
      grid: { left: 8, right: 12, top: 10, bottom: 4, containLabel: true },
      tooltip: {
        trigger: "axis", confine: true, backgroundColor: css("--surface-1"), borderColor: css("--border"),
        textStyle: { color: css("--text-primary"), fontSize: 12 },
        axisPointer: { type: anyBar ? "shadow" : "line", lineStyle: { color: text3 }, shadowStyle: { color: grid, opacity: 0.6 } },
        formatter: (ps) => {
          const head = `<div style="color:${text2};margin-bottom:2px">${periodLabel(keys[ps[0].dataIndex])}</div>`;
          return head + ps.filter((p) => p.value != null).map((p) =>
            `<div>${p.marker}${esc(p.seriesName)} <b style="margin-left:6px">${fmt(p.value, unit)}${tipUnit}</b></div>`).join("");
        },
      },
      xAxis: {
        type: "category", data: keys, boundaryGap: anyBar,
        axisLine: { lineStyle: { color: grid } }, axisTick: { show: false },
        axisLabel: { color: text3, fontSize: 11, hideOverlap: true, interval: (i, v) => v.endsWith(v.includes("Q") ? "Q1" : "-01") && (state.range !== 0 || Number(v.slice(0, 4)) % 2 === 0),
          formatter: (v) => v.slice(0, 4) },
      },
      yAxis: {
        type: "value", scale: ind.show !== "yoy" && ind.unit !== "jobs", splitNumber: 3,
        ...(ind.axis ? {
          min: (v) => (v.min < ind.axis[0] ? ind.axis[0] : null),
          max: (v) => (v.max > ind.axis[1] ? ind.axis[1] : null),
        } : {}),
        axisLabel: { color: text3, fontSize: 11, formatter: (v) => unit === "jobs" ? (Math.abs(v) >= 1000 ? `${v / 1000}k` : v) : v },
        splitLine: { lineStyle: { color: grid } },
      },
      series: series.map((x) => ({ ...x, clip: true })),
    };
  }

  function tableHtml(ind) {
    const cols = ind.series.map((s) => s.label);
    const maps = ind.series.map((s) => new Map(s.points));
    const keys = Array.from(new Set(ind.series.flatMap((s) => s.points.map((p) => p[0])))).sort().reverse();
    const unit = ind.show === "yoy" ? " (% y/y)" : ind.unit === "jobs" ? "" : ` (${ind.unit})`;
    return `<table><thead><tr><th>Period</th>${cols.map((c) => `<th>${esc(c)}${unit}</th>`).join("")}</tr></thead><tbody>` +
      keys.map((k) => `<tr><td>${periodLabel(k)}</td>${maps.map((m) => `<td>${fmt(m.get(k), ind.unit)}</td>`).join("")}</tr>`).join("") +
      `</tbody></table>`;
  }

  function downloadCsv(ind) {
    const maps = ind.series.map((s) => new Map(s.points));
    const keys = Array.from(new Set(ind.series.flatMap((s) => s.points.map((p) => p[0])))).sort();
    const head = ["period", ...ind.series.map((s) => s.id + (ind.show === "yoy" ? "_yoy_pct" : ""))];
    const lines = [head.join(","), ...keys.map((k) => [k, ...maps.map((m) => m.get(k) ?? "")].join(","))];
    const blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `greece_${ind.id}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  function renderIndicators() {
    if (!state.data) return;
    state.charts.forEach((c) => c.dispose());
    state.charts = [];
    const inds = state.data.indicators.filter((i) => i.pages.includes(state.page));
    const groups = [];
    inds.forEach((i) => { let g = groups.find((x) => x.name === i.group); if (!g) groups.push((g = { name: i.group, items: [] })); g.items.push(i); });
    $("#indicators").innerHTML = groups.map((g) =>
      `<section class="group"><h2>${esc(g.name)}</h2><div class="grid">${g.items.map(card).join("")}</div></section>`).join("");
    inds.forEach((ind) => {
      const el = $(`#card-${ind.id}`);
      if (window.echarts) {
        const chart = echarts.init($(".chart", el), null, { renderer: "svg" });
        chart.setOption(chartOption(ind));
        state.charts.push(chart);
      }
      $('[data-act="table"]', el).addEventListener("click", (e) => {
        const tv = $(".table-view", el);
        if (tv.hidden && !tv.innerHTML) tv.innerHTML = tableHtml(ind);
        tv.hidden = !tv.hidden;
        e.target.textContent = tv.hidden ? "Show data" : "Hide data";
      });
      $('[data-act="csv"]', el).addEventListener("click", () => downloadCsv(ind));
    });
  }

  // ---------- calendar ----------
  function renderCalendar() {
    if (!state.cal) return;
    const today = athensToday();
    const q = state.q.trim().toLowerCase();
    let rows = state.cal.releases.filter((r) => state.when === "upcoming"
      ? r.date >= today && daysBetween(today, r.date) <= 120
      : r.date < today && daysBetween(r.date, today) <= 60);
    if (state.filter === "tracked") rows = rows.filter((r) => r.tracked);
    if (state.filter === "headline") rows = rows.filter((r) => r.headline.length);
    if (q) rows = rows.filter((r) => `${r.release} ${r.ref} ${r.source} ${r.headline.join(" ")}`.toLowerCase().includes(q));
    if (state.when === "recent") rows = rows.slice().reverse();

    const byDate = new Map();
    rows.forEach((r) => { if (!byDate.has(r.date)) byDate.set(r.date, []); byDate.get(r.date).push(r); });

    const u = state.cal.unscheduled[0];
    $("#cal-unscheduled").innerHTML = u ? `<div class="unsched"><b>${esc(u.release)}</b> (${esc(u.source)}): ${esc(u.note)}` +
      (u.last ? ` Latest report covers <b>${esc(u.last.ref)}</b>, published ${MONTHS[Number(u.last.month.slice(5)) - 1]} ${u.last.month.slice(0, 4)}.` : "") + `</div>` : "";

    if (!byDate.size) { $("#calendar").innerHTML = `<p class="empty">No releases match.</p>`; return; }
    $("#calendar").innerHTML = Array.from(byDate.entries()).map(([d, rs]) => {
      const dt = parseDate(d);
      const rel = relDay(d, today);
      return `<div class="day${d === today ? " today" : ""}">
        <div class="date-block"><div class="dnum">${dt.getUTCDate()}</div><div class="dmon">${MONTHS[dt.getUTCMonth()]} ${dt.getUTCFullYear()}</div>
          <div class="dwk">${WEEKDAYS[dt.getUTCDay()]}</div>${Math.abs(daysBetween(today, d)) <= 7 ? `<span class="rel">${rel}</span>` : ""}</div>
        <div class="rels">${rs.map((r) => `<div class="rel-row${r.tracked ? "" : " minor"}">
            <span class="rel-time">${esc(r.time)}</span>
            <span class="rel-name">${esc(r.release)} <span class="ref">· ${esc(r.ref)}</span></span>
            <span class="tags">${r.headline.map((h) => `<span class="tag head">${esc(h)}</span>`).join("")}<span class="tag src">${esc(r.source === "EC DG ECFIN" ? "European Commission" : r.source)}</span></span>
          </div>`).join("")}</div>
      </div>`;
    }).join("");
  }

  function initControls() {
    $$(".range button").forEach((b) => b.addEventListener("click", () => {
      $$(".range button").forEach((x) => x.classList.toggle("on", x === b));
      state.range = Number(b.dataset.range);
      renderIndicators();
    }));
    $$("[data-when]").forEach((b) => b.addEventListener("click", () => {
      $$("[data-when]").forEach((x) => x.classList.toggle("on", x === b));
      state.when = b.dataset.when; renderCalendar();
    }));
    $$("[data-filter]").forEach((b) => b.addEventListener("click", () => {
      $$("[data-filter]").forEach((x) => x.classList.toggle("on", x === b));
      state.filter = b.dataset.filter; renderCalendar();
    }));
    $("#cal-search").addEventListener("input", (e) => { state.q = e.target.value; renderCalendar(); });
    let t;
    window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => state.charts.forEach((c) => c.resize()), 120); });
  }

  async function load() {
    const get = (f) => fetch(`data/${f}`, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(f); return r.json(); });
    $("#indicators").innerHTML = `<p class="loading">Loading data…</p>`;
    try {
      [state.data, state.cal, state.meta] = await Promise.all([get("indicators.json"), get("calendar.json"), get("meta.json")]);
    } catch (e) {
      $("#indicators").innerHTML = `<p class="empty">Could not load the data (${esc(e.message)}).</p>`;
      return;
    }
    const built = state.meta.built.replace("T", " ").replace("Z", " UTC");
    $("#meta").textContent = `Updated ${built}. Data vintage ${state.meta.vintage || "–"}.`;
    $("#subtabs").innerHTML = state.data.pages.map((p) =>
      `<a href="#economy/${esc(p.id)}" data-page="${esc(p.id)}">${esc(p.title)}</a>`).join("");
    renderCalendar();
    showTab();
  }

  window.addEventListener("hashchange", showTab);
  document.addEventListener("DOMContentLoaded", () => { initTheme(); initControls(); load(); });
})();
