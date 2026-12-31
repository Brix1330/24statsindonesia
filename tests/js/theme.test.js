const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const themeSource = fs.readFileSync(
  path.join(__dirname, "../../site/js/theme.js"),
  "utf8",
);

function loadTheme({ dark = false } = {}) {
  const manifestLink = { rel: "manifest", href: "site.webmanifest" };
  const themeMeta = {
    name: "theme-color",
    content: "#f2f2f7",
    setAttribute(name, value) {
      this[name] = value;
    },
  };
  const media = {
    matches: dark,
    addEventListener() {},
  };
  const sandbox = {
    document: {
      querySelector(selector) {
        if (selector === 'meta[name="theme-color"]:not([media])')
          return themeMeta;
        if (selector === 'link[rel="manifest"]') return manifestLink;
        return null;
      },
    },
    window: { matchMedia: () => media },
  };
  vm.runInNewContext(themeSource, sandbox);
  return { manifestLink, themeMeta };
}

test("theme: manifest switch static files, tidak ada blob", () => {
  const { manifestLink } = loadTheme({ dark: false });
  assert.equal(manifestLink.href, "site.webmanifest");
});

test("theme: manifest gelap dipakai saat preferensi gelap", () => {
  const { manifestLink } = loadTheme({ dark: true });
  assert.equal(manifestLink.href, "site.dark.webmanifest");
});

test("theme: theme-color mengikuti mode gelap", () => {
  const { themeMeta } = loadTheme({ dark: true });
  assert.equal(themeMeta.content, "#000000");
});

test("theme: theme-color default terang", () => {
  const { themeMeta } = loadTheme({ dark: false });
  assert.equal(themeMeta.content, "#f2f2f7");
});
