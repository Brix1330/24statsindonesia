// i18n — runtime untuk bahasa Indonesia (default) dan English.
// Katalog terpisah: js/locales/id.js (window.I18N_ID) dan js/locales/en.js (window.I18N_EN).
// Deteksi bahasa: localStorage (pilihan manual) → navigator.language → id.
// Pilihan manual disimpan di localStorage dan difungsikan melalui tombol
// bahasa di header (mobile) dan di rail (desktop).
(function () {
  const SUPPORTED = ["id", "en"];
  const DEFAULT = "id";
  const STORAGE_KEY = "osmstats_lang";
  const isBrowser = typeof window !== "undefined";

  function getCatalog(lang) {
    if (!isBrowser) return null;
    return lang === "en" ? window.I18N_EN : window.I18N_ID;
  }

  let current = DEFAULT;
  let resolved = false;

  function getPath(obj, path) {
    const parts = path.split(".");
    let node = obj;
    for (const part of parts) {
      if (node === null || typeof node !== "object") return undefined;
      node = node[part];
    }
    return node;
  }

  function interpolate(str, params) {
    if (typeof str !== "string") return str;
    return str.replace(/\{\{(\w+)\}\}/g, (_, key) => {
      return params !== null && params !== undefined && key in params
        ? String(params[key])
        : "{{" + key + "}}";
    });
  }

  function t(key, params) {
    const cat = getCatalog(current);
    const str = cat ? getPath(cat, key) : undefined;
    if (typeof str !== "string") return key;
    return interpolate(str, params);
  }

  function getLang() {
    return current;
  }

  function setLang(lang) {
    if (!SUPPORTED.includes(lang)) return false;
    current = lang;
    resolved = true;
    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch {
      // localStorage tidak tersedia; abaikan.
    }
    applyTranslations();
    if (typeof document !== "undefined") {
      // app.js memuat data sekali; reload memastikan seluruh konten
      // (termasuk baris yang dirender JS) memakai bahasa baru.
      document.dispatchEvent(
        new CustomEvent("i18n:langchange", { detail: { lang: current } }),
      );
    }
    return true;
  }

  function detectSystemLang() {
    const navLang = (
      navigator.language ||
      navigator.userLanguage ||
      ""
    ).toLowerCase();
    const primary = navLang.split("-")[0];
    if (SUPPORTED.includes(primary)) return primary;
    return null;
  }

  async function detectAndSet() {
    // 1. Pilihan manual disimpan.
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored && SUPPORTED.includes(stored)) {
        current = stored;
        resolved = true;
        applyTranslations();
        return;
      }
    } catch {
      // abaikan
    }

    // 2. Bahasa sistem.
    const sys = detectSystemLang();
    if (sys) {
      current = sys;
      resolved = true;
      applyTranslations();
      return;
    }

    // 3. Default.
    current = DEFAULT;
    resolved = true;
    applyTranslations();
  }

  function applyTranslations() {
    const html = document.documentElement;
    html.lang = current === "id" ? "id" : "en";
    html.dir = "ltr";

    // Resolve params: literal strings passthrough, "@key" dicatat sebagai
    // referensi ke katalog lain yang di-resolve saat runtime.
    function resolveParams(el) {
      const raw = el.getAttribute("data-i18n-params");
      if (!raw) return undefined;
      let parsed;
      try {
        parsed = JSON.parse(raw);
      } catch {
        return undefined;
      }
      if (!parsed || typeof parsed !== "object") return undefined;
      const out = {};
      for (const [k, v] of Object.entries(parsed)) {
        out[k] = typeof v === "string" && v.startsWith("@") ? t(v.slice(1)) : v;
      }
      return out;
    }

    // Teks statis dengan data-i18n.
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      el.textContent = t(key, resolveParams(el));
    });

    // HTML statis dengan data-i18n-html.
    document.querySelectorAll("[data-i18n-html]").forEach((el) => {
      const key = el.getAttribute("data-i18n-html");
      el.innerHTML = t(key, resolveParams(el));
    });

    // Atribut (title, aria-label, placeholder) dengan data-i18n-attr-*.
    document.querySelectorAll("[data-i18n-attr]").forEach((el) => {
      const attr = el.getAttribute("data-i18n-attr");
      const key = el.getAttribute("data-i18n-attr-key");
      if (attr && key) {
        el.setAttribute(attr, t(key, resolveParams(el)));
      }
    });

    // Tombol bahasa: salinan header (mobile) dan salinan rail (desktop).
    document.querySelectorAll(".lang-switch").forEach((btn) => {
      btn.setAttribute("aria-label", t("ui.ariaLanguage"));
      if (btn.dataset.i18nBound === "true") return;
      btn.addEventListener("click", () => {
        const next = current === "id" ? "en" : "id";
        setLang(next);
      });
      btn.dataset.i18nBound = "true";
    });

    document.querySelectorAll(".lang-current").forEach((label) => {
      label.textContent = current === "en" ? t("ui.langId") : t("ui.langEn");
    });
  }

  if (isBrowser) {
    // Parity check: kunci id dan en harus identik.
    function flattenKeys(obj, prefix, out) {
      for (const [k, v] of Object.entries(obj || {})) {
        const key = prefix ? `${prefix}.${k}` : k;
        if (v && typeof v === "object" && !Array.isArray(v))
          flattenKeys(v, key, out);
        else out.add(key);
      }
      return out;
    }
    const idKeys = flattenKeys(window.I18N_ID, "", new Set());
    const enKeys = flattenKeys(window.I18N_EN, "", new Set());
    const missing = [...idKeys].filter((k) => !enKeys.has(k));
    const extra = [...enKeys].filter((k) => !idKeys.has(k));
    if (missing.length || extra.length) {
      console.warn("[i18n] key parity mismatch", { missing, extra });
    }

    // Ekspor ke global agar app.js dapat mengakses.
    window.i18n = {
      t,
      getLang,
      setLang,
      detectAndSet,
      applyTranslations,
      SUPPORTED,
      DEFAULT,
    };

    // Mulai deteksi bahasa saat modul dimuat.
    detectAndSet();
  }
})();
