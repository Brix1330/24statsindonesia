// Zona waktu proses harus disetel sebelum require agar formatter WIB
// (Intl dengan timeZone Asia/Jakarta) dan Date konsisten dengan situs.
process.env.TZ = "Asia/Jakarta";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const {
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
} = require("../../site/js/app.js");

// --- P0: esc / safeUrl -------------------------------------------------------

test("esc: entri <script> tidak menyisakan tag mentah", () => {
  const out = esc('<script>alert("x")</script>');
  assert.equal(out, "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;");
  assert.ok(!/[<>"']/.test(out), "tidak boleh ada < > \" ' mentah");
});

test('esc: payload atribut "><svg onload> dinetralkan', () => {
  const out = esc('"><svg onload=alert(1)>');
  assert.equal(out, "&quot;&gt;&lt;svg onload=alert(1)&gt;");
  assert.ok(!/[<>"']/.test(out), "tidak boleh ada < > \" ' mentah");
});

test("esc: entitas &quot; input tidak lolos sebagai entitas hidup", () => {
  // Ampersand ikut di-escape: "&quot;" menjadi "&amp;quot;", bukan kutip aktif.
  assert.equal(esc("&quot;"), "&amp;quot;");
});

test("esc: kutip/apos tunggal dan ampersand die-escape; null/undefined kosong", () => {
  assert.equal(esc("'\"&"), "&#39;&quot;&amp;");
  assert.equal(esc(null), "");
  assert.equal(esc(undefined), "");
});

test('safeUrl: skema berbahaya dan non-https fail-closed ke "#"', () => {
  assert.equal(safeUrl("javascript:alert(1)"), "#");
  assert.equal(safeUrl("http://example.com"), "#");
  assert.equal(safeUrl("data:text/html;base64,PHNjcmlwdD4="), "#");
  assert.equal(safeUrl("//openstreetmap.org/x"), "#");
  assert.equal(safeUrl(null), "#");
});

test("safeUrl: https dengan spasi pinggir di-trim, https biasa lolos", () => {
  assert.equal(safeUrl(" https://example.com/x "), "https://example.com/x");
  assert.equal(
    safeUrl("https://www.openstreetmap.org/copyright"),
    "https://www.openstreetmap.org/copyright",
  );
  // HTTPS huruf besar kini lolos: URL parser menormalisasi protokol ke huruf kecil.
  assert.equal(safeUrl("HTTPS://example.com"), "HTTPS://example.com");
  // Karakter kontrol ditolak meski awalan https tampak benar.
  assert.equal(safeUrl("https://example.com\n/x"), "#");
});

// --- P0: normalizeData -------------------------------------------------------

test("normalizeData: payload kosong {} mendapat kontainer dan null aman", () => {
  const d = normalizeData({});
  assert.deepEqual(d.window, {});
  assert.deepEqual(d.summary, { contributors: null, changesets: null });
  for (const k of ["create", "modify", "delete"])
    assert.deepEqual(d.actions[k], {
      total: null,
      node: null,
      way: null,
      relation: null,
    });
  assert.deepEqual(d.trend.daily, []);
  assert.deepEqual(d.trend.previous, {
    contributors: null,
    changesets: null,
    changes: null,
    create: null,
    modify: null,
    delete: null,
    new_mappers: null,
  });
  assert.deepEqual(d.hours_wib, []);
  assert.deepEqual(d.map_points, []);
  assert.deepEqual(d.new_mappers, { count: 0, definition_days: 1, list: [] });
  assert.deepEqual(d.discussions, {
    changesets_with_comments: 0,
    total_comments: 0,
    list: [],
  });
  // Bagian opsional yang absen tetap undefined (bukan dibuat) — render membaca
  // kondisi null/undefined untuk pesan "tidak bisa dihubungi".
  assert.equal(d.forum, undefined);
  assert.equal(d.notes, undefined);
  assert.equal(d.tasking_manager, undefined);
  assert.equal(d.review, undefined);
  assert.equal(d.osmose, undefined);
});

test("normalizeData: akar null melempar TypeError (perilaku saat ini, dipin)", () => {
  // Kejutan perilaku saat ini: ekstraksi verbatim mempertahankan throw pada
  // akar null/string. .then() punya .catch global, jadi runtuhnya hanya
  // ditampilkan sebagai galat muat, bukan crash halaman.
  assert.throws(() => normalizeData(null), TypeError);
  assert.throws(() => normalizeData("bukan-objek"), TypeError);
});

test("normalizeData: akar array tidak melempar; kontainer ditambah sebagai properti", () => {
  const d = normalizeData([]);
  assert.ok(Array.isArray(d));
  assert.deepEqual(d.window, {});
  assert.deepEqual(d.summary, { contributors: null, changesets: null });
  assert.deepEqual(d.map_points, []);
  assert.equal(d.forum, undefined);
});

test("normalizeData: bagian opsional null tetap null, tipe rusak menjadi null", () => {
  const nulls = normalizeData({
    osmose: null,
    notes: null,
    forum: null,
    tasking_manager: null,
    review: null,
  });
  assert.equal(nulls.osmose, null);
  assert.equal(nulls.notes, null);
  assert.equal(nulls.forum, null);
  assert.equal(nulls.tasking_manager, null);
  assert.equal(nulls.review, null);

  const rusak = normalizeData({
    osmose: "rusak",
    notes: [1, 2],
    forum: 42,
    tasking_manager: 0,
    review: true,
  });
  assert.equal(rusak.osmose, null);
  assert.equal(rusak.notes, null);
  assert.equal(rusak.forum, null);
  // 0 dan true != null dan bukan objek: ikut menjadi null.
  assert.equal(rusak.tasking_manager, null);
  assert.equal(rusak.review, null);
});

test("normalizeData: numerik string dikoersi, sampah menjadi null/0 sesuai jalur", () => {
  const d = normalizeData({
    summary: { contributors: "123", changesets: "abc" },
    actions: { create: { total: "30000", node: "x" } },
    trend: { previous: { contributors: "165", new_mappers: "15" } },
    top_contributors: [
      { user: "a", changes: "10", changesets: "2" },
      { user: "b" },
    ],
  });
  assert.equal(d.summary.contributors, 123);
  assert.equal(d.summary.changesets, null); // numOrNull: sampah -> null (tampil "–")
  assert.equal(d.actions.create.total, 30000);
  assert.equal(d.actions.create.node, null);
  assert.equal(d.trend.previous.contributors, 165);
  assert.equal(d.trend.previous.new_mappers, 15);
  assert.equal(d.top_contributors[0].changes, 10); // numFields: string numerik -> angka
  assert.equal(d.top_contributors[0].changesets, 2);
  // Field absen pada item daftar tidak dibuatkan kunci.
  assert.ok(!("changes" in d.top_contributors[1]));
});

test("normalizeData: daftar kontainer membuang non-objek (null/string/array)", () => {
  const d = normalizeData({
    top_contributors: [{ user: "a" }, null, "string", [1, 2], 42],
    top_tags: "bukan-array",
  });
  assert.deepEqual(d.top_contributors, [{ user: "a" }]);
  assert.deepEqual(d.top_tags, []);
});

test("normalizeData: hours_wib >24 dipotong 24, null dipertahankan sebagai null", () => {
  const d = normalizeData({
    hours_wib: [1, "2", null, "x", "", ...Array(20).fill(5), 999],
  });
  assert.equal(d.hours_wib.length, 24);
  assert.deepEqual(d.hours_wib.slice(0, 5), [1, 2, null, null, null]);
  assert.ok(d.hours_wib.slice(5).every((v) => v === 5));
});

test("normalizeData: map_points menyaring koordinat rusak, string numerik diterima", () => {
  const d = normalizeData({
    map_points: [
      ["-6.2", "106.8", "42", 111, "u"], // string numerik: lolos, dikonversi Number
      ["abc", 106, 1, 112, "v"], // koordinat bukan angka: dibuang
      [null, 106, 1, 113, "w"], // koordinat hilang: dibuang
      [-6, 107, -5, 114, "x"], // jumlah negatif: di-clamp Math.max(0, ...)
      ["  ", 107, 1, 115, "y"], // string kosong: dibuang
      "bukan-array", // bukan array: dibuang
      [-6, 107, "bukan-angka", 116, "z"], // jumlah rusak: num() -> 0, tetap lolos
    ],
  });
  assert.deepEqual(d.map_points, [
    [-6.2, 106.8, 42, 111, "u"],
    [-6, 107, 0, 114, "x"],
    [-6, 107, 0, 116, "z"],
  ]);
});

test("normalizeData: trend.daily menyaring waktu rusak, angka epoch jadi ISO", () => {
  const d = normalizeData({
    trend: {
      daily: [
        { time: "2026-01-01T00:00:00Z", contributors: "3", changes: 9 },
        { time: "bukan-waktu", changes: 1 },
        { time: 1767225600000, changes: 2 },
        null,
        { time: NaN, changes: 1 },
        { time: "2026-01-02T00:00:00Z", contributors: null, changes: null },
      ],
    },
  });
  assert.equal(d.trend.daily.length, 3);
  assert.equal(d.trend.daily[0].contributors, 3); // num() mengoersi string numerik
  assert.equal(d.trend.daily[1].time, "2026-01-01T00:00:00.000Z"); // epoch ms -> ISO
  // null pada field tren dipertahankan (penanda hari tanpa data di render).
  assert.equal(d.trend.daily[2].contributors, null);
  assert.equal(d.trend.daily[2].changes, null);
});

// --- P1: fmt / num / numOrNull / fmtOrDash / arr ------------------------------

test("fmt: pengelompokan id-ID memakai titik pemisah ribuan (full-icu Node 26)", () => {
  assert.equal(fmt(1234567), "1.234.567");
  assert.equal(fmt(0), "0");
  assert.equal(fmt(-1234), "-1.234");
});

test('fmt: null/undefined menjadi "0", bukan "–" (perilaku saat ini)', () => {
  // fmt sendiri tidak pernah menampilkan "–"; jalur itu lewat fmtOrDash/
  // numOrNull. Memakai fmt(null) mentah menampilkan 0 palsu — dipin apa adanya.
  assert.equal(fmt(null), "0");
  assert.equal(fmt(undefined), "0");
});

test("num: string numerik valid, sisanya 0", () => {
  assert.equal(num("42"), 42);
  assert.equal(num("3.5"), 3.5);
  assert.equal(num("abc"), 0);
  assert.equal(num(null), 0);
  assert.equal(num(undefined), 0);
  assert.equal(num("  "), 0);
  assert.equal(num(Infinity), 0);
  assert.equal(num(true), 0);
});

test("numOrNull: kosong/sampah menjadi null, angka valid lolos (termasuk 0)", () => {
  assert.equal(numOrNull(null), null);
  assert.equal(numOrNull(undefined), null);
  assert.equal(numOrNull(""), null);
  assert.equal(numOrNull("  "), null);
  assert.equal(numOrNull("x"), null);
  assert.equal(numOrNull("7"), 7);
  assert.equal(numOrNull(0), 0);
  assert.equal(numOrNull(true), null);
});

test('fmtOrDash: null/undefined menjadi "–", 0 tetap "0"', () => {
  assert.equal(fmtOrDash(null), "–");
  assert.equal(fmtOrDash(undefined), "–");
  assert.equal(fmtOrDash(0), "0");
  assert.equal(fmtOrDash(1234567), "1.234.567");
});

test("arr: hanya array yang lolos, selainnya []", () => {
  assert.deepEqual(arr([1, 2]), [1, 2]);
  assert.deepEqual(arr("x"), []);
  assert.deepEqual(arr(null), []);
  assert.deepEqual(arr({}), []);
});

// --- P1: delta / pctText ------------------------------------------------------

test("delta: prev null atau now tak hingga menghilangkan badge; prev 0 dengan now > 0 menampilkan +N baru", () => {
  assert.equal(delta(5, 0), '<span class="caption up">+5 baru</span>');
  assert.equal(delta(0, 0), '<span class="caption ">0% vs kemarin</span>');
  assert.equal(delta(50, null), "");
  assert.equal(delta(null, 100), "");
});

test("delta: tanda persen dan kelas up/down/plain sesuai arah", () => {
  assert.equal(
    delta(110, 100),
    '<span class="caption up">+10% vs kemarin</span>',
  );
  assert.equal(
    delta(90, 100),
    '<span class="caption down">-10% vs kemarin</span>',
  );
  assert.equal(delta(100, 100), '<span class="caption ">0% vs kemarin</span>');
  // Pembulatan Math.round: 5.4% -> +5%.
  assert.equal(
    delta(105.4, 100),
    '<span class="caption up">+5% vs kemarin</span>',
  );
});

test("delta: invert menukar kelas saja (teks persen tetap), neutral meniadakan kelas", () => {
  // Untuk KPI "dihapus": turun ditampilkan hijau (up) walau teks tetap "-10%".
  assert.equal(
    delta(90, 100, true),
    '<span class="caption up">-10% vs kemarin</span>',
  );
  assert.equal(
    delta(110, 100, false, true),
    '<span class="caption ">+10% vs kemarin</span>',
  );
});

test('pctText: desimal koma id-ID maks 1 digit; non-angka menjadi "–"', () => {
  assert.equal(pctText(12.5), "12,5");
  assert.equal(pctText(12.34), "12,3");
  assert.equal(pctText(0), "0");
  assert.equal(pctText(NaN), "–");
  assert.equal(pctText(null), "–");
  // pctText tidak mengoersi string (Number.isFinite("12") === false).
  assert.equal(pctText("12"), "–");
});

// --- P1: partsWIB / fmtDateTime / fmtWindow / timeAgo ------------------------

test("partsWIB: 17:30Z menyeberang tengah malam ke 00:30 WIB hari berikutnya", () => {
  // Asia/Jakarta = UTC+7: 2026-01-01T17:30Z adalah 2026-01-02 00:30 WIB.
  const p = partsWIB("2026-01-01T17:30:00Z");
  assert.equal(p.day, "02");
  assert.equal(p.month, "01");
  assert.equal(p.year, "2026");
  assert.equal(p.hour, "00");
  assert.equal(p.minute, "30");
  assert.equal(fmtDateTime("2026-01-01T17:30:00Z"), "02/01/2026 00:30 WIB");
});

test('partsWIB/fmtDateTime: input rusak dan bukan-string aman (null/"")', () => {
  assert.equal(partsWIB("bukan-tanggal"), null);
  assert.equal(partsWIB(null), null);
  assert.equal(partsWIB(123), null);
  assert.equal(fmtDateTime("bukan-tanggal"), "");
  assert.equal(fmtDateTime(null), "");
});

test("fmtWindow: awal tanggal pendek, akhir tanggal+jam WIB", () => {
  assert.equal(
    fmtWindow("2026-12-12T16:25:56Z", "2026-12-13T16:25:56Z"),
    "12/12 – 13/12 23:25 WIB",
  );
  // Batas hari: awal 00:30 WIB, akhir 00:30 WIB hari berikutnya.
  assert.equal(
    fmtWindow("2026-12-12T17:30:00Z", "2026-12-13T17:30:00Z"),
    "13/12 – 14/12 00:30 WIB",
  );
});

test("fmtWindow: input rusak atau bukan-string menghasilkan kosong", () => {
  assert.equal(fmtWindow("bukan-tanggal", "2026-12-13T16:25:56Z"), "");
  assert.equal(fmtWindow("2026-12-12T16:25:56Z", null), "");
  assert.equal(fmtWindow(null, 123), "");
});

test('timeAgo: sampah menjadi "", 30 menit lalu berlabel menit', () => {
  assert.equal(timeAgo("bukan-tanggal"), "");
  assert.equal(timeAgo(null), "");
  const iso30m = new Date(Date.now() - 30 * 60000).toISOString();
  assert.equal(timeAgo(iso30m), "30 menit lalu");
});

// --- P1: URL builders ---------------------------------------------------------

test("osmUser/osmMsg: username dienkode encodeURIComponent", () => {
  assert.equal(
    osmUser("a b/c?d"),
    "https://www.openstreetmap.org/user/a%20b%2Fc%3Fd",
  );
  assert.equal(
    osmMsg("a b"),
    "https://www.openstreetmap.org/messages/new/a%20b",
  );
  assert.equal(
    osmUser("plainuser"),
    "https://www.openstreetmap.org/user/plainuser",
  );
});

test("osmCs: id dienkode encodeURIComponent untuk mencegah traversal jalur", () => {
  assert.equal(osmCs("123"), "https://www.openstreetmap.org/changeset/123");
  assert.equal(osmCs(123), "https://www.openstreetmap.org/changeset/123");
  // Karakter seperti "/" dan ".." dienkode agar tidak mengubah jalur URL.
  assert.equal(
    osmCs("1/../x"),
    "https://www.openstreetmap.org/changeset/1%2F..%2Fx",
  );
});

// --- P2: loadMoreFitCount -----------------------------------------------------

test("loadMoreFitCount: tanpa baris valid mengembalikan null (bukan angka)", () => {
  assert.equal(
    loadMoreFitCount(
      { rowCount: 0, rowsH: 0, topChrome: 0, slotH: 0, bottomChrome: 0 },
      100,
      10,
    ),
    null,
  );
  assert.equal(
    loadMoreFitCount(
      { rowCount: 3, rowsH: 0, topChrome: 0, slotH: 0, bottomChrome: 0 },
      100,
      10,
    ),
    null,
  );
});

test("loadMoreFitCount: ruang tak positif berarti minimum 5 baris", () => {
  assert.equal(
    loadMoreFitCount(
      { rowCount: 5, rowsH: 100, topChrome: 60, slotH: 30, bottomChrome: 20 },
      100,
      10,
    ),
    5,
  );
});

test("loadMoreFitCount: hasil di-clamp minimum 5 dan maksimum total", () => {
  // Ruang besar tetapi total hanya 3: Math.max(5, min(3, fit)) tetap 5 —
  // minimum menang atas total kecil (perilaku saat ini, dipin).
  assert.equal(
    loadMoreFitCount(
      { rowCount: 1, rowsH: 10, topChrome: 0, slotH: 0, bottomChrome: 0 },
      1000,
      3,
    ),
    5,
  );
  // Fit 4 baris dinaikkan ke minimum 5.
  assert.equal(
    loadMoreFitCount(
      { rowCount: 2, rowsH: 100, topChrome: 0, slotH: 0, bottomChrome: 0 },
      220,
      10,
    ),
    5,
  );
});

test("loadMoreFitCount: kasus normal dan clamp ke total", () => {
  assert.equal(
    loadMoreFitCount(
      { rowCount: 2, rowsH: 100, topChrome: 0, slotH: 0, bottomChrome: 0 },
      1000,
      10,
    ),
    10,
  );
  assert.equal(
    loadMoreFitCount(
      { rowCount: 2, rowsH: 100, topChrome: 0, slotH: 0, bottomChrome: 0 },
      1000,
      30,
    ),
    20,
  );
});

test("loadMoreFitCount: bottomChrome intrinsik (padding bawah, bukan spasi putih) tidak menyerap ruang yang akan diisi", () => {
  // Kartua pendek: 5 baris (200px), topChrome 20, slot 40, padding bawah 20.
  // Tetangga 400px. Ruang = 400 - 20 - 40 - 20 = 320, avg = 40 -> fit 8.
  assert.equal(
    loadMoreFitCount(
      { rowCount: 5, rowsH: 200, topChrome: 20, slotH: 40, bottomChrome: 20 },
      400,
      10,
    ),
    8,
  );
  // Jika total baru 6, di-clamp ke 6 (isi semua, tidak ada spasi tersisa).
  assert.equal(
    loadMoreFitCount(
      { rowCount: 5, rowsH: 200, topChrome: 20, slotH: 40, bottomChrome: 20 },
      400,
      6,
    ),
    6,
  );
  // Saat sudah pas (tinggi asli sama dengan target), fit = jumlah saat ini
  // dan tidak ada perubahan (kondisi stabil, tidak osilasi).
  assert.equal(
    loadMoreFitCount(
      { rowCount: 8, rowsH: 320, topChrome: 20, slotH: 40, bottomChrome: 20 },
      400,
      10,
    ),
    8,
  );
});

// --- P2: kontrak sample.data.json ---------------------------------------------

test("kontrak: kunci normalizeData(sample) ⊆ KUNCI_WAJIB ∪ {sample} dan semua wajib hadir", () => {
  // Cermin src/osmstatsindonesia/check_output.py:22-28 (KUNCI_WAJIB). Uji terdahulu hanya
  // membandingkan daftar dengan dirinya sendiri (tautologi); kini kunci nyata
  // hasil normalizeData atas sample.data.json dibandingkan satu per satu.
  // Perbarui daftar ini bersamaan bila KUNCI_WAJIB Python berubah.
  const KUNCI_WAJIB = [
    "generated_at",
    "window",
    "summary",
    "trend",
    "top_contributors",
    "top_adders",
    "top_modifiers",
    "top_deleters",
    "top_tags",
    "osmose",
    "actions",
    "top_provinces",
    "top_regencies",
    "new_mappers",
    "discussions",
    "top_editors",
    "hashtags",
    "hours_wib",
    "map_points",
    "review",
    "notes",
    "tasking_manager",
    "organised_editing",
    "organised_configured",
    "forum",
  ];
  const raw = JSON.parse(
    fs.readFileSync(
      path.join(__dirname, "..", "..", "site", "data", "sample.data.json"),
      "utf8",
    ),
  );

  const d = normalizeData(raw);

  // Tak ada kunci liar di luar kontrak Python (selain "sample" opsional),
  // dan setiap kunci wajib yang dibaca render benar-benar ada di hasil.
  for (const k of Object.keys(d))
    assert.ok(
      KUNCI_WAJIB.includes(k) || k === "sample",
      `kunci output ${k} di luar kontrak Python`,
    );
  for (const k of KUNCI_WAJIB)
    assert.ok(k in d, `kunci wajib ${k} hilang dari output normalizeData`);
});

test("kontrak: sample.data.json ternormalisasi mempertahankan field KPI kritis", () => {
  const raw = JSON.parse(
    fs.readFileSync(
      path.join(__dirname, "..", "..", "site", "data", "sample.data.json"),
      "utf8",
    ),
  );

  const d = normalizeData(raw);

  // Nilai contoh saat ini (site/data/sample.data.json): bila fixture berubah dan
  // uji ini gagal, perbarui angka pin di bawah mengikuti fixture.
  assert.equal(d.summary.contributors, 180);
  assert.equal(d.summary.changesets, 420);
  assert.equal(d.actions.create.total, 30000);
  assert.equal(d.actions.create.node, 24000);
  assert.equal(d.actions.modify.total, 15000);
  assert.equal(d.actions.delete.total, 7000);
  assert.equal(d.trend.previous.contributors, 165);
  assert.equal(d.trend.previous.new_mappers, 15);
  assert.equal(d.trend.daily.length, 7);
  assert.equal(d.hours_wib.length, 24);
  assert.equal(d.hours_wib[0], 950);
  assert.equal(d.new_mappers.count, 12);
  assert.equal(d.new_mappers.definition_days, 1);
  assert.equal(d.new_mappers.list.length, 12);
  assert.equal(d.top_contributors[0].changes, 5000);
  assert.ok(
    [40, 10, 12, 9, 10, 3].every(
      (n, i) =>
        [
          d.map_points.length,
          d.top_provinces.length,
          d.top_tags.length,
          d.top_editors.length,
          d.hashtags.length,
          d.organised_editing.length,
        ][i] === n,
    ),
  );
  // Bagian opsional contoh adalah objek hidup, bukan null.
  for (const k of ["osmose", "notes", "forum", "tasking_manager", "review"])
    assert.ok(
      d[k] && typeof d[k] === "object" && !Array.isArray(d[k]),
      `${k} harus objek pada contoh`,
    );
  assert.equal(d.window.start, "2026-12-12T16:25:56Z");
  assert.equal(d.generated_at, "2026-12-13T16:25:56Z");
  assert.equal(d.sample, true);
});

// --- P2: wiring statik esc() pada sink render -------------------------------
//
// Kontrak: blok render DOM (~800 baris di site/js/app.js) tidak pernah tereksekusi
// oleh node --test, yang hanya mengimpor helper murni. Menghapus esc() pada
// satu sink username/judul/komentar akan lolos semua uji perilaku di atas —
// itulah survivor N20. Uji statik ini membaca sumber app.js dan memin setiap
// interpolasi field terkendali-OSM pada sink innerHTML/bindPopup: baris sink
// harus tetap mengandung esc(<field>) (atau tag()/extLink() yang sendirinya
// me-esc), dan jumlah kemunculan setiap sink diduplikasi dipin persis.
// Bila render diubah sah-sah saja, perbarui daftar pin di bawah mengikuti kode.
// APP_JS_PATH memungkinkan pengujian salinan sementara (mutasi esc dihapus)
// tanpa menyentuh berkas repo; default membaca site/js/app.js asli.

const APP_JS_PATH =
  process.env.APP_JS_PATH ||
  path.join(__dirname, "..", "..", "site", "js", "app.js");
const appSrc = fs.readFileSync(APP_JS_PATH, "utf8");
const appLines = appSrc.split("\n");

const countOf = (needle) => appSrc.split(needle).length - 1;
// Baris pertama yang mengandung needle; kegagalan menamai sink yang hilang.
function lineWith(needle) {
  const i = appLines.findIndex((l) => l.includes(needle));
  assert.ok(i >= 0, `sink tidak ditemukan di sumber: ${needle}`);
  return appLines[i];
}

test("wiring: kontributor teratas memakai esc(r.user) pada baris sink-nya", () => {
  assert.ok(lineWith("const userName = esc(r.user)").includes("esc(r.user)"));
  assert.equal(countOf("esc(r.user)"), 4);
});

test("wiring: provinsi memakai esc(provID(r.province))", () => {
  assert.ok(
    lineWith("const provName = esc(provID(r.province))").includes(
      "esc(provID(r.province))",
    ),
  );
  assert.equal(countOf("esc(provID(r.province))"), 1);
});

test("wiring: kabupaten memakai esc(r.regency), notes memakai esc(n.regency)", () => {
  assert.ok(lineWith("label: esc(r.regency)").includes("esc(r.regency)"));
  assert.equal(countOf("esc(r.regency)"), 1);
  assert.ok(lineWith("esc(n.regency)").includes("esc(n.regency)"));
  assert.equal(countOf("esc(n.regency)"), 1);
});

test("wiring: tag dan hashtag memakai esc(r.tag) di kedua sink", () => {
  // Dua sink: daftar tags dan tautan hashtag; mutasi satu esc harus gagal.
  assert.ok(lineWith("`<code>${esc(r.tag)}</code>`").includes("esc(r.tag)"));
  assert.ok(lineWith("osmchaHashtag(r.tag)").includes("esc(r.tag)"));
  assert.equal(countOf("esc(r.tag)"), 2);
});

test("wiring: editor memakai esc(r.editor)", () => {
  assert.ok(lineWith("(r) => esc(r.editor)").includes("esc(r.editor)"));
  assert.equal(countOf("esc(r.editor)"), 1);
});

test("wiring: tasking manager memakai esc(p.name) dan esc(p.organisation)", () => {
  assert.ok(
    lineWith("const projectName = esc(p.name)").includes("esc(p.name)"),
  );
  assert.ok(
    lineWith("const orgName = esc(p.organisation").includes(
      "esc(p.organisation",
    ),
  );
  assert.equal(countOf("esc(p.name)"), 1);
});

test("wiring: mapper baru memakai esc(u.name) dan esc(provID(u.province))", () => {
  assert.ok(lineWith("const userName = esc(u.name)").includes("esc(u.name)"));
  assert.ok(
    lineWith("esc(provID(u.province))").includes("esc(provID(u.province))"),
  );
  assert.equal(countOf("esc(u.name)"), 1);
  assert.equal(countOf("esc(provID(u.province))"), 1);
});

test("wiring: diskusi memakai esc(c.comment), esc(c.user), esc(c.id) di kedua konteks", () => {
  // c.comment/c.user/c.id muncul di diskusi dan review; keduanya dipin.
  assert.ok(
    lineWith("const commentText = esc(c.comment)").includes("esc(c.comment)"),
  );
  assert.equal(countOf("esc(c.comment)"), 2);
  assert.equal(countOf("esc(c.user)"), 2);
  assert.equal(countOf("esc(c.id)"), 2);
  assert.equal(countOf("esc(provID(c.province))"), 2);
});

test("wiring: forum memakai esc(topic.title), esc(topic.source), esc(topic.last_poster)", () => {
  assert.ok(
    lineWith("const topicTitle = esc(topic.title)").includes(
      "esc(topic.title)",
    ),
  );
  const forumLine = lineWith("esc(topic.source)");
  assert.ok(forumLine.includes("esc(topic.source)"));
  assert.ok(forumLine.includes("esc(topic.last_poster"));
  assert.equal(countOf("esc(topic.title)"), 1);
  assert.equal(countOf("esc(topic.source)"), 1);
});

test("wiring: organised memakai esc(r.team)", () => {
  assert.ok(lineWith("const teamName = esc(r.team)").includes("esc(r.team)"));
  assert.equal(countOf("esc(r.team)"), 1);
});

test("wiring: review memakai tag(x) untuk reasons dan esc(c.user) pada baris yang sama", () => {
  const reviewLine = lineWith('tag(x, "warn")');
  assert.ok(reviewLine.includes("tag(x,"));
  assert.ok(reviewLine.includes("esc(c.user)"));
  assert.ok(reviewLine.includes("esc(provID(c.province))"));
});

test("wiring: notes memakai esc(n.text), esc(n.by), esc(n.closed_by) di kedua cabang", () => {
  assert.ok(lineWith("const noteText = esc(n.text)").includes("esc(n.text)"));
  assert.ok(lineWith("let sub = `${esc(n.by)}").includes("esc(n.by)"));
  assert.ok(lineWith("esc(n.closed_by").includes("esc(n.closed_by"));
  assert.equal(countOf("esc(n.closed_by"), 2);
  assert.equal(countOf("esc(n.by)"), 1);
});

test("wiring: osmose memakai esc(r.title) dan tag(r.level) untuk level", () => {
  assert.ok(
    lineWith("const titleText = esc(r.title)").includes("esc(r.title)"),
  );
  assert.ok(lineWith("tag(r.level").includes("tag(r.level"));
  assert.equal(countOf("esc(r.title)"), 1);
});

test("wiring: peta memakai esc(user) pada daftar dan bindPopup, esc(idStr) di kedua jalur", () => {
  // Daftar di bawah peta dan popup peta sama-sama menginterpolasi user mentah
  // dari map_points — keduanya wajib esc. idStr dipin pada dua sink (daftar/popup).
  assert.ok(lineWith("<li>${csPart}").includes("${esc(user)}"));
  assert.ok(lineWith("}<br>${esc(user)}").includes("${esc(user)}"));
  assert.ok(lineWith("const idText = `#${esc(idStr)}`").includes("esc(idStr)"));
  assert.ok(
    lineWith("const csText = `Changeset #${esc(idStr)}`").includes(
      "esc(idStr)",
    ),
  );
  assert.equal(countOf("esc(user)"), 2);
  assert.equal(countOf("esc(idStr)"), 2);
});

test("wiring: meta memakai esc(winText)", () => {
  assert.ok(lineWith("<span>${esc(winText)}</span>").includes("esc(winText)"));
  assert.equal(countOf("esc(winText)"), 1);
});

test("wiring: helper inti tetap me-esc — tag(), extLink(), rankedRow title, subText title, infoRow rank", () => {
  // Helper ini fondasi sink lain: tag() me-esc teksnya, extLink() me-esc
  // href/title/cls, rankedRow() dan subText() me-esc atribut title, infoRow() me-esc rank.
  assert.ok(lineWith('return `<span class="tag').includes("${esc(text)}"));
  assert.ok(lineWith('title="${esc(title)}"').includes("esc(title)"));
  assert.ok(lineWith("rank === listDot").includes("esc(rank)"));
  assert.equal(countOf("esc(safeUrl(href))"), 2); // extLink + btnLink
  assert.equal(countOf("esc(title)"), 3); // subText + rankedRow + extLink
  assert.equal(countOf("esc(text)"), 1);
  assert.equal(countOf("esc(rank)"), 1);
  assert.equal(countOf("esc(cls)"), 1);
});

test("wiring: total kemunculan esc( tidak kurang dari pin renderer", () => {
  // Jaring pengaman agregat: penghapusan esc() di sink mana pun yang tidak
  // tercakup daftar per-field di atas tetap menurunkan jumlah total.
  // Nilai saat ini 47 (termasuk definisi helper; +1 untuk esc(n.regency)
  // pada catatan peta). Turunkan pin ini hanya
  // bersamaan dengan perubahan render yang disengaja dan terverifikasi.
  assert.ok(
    countOf("esc(") >= 42,
    `total esc( adalah ${countOf("esc(")}, di bawah pin 42`,
  );
});
