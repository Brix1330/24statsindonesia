// Tes parity katalog i18n: setiap kunci di id harus ada di en dan sebaliknya.
const { test } = require("node:test");
const assert = require("node:assert/strict");

const id = require("../../site/js/locales/id.js");
const en = require("../../site/js/locales/en.js");

function flattenKeys(obj, prefix, out) {
  for (const [k, v] of Object.entries(obj || {})) {
    const key = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v))
      flattenKeys(v, key, out);
    else out.add(key);
  }
  return out;
}

test("i18n: kunci id dan en identik (parity)", () => {
  const idKeys = flattenKeys(id, "", new Set());
  const enKeys = flattenKeys(en, "", new Set());
  const missing = [...idKeys].filter((k) => !enKeys.has(k));
  const extra = [...enKeys].filter((k) => !idKeys.has(k));
  assert.deepEqual(
    missing,
    [],
    `kunci id tanpa terjemahan en: ${missing.join(", ")}`,
  );
  assert.deepEqual(
    extra,
    [],
    `kunci en tanpa terjemahan id: ${extra.join(", ")}`,
  );
});
