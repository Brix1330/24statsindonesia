document.addEventListener("dragstart", (e) => {
  if (e.target.closest && e.target.closest("button, .btn, [role='button']")) {
    e.preventDefault();
  }
});

if (window.lucide) lucide.createIcons();

document.getElementById("to-top")?.addEventListener("click", () => {
  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
});

document.querySelectorAll(".hint-btn").forEach((btn) => {
  const hint = btn.closest(".hint");
  const setOpen = (open) => {
    hint.classList.toggle("open", open);
    btn.setAttribute("aria-expanded", String(open));
  };
  btn.addEventListener("click", () => {
    const willOpen = !hint.classList.contains("open");
    if (willOpen)
      document.querySelectorAll(".hint.open").forEach((h) => {
        h.classList.remove("open");
        h.querySelector(".hint-btn")?.setAttribute("aria-expanded", "false");
      });
    setOpen(willOpen);
  });
  hint.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      setOpen(false);
      btn.focus();
    }
  });
  hint.addEventListener("focusout", (e) => {
    if (!hint.contains(e.relatedTarget)) setOpen(false);
  });
});
document.addEventListener("click", (e) => {
  if (e.target.closest && e.target.closest(".hint")) return;
  document.querySelectorAll(".hint.open").forEach((hint) => {
    hint.classList.remove("open");
    hint.querySelector(".hint-btn")?.setAttribute("aria-expanded", "false");
  });
});

const loadMoreState = new Map();

function renderWithLoadMore(
  containerId,
  items,
  renderFn,
  limit = 10,
  prefixHTML = "",
) {
  const el = document.getElementById(containerId);
  if (!el) return;
  if (!items || !items.length) {
    // Ganti teks placeholder di HTML (untuk crawler tanpa JS) dengan keadaan kosong asli
    el.innerHTML = prefixHTML || empty("Belum ada data");
    return;
  }

  const state = loadMoreState.get(containerId) || { expanded: false };
  loadMoreState.set(containerId, state);

  const toShow = state.expanded ? items : items.slice(0, limit);
  const rowsHTML = toShow.map((item, i) => renderFn(item, i)).join("");
  el.innerHTML = prefixHTML + rowsHTML;

  if (items.length > limit) {
    const wrap = document.createElement("div");
    wrap.className = "load-more-wrap";
    const btn = document.createElement("button");
    btn.className = "btn load-more-btn";
    btn.draggable = false;
    btn.setAttribute("aria-expanded", state.expanded);
    const iconName = state.expanded ? "chevron-up" : "chevron-down";
    const label = state.expanded ? "Muat lebih sedikit" : "Muat lebih banyak";
    btn.innerHTML = `${icon(iconName)}${label}`;
    btn.addEventListener("click", () => {
      state.expanded = !state.expanded;
      renderWithLoadMore(containerId, items, renderFn, limit, prefixHTML);
      if (!state.expanded) {
        const section = el.closest("section");
        if (section) {
          section.scrollIntoView({ behavior: "auto", block: "start" });
        }
      }
    });
    wrap.appendChild(btn);
    el.appendChild(wrap);
  }

  if (window.lucide) lucide.createIcons();
}

const fmt = (n) => (n ?? 0).toLocaleString("id-ID");
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
// Format waktu baku situs: dd/mm/yyyy hh:mm WIB (Asia/Jakarta, titik dua, tanpa koma)
const dtfWIB = new Intl.DateTimeFormat("id-ID", {
  timeZone: "Asia/Jakarta",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const partsWIB = (iso) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? null
    : Object.fromEntries(
        dtfWIB.formatToParts(d).map((p) => [p.type, p.value]),
      );
};
const fmtDateTime = (iso) => {
  const p = partsWIB(iso);
  return p ? `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute} WIB` : "";
};
// Label sumbu grafik tren: versi pendek dari format baku agar muat di kolom sempit
const fmtDayMonth = (iso) => {
  const p = partsWIB(iso);
  return p ? `${p.day}/${p.month}` : "";
};
const fmtHour = (h) => `${String(h).padStart(2, "0")}:00 WIB`;
const PROVINCE_ID = {
  "Aceh": "Aceh",
  "Bali": "Bali",
  "Bangka-Belitung Islands": "Kepulauan Bangka Belitung",
  "Banten": "Banten",
  "Bengkulu": "Bengkulu",
  "Central Java": "Jawa Tengah",
  "Central Kalimantan": "Kalimantan Tengah",
  "Central Sulawesi": "Sulawesi Tengah",
  "East Java": "Jawa Timur",
  "East Kalimantan": "Kalimantan Timur",
  "East Nusa Tenggara": "Nusa Tenggara Timur",
  "Gorontalo": "Gorontalo",
  "Jakarta Special Capital Region": "DKI Jakarta",
  "Jambi": "Jambi",
  "Lampung": "Lampung",
  "Maluku": "Maluku",
  "North Kalimantan": "Kalimantan Utara",
  "North Maluku": "Maluku Utara",
  "North Sulawesi": "Sulawesi Utara",
  "North Sumatra": "Sumatera Utara",
  "Papua": "Papua",
  "Riau Islands": "Kepulauan Riau",
  "Riau": "Riau",
  "South Kalimantan": "Kalimantan Selatan",
  "South Sulawesi": "Sulawesi Selatan",
  "South Sumatra": "Sumatera Selatan",
  "Southeast Sulawesi": "Sulawesi Tenggara",
  "Special Region of Yogyakarta": "DI Yogyakarta",
  "West Java": "Jawa Barat",
  "West Kalimantan": "Kalimantan Barat",
  "West Nusa Tenggara": "Nusa Tenggara Barat",
  "West Papua": "Papua Barat",
  "West Sulawesi": "Sulawesi Barat",
  "West Sumatra": "Sumatera Barat",
};
const provID = (n) => PROVINCE_ID[n] ?? n;
const osmUser = (u) =>
  `https://www.openstreetmap.org/user/${encodeURIComponent(u)}`;
const osmMsg = (u) =>
  `https://www.openstreetmap.org/messages/new/${encodeURIComponent(u)}`;
const osmCs = (id) => `https://www.openstreetmap.org/changeset/${id}`;
const osmchaHashtag = (tag) =>
  `https://osmcha.org/?filters=${encodeURIComponent(JSON.stringify({ comment: [{ label: tag, value: tag }] }))}`;
const $ = (id) => document.getElementById(id);
const empty = (t) => `<p class="empty">${t}</p>`;
const icon = (name) =>
  `<i data-lucide="${name}" class="icon" stroke-width="1.5" aria-hidden="true"></i>`;
const listDot = `<span class="list-dot" aria-hidden="true"></span>`;

function rankedRow({ rank, label, title, value, width, peak = false }) {
  return `<div class="row"><span class="rank">${rank}</span><div class="label"><span class="name" title="${esc(title)}">${label}</span><div class="track"><i class="${peak ? "peak" : ""}" style="width:${width.toFixed(1)}%"></i></div></div><span class="num">${value}</span></div>`;
}

function infoRow(rank, label, trailing) {
  return `<div class="row"><span class="rank">${rank}</span><span class="label">${label}</span>${trailing}</div>`;
}

function kpi(value, label, deltaHTML = "") {
  return `<div class="kpi"><b>${value}</b><small>${label}</small>${deltaHTML}</div>`;
}

function objectsHTML(actions) {
  const types = [
    ["Node", "node"],
    ["Way", "way"],
    ["Relation", "relation"],
  ].map(([label, key]) => ({
    label,
    create: actions?.create?.[key] ?? 0,
    modify: actions?.modify?.[key] ?? 0,
    delete: actions?.delete?.[key] ?? 0,
  }));
  if (!types.some((r) => r.create + r.modify + r.delete > 0)) return empty("Belum ada data");
  const pct = (v, t) => `${((v / t) * 100).toFixed(1).replace(".", ",")}%`;
  const legend = `<div class="daily-legend obj-legend"><span><i class="sw act-create"></i>Dibuat</span><span><i class="sw act-change"></i>Diubah</span><span><i class="sw act-delete"></i>Dihapus</span></div>`;
  const body = types
    .map((r) => {
      const total = r.create + r.modify + r.delete;
      if (!total)
        return `<div class="obj-row"><p class="obj-action">${r.label} · 0 objek</p><div class="obj-bar" aria-hidden="true"></div><p class="obj-meta">dibuat – · diubah – · dihapus –</p></div>`;
      return `<div class="obj-row"><p class="obj-action">${r.label} · ${fmt(total)} objek</p><div class="obj-bar" aria-hidden="true"><i class="act-create" style="width:${((r.create / total) * 100).toFixed(1)}%"></i><i class="act-change" style="width:${((r.modify / total) * 100).toFixed(1)}%"></i><i class="act-delete" style="width:${((r.delete / total) * 100).toFixed(1)}%"></i></div><p class="obj-meta">dibuat ${pct(r.create, total)} · diubah ${pct(r.modify, total)} · dihapus ${pct(r.delete, total)}</p></div>`;
    })
    .join("");
  return legend + body;
}

function bigStat(value) {
  return `<div class="big">${value}</div>`;
}

function btnLink(href, iconName, label) {
  return `<a class="btn" href="${href}" target="_blank" rel="noopener" draggable="false">${icon(iconName)}${label}</a>`;
}

function bars(el, rows, labelFn, valueFn, extraFn = () => "") {
  if (!rows || !rows.length) {
    el.innerHTML = empty("Belum ada data");
    return;
  }
  const max = Math.max(...rows.map(valueFn)) || 1;
  el.innerHTML = rows
    .map((r, i) => {
      const val = valueFn(r);
      const label = labelFn(r);
      const plainLabel = label
        .replace(/<[^>]*>/g, "")
        .replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/&amp;/g, "&");
      return rankedRow({
        rank: i + 1,
        label,
        title: plainLabel,
        value: `${fmt(val)}${extraFn(r)}`,
        width: (val / max) * 100,
        peak: i === 0,
      });
    })
    .join("");
}

function timeAgo(iso) {
  if (!iso) return "";
  const m = Math.round(
    (Date.now() - new Date(iso.replace(" UTC", "Z").replace(" ", "T"))) / 60000,
  );
  if (m < 60) return `${m} menit lalu`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} jam lalu`;
  const d = Math.round(h / 24);
  if (d < 30) return `${d} hari lalu`;
  const mo = Math.round(d / 30);
  if (mo < 12) return `${mo} bulan lalu`;
  const y = Math.round(mo / 12);
  return `${y} tahun lalu`;
}

function delta(now, prev) {
  if (prev == null || !prev) return "";
  const p = Math.round(((now - prev) / prev) * 100);
  const cls = p > 0 ? "up" : p < 0 ? "down" : "";
  return `<span class="d ${cls}">${p > 0 ? "+" : ""}${p}% vs kemarin</span>`;
}

const useSample = new URLSearchParams(location.search).has("sample");
// Halaman contoh (?sample=1) adalah duplikat halaman utama: jangan indeks
if (useSample) {
  const robotsMeta = document.querySelector('meta[name="robots"]');
  if (robotsMeta) robotsMeta.content = "noindex, follow";
}
const primary = useSample ? "sample.data.json" : "data.json";
const backup = useSample ? "data.json" : "sample.data.json";

fetch(primary + "?" + Date.now())
  .then((r) => {
    if (!r.ok) throw new Error("not ok");
    return r.json();
  })
  .catch(() =>
    fetch(backup + "?" + Date.now()).then((r) => {
      if (!r.ok) throw new Error("not ok");
      return r.json();
    }),
  )
  .then((d) => {
    // Normalisasi skema sekali di awal: data lama/parsial tidak boleh membatalkan seluruh render
    d.window ??= {};
    d.summary ??= {};
    d.actions ??= {};
    for (const k of ["create", "modify", "delete"]) d.actions[k] ??= { total: 0 };
    d.trend ??= {};
    d.trend.previous ??= {};
    d.trend.daily ??= [];
    d.top_contributors ??= [];
    d.top_provinces ??= [];
    d.top_regencies ??= [];
    d.top_tags ??= [];
    d.top_editors ??= [];
    d.hashtags ??= [];
    d.hours_wib ??= [];
    d.map_points ??= [];
    d.new_mappers ??= { count: 0, definition_days: 30, list: [] };
    d.new_mappers.list ??= [];
    d.new_mappers.definition_days ??= 30;
    d.discussions ??= { changesets_with_comments: 0, total_comments: 0, list: [] };
    d.discussions.list ??= [];
    d.organised_editing ??= [];
    if (d.forum) d.forum.topics ??= [];
    if (d.notes) {
      d.notes.opened_list ??= [];
      d.notes.closed_list ??= [];
    }
    if (d.tasking_manager) d.tasking_manager.projects ??= [];
    if (d.osmose) {
      d.osmose.top_new ??= [];
      d.osmose.top_open ??= [];
    }
    const winStart = fmtDateTime(d.window.start);
    const winEnd = fmtDateTime(d.window.end);
    const winText =
      winStart && winEnd ? `${winStart} – ${winEnd}` : "Jendela 24 jam terakhir";
    $("meta").innerHTML =
      `<span>${esc(winText)}</span>` +
      `<span class="meta-live">diperbarui ${timeAgo(d.generated_at)}</span>`;
    if (d.sample)
      $("banner").innerHTML =
        '<div class="banner">Data contoh — data asli muncul setelah GitHub Actions berjalan</div>';

    // --- KPI + tren ---------------------------------------------------------
    const a = d.actions;
    const sum = d.summary;
    const prev = d.trend.previous || {};
    const nmCount = d.new_mappers.count;
    $("kpis").innerHTML = [
      kpi(fmt(sum.contributors), "kontributor aktif", delta(sum.contributors, prev.contributors)),
      kpi(fmt(sum.changesets), "changeset", delta(sum.changesets, prev.changesets)),
      kpi(fmt(a.create.total), "dibuat", delta(a.create.total, prev.create)),
      kpi(fmt(a.modify.total), "diubah", delta(a.modify.total, prev.modify)),
      kpi(fmt(a.delete.total), "dihapus", delta(a.delete.total, prev.delete)),
      kpi(fmt(nmCount), "mapper baru", delta(nmCount, prev.new_mappers)),
      kpi(d.notes ? fmt(d.notes.opened) : "–", "catatan peta baru"),
      kpi(d.forum ? fmt(d.forum.active_topics) : "–", "topik forum aktif"),
    ].join("");

    // --- peta ---------------------------------------------------------------
    if (window.L && d.map_points.length) {
      const initialView = { center: [-2.5, 118], zoom: 5 };
      const map = L.map("map", { scrollWheelZoom: false }).setView(
        initialView.center,
        initialView.zoom,
      );
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 18,
        attribution:
          '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">kontributor OpenStreetMap</a>',
      }).addTo(map);

      let lastZoomTime = 0;
      const ZOOM_COOLDOWN = 200;
      const container = map.getContainer();

      const toast = document.createElement("div");
      toast.className = "map-toast";
      toast.textContent = "Tekan Shift + Scroll untuk zoom";
      container.appendChild(toast);

      let toastTimer = null;
      let lastWheelTime = 0;
      let wheelAccum = 0;
      let toastShownThisGesture = false;
      let shiftZoomDone = false;

      const hideToast = () => {
        toast.classList.remove("show");
        clearTimeout(toastTimer);
        toastTimer = null;
      };

      const showToast = () => {
        if (shiftZoomDone) return;
        toast.classList.add("show");
        clearTimeout(toastTimer);
        toastTimer = setTimeout(hideToast, 3500);
      };

      container.addEventListener(
        "wheel",
        (e) => {
          const now = Date.now();
          if (e.shiftKey) {
            hideToast();
          } else {
            if (now - lastWheelTime > 500) {
              wheelAccum = 0;
              toastShownThisGesture = false;
            }
            const factor = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 400 : 1;
            wheelAccum += Math.abs(e.deltaY || e.deltaX || 0) * factor;
            if (!toastShownThisGesture && wheelAccum >= 50) {
              toastShownThisGesture = true;
              showToast();
            }
          }
          lastWheelTime = now;

          if (!e.shiftKey) return;
          const delta = e.deltaY || e.deltaX;
          if (delta === 0) return;
          if (now - lastZoomTime < ZOOM_COOLDOWN) {
            e.preventDefault();
            e.stopPropagation();
            return;
          }
          lastZoomTime = now;
          e.preventDefault();
          e.stopPropagation();
          shiftZoomDone = true;
          if (delta < 0) map.zoomIn();
          else map.zoomOut();
        },
        { passive: false },
      );

      container.addEventListener("mousedown", (e) => {
        if (e.shiftKey && e.button === 1) {
          hideToast();
          e.preventDefault();
          map.setView(initialView.center, initialView.zoom, { animate: true });
        }
      });

      const css = getComputedStyle(document.documentElement);
      const col = css.getPropertyValue("--color-primary").trim();
      d.map_points.forEach(([lat, lon, n, id, user]) => {
        const radius = Math.min(4 + Math.sqrt(n) / 3, 22);
        L.circleMarker([lat, lon], {
          radius,
          color: col,
          weight: 1.5,
          fillColor: col,
          fillOpacity: 0.25,
        })
          .bindPopup(
            `<a href="${osmCs(id)}" target="_blank" rel="noopener">Changeset #${id}</a><br>${esc(user)} · ${fmt(n)} perubahan`,
          )
          .addTo(map);
      });
    } else {
      $("map").innerHTML = empty(
        window.L ? "Belum ada data sebaran edit" : "Peta tidak bisa dimuat",
      );
    }

    // --- aktivitas ----------------------------------------------------------
    const topContributors = d.top_contributors;
    const topContributorsMax =
      Math.max(...topContributors.map((x) => x.changes)) || 1;
    renderWithLoadMore("users", topContributors, (r, i) => {
      const userName = esc(r.user);
      return rankedRow({
        rank: i + 1,
        label: `<a href="${osmUser(r.user)}" target="_blank" rel="noopener" title="${userName}">${userName}</a>${r.new_mapper ? '<span class="tag">baru</span>' : ""}`,
        title: r.user,
        value: `${fmt(r.changes)} <small>· ${r.changesets} cs</small>`,
        width: (r.changes / topContributorsMax) * 100,
        peak: i === 0,
      });
    });

    const topProvinces = d.top_provinces;
    const topProvincesMax =
      Math.max(...topProvinces.map((x) => x.changes)) || 1;
    renderWithLoadMore("provs", topProvinces, (r, i) => {
      const provName = esc(provID(r.province));
      return rankedRow({
        rank: i + 1,
        label: provName,
        title: provID(r.province),
        value: `${fmt(r.changes)} <small>· ${r.users} org</small>`,
        width: (r.changes / topProvincesMax) * 100,
        peak: i === 0,
      });
    });

    const topRegencies = d.top_regencies;
    const topRegenciesMax =
      Math.max(...topRegencies.map((x) => x.changes)) || 1;
    renderWithLoadMore("regs", topRegencies, (r, i) => {
      return rankedRow({
        rank: i + 1,
        label: esc(r.regency),
        title: r.province ? `${r.regency} · ${provID(r.province)}` : r.regency,
        value: `${fmt(r.changes)} <small>· ${r.users} org</small>`,
        width: (r.changes / topRegenciesMax) * 100,
        peak: i === 0,
      });
    });

    const hrs = d.hours_wib;
    const hmax = Math.max(...hrs, 1);
    const busiest = hrs.indexOf(Math.max(...hrs));
    const hoursLabel = `Grafik bar perubahan per jam (WIB). Puncak pukul ${fmtHour(busiest)} dengan ${fmt(hrs[busiest] ?? 0)} perubahan. Total ${fmt(hrs.reduce((a, v) => a + v, 0))} perubahan dalam 24 jam.`;
    $("hours").innerHTML = hrs.length
      ? `
    <div class="hours" role="img" aria-label="${hoursLabel}">${hrs.map((v, i) => `<i class="${i === busiest ? "peak" : ""}" title="${fmtHour(i)}: ${fmt(v)} perubahan" style="height:${((v / hmax) * 100).toFixed(1)}%"></i>`).join("")}</div>
    <div class="hours-lbl">${hrs.map((_, i) => `<span>${i % 3 === 0 ? i : ""}</span>`).join("")}</div>
    <p class="sub hours-note">Paling sibuk sekitar pukul ${fmtHour(busiest)}</p>`
      : empty("Belum ada data");

    const t = d.trend;
    const dayKey = (s) => {
      const parts = new Intl.DateTimeFormat("en-US", {
        timeZone: "Asia/Jakarta",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).formatToParts(new Date(s));
      const get = (type) => parts.find((p) => p.type === type).value;
      return `${get("year")}-${get("month")}-${get("day")}`;
    };
    const realSorted = [...t.daily]
      .sort((a, b) => a.time.localeCompare(b.time))
      .filter((x) => x.changes != null);
    const slots = [];
    if (realSorted.length) {
      const byDay = new Map(realSorted.map((x) => [dayKey(x.time), x]));
      const anchorTime = new Date(realSorted.at(-1).time);
      for (let i = 6; i >= 0; i--) {
        const slotDate = new Date(anchorTime.getTime() - i * 86400000);
        slots.push(
          byDay.get(dayKey(slotDate.toISOString())) ?? {
            time: slotDate.toISOString().replace(/\.\d+Z$/, "Z"),
            contributors: null,
            changesets: null,
            changes: null,
            create: null,
            modify: null,
            delete: null,
          },
        );
      }
    }
    const realDays = slots.filter((x) => x.changes != null);

    if (realDays.length) {
      const segOf = (x) => [
        { cls: "seg-new", v: x.create ?? 0 },
        { cls: "seg-mod", v: x.modify ?? 0 },
        { cls: "seg-del", v: x.delete ?? 0 },
      ];
      const dmax = Math.max(
        ...slots.map((x) => segOf(x).reduce((a, s) => a + s.v, 0)),
        1,
      );
      const peakDay = realDays.reduce(
        (a, x) => (x.changes > a.changes ? x : a),
        realDays[0],
      );
      const missingCount = slots.length - realDays.length;
      const missingNote = missingCount ? ` ${missingCount} hari tidak ada data.` : "";
      const trendLabel = `Grafik bar tumpuk perubahan harian, ${fmtDayMonth(slots[0].time)} sampai ${fmtDayMonth(slots.at(-1).time)}. Tertinggi ${fmtDayMonth(peakDay.time)}: ${fmt(peakDay.changes)} perubahan dari ${fmt(peakDay.contributors)} kontributor.${missingNote}`;
      $("trend").innerHTML =
        `<div class="daily-legend top"><span><i class="sw seg-new"></i>Dibuat</span><span><i class="sw seg-mod"></i>Diubah</span><span><i class="sw seg-del"></i>Dihapus</span></div>` +
        `        <div class="daily" role="img" aria-label="${trendLabel}">${slots
          .map((x) => {
            const date = fmtDayMonth(x.time);
            const title = x.changes == null
              ? `${fmtDateTime(x.time)}: tidak ada data`
              : `${fmtDateTime(x.time)}: ${fmt(x.changes)} perubahan · ${fmt(x.create)} dibuat · ${fmt(x.modify)} diubah · ${fmt(x.delete)} dihapus · ${fmt(x.contributors)} kontributor`;
            const stack = [...segOf(x)]
              .reverse()
              .filter((s) => s.v > 0)
              .map(
                (s) =>
                  `<i class="${s.cls}" style="flex:${(s.v / dmax).toFixed(3)} 1 0"></i>`,
              )
              .join("");
            return `<div class="daily-col" title="${title}"><div class="daily-stack">${stack}</div><small>${date}</small></div>`;
          })
          .join("")}</div>` +
        `<p class="sub hours-note">Paling tinggi: ${fmtDayMonth(peakDay.time)} · ${fmt(peakDay.changes)} perubahan · ${fmt(peakDay.contributors)} kontributor</p>`;
    } else {
      $("trend").innerHTML = empty(
        `Belum ada data tren. Riwayat mulai dicatat ${t.first_record ? fmtDateTime(t.first_record) : "hari ini"}.`,
      );
    }

    const objectsEl = $("objects");
    if (objectsEl) objectsEl.innerHTML = objectsHTML(a);

    bars(
      $("tags"),
      d.top_tags.slice(0, 10),
      (r) => `<code>${esc(r.tag)}</code>`,
      (r) => r.count,
    );
    bars(
      $("editors"),
      d.top_editors.slice(0, 8),
      (r) => esc(r.editor),
      (r) => r.changesets,
    );
    bars(
      $("hashtags"),
      d.hashtags.slice(0, 10),
      (r) =>
        `<a href="${osmchaHashtag(r.tag)}" target="_blank" rel="noopener" title="${esc(r.tag)}"><code>${esc(r.tag)}</code></a>`,
      (r) => r.changesets,
      () => " cs",
    );

    const tm = d.tasking_manager;
    if (!tm) {
      $("tm").innerHTML = empty(
        "Tasking Manager tidak bisa dihubungi saat pembaruan terakhir",
      );
    } else {
      $("tm-sub").textContent =
        `${fmt(tm.active_24h)} proyek ada aktivitas dalam 24 jam terakhir`;
      $("tm").innerHTML = tm.projects.length
        ? tm.projects
            .slice(0, 8)
            .map((p, i) => {
              const projectName = esc(p.name);
              const orgName = esc(p.organisation || "");
              const mappedPct = p.mapped ?? "?";
              const validatedPct = p.validated ?? "?";
              return infoRow(
                i + 1,
                `<a href="${p.url}" target="_blank" rel="noopener" title="${projectName}">${projectName}</a>${p.active_24h ? '<span class="tag">aktif</span>' : ""}<br><small class="sub" title="${orgName} · ${mappedPct}% dipetakan · ${validatedPct}% divalidasi">${orgName} · ${mappedPct}% dipetakan · ${validatedPct}% divalidasi</small>`,
                `<span class="num"><small>${timeAgo(p.last_updated)}</small></span>`,
              );
            })
            .join("")
        : empty("Tidak ada proyek aktif");
    }

    // --- komunitas ----------------------------------------------------------
    const nm = d.new_mappers;
    const nmList = nm.list;
    $("nm-sub").textContent =
      `${fmt(nm.count)} akun yang dibuat dalam ${nm.definition_days} hari terakhir mengedit di Indonesia. Kirim pesan sambutan lewat tombol di samping namanya.`;
    if (nmList.length) {
      renderWithLoadMore("newmappers", nmList, (u, i) => {
        const userName = esc(u.name);
        const meta = [
          `akun dibuat ${fmtDateTime(u.account_created)}`,
        ];
        const metaPlain = [...meta];
        if (u.changes_24h != null) {
          const t = `${fmt(u.changes_24h)} perubahan`;
          meta.push(t);
          metaPlain.push(t);
        }
        if (u.province) {
          meta.push(`di ${esc(provID(u.province))}`);
          metaPlain.push(`di ${provID(u.province)}`);
        }
        return infoRow(
          listDot,
          `<a href="${osmUser(u.name)}" target="_blank" rel="noopener" title="${userName}">${userName}</a><small class="sub" title="${esc(metaPlain.join(" · "))}">${meta.join(" · ")}</small>`,
          btnLink(osmMsg(u.name), "message-circle", "Sapa"),
        );
      });
    } else {
      $("newmappers").innerHTML = empty(
        "Tidak ada mapper baru dalam 24 jam terakhir",
      );
    }

    const ds = d.discussions;
    const dsList = ds.list;
    const discPrefix = `${bigStat(fmt(ds.changesets_with_comments))}<p class="sub">${fmt(ds.total_comments)} komentar</p>`;
    if (dsList.length) {
      renderWithLoadMore(
        "disc",
        dsList,
        (c, i) => {
          const commentText = esc(c.comment);
          return infoRow(
            c.comments,
            `<a href="${osmCs(c.id)}" target="_blank" rel="noopener">#${c.id}</a> · ${esc(c.user)}<br><small class="sub" title="${commentText}">${commentText}</small>`,
            `<span class="num"><small>${esc(provID(c.province))}</small></span>`,
          );
        },
        10,
        discPrefix,
      );
    } else {
      $("disc").innerHTML = discPrefix + empty("Tidak ada diskusi");
    }

    const f = d.forum;
    if (!f) {
      $("forum").innerHTML = empty(
        "Forum tidak bisa dihubungi saat pembaruan terakhir",
      );
    } else {
      $("forum-sub").innerHTML =
        `Dari <a href="${f.category_url}" target="_blank" rel="noopener">kategori Indonesia</a> dan topik lain yang menyebut Indonesia. ${fmt(f.new_topics)} topik baru.`;
      const forumPrefix = bigStat(fmt(f.active_topics));
      const topics = f.topics;
      if (topics.length) {
        renderWithLoadMore(
          "forum",
          topics,
          (t, i) => {
            const topicTitle = esc(t.title);
            return infoRow(
              t.posts_count ?? "",
              `<a href="${t.url}" target="_blank" rel="noopener" title="${topicTitle}">${topicTitle}</a>${t.new ? '<span class="tag">baru</span>' : ""}<br><small class="sub">${esc(t.source)} · terakhir oleh ${esc(t.last_poster || "?")} · ${timeAgo(t.last_posted_at)}</small>`,
              `<span class="num"><small>${fmt(t.views)} dilihat</small></span>`,
            );
          },
          10,
          forumPrefix,
        );
      } else {
        $("forum").innerHTML =
          forumPrefix + empty("Tidak ada topik aktif dalam 24 jam terakhir");
      }
    }

    if (d.organised_configured) {
      $("org-section").hidden = false;
      const orgData = d.organised_editing;
      if (orgData.length) {
        const orgMax = Math.max(...orgData.map((x) => x.changes)) || 1;
        renderWithLoadMore("org", orgData, (r, i) => {
          const teamName = esc(r.team);
          return rankedRow({
            rank: i + 1,
            label: teamName,
            title: r.team,
            value: `${fmt(r.changes)} <small>· ${r.share}% dari total</small>`,
            width: (r.changes / orgMax) * 100,
            peak: i === 0,
          });
        });
      } else {
        $("org").innerHTML = empty("Belum ada data");
      }
    }

    // --- kualitas data ------------------------------------------------------
    const rv = d.review;
    if (rv) {
      $("rev-sub").textContent =
        `Ditandai otomatis karena penghapusan besar atau akun baru dengan edit besar. Bukan berarti salah, hanya layak dilihat. ${fmt(rv.no_comment)} changeset tanpa komentar`;
      const reviewPrefix = bigStat(fmt(rv.flagged_count));
      const flagged = rv.flagged ?? [];
      if (flagged.length) {
        renderWithLoadMore(
          "review",
          flagged,
          (c, i) => {
            const commentText = esc(c.comment);
            return infoRow(
              i + 1,
              `<a href="${osmCs(c.id)}" target="_blank" rel="noopener">#${c.id}</a> · ${esc(c.user)} · ${esc(provID(c.province))}<br>${c.reasons.map((x) => `<span class="tag warn">${esc(x)}</span>`).join(" ")}<br><small class="sub" title="${commentText}">${commentText}</small>`,
              btnLink(`https://osmcha.org/changesets/${c.id}`, "external-link", "OSMCha"),
            );
          },
          10,
          reviewPrefix,
        );
      } else {
        $("review").innerHTML = reviewPrefix;
      }
    } else {
      $("review").innerHTML = empty("Belum ada data");
    }

    const no = d.notes;
    if (!no) {
      $("notes").innerHTML = empty(
        "Catatan peta tidak bisa diambil saat pembaruan terakhir",
      );
    } else {
      const notesPrefix = `<div class="pair"><div>${bigStat(fmt(no.opened))}<small>dibuka</small></div><div>${bigStat(fmt(no.closed))}<small>diselesaikan</small></div></div>`;
      const closedById = new Map(no.closed_list.map((c) => [c.id, c]));
      const openedIds = new Set(no.opened_list.map((n) => n.id));
      const notesList = no.opened_list.map((n) => {
        const c = closedById.get(n.id);
        return {
          ...n,
          closed: Boolean(n.closed || c),
          closed_by: n.closed_by ?? c?.closed_by,
          closed_at: n.closed_at ?? c?.time,
        };
      });
      for (const c of no.closed_list) {
        if (!openedIds.has(c.id)) {
          notesList.push({
            ...c,
            closed: true,
            closed_at: c.closed_at ?? c.time,
          });
        }
      }
      const ts = (iso) =>
        iso
          ? new Date(iso.replace(" UTC", "Z").replace(" ", "T")).getTime() || 0
          : 0;
      notesList.sort(
        (a, b) => ts(b.closed_at || b.time) - ts(a.closed_at || a.time),
      );
      if (notesList.length) {
        renderWithLoadMore(
          "notes",
          notesList,
          (n) => {
            const noteText = esc(n.text) || "(tanpa teks)";
            const badge = n.closed
              ? `<span class="tag success">Selesai</span>`
              : "";
            let sub = `${esc(n.by)} · ${esc(provID(n.province))} · `;
            if (!openedIds.has(n.id)) {
              sub += `diselesaikan oleh ${esc(n.closed_by || "anonim")} ${timeAgo(n.closed_at || n.time)}`;
            } else if (n.closed) {
              sub += `dibuka ${timeAgo(n.time)} · diselesaikan oleh ${esc(n.closed_by || "anonim")} ${timeAgo(n.closed_at)}`;
            } else {
              sub += timeAgo(n.time);
            }
            return infoRow(
              listDot,
              `<span class="note-line"><a class="note-text" href="${n.url}" target="_blank" rel="noopener" title="${noteText}">${noteText}</a>${badge}</span><small class="sub">${sub}</small>`,
              `<span class="num"></span>`,
            );
          },
          10,
          notesPrefix,
        );
      } else {
        $("notes").innerHTML = notesPrefix;
      }
    }

    const o = d.osmose;
    if (!o) {
      $("osmose").innerHTML = empty(
        "Osmose tidak bisa dihubungi saat pembaruan terakhir",
      );
    } else {
      const useNew = o.top_new.length > 0;
      $("osmose-sub").textContent = useNew
        ? `Bertambah paling banyak sejak ${fmtDateTime(o.compared_with)}. Total issue terbuka: ${fmt(o.total_open)}.`
        : `Jumlah issue terbuka saat ini (perbandingan 24 jam tersedia setelah situs berjalan sehari). Total: ${fmt(o.total_open)}.`;
      const osmoseData = useNew ? o.top_new : o.top_open;
      if (osmoseData.length) {
        const maxVal = Math.max(
          ...osmoseData.map((r) => (useNew ? r.change_24h : r.count)),
          1,
        );
        renderWithLoadMore("osmose", osmoseData, (r, i) => {
          const titleText = esc(r.title);
          return rankedRow({
            rank: i + 1,
            label: `${titleText}<span class="tag lvl-${r.level}">${r.level}</span>`,
            title: r.title,
            value: `${fmt(useNew ? r.change_24h : r.count)}${useNew ? ` <small>/ ${fmt(r.count)}</small>` : ""}`,
            width: ((useNew ? r.change_24h : r.count) / maxVal) * 100,
            peak: i === 0,
          });
        });
      } else {
        $("osmose").innerHTML = empty("Belum ada data");
      }
    }

    if (window.lucide) lucide.createIcons();
  })
  .catch((e) => {
    $("meta").innerHTML = `<span>Gagal memuat data</span>`;
    // Placeholder statis (untuk crawler tanpa JS) jangan tertinggal saat data gagal dimuat
    document
      .querySelectorAll(".empty")
      .forEach((el) => (el.textContent = "Data tidak bisa dimuat saat ini"));
    console.error(e);
  });
