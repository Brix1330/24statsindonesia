let kpiRendered = false;
let mapInitialized = false;
let deepLinkInteracted = false;

const scrollToSection = (id, smooth = true) => {
  if (typeof document === "undefined") return;
  const section = id ? document.getElementById(id) : null;
  if (!section) return;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const topbar = document.querySelector(".topbar");
  const offset = (topbar ? topbar.getBoundingClientRect().height : 84) + 16;
  const behavior = reduce || !smooth ? "auto" : "smooth";
  const go = () => {
    const y = section.getBoundingClientRect().top + window.scrollY - offset;
    window.scrollTo({ top: Math.max(0, y), behavior });
  };
  go();
  if (behavior === "auto" && typeof requestAnimationFrame === "function") {
    requestAnimationFrame(go);
  }
};

if (typeof document !== "undefined") {
  document.addEventListener("dragstart", (e) => {
    if (e.target.closest && e.target.closest("button, .btn, [role='button']")) {
      e.preventDefault();
    }
  });

  document.getElementById("to-top")?.addEventListener("click", () => {
    window.scrollTo(0, 0);
  });

  // Navigasi bagian: scroll-spy, deep link, status SR.
  const rail = document.getElementById("rail");
  if (rail) {
    const deepLinkTimers = [];
    const railItems = [...rail.querySelectorAll(".rail-item")];
    const sections = railItems
      .map((item) => document.getElementById(item.dataset.section))
      .filter(Boolean);
    const railStatus = document.getElementById("rail-status");
    const labelFor = (id) =>
      railItems
        .find((item) => item.dataset.section === id)
        ?.querySelector(".rail-label")
        ?.textContent?.trim() ?? id;
    const initialRailActive =
      railItems.find((item) => item.classList.contains("is-active"))?.dataset
        .section ?? null;
    let lastRailActive = initialRailActive;
    const indicator = rail.querySelector(".rail-indicator");
    const syncRailIndicator = () => {
      if (!indicator) return;
      if (!window.matchMedia("(max-width: 767.98px)").matches) {
        rail.classList.remove("has-indicator");
        return;
      }
      const active = railItems.find((item) =>
        item.classList.contains("is-active"),
      );
      if (!active) {
        rail.classList.remove("has-indicator");
        return;
      }
      const railRect = rail.getBoundingClientRect();
      const itemRect = active.getBoundingClientRect();
      const border = parseFloat(getComputedStyle(rail).borderLeftWidth) || 0;
      indicator.style.width = `${itemRect.width}px`;
      indicator.style.transform = `translateX(${
        itemRect.left - railRect.left - border
      }px)`;
      rail.classList.add("has-indicator");
    };
    const setRailActive = (id) => {
      railItems.forEach((item) => {
        const on = item.dataset.section === id;
        item.classList.toggle("is-active", on);
        if (on) item.setAttribute("aria-current", "location");
        else item.removeAttribute("aria-current");
      });
      syncRailIndicator();
      if (id !== lastRailActive) {
        lastRailActive = id;
        if (railStatus) railStatus.textContent = `Menampilkan ${labelFor(id)}`;
      }
    };
    let suppressRail = false;
    const pickRail = () => {
      if (suppressRail) return;
      if (!sections.length) return;
      const topbar = document.querySelector(".topbar");
      const offset =
        (topbar?.getBoundingClientRect().height ?? 84) +
        24 +
        Math.min(180, window.innerHeight * 0.2);
      let current = sections[0].id;
      for (const section of sections) {
        if (section.getBoundingClientRect().top <= offset) current = section.id;
      }
      const changed = current !== lastRailActive;
      setRailActive(current);
      if (changed) history.replaceState(null, "", `#${current}`);
    };
    let railTick = false;
    const onRailScroll = () => {
      if (railTick) return;
      railTick = true;
      requestAnimationFrame(() => {
        pickRail();
        railTick = false;
      });
    };
    document.addEventListener("scroll", onRailScroll, { passive: true });
    window.addEventListener("resize", onRailScroll);
    railItems.forEach((item) => {
      item.addEventListener("click", (event) => {
        const id = item.dataset.section;
        const section = document.getElementById(id);
        if (!section) return;
        event.preventDefault();
        deepLinkTimers.forEach(clearTimeout);
        deepLinkTimers.splice(0);
        const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
        suppressRail = true;
        window.setTimeout(() => {
          suppressRail = false;
          pickRail();
        }, 900);
        scrollToSection(id);
        history.replaceState(null, "", `#${id}`);
        setRailActive(id);
      });
    });
    const onHash = () => {
      deepLinkTimers.forEach(clearTimeout);
      deepLinkTimers.splice(0);
      const id = location.hash.slice(1);
      const section = id ? document.getElementById(id) : null;
      if (!section) return;
      suppressRail = true;
      window.setTimeout(() => {
        suppressRail = false;
        pickRail();
      }, 3500);
      scrollToSection(id);
      setRailActive(id);
    };
    window.addEventListener("hashchange", onHash);
    if (location.hash) onHash();
    else pickRail();
    // Saat hash dimuat, guliskan ke bagian target. Tandai interaksi pengguna
    // agar render data tidak paksa kembali ke tujuan.
    const tandaiInteraksi = () => {
      deepLinkInteracted = true;
    };
    window.addEventListener("scroll", tandaiInteraksi, {
      once: true,
      passive: true,
    });
    window.addEventListener("pointerdown", tandaiInteraksi, { once: true });
    window.addEventListener("keydown", tandaiInteraksi, { once: true });
    window.addEventListener("load", pickRail);
  }
}

const NO_COLLAPSE = new Set([
  "users",
  "provs",
  "regs",
  "top-adders",
  "top-modifiers",
  "top-deleters",
]);
const loadMoreState = new Map();
// Kartu yang belum diperluas dan melebihi batas awal, dengan jumlah baris tampil yang dihitung ulang.
const loadMoreRegistry = new Map();
let loadMoreFitQueued = false;

function renderWithLoadMore(
  containerId,
  items,
  renderFn,
  limit = 5,
  prefixHTML = "",
  expandedOverride,
) {
  const el = document.getElementById(containerId);
  if (!el) return;
  if (!items || !items.length) {
    loadMoreRegistry.delete(containerId);
    // Ganti teks placeholder di HTML (untuk crawler tanpa JS) dengan keadaan kosong asli
    el.innerHTML = prefixHTML || empty(t("empty.noData"));
    return;
  }

  const state = loadMoreState.get(containerId) || { expanded: false };
  if (NO_COLLAPSE.has(containerId)) state.expanded = true;
  loadMoreState.set(containerId, state);
  const expanded = expandedOverride ?? state.expanded;

  let reg = loadMoreRegistry.get(containerId);
  state.count ??= reg?.count;
  if (!expanded && items.length > Math.max(5, limit)) {
    reg ||= { count: state.count ?? limit };
    if (state.count != null) reg.count = state.count;
    reg.items = items;
    reg.renderFn = renderFn;
    reg.limit = limit;
    reg.prefixHTML = prefixHTML;
    state.count = reg.count;
    loadMoreRegistry.set(containerId, reg);
  } else {
    if (reg) state.count = reg.count;
    loadMoreRegistry.delete(containerId);
    reg = null;
  }

  const collapsedCount = expanded
    ? items.length
    : Math.min(items.length, reg?.count ?? limit);
  const toShow = items.slice(0, collapsedCount);
  const rowsHTML = toShow.map((item, i) => renderFn(item, i)).join("");
  el.innerHTML = prefixHTML + rowsHTML;

  if (
    !NO_COLLAPSE.has(containerId) &&
    (expanded || items.length > collapsedCount)
  ) {
    const wrap = document.createElement("div");
    wrap.className = "load-more-wrap";
    const btn = document.createElement("button");
    btn.className = "btn load-more-btn";
    btn.draggable = false;
    btn.dataset.loadMoreId = containerId;
    btn.setAttribute("aria-expanded", String(expanded));
    const iconName = expanded ? "chevron-up" : "chevron-down";
    const label = expanded ? t("loadMore.less") : t("loadMore.more");
    btn.innerHTML = `${icon(iconName)}${label}`;
    btn.addEventListener("click", () => {
      const prevExpanded = state.expanded;
      const nextExpanded = !prevExpanded;
      const savedNodes = el.childNodes ? [...el.childNodes] : null;
      try {
        renderWithLoadMore(
          containerId,
          items,
          renderFn,
          limit,
          prefixHTML,
          nextExpanded,
        );
      } catch (e) {
        state.expanded = prevExpanded;
        if (savedNodes && typeof el.replaceChildren === "function")
          el.replaceChildren(...savedNodes);
        console.error(e);
        return;
      }
      state.expanded = nextExpanded;
      if (!nextExpanded) {
        const section = el.closest("section");
        if (section) {
          section.scrollIntoView({ behavior: "auto", block: "start" });
        }
        queueLoadMoreFit();
        setTimeout(queueLoadMoreFit, 300);
      }
      const newBtn = el.querySelector(".load-more-btn");
      if (newBtn) newBtn.focus({ preventScroll: true });
    });
    wrap.appendChild(btn);
    el.appendChild(wrap);
  }
}

// Ukuran kartu dari rect: chrome atas + rentang baris + slot tombol + chrome bawah = sisa tinggi.
function loadMoreChrome(el) {
  const section = el.closest("section");
  if (!section) return null;
  const rows = [...el.querySelectorAll(":scope > .row")];
  if (!rows.length) return null;
  const sRect = section.getBoundingClientRect();
  const first = rows[0].getBoundingClientRect();
  const last = rows[rows.length - 1].getBoundingClientRect();
  const wrap = el.querySelector(":scope > .load-more-wrap");
  const wrapH = wrap ? wrap.getBoundingClientRect().height : 0;
  const topChrome = first.top - sRect.top;
  const rowsH = last.bottom - first.top;
  return {
    section,
    naturalH: sRect.height,
    topChrome,
    bottomChrome: Math.max(0, sRect.height - topChrome - rowsH - wrapH),
    rowsH,
    rowCount: rows.length,
    slotH: wrapH,
    btnShown: Boolean(wrap),
  };
}

// Jumlah baris muat: (tinggi target − chrome) / tinggi baris rata-rata; min 5, maks semua entri.
function loadMoreFitCount(chrome, targetH, total) {
  if (!(chrome.rowCount > 0) || !(chrome.rowsH > 0)) return null;
  const avg = chrome.rowsH / chrome.rowCount;
  const room = targetH - chrome.topChrome - chrome.slotH - chrome.bottomChrome;
  if (!(room > 0)) return 5;
  const fit = Math.floor(room / avg);
  return Math.max(5, Math.min(total, fit));
}

function applyLoadMoreFit() {
  if (!loadMoreRegistry.size) return;
  // Kelompokkan kartu terdaftar menurut baris grid-nya (offsetTop yang sama).
  const groups = new Map();
  const entries = [...loadMoreRegistry]
    .map(([id, reg]) => {
      const el = document.getElementById(id);
      if (!el || !(reg.items?.length > Math.max(5, reg.limit))) return null;
      const chrome = loadMoreChrome(el);
      if (!chrome) return null;
      return { id, el, reg, chrome };
    })
    .filter(Boolean);
  for (const e of entries) {
    const parent = e.chrome.section.parentElement;
    if (!parent) continue;
    const key = `${parent.className}|${e.chrome.section.offsetTop}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(e);
  }
  for (const group of groups.values()) {
    const parent = group[0].chrome.section.parentElement;
    // Tinggi isi asli tiap kartu di baris: grid merenggangkan semua kartu
    // setinggi barisnya, jadi offsetHeight bukan ukuran isi. Turunkan
    // sementara dengan align-self: start, ukur, lalu pulihkan — berlaku
    // juga untuk kartu kosong dan kartu tanpa baris .row.
    const siblings = [...parent.children].filter(
      (sib) => sib instanceof HTMLElement && !sib.hidden,
    );
    const saved = siblings.map((sib) => sib.style.alignSelf);
    for (const sib of siblings) sib.style.alignSelf = "start";
    void parent.offsetHeight; // paksa reflow sebelum membaca tinggi
    const naturals = new Map(
      siblings.map((sib) => [sib, sib.getBoundingClientRect().height]),
    );
    // Ukur ulang chrome dengan align-self: start agar bottomChrome menangkap padding dalam-kartu, bukan spasi putih dari peregangan grid.
    for (const e of group) {
      const chrome = loadMoreChrome(e.el);
      if (chrome) e.chrome = chrome;
    }
    siblings.forEach((sib, i) => {
      if (saved[i]) sib.style.alignSelf = saved[i];
      else sib.style.removeProperty("align-self");
    });
    // Kartu yang diperluas tidak dihitung (tinggi belum final).
    const isExpanded = (sib) =>
      [...sib.querySelectorAll("[data-load-more-id]")].some(
        (b) => loadMoreState.get(b.dataset.loadMoreId)?.expanded,
      );
    // Target: tinggi isi teringgi di baris grid (bukan kartu yang diperluas,
    // yang tingginya belum final). Semua kartu di baris ini diisi ke target
    // yang sama dalam satu lewak — tidak ada loop konvergen, jadi tidak ada
    // forced reflow berulang yang lambatkan browser.
    let target = 0;
    for (const sib of siblings) {
      if (isExpanded(sib)) continue;
      target = Math.max(target, naturals.get(sib) ?? 0);
    }
    if (!(target > 0)) continue;
    for (const e of group) {
      const next = loadMoreFitCount(e.chrome, target, e.reg.items.length);
      if (next == null || next <= e.reg.count) continue;
      const state = loadMoreState.get(e.id);
      if (state) state.count = next; // agar renderWithLoadMore tidak menurunkan kembali ke 5
      const focusId = document.activeElement?.dataset?.loadMoreId;
      e.reg.count = next;
      renderWithLoadMore(
        e.id,
        e.reg.items,
        e.reg.renderFn,
        e.reg.limit,
        e.reg.prefixHTML,
      );
      if (focusId === e.id) {
        e.el.querySelector(".load-more-btn")?.focus({ preventScroll: true });
      }
    }
  }
}

function queueLoadMoreFit() {
  if (loadMoreFitQueued || !loadMoreRegistry.size) return;
  loadMoreFitQueued = true;
  const run = () => {
    loadMoreFitQueued = false;
    applyLoadMoreFit();
  };
  // Dua frame berturut-turut: layout sesudah resize/font baru stabil pada
  // frame kedua, sehingga pengukuran tidak membaca tinggi transien.
  if (typeof requestAnimationFrame === "function") {
    requestAnimationFrame(() => requestAnimationFrame(run));
  } else run();
}

if (typeof addEventListener === "function")
  addEventListener("resize", queueLoadMoreFit);
if (typeof document !== "undefined" && document.fonts?.ready)
  document.fonts.ready.then(queueLoadMoreFit);

const i18nLang = () => {
  try {
    return typeof window !== "undefined" && window.i18n
      ? window.i18n.getLang()
      : "id";
  } catch {
    return "id";
  }
};
// Wrapper t() yang tetap berfungsi di Node/tes tanpa window.i18n.
// Katalog Indonesia minimal untuk fallback; browser memakai i18n.js penuh.
const t = (key, params) => {
  if (typeof window !== "undefined" && window.i18n)
    return window.i18n.t(key, params);
  const FALLBACK = {
    "delta.zeroPct": "0% vs kemarin",
    "delta.plusNew": "+{{n}} baru",
    "delta.pctVsYesterday": "{{p}}% vs kemarin",
    "delta.up": "Naik {{diff}} posisi dari peringkat {{prev}}",
    "delta.down": "Turun {{diff}} posisi dari peringkat {{prev}}",
    "delta.equal": "Tetap di peringkat {{rank}}",
    "time.justNow": "baru saja",
    "time.minutesAgo": "{{m}} menit lalu",
    "time.hoursAgo": "{{h}} jam lalu",
    "time.daysAgo": "{{d}} hari lalu",
    "time.monthsAgo": "{{mo}} bulan lalu",
    "time.yearsAgo": "{{y}} tahun lalu",
  };
  let str = FALLBACK[key] ?? key;
  if (params)
    str = str.replace(/\{\{(\w+)\}\}/g, (_, k) =>
      String(params[k] ?? `{{${k}}}`),
    );
  return str;
};
const fmt = (n) =>
  (n ?? 0).toLocaleString(i18nLang() === "en" ? "en-US" : "id-ID");
const changesLabel = (n) =>
  Number(n) === 1 ? t("unit.oneChange") : t("unit.changes", { n: fmt(n) });
const usersLabel = (n) =>
  Number(n) === 1 ? t("unit.oneUser") : t("unit.users", { n: fmt(n) });
// Payload parsial: tak hingga/bukan angka → 0; bukan array → [].
const num = (v) => {
  if (typeof v === "string" && v.trim() !== "") {
    const n = Number(v);
    return Number.isFinite(n) ? n : 0;
  }
  return Number.isFinite(v) ? v : 0;
};
// Skalar opsional: tak numerik → null (tampil "–"), bukan 0 palsu.
const numOrNull = (v) => {
  if (v == null) return null;
  if (typeof v === "string" && v.trim() === "") return null;
  const n = typeof v === "string" ? Number(v) : v;
  return Number.isFinite(n) ? n : null;
};
const fmtOrDash = (v) => (v == null ? "–" : fmt(v));
const safeUrl = (u) => {
  if (typeof u !== "string") return "#";
  const t = u.trim();
  // Tolak kontrol sebelum parsing (hindari injeksi skema lewat newline/tab).
  if (/[\u0000-\u001f\u007f-\u009f]/.test(t)) return "#";
  let parsed;
  try {
    parsed = new URL(t);
  } catch {
    return "#";
  }
  // Hanya skema https dipercayai.
  return parsed.protocol === "https:" ? t : "#";
};
const arr = (v) => (Array.isArray(v) ? v : []);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
// Format waktu baku: locale-aware, zona Asia/Jakarta.
function makeDtfWIB(lang) {
  return new Intl.DateTimeFormat(lang === "en" ? "en-US" : "id-ID", {
    timeZone: "Asia/Jakarta",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: lang === "en" ? "h12" : "h23",
  });
}
const dtfWIB = makeDtfWIB(i18nLang());
const partsWIB = (iso) => {
  if (typeof iso !== "string") return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? null
    : Object.fromEntries(dtfWIB.formatToParts(d).map((p) => [p.type, p.value]));
};
const fmtDateTime = (iso) => {
  const p = partsWIB(iso);
  if (!p) return "";
  if (i18nLang() === "en") {
    return `${p.month}/${p.day}/${p.year} ${p.hour}:${p.minute} ${p.dayPeriod || ""} WIB`;
  }
  return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute} WIB`;
};
// Label sumbu tren: versi pendek untuk kolom sempit.
const fmtDayMonth = (iso) => {
  const p = partsWIB(iso);
  if (!p) return "";
  if (i18nLang() === "en") {
    return `${p.month}/${p.day}`;
  }
  return `${p.day}/${p.month}`;
};
// Label jendela topbar: awal pendek, akhir penuh.
const fmtWindow = (startIso, endIso) => {
  const s = partsWIB(startIso);
  const e = partsWIB(endIso);
  return s && e
    ? i18nLang() === "en"
      ? `${s.month}/${s.day} – ${e.month}/${e.day} ${e.hour}:${e.minute} ${e.dayPeriod || ""} WIB`
      : `${s.day}/${s.month} – ${e.day}/${e.month} ${e.hour}:${e.minute} WIB`
    : "";
};
const fmtHour = (h) => `${String(h).padStart(2, "0")}:00 WIB`;
const PROVINCE_ID = {
  Aceh: "Aceh",
  Bali: "Bali",
  "Bangka-Belitung Islands": "Kepulauan Bangka Belitung",
  Banten: "Banten",
  Bengkulu: "Bengkulu",
  "Central Java": "Jawa Tengah",
  "Central Kalimantan": "Kalimantan Tengah",
  "Central Sulawesi": "Sulawesi Tengah",
  "East Java": "Jawa Timur",
  "East Kalimantan": "Kalimantan Timur",
  "East Nusa Tenggara": "Nusa Tenggara Timur",
  Gorontalo: "Gorontalo",
  "Jakarta Special Capital Region": "DKI Jakarta",
  Jambi: "Jambi",
  Lampung: "Lampung",
  Maluku: "Maluku",
  "North Kalimantan": "Kalimantan Utara",
  "North Maluku": "Maluku Utara",
  "North Sulawesi": "Sulawesi Utara",
  "North Sumatra": "Sumatera Utara",
  Papua: "Papua",
  "Riau Islands": "Kepulauan Riau",
  Riau: "Riau",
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
const osmCs = (id) =>
  `https://www.openstreetmap.org/changeset/${encodeURIComponent(String(id))}`;
const osmchaHashtag = (tag) =>
  `https://osmcha.org/?filters=${encodeURIComponent(JSON.stringify({ comment: [{ label: tag, value: tag }] }))}`;
const $ = (id) => document.getElementById(id);
const empty = (t) => `<p class="empty">${esc(t)}</p>`;
// Inline SVG ikon: hindari runtime CDN.
const ICON_PATHS = {
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  "arrow-up": '<path d="m5 12 7-7 7 7"/><path d="M12 19V5"/>',
  "chevron-down":
    '<path d="M18 9.00005C18 9.00005 13.5811 15 12 15C10.4188 15 6 9 6 9"/>',
  "chevron-up":
    '<path d="M18 15C18 15 13.5811 9.00001 12 9C10.4188 8.99999 6 15 6 15"/>',
  "message-circle":
    '<path d="M8.87038 6.13264L14.7327 4.19538C18.033 3.10476 19.6831 2.55945 20.5579 3.43426C21.4327 4.30907 20.8874 5.95922 19.7968 9.25953L17.8595 15.1218C16.6236 18.8619 16.0056 20.7319 14.8796 20.9603C14.6411 21.0087 14.3955 21.0129 14.1549 20.9727C13.019 20.7832 12.3132 18.9359 10.9016 15.2413C10.6328 14.5376 10.4983 14.1858 10.2574 13.9127C10.2018 13.8497 10.1424 13.7903 10.0795 13.7348C9.80638 13.4938 9.45455 13.3594 8.75089 13.0906C5.05627 11.679 3.20896 10.9732 3.01945 9.83727C2.97931 9.59669 2.98353 9.35108 3.03189 9.11259C3.26025 7.98657 5.13029 7.36859 8.87038 6.13264Z"/><path d="M12.8008 11.1865L15.498 8.48926"/>',
  "external-link":
    '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
};
const icon = (name) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" class="icon" aria-hidden="true">${ICON_PATHS[name] || ""}</svg>`;
const listDot = `<span class="list-dot" aria-hidden="true"></span>`;
const tag = (text, variant = "") => {
  if (text == null || String(text) === "") return "";
  const cls = String(variant ?? "")
    .split(/\s+/)
    .map((t) => t.replace(/[^A-Za-z0-9_-]/g, ""))
    .filter(Boolean)
    .join(" ");
  return `<span class="tag${cls ? ` ${cls}` : ""}">${esc(text)}</span>`;
};

// Nilai numerik kecil + sublabel baris.
const numVal = (inner) => `<span class="num">${inner}</span>`;
const numSmall = (text) => numVal(`<small>${text}</small>`);
const subText = (inner, title) =>
  `<small class="sub"${title != null ? ` title="${esc(title)}"` : ""}>${inner}</small>`;
// Legenda aksi Created/Changed/Deleted.
function actionLegend(extraClass = "") {
  return `<div class="daily-legend${extraClass ? ` ${extraClass}` : ""}"><span><i class="sw act-create"></i>${t("action.create")}</span><span><i class="sw act-change"></i>${t("action.change")}</span><span><i class="sw act-delete"></i>${t("action.delete")}</span></div>`;
}
// Maksimum lebar bar (pembagi >= 1).
const max1 = (values) => Math.max(...values, 1);
// Gagalkan render bagian: log, tampilkan keadaan kosong.
function fail(id, textKey, prefix = "", err) {
  console.error(err ?? new Error(t("fail.renderFailed", { id })));
  const node = $(id);
  if (!node) {
    console.warn("fail: missing container", id);
    return;
  }
  node.innerHTML = prefix + empty(t(textKey));
}

// Indikator naik/turun peringkat versus data run sebelumnya.
// Posisi 1 adalah terbaik: nilai sekarang < sebelumnya = naik (▲, hijau),
// nilai sekarang > sebelumnya = turun (▼, merah). Tidak berubah dan entri
// baru (belum ada data sebelumnya) tidak menunjukkan apa-apa.
function rankDelta(prevRank, rank, stabil = false) {
  if (prevRank == null || !Number.isFinite(prevRank)) return "";
  if (!Number.isFinite(rank) || rank < 1) return "";
  const selisih = prevRank - rank; // positif = naik (peringkat membaik)
  if (selisih > 0)
    return `<span class="rank-delta up" aria-hidden="true" title="${t("delta.up", { diff: selisih, prev: prevRank })}">▲</span>`;
  if (selisih < 0)
    return `<span class="rank-delta down" aria-hidden="true" title="${t("delta.down", { diff: -selisih, prev: prevRank })}">▼</span>`;
  // tidak berubah: tunjukkan "=" hanya jika sudah diam run sebelumnya pula
  if (stabil)
    return `<span class="rank-delta equal" aria-hidden="true" title="${t("delta.equal", { rank })}">=</span>`;
  return "";
}

// rankedRow: label/value sudah di-esc pemanggil; hanya title di-esc di sini.
function rankedRow({
  rank,
  label,
  title,
  value,
  width,
  peak = false,
  prevRank,
  stabil,
}) {
  const w = Number.isFinite(width) ? Math.min(100, Math.max(0, width)) : 0;
  const delta = rankDelta(prevRank, rank, stabil);
  return `<div class="row"><span class="rank">${rank}${delta}</span><div class="truncate"><span class="ellipsis" title="${esc(title)}">${label}</span><div class="track"><i class="${peak ? "peak" : ""}" style="width:${w.toFixed(1)}%"></i></div></div><span class="num">${value}</span></div>`;
}

function infoRow(rank, label, trailing) {
  const rankHTML = rank === listDot ? rank : esc(rank);
  return `<div class="row"><span class="rank">${rankHTML}</span><span class="truncate">${label}</span>${trailing}</div>`;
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
  if (!types.some((r) => r.create + r.modify + r.delete > 0))
    return empty(t("empty.noData"));
  const pct = (v, t) => {
    const p = ((v / t) * 100).toFixed(1);
    return i18nLang() === "en" ? p : p.replace(".", ",");
  };
  const lang = i18nLang();
  const objLabel = t("unit.objLabel");
  const objZero = t("unit.objects", { n: 0 });
  const objMetaZero = `${t("action.create")} ${t("unit.dash")} · ${t("action.change")} ${t("unit.dash")} · ${t("action.delete")} ${t("unit.dash")}`;
  const legend = actionLegend("obj-legend");
  const body = types
    .map((r) => {
      const total = r.create + r.modify + r.delete;
      if (!total)
        return `<div class="obj-row"><p class="obj-action">${r.label} · ${objZero}</p><div class="obj-bar" aria-hidden="true"></div><p class="obj-meta">${objMetaZero}</p></div>`;
      return `<div class="obj-row"><p class="obj-action">${r.label} · ${fmt(total)} ${objLabel}</p><div class="obj-bar" aria-hidden="true"><i class="act-create" style="width:${((r.create / total) * 100).toFixed(1)}%"></i><i class="act-change" style="width:${((r.modify / total) * 100).toFixed(1)}%"></i><i class="act-delete" style="width:${((r.delete / total) * 100).toFixed(1)}%"></i></div><p class="obj-meta">${t("action.create", {})} ${pct(r.create, total)} · ${t("action.change", {})} ${pct(r.modify, total)} · ${t("action.delete", {})} ${pct(r.delete, total)}</p></div>`;
    })
    .join("");
  return legend + body;
}

function bigStat(value) {
  return `<div class="stat">${value}</div>`;
}

function extLink(href, inner, { title, cls, tabIndex } = {}) {
  return `<a href="${esc(safeUrl(href))}" target="_blank" rel="noopener"${cls ? ` class="${esc(cls)}"` : ""}${title ? ` title="${esc(title)}"` : ""}${tabIndex != null ? ` tabindex="${tabIndex}"` : ""}>${inner}</a>`;
}

function btnLink(href, iconName, label) {
  return `<a class="btn" href="${esc(safeUrl(href))}" target="_blank" rel="noopener" draggable="false">${icon(iconName)}${label}</a>`;
}

function bars(el, rows, labelFn, valueFn, extraFn = () => "") {
  if (!rows || !rows.length) {
    el.innerHTML = empty(t("empty.noData"));
    return;
  }
  const vals = rows.map((r) => num(valueFn(r)));
  const max = Math.max(...vals) || 1;
  el.innerHTML = rows
    .map((r, i) => {
      const val = vals[i];
      const label = labelFn(r);
      // plainLabel untuk title: strip tag, tanpa unescape entitas.
      const plainLabel = label.replace(/<[^>]*>/g, "");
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
  if (typeof iso !== "string") return "";
  const ts = new Date(iso.replace(" UTC", "Z").replace(" ", "T")).getTime();
  if (Number.isNaN(ts)) return "";
  const m = Math.floor((Date.now() - ts) / 60000);
  if (m < -5) return "";
  if (m < 1) return t("time.justNow");
  if (m < 60) return t("time.minutesAgo", { m });
  const h = Math.floor(m / 60);
  if (h < 24) return t("time.hoursAgo", { h });
  const d = Math.floor(h / 24);
  if (d < 30) return t("time.daysAgo", { d });
  const mo = Math.floor(d / 30);
  if (mo < 12) return t("time.monthsAgo", { mo });
  const y = Math.floor(mo / 12);
  return t("time.yearsAgo", { y });
}

function delta(now, prev, invert = false, neutral = false) {
  // prev null/undefined/tak hingga → tidak ada baseline; 0 tetap valid.
  if (prev == null || !Number.isFinite(prev)) return "";
  if (!Number.isFinite(now)) return "";
  const lang = i18nLang();
  let p, cls, teks;
  if (prev === 0) {
    if (now === 0) {
      p = 0;
      cls = "";
      teks = t("delta.zeroPct");
    } else {
      cls = now > 0 ? "up" : "down";
      teks = t("delta.plusNew", { n: fmt(now) });
    }
  } else {
    p = Math.round(((now - prev) / prev) * 100);
    cls = p > 0 ? "up" : p < 0 ? "down" : "";
    teks = t("delta.pctVsYesterday", {
      p: p > 0 ? `+${p}` : String(p),
    });
  }
  if (neutral) cls = "";
  else if (invert && cls) cls = cls === "up" ? "down" : "up";
  return `<span class="caption ${cls}">${teks}</span>`;
}

// Persen untuk teks lokasi; "–" bila tak berhingga.
function pctText(v) {
  return Number.isFinite(v)
    ? v.toLocaleString(i18nLang() === "en" ? "en-US" : "id-ID", {
        maximumFractionDigits: 1,
      })
    : "–";
}

// Normalisasi skema: data parsial tidak membatalkan render; satu nilai rusak tidak menghasilkan NaN%.
function normalizeData(raw) {
  // Bekerja pada salinan (structuredClone) agar pemanggil tidak ter-mutasi.
  const d =
    raw !== null && typeof raw === "object" ? structuredClone(raw) : raw;
  for (const k of ["forum", "notes", "osmose", "tasking_manager", "review"])
    if (d[k] != null && (typeof d[k] !== "object" || Array.isArray(d[k])))
      d[k] = null;
  if (!d.window || typeof d.window !== "object") d.window = {};
  if (!d.summary || typeof d.summary !== "object") d.summary = {};
  d.summary.contributors = numOrNull(d.summary.contributors);
  d.summary.changesets = numOrNull(d.summary.changesets);
  if (!d.actions || typeof d.actions !== "object") d.actions = {};
  for (const k of ["create", "modify", "delete"]) {
    if (!d.actions[k] || typeof d.actions[k] !== "object") d.actions[k] = {};
    for (const f of ["total", "node", "way", "relation"])
      d.actions[k][f] = numOrNull(d.actions[k][f]);
  }
  if (!d.trend || typeof d.trend !== "object") d.trend = {};
  if (!d.trend.previous || typeof d.trend.previous !== "object")
    d.trend.previous = {};
  for (const f of [
    "contributors",
    "changesets",
    "changes",
    "create",
    "modify",
    "delete",
    "new_mappers",
  ])
    d.trend.previous[f] = numOrNull(d.trend.previous[f]);
  d.trend.daily = arr(d.trend.daily)
    .filter(
      (x) =>
        x &&
        typeof x === "object" &&
        !Array.isArray(x) &&
        ((typeof x.time === "string" && !Number.isNaN(Date.parse(x.time))) ||
          (typeof x.time === "number" && Number.isFinite(x.time))),
    )
    .map((x) => {
      if (typeof x.time === "number") x.time = new Date(x.time).toISOString();
      return x;
    });
  for (const x of d.trend.daily)
    for (const f of ["contributors", "changes", "create", "modify", "delete"])
      if (x[f] != null) x[f] = num(x[f]);
  const objArr = (v) =>
    arr(v).filter((x) => x && typeof x === "object" && !Array.isArray(x));
  const numFields = (list, fields) => {
    for (const r of arr(list))
      if (r && typeof r === "object")
        for (const f of fields) if (r[f] != null) r[f] = num(r[f]);
  };
  d.top_contributors = objArr(d.top_contributors);
  d.top_adders = objArr(d.top_adders);
  d.top_modifiers = objArr(d.top_modifiers);
  d.top_deleters = objArr(d.top_deleters);
  d.top_provinces = objArr(d.top_provinces);
  d.top_regencies = objArr(d.top_regencies);
  d.top_tags = objArr(d.top_tags);
  d.top_editors = objArr(d.top_editors);
  d.hashtags = objArr(d.hashtags);
  numFields(d.top_contributors, ["changes", "changesets"]);
  numFields(d.top_adders, ["added", "changesets"]);
  numFields(d.top_modifiers, ["modified", "changesets"]);
  numFields(d.top_deleters, ["deleted", "changesets"]);
  numFields(d.top_provinces, ["changes", "users"]);
  numFields(d.top_regencies, ["changes", "users"]);
  numFields(d.top_tags, ["count"]);
  numFields(d.top_editors, ["changesets"]);
  numFields(d.hashtags, ["changesets"]);
  const hoursRaw = arr(d.hours_wib);
  d.hours_wib = hoursRaw.length
    ? hoursRaw.slice(0, 24).map((v) => {
        const n = numOrNull(v);
        return n;
      })
    : [];
  const coordOk = (v) =>
    (typeof v === "number" && Number.isFinite(v)) ||
    (typeof v === "string" && v.trim() !== "" && Number.isFinite(Number(v)));
  d.map_points = arr(d.map_points)
    .filter((p) => Array.isArray(p) && coordOk(p[0]) && coordOk(p[1]))
    .map((p) => [
      Number(p[0]),
      Number(p[1]),
      Math.max(0, num(p[2])),
      p[3],
      p[4],
    ]);
  if (!d.new_mappers || typeof d.new_mappers !== "object")
    d.new_mappers = { count: 0, definition_days: 1, list: [] };
  d.new_mappers.list = objArr(d.new_mappers.list);
  d.new_mappers.count = numOrNull(d.new_mappers.count);
  d.new_mappers.definition_days ??= 1;
  numFields(d.new_mappers.list, ["changes_24h"]);
  if (!d.discussions || typeof d.discussions !== "object")
    d.discussions = {
      changesets_with_comments: 0,
      total_comments: 0,
      list: [],
    };
  d.discussions.changesets_with_comments = numOrNull(
    d.discussions.changesets_with_comments,
  );
  d.discussions.total_comments = numOrNull(d.discussions.total_comments);
  d.discussions.list = objArr(d.discussions.list);
  d.organised_editing = objArr(d.organised_editing);
  numFields(d.organised_editing, ["changes", "share"]);
  if (d.forum) {
    d.forum.active_topics = numOrNull(d.forum.active_topics);
    d.forum.new_topics = numOrNull(d.forum.new_topics);
    d.forum.topics = objArr(d.forum.topics);
  }
  if (d.notes) {
    d.notes.opened = numOrNull(d.notes.opened);
    d.notes.closed = numOrNull(d.notes.closed);
    d.notes.opened_list = objArr(d.notes.opened_list);
    d.notes.closed_list = objArr(d.notes.closed_list);
  }
  if (d.tasking_manager) {
    d.tasking_manager.projects = objArr(d.tasking_manager.projects);
    d.tasking_manager.active_24h = numOrNull(d.tasking_manager.active_24h);
  }
  if (d.review) {
    d.review.flagged_count = numOrNull(d.review.flagged_count);
    d.review.no_comment = numOrNull(d.review.no_comment);
    d.review.flagged = objArr(d.review.flagged);
  }
  if (d.osmose) {
    d.osmose.total_open = numOrNull(d.osmose.total_open);
    d.osmose.top_new = objArr(d.osmose.top_new);
    d.osmose.top_open = objArr(d.osmose.top_open);
    numFields(d.osmose.top_new, ["count", "change_24h"]);
    numFields(d.osmose.top_open, ["count", "change_24h"]);
  }
  return d;
}

if (typeof document !== "undefined") {
  const isLocalhost =
    location.hostname === "localhost" || location.hostname === "127.0.0.1";
  const useSample =
    isLocalhost && new URLSearchParams(location.search).has("sample");
  // Halaman contoh (?sample=1) hanya di dev (localhost): jangan indeks di prod
  if (useSample) {
    const robotsMeta = document.querySelector('meta[name="robots"]');
    if (robotsMeta) robotsMeta.content = "noindex, follow";
  }
  const primary = useSample ? "data/sample.data.json" : "data/data.json";
  const backup = useSample ? "data/data.json" : "data/sample.data.json";

  // Pengganti bahasa muat ulang: data diambil sekali, dan render dinamis
  // butuh pipeline penuh. Posisi scroll disimpan agar tidak lompat.
  let pendingLangScroll = null;
  try {
    const raw = sessionStorage.getItem("osmstats_lang_scroll");
    if (raw != null) {
      sessionStorage.removeItem("osmstats_lang_scroll");
      pendingLangScroll = Number(raw) || 0;
    }
  } catch {
    // abaikan
  }

  function restoreLangScroll() {
    if (pendingLangScroll == null) return;
    const y = pendingLangScroll;
    const run = () => window.scrollTo(0, y);
    // Dua frame untuk layout awal, lalu jeda kecil untuk menahan
    // restorasi browser/anchor yang berjalan sesudah muat.
    requestAnimationFrame(() => requestAnimationFrame(run));
    setTimeout(run, 250);
    setTimeout(run, 800);
  }

  document.addEventListener("i18n:langchange", () => {
    try {
      sessionStorage.setItem("osmstats_lang_scroll", String(window.scrollY));
      // Buang hash agar browser tidak menyocok ke section saat muat ulang;
      // posisi disimpan dan dipulihkan setelah render.
      history.replaceState(null, "", location.pathname + location.search);
    } catch {
      // abaikan
    }
    location.reload();
  });

  const fetchJSON = (url) => {
    const ctrl =
      typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), 15000) : null;
    return fetch(url, ctrl ? { signal: ctrl.signal } : undefined)
      .then((r) => {
        if (!r.ok) throw new Error("not ok");
        return r.json();
      })
      .finally(() => {
        if (timer) clearTimeout(timer);
      });
  };

  // Tanpa ?Date.now(): GitHub Pages timpa URL setiap deploy; cache-busting tiap muat.
  fetchJSON(primary)
    .catch((e) => {
      console.warn("Gagal memuat data utama, mencoba data cadangan", e);
      return fetchJSON(backup);
    })
    .then((raw) => {
      const d = normalizeData(raw);
      const winText =
        fmtWindow(d.window.start, d.window.end) || t("meta.window");
      const agoText = timeAgo(d.generated_at);
      try {
        $("meta").innerHTML =
          `<span>${esc(winText)}</span>` +
          (agoText
            ? `<span class="meta-live">${t("meta.updated", { ago: agoText })}</span>`
            : "");
      } catch (e) {
        console.error(e);
      }
      if (d.sample)
        $("banner").innerHTML =
          `<div class="banner">${t("banner.sample")}</div>`;

      // KPI + tren.
      const a = d.actions;
      const sum = d.summary;
      const prev = d.trend.previous || {};
      const nmCount = d.new_mappers.count;
      try {
        $("kpis").innerHTML = [
          kpi(
            fmtOrDash(sum.contributors),
            t("kpi.contributors"),
            delta(sum.contributors, prev.contributors),
          ),
          kpi(
            fmtOrDash(sum.changesets),
            t("kpi.changesets"),
            delta(sum.changesets, prev.changesets),
          ),
          kpi(
            fmtOrDash(a.create.total),
            t("kpi.created"),
            delta(a.create.total, prev.create),
          ),
          kpi(
            fmtOrDash(a.modify.total),
            t("kpi.modified"),
            delta(a.modify.total, prev.modify),
          ),
          kpi(
            fmtOrDash(a.delete.total),
            t("kpi.deleted"),
            delta(a.delete.total, prev.delete, true),
          ),
          kpi(
            fmtOrDash(nmCount),
            t("kpi.newMappers"),
            delta(nmCount, prev.new_mappers),
          ),
          kpi(
            d.notes?.opened != null ? fmt(d.notes.opened) : t("unit.dash"),
            t("kpi.notesOpened"),
          ),
          kpi(
            d.forum?.active_topics != null
              ? fmt(d.forum.active_topics)
              : t("unit.dash"),
            t("kpi.forumTopics"),
          ),
        ].join("");
        kpiRendered = true;
      } catch (e) {
        console.error(e);
      }

      // Peta.
      try {
        const mapListEl = $("map-list");
        if (mapListEl) {
          mapListEl.innerHTML = [...d.map_points]
            .sort((x, y) => y[2] - x[2])
            .slice(0, 50)
            .map(([lat, lon, n, id, user]) => {
              const idStr = String(id ?? "");
              const idText = `#${esc(idStr)}`;
              const csPart = /^[0-9]+$/.test(idStr)
                ? extLink(osmCs(idStr), idText)
                : idText;
              return `<li>${csPart} · ${esc(user)} · ${changesLabel(n)}</li>`;
            })
            .join("");
        }
        const mapListWrap = document.getElementById("map-list-wrap");
        if (mapListWrap) mapListWrap.hidden = !d.map_points.length;
      } catch (e) {
        console.error(e);
      }
      // Peta diinisialisasi malas via IntersectionObserver (jaga LCP).
      function initMap() {
        if (mapInitialized) return;
        mapInitialized = true;
        try {
          if (window.L && d.map_points.length) {
            const mapContainer = $("map");
            const staticEmpty = mapContainer?.querySelector("p.empty");
            if (staticEmpty) staticEmpty.remove();
            const initialView = { center: [-2.5, 118], zoom: 5 };
            const reduceMotion = matchMedia(
              "(prefers-reduced-motion: reduce)",
            ).matches;
            const map = L.map("map", {
              scrollWheelZoom: false,
              zoomAnimation: !reduceMotion,
              fadeAnimation: !reduceMotion,
              markerZoomAnimation: !reduceMotion,
            }).setView(initialView.center, initialView.zoom);
            L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
              maxZoom: 18,
              attribution: `© ${extLink("https://www.openstreetmap.org/copyright", "kontributor OpenStreetMap")}`,
            }).addTo(map);

            let lastZoomTime = 0;
            const ZOOM_COOLDOWN = 200;
            const container = map.getContainer();

            const toast = document.createElement("div");
            toast.className = "map-toast";
            toast.textContent = t("map.toast");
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
                  const factor =
                    e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 400 : 1;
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
                map.setView(initialView.center, initialView.zoom, {
                  animate: true,
                });
              }
            });

            const css = getComputedStyle(document.documentElement);
            const col = css.getPropertyValue("--color-primary").trim();
            // Satu layer group: satu addLayer, bukan 454 addTo.
            const markers = L.layerGroup();
            d.map_points.forEach(([lat, lon, n, id, user]) => {
              const radius = Math.min(4 + Math.sqrt(n) / 3, 22);
              const idStr = String(id ?? "");
              const csText = `Changeset #${esc(idStr)}`;
              const popupHTML = `${
                /^[0-9]+$/.test(idStr) ? extLink(osmCs(idStr), csText) : csText
              }<br>${esc(user)} · ${fmt(n)} perubahan`;
              const marker = L.circleMarker([lat, lon], {
                radius,
                color: col,
                weight: 1.5,
                fillColor: col,
                fillOpacity: 0.25,
              }).bindPopup(popupHTML);
              marker._cs = { idStr, user: String(user ?? ""), n };
              markers.addLayer(marker);
            });
            markers.addTo(map);
          } else {
            $("map").innerHTML = empty(
              window.L ? t("map.noData") : t("map.cannotLoad"),
            );
          }
        } catch (e) {
          mapInitialized = false;
          fail("map", "map.cannotLoad", "", e);
        }
      }
      // Leaflet CDN gagal: fallback #map-list sudah terisi di atas.
      if (window.L && d.map_points.length) {
        const mapEl = document.getElementById("map");
        if (typeof IntersectionObserver !== "undefined" && mapEl) {
          const io = new IntersectionObserver(
            (entries) => {
              if (entries.some((en) => en.isIntersecting)) {
                io.disconnect();
                initMap();
              }
            },
            { rootMargin: "400px 0px" },
          );
          io.observe(mapEl);
        } else {
          initMap();
        }
      } else {
        initMap();
      }

      // Aktivitas.
      try {
        const topContributors = d.top_contributors;
        const topContributorsMax = max1(topContributors.map((x) => x.changes));
        renderWithLoadMore("users", topContributors, (r, i) => {
          const userName = esc(r.user);
          const lang = i18nLang();
          return rankedRow({
            rank: i + 1,
            prevRank: r.prev_rank,
            stabil: r.stabil,
            label: `${extLink(osmUser(r.user), userName, { title: r.user })}${r.new_mapper ? tag(t("tag.new")) : ""}${r.is_admin ? tag(t("tag.admin")) : ""}${r.is_mod ? tag(t("tag.mod")) : ""}`,
            title: r.user,
            value: `${fmt(r.changes)} <small>· ${r.changesets} ${t("unit.changesShort")}</small>`,
            width: (r.changes / topContributorsMax) * 100,
            peak: i === 0,
          });
        });
      } catch (e) {
        fail("users", "empty.noData", "", e);
      }

      try {
        const topAdders = d.top_adders;
        const topAddersMax = max1(topAdders.map((x) => x.added));
        renderWithLoadMore("top-adders", topAdders, (r, i) => {
          const userName = esc(r.user);
          return rankedRow({
            rank: i + 1,
            prevRank: r.prev_rank,
            stabil: r.stabil,
            label: `${extLink(osmUser(r.user), userName, { title: r.user })}`,
            title: r.user,
            value: `${fmt(r.added)} <small>· ${r.changesets} ${t("unit.changesShort")}</small>`,
            width: (r.added / topAddersMax) * 100,
            peak: i === 0,
          });
        });
      } catch (e) {
        fail("top-adders", "empty.noData", "", e);
      }

      try {
        const topModifiers = d.top_modifiers;
        const topModifiersMax = max1(topModifiers.map((x) => x.modified));
        renderWithLoadMore("top-modifiers", topModifiers, (r, i) => {
          const userName = esc(r.user);
          return rankedRow({
            rank: i + 1,
            prevRank: r.prev_rank,
            stabil: r.stabil,
            label: `${extLink(osmUser(r.user), userName, { title: r.user })}`,
            title: r.user,
            value: `${fmt(r.modified)} <small>· ${r.changesets} ${t("unit.changesShort")}</small>`,
            width: (r.modified / topModifiersMax) * 100,
            peak: i === 0,
          });
        });
      } catch (e) {
        fail("top-modifiers", "empty.noData", "", e);
      }

      try {
        const topDeleters = d.top_deleters;
        const topDeletersMax = max1(topDeleters.map((x) => x.deleted));
        renderWithLoadMore("top-deleters", topDeleters, (r, i) => {
          const userName = esc(r.user);
          return rankedRow({
            rank: i + 1,
            prevRank: r.prev_rank,
            stabil: r.stabil,
            label: `${extLink(osmUser(r.user), userName, { title: r.user })}`,
            title: r.user,
            value: `${fmt(r.deleted)} <small>· ${r.changesets} ${t("unit.changesShort")}</small>`,
            width: (r.deleted / topDeletersMax) * 100,
            peak: i === 0,
          });
        });
      } catch (e) {
        fail("top-deleters", "empty.noData", "", e);
      }

      try {
        const topProvinces = d.top_provinces;
        const topProvincesMax = max1(topProvinces.map((x) => x.changes));
        renderWithLoadMore("provs", topProvinces, (r, i) => {
          const provName = esc(provID(r.province));
          return rankedRow({
            rank: i + 1,
            prevRank: r.prev_rank,
            stabil: r.stabil,
            label: provName,
            title: provID(r.province),
            value: `${fmt(r.changes)} <small>· ${usersLabel(r.users)}</small>`,
            width: (r.changes / topProvincesMax) * 100,
            peak: i === 0,
          });
        });
      } catch (e) {
        fail("provs", "empty.noData", "", e);
      }

      try {
        const topRegencies = d.top_regencies;
        const topRegenciesMax = max1(topRegencies.map((x) => x.changes));
        renderWithLoadMore("regs", topRegencies, (r, i) => {
          return rankedRow({
            rank: i + 1,
            prevRank: r.prev_rank,
            stabil: r.stabil,
            label: esc(r.regency),
            title: r.province
              ? `${r.regency} · ${provID(r.province)}`
              : r.regency,
            value: `${fmt(r.changes)} <small>· ${usersLabel(r.users)}</small>`,
            width: (r.changes / topRegenciesMax) * 100,
            peak: i === 0,
          });
        });
      } catch (e) {
        fail("regs", "empty.noData", "", e);
      }

      try {
        const hrs = d.hours_wib;
        const validEntries = hrs
          .map((v, i) => ({ v, i }))
          .filter((x) => x.v != null);
        const busiest = validEntries.length
          ? validEntries.reduce((a, b) => (b.v > a.v ? b : a)).i
          : -1;
        const hmax = Math.max(...hrs.filter((v) => v != null), 1);
        const hoursLabel =
          busiest >= 0
            ? t("hours.busyLabel", {
                peakHour: fmtHour(busiest),
                peakCount: fmt(hrs[busiest] ?? 0),
                total: fmt(hrs.reduce((a, v) => a + v, 0)),
              })
            : t("hours.incomplete");
        if (!hrs.some((v) => v != null)) {
          $("hours").innerHTML = empty(t("empty.noData"));
        } else {
          const peakNote = t("hours.peakNote", { hour: fmtHour(busiest) });
          $("hours").innerHTML = `
    <div class="hours" role="img" aria-label="${hoursLabel}">${hrs.map((v, i) => `<i class="${i === busiest ? "peak" : ""}" title="${fmtHour(i)}: ${v == null ? t("unit.dash") : changesLabel(v)}" style="height:${(((v ?? 0) / hmax) * 100).toFixed(1)}%"></i>`).join("")}</div>
    <ul class="visually-hidden">${hrs.map((v, i) => `<li>${fmtHour(i)}: ${v == null ? t("unit.dash") : `${fmt(v)} ${t("unit.changesShort")}`}</li>`).join("")}</ul>
    <div class="hours-lbl">${hrs.map((_, i) => `<span>${i % 3 === 0 ? i : ""}</span>`).join("")}</div>
    <p class="sub hours-note">${peakNote}</p>`;
        }
      } catch (e) {
        fail("hours", "empty.noData", "", e);
      }

      try {
        const trendData = d.trend;
        const dayKey = (s) => {
          const date = new Date(s);
          if (Number.isNaN(date.getTime())) return "";
          const parts = new Intl.DateTimeFormat("en-US", {
            timeZone: "Asia/Jakarta",
            year: "numeric",
            month: "2-digit",
            day: "2-digit",
          }).formatToParts(date);
          const get = (type) => parts.find((p) => p.type === type).value;
          return `${get("year")}-${get("month")}-${get("day")}`;
        };
        const realSorted = [...trendData.daily]
          .sort((a, b) => a.time.localeCompare(b.time))
          .filter((x) => x.changes != null);
        const slots = [];
        if (realSorted.length) {
          const byDay = new Map();
          for (const x of realSorted) {
            const key = dayKey(x.time);
            if (!byDay.has(key)) byDay.set(key, []);
            byDay.get(key).push(x);
          }
          const pickForSlot = (slotDate) => {
            const candidates = byDay.get(dayKey(slotDate.toISOString()));
            if (!candidates?.length) return undefined;
            const slotMs = slotDate.getTime();
            return candidates.reduce(
              (best, x) =>
                Math.abs(new Date(x.time).getTime() - slotMs) <
                Math.abs(new Date(best.time).getTime() - slotMs)
                  ? x
                  : best,
              candidates[0],
            );
          };
          const anchorTime = new Date(realSorted.at(-1).time);
          for (let i = 6; i >= 0; i--) {
            const slotDate = new Date(anchorTime.getTime() - i * 86400000);
            slots.push(
              pickForSlot(slotDate) ?? {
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
            { cls: "act-create", v: x.create ?? 0 },
            { cls: "act-change", v: x.modify ?? 0 },
            { cls: "act-delete", v: x.delete ?? 0 },
          ];
          const dmax = max1(
            slots.map((x) => segOf(x).reduce((a, s) => a + s.v, 0)),
          );
          const peakDay = realDays.reduce(
            (a, x) => (x.changes > a.changes ? x : a),
            realDays[0],
          );
          const missingCount = slots.length - realDays.length;
          const missingNote = missingCount
            ? ` ${t("hours.missingDays", { count: missingCount })}`
            : "";
          const trendLabel = `Grafik bar tumpuk perubahan harian, ${fmtDayMonth(slots[0].time)} sampai ${fmtDayMonth(slots.at(-1).time)}. Tertinggi ${fmtDayMonth(peakDay.time)}: ${fmt(peakDay.changes)} perubahan dari ${fmt(peakDay.contributors)} kontributor.${missingNote}`;
          $("trend").innerHTML =
            actionLegend("top") +
            `        <div class="daily" role="img" aria-label="${trendLabel}">${slots
              .map((x) => {
                const date = fmtDayMonth(x.time);
                const title =
                  x.changes == null
                    ? `${fmtDateTime(x.time)}: ${t("unit.dash")}`
                    : `${fmtDateTime(x.time)}: ${t("trend.detail", {
                        changes: fmt(x.changes),
                        create: fmt(x.create),
                        modify: fmt(x.modify),
                        delete: fmt(x.delete),
                        contributors: fmt(x.contributors),
                      })}`;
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
            `<ul class="visually-hidden">${slots
              .map((x) =>
                x.changes == null
                  ? `<li>${fmtDateTime(x.time)}: ${t("unit.dash")}</li>`
                  : `<li>${fmtDateTime(x.time)}: ${t("trend.detailShort", {
                      create: fmt(x.create),
                      modify: fmt(x.modify),
                      delete: fmt(x.delete),
                      changes: fmt(x.changes),
                    })}</li>`,
              )
              .join("")}</ul>` +
            `<p class="sub hours-note">${t("hours.peakNoteTrend", {
              day: fmtDayMonth(peakDay.time),
              n: fmt(peakDay.changes),
              c: fmt(peakDay.contributors),
            })}</p>`;
        } else {
          const firstText = t.first_record ? fmtDateTime(t.first_record) : "";
          $("trend").innerHTML = empty(
            firstText
              ? t("hours.trendNoDataHistory", { date: firstText })
              : t("hours.trendNoData"),
          );
        }
      } catch (e) {
        fail("trend", "hours.trendNoData", "", e);
      }

      try {
        const objectsEl = $("objects");
        if (objectsEl) objectsEl.innerHTML = objectsHTML(a);
      } catch (e) {
        fail("objects", "fail.objectRenderFailed", "", e);
      }

      try {
        bars(
          $("tags"),
          d.top_tags.slice(0, 10),
          (r) => `<code>${esc(r.tag)}</code>`,
          (r) => r.count,
        );
      } catch (e) {
        fail("tags", "empty.noData", "", e);
      }
      try {
        bars(
          $("editors"),
          d.top_editors.slice(0, 8),
          (r) => esc(r.editor),
          (r) => r.changesets,
        );
      } catch (e) {
        fail("editors", "empty.noData", "", e);
      }
      try {
        bars(
          $("hashtags"),
          d.hashtags.slice(0, 10),
          (r) =>
            extLink(osmchaHashtag(r.tag), `<code>${esc(r.tag)}</code>`, {
              title: r.tag,
            }),
          (r) => r.changesets,
          () => t("unit.changesShort"),
        );
      } catch (e) {
        fail("hashtags", "empty.noData", "", e);
      }

      try {
        const tm = d.tasking_manager;
        if (!tm) {
          $("tm").innerHTML = empty(t("tm.cannotContact"));
        } else {
          const tmSub = $("tm-sub");
          if (tmSub)
            tmSub.textContent = t("tm.active24h", {
              n: fmtOrDash(tm.active_24h),
            });
          $("tm").innerHTML = tm.projects.length
            ? tm.projects
                .slice(0, 8)
                .map((p, i) => {
                  const projectName = esc(p.name);
                  const orgName = esc(p.organisation || "");
                  const pctOf = (v) => {
                    const n =
                      typeof v === "string" &&
                      v.trim() !== "" &&
                      Number.isFinite(Number(v))
                        ? Number(v)
                        : v;
                    return pctText(numOrNull(n));
                  };
                  const mappedPct = pctOf(p.mapped);
                  const validatedPct = pctOf(p.validated);
                  return infoRow(
                    i + 1,
                    `${extLink(p.url, projectName, { title: p.name })}${p.active_24h ? tag(t("tag.active")) : ""}<br>${subText(
                      `${orgName} · ${mappedPct}% ${t("tm.mapped")} · ${validatedPct}% ${t("tm.validated")}`,
                      `${orgName} · ${mappedPct}% ${t("tm.mapped")} · ${validatedPct}% ${t("tm.validated")}`,
                    )}`,
                    numSmall(timeAgo(p.last_updated)),
                  );
                })
                .join("")
            : empty(t("empty.noDataTm"));
        }
      } catch (e) {
        fail("tm", "tm.cannotContact", "", e);
      }

      // Komunitas.
      let nmPrefix = "";
      try {
        const nm = d.new_mappers;
        const nmList = nm.list;
        const nmSub = $("nm-sub");
        if (nmSub)
          nmSub.textContent = t("nm.sub", {
            count: fmtOrDash(nm.count),
            days: nm.definition_days,
          });
        nmPrefix = `${bigStat(fmtOrDash(nm.count))}<p class="sub">${t("nm.within", { days: nm.definition_days ?? 1 })}</p>`;
        if (nmList.length) {
          renderWithLoadMore(
            "newmappers",
            nmList,
            (u, i) => {
              const userName = esc(u.name);
              const meta = [
                `${t("nm.accountCreated", { date: fmtDateTime(u.account_created) })}`,
              ];
              const metaPlain = [...meta];
              if (u.changes_24h != null) {
                const changesText = changesLabel(u.changes_24h);
                meta.push(changesText);
                metaPlain.push(changesText);
              }
              if (u.province) {
                meta.push(`${t("unit.in")} ${esc(provID(u.province))}`);
                metaPlain.push(`${t("unit.in")} ${provID(u.province)}`);
              }
              return infoRow(
                listDot,
                `${extLink(osmUser(u.name), userName, { title: u.name })}${subText(meta.join(" · "), esc(metaPlain.join(" · ")))}`,
                btnLink(osmMsg(u.name), "message-circle", t("nm.messageBtn")),
              );
            },
            5,

            nmPrefix,
          );
        } else {
          $("newmappers").innerHTML =
            nmPrefix + empty(t("nm.noNew", { days: nm.definition_days ?? 1 }));
        }
      } catch (e) {
        fail("newmappers", "empty.noData", nmPrefix, e);
      }

      const ds = d.discussions;
      const discPrefix = `${bigStat(fmtOrDash(ds.changesets_with_comments))}<p class="sub">${fmtOrDash(ds.total_comments)} ${t("unit.comments")}</p>`;
      try {
        const dsList = ds.list;
        if (dsList.length) {
          renderWithLoadMore(
            "disc",
            dsList,
            (c, i) => {
              const commentText = esc(c.comment);
              return infoRow(
                c.comments,
                `${extLink(osmCs(c.id), `#${esc(c.id)}`)} · ${esc(c.user)}<br>${subText(commentText, commentText)}`,
                numSmall(esc(provID(c.province))),
              );
            },
            5,

            discPrefix,
          );
        } else {
          $("disc").innerHTML = discPrefix + empty(t("empty.noDataDisc"));
        }
      } catch (e) {
        fail("disc", "empty.noDataDisc", discPrefix, e);
      }

      try {
        const f = d.forum;
        if (!f) {
          $("forum").innerHTML = empty(t("fail.forumContactFailed"));
        } else {
          const forumSub = $("forum-sub");
          if (forumSub) {
            forumSub.innerHTML = t("forum.fromCategory", {
              cat: extLink(f.category_url, t("forum.categoryId")),
              n: fmtOrDash(f.new_topics),
            });
          }
          const forumPrefix = bigStat(fmtOrDash(f.active_topics));
          const topics = f.topics;
          if (topics.length) {
            renderWithLoadMore(
              "forum",
              topics,
              (topic, i) => {
                const topicTitle = esc(topic.title);
                const lastAgo = timeAgo(topic.last_posted_at);
                return infoRow(
                  topic.posts_count ?? "",
                  `${extLink(topic.url, topicTitle, { title: topic.title })}${t.new ? tag(t("tag.new")) : ""}<br>${subText(`${esc(topic.source)} · ${t("forum.lastBy")} ${esc(topic.last_poster || "?")}${lastAgo ? ` · ${lastAgo}` : ""}`)}`,
                  numSmall(`${fmt(topic.views)} ${t("unit.viewsShort")}`),
                );
              },
              5,

              forumPrefix,
            );
          } else {
            $("forum").innerHTML = forumPrefix + empty(t("empty.noDataForum"));
          }
        }
      } catch (e) {
        fail("forum", "fail.forumContactFailed", "", e);
      }

      try {
        if (d.organised_configured) {
          $("org-section").hidden = false;
          const orgData = d.organised_editing;
          if (orgData.length) {
            const orgMax = max1(orgData.map((x) => x.changes));
            renderWithLoadMore("org", orgData, (r, i) => {
              const teamName = esc(r.team);
              return rankedRow({
                rank: i + 1,
                prevRank: r.prev_rank,
                stabil: r.stabil,
                label: teamName,
                title: r.team,
                value: `${fmt(r.changes)} <small>· ${pctText(numOrNull(r.share))}% ${t("unit.ofTotal")}</small>`,
                width: (r.changes / orgMax) * 100,
                peak: i === 0,
              });
            });
          } else {
            $("org").innerHTML = empty(t("empty.noDataOrg"));
          }
        }
      } catch (e) {
        fail("org", "empty.noDataOrg", "", e);
      }

      // Kualitas data.
      const reviewPrefix = d.review
        ? bigStat(fmtOrDash(d.review.flagged_count))
        : "";
      try {
        const rv = d.review;
        if (rv) {
          const revSub = $("rev-sub");
          if (revSub) {
            const lang = i18nLang();
            revSub.textContent = `${t("review.flaggedDesc", { n: fmtOrDash(rv.no_comment) })}`;
          }
          const flagged = rv.flagged ?? [];
          if (flagged.length) {
            renderWithLoadMore(
              "review",
              flagged,
              (c, i) => {
                const commentText = esc(c.comment);
                return infoRow(
                  i + 1,
                  `${extLink(osmCs(c.id), `#${esc(c.id)}`)} · ${esc(c.user)} · ${esc(provID(c.province))}<br>${(Array.isArray(c.reasons) ? c.reasons : []).map((x) => tag(x, "warn")).join(" ")}<br>${subText(commentText, commentText)}`,
                  btnLink(
                    `https://osmcha.org/changesets/${c.id}`,
                    "external-link",
                    "OSMCha",
                  ),
                );
              },
              5,

              reviewPrefix,
            );
          } else {
            $("review").innerHTML = reviewPrefix;
          }
        } else {
          $("rev-sub") && ($("rev-sub").textContent = t("review.noData"));
          $("review").innerHTML = empty(t("empty.noDataReview"));
        }
      } catch (e) {
        fail("review", "empty.noDataReview", reviewPrefix, e);
      }

      const notesPrefix = d.notes
        ? `<div class="pair"><div>${bigStat(fmtOrDash(d.notes.opened))}<small>${t("notes.opened")}</small></div><div>${bigStat(fmtOrDash(d.notes.closed))}<small>${t("notes.closed")}</small></div></div>`
        : "";
      try {
        const no = d.notes;
        if (!no) {
          $("notes").innerHTML = empty(t("fail.notesContactFailed"));
        } else {
          const seenOpened = new Set();
          const openedDeduped = no.opened_list.filter((n) => {
            if (seenOpened.has(n.id)) return false;
            seenOpened.add(n.id);
            return true;
          });
          const closedById = new Map(no.closed_list.map((c) => [c.id, c]));
          const openedIds = new Set(openedDeduped.map((n) => n.id));
          const notesList = openedDeduped.map((n) => {
            const c = closedById.get(n.id);
            return {
              ...n,
              closed: Boolean(n.closed || c),
              closed_by: n.closed_by ?? c?.closed_by,
              closed_at: n.closed_at ?? c?.time,
            };
          });
          const pushedClosed = new Set();
          for (const c of no.closed_list) {
            if (pushedClosed.has(c.id)) continue;
            pushedClosed.add(c.id);
            if (!openedIds.has(c.id)) {
              notesList.push({
                ...c,
                closed: true,
                closed_at: c.closed_at ?? c.time,
              });
            }
          }
          const parseMs = (iso) =>
            typeof iso === "string" && iso
              ? new Date(iso.replace(" UTC", "Z").replace(" ", "T")).getTime()
              : NaN;
          const ts = (iso) => {
            const ms = parseMs(iso);
            return Number.isNaN(ms) ? 0 : ms;
          };
          const timedNotes = notesList.filter(
            (n) =>
              !Number.isNaN(parseMs(n.time)) ||
              !Number.isNaN(parseMs(n.closed_at)),
          );
          timedNotes.sort(
            (a, b) => ts(b.closed_at || b.time) - ts(a.closed_at || a.time),
          );
          if (timedNotes.length) {
            renderWithLoadMore(
              "notes",
              timedNotes,
              (n) => {
                const noteText = esc(n.text) || t("notes.noText");
                const badge = n.closed ? tag(t("tag.done"), "success") : "";
                const ago = (v) => {
                  const t = timeAgo(v);
                  return t ? ` ${t}` : "";
                };
                const place = n.regency
                  ? esc(n.regency)
                  : esc(provID(n.province));
                let sub = `${esc(n.by)} · ${place} · `;
                if (!openedIds.has(n.id)) {
                  sub += `${t("notes.closedBy", {
                    user: esc(n.closed_by || t("notes.anon")),
                  })}${ago(n.closed_at || n.time)}`;
                } else if (n.closed) {
                  sub += `${t("notes.opened")}${ago(n.time)} · ${t(
                    "notes.closedBy",
                    {
                      user: esc(n.closed_by || t("notes.anon")),
                    },
                  )}${ago(n.closed_at)}`;
                } else {
                  sub += timeAgo(n.time);
                }
                return infoRow(
                  listDot,
                  `<span class="note-line">${extLink(n.url, noteText, { cls: "note-text", title: n.text || t("notes.noText") })}${badge}</span>${subText(sub)}`,
                  numVal(""),
                );
              },
              5,

              notesPrefix,
            );
          } else {
            $("notes").innerHTML = notesPrefix;
          }
        }
      } catch (e) {
        fail("notes", "fail.notesContactFailed", notesPrefix || "", e);
      }

      try {
        const o = d.osmose;
        const osmosePrefix = o
          ? `<div class="pair"><div>${bigStat(fmtOrDash(o.total_open))}<small>${t("osmose.totalOpenShort")}</small></div></div>`
          : "";
        if (!o) {
          $("osmose").innerHTML = empty(t("osmose.cannotContact"));
        } else {
          const useNew = o.top_new.length > 0;
          const hasBaseline = o.has_baseline ?? o.compared_with != null;
          const osmoseSub = $("osmose-sub");
          if (osmoseSub) {
            const lang = i18nLang();
            osmoseSub.textContent = hasBaseline
              ? useNew
                ? t("osmose.increasedSince", {
                    date: fmtDateTime(o.compared_with),
                  }) +
                  " " +
                  t("osmose.totalOpen", { n: fmtOrDash(o.total_open) })
                : t("osmose.noIncrease") +
                  " " +
                  t("osmose.totalOpen", { n: fmtOrDash(o.total_open) })
              : t("osmose.currentCount") +
                " " +
                t("osmose.totalOpen", { n: fmtOrDash(o.total_open) });
          }
          const osmoseData = useNew ? o.top_new : o.top_open;
          if (osmoseData.length) {
            const maxVal = max1(
              osmoseData.map((r) => (useNew ? r.change_24h : r.count)),
            );
            renderWithLoadMore(
              "osmose",
              osmoseData,
              (r, i) => {
                const titleText = esc(r.title);
                return rankedRow({
                  rank: i + 1,
                  prevRank: r.prev_rank,
                  stabil: r.stabil,
                  label: `${titleText}${tag(r.level, `lvl-${r.level}`)}`,
                  title: r.title,
                  value: `${fmt(useNew ? r.change_24h : r.count)}${useNew ? ` <small>/ ${fmt(r.count)}</small>` : ""}`,
                  width: ((useNew ? r.change_24h : r.count) / maxVal) * 100,
                  peak: i === 0,
                });
              },
              5,
              osmosePrefix,
            );
          } else {
            $("osmose").innerHTML =
              osmosePrefix || empty(t("empty.noDataOsmose"));
          }
        }
      } catch (e) {
        fail("osmose", "osmose.cannotContact", "", e);
      }

      queueLoadMoreFit();
      if (location.hash && !deepLinkInteracted) {
        const hashId = location.hash.slice(1);
        window.setTimeout(() => {
          if (!deepLinkInteracted) scrollToSection(hashId, false);
        }, 0);
      }
      // Setelah render + jeda hash, pulihkan posisi scroll dari pengganti bahasa.
      restoreLangScroll();
    })
    .catch((e) => {
      // Hanya tampilkan galat global bila render belum menghasilkan KPI sama sekali;
      // kegagalan sebagian sudah ditangani per bagian di dalam render.
      if (!kpiRendered) {
        $("meta").innerHTML = `<span>${t("fail.loadFailed")}</span>`;
      }
      console.error(e);
    });
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    esc,
    safeUrl,
    fmt,
    num,
    numOrNull,
    fmtOrDash,
    arr,
    normalizeData,
    loadMoreFitCount,
    osmUser,
    osmMsg,
    osmCs,
    delta,
    pctText,
    partsWIB,
    fmtDateTime,
    fmtWindow,
    timeAgo,
  };
}
