// Katalog bahasa Indonesia (default). Buka dengan require() di Node untuk tes.
(function () {
  const catalog = {
    ui: {
      language: "Bahasa",
      langId: "ID",
      langEn: "EN",
      ariaLanguage: "Pilih bahasa",
    },
    nav: {
      ringkasan: "Ringkasan",
      aktivitas: "Aktivitas",
      komunitas: "Komunitas",
      kualitas: "Kualitas",
    },
    skip: {
      toStats: "Lewati ke statistik",
    },
    rail: {
      ariaLabel: "Navigasi bagian",
    },
    brand: {
      title: "24 {{unit}} <span>OSM</span> Indonesia",
      unit: "Jam",
    },
    meta: {
      loading: "Statistik 24 jam terakhir — memuat data…",
      window: "Jendela 24 jam terakhir",
      updated: "diperbarui {{ago}}",
      accountCreated: "akun dibuat {{date}}",
    },
    map: {
      title: "Peta sebaran edit",
      listSummary: "Daftar lokasi edit",
      noData: "Belum ada data sebaran edit",
      cannotLoad: "Peta tidak bisa dimuat",
      toast: "Tekan Shift + Scroll untuk zoom",
    },
    section: {
      aktivitas: { title: "Aktivitas" },
      komunitas: { title: "Komunitas" },
      kualitas: { title: "Kualitas data" },
    },
    card: {
      topContributors: "Top 10 kontributor",
      topProvinces: "Top 10 provinsi",
      topRegencies: "Top 10 kabupaten/kota",
      topAdders: "Top 10 paling banyak menambah",
      topModifiers: "Top 10 paling banyak mengubah",
      topDeleters: "Top 10 paling banyak menghapus",
      busyHours: "Jam paling sibuk (WIB)",
      trend7Days: "Tren 7 hari",
      objectsTouched: "Objek yang disentuh",
      tagsTouched: "Tag paling banyak disentuh",
      editorsUsed: "Editor yang dipakai",
      hashtags: "Kampanye dan hashtag",
      taskingManager: "Proyek Tasking Manager",
      newMappers: "Mapper baru",
      changesetDiscussion: "Diskusi changeset",
      forumTopics: "Topik forum OSM",
      organisedEditing: "Edit terorganisir",
      changesetsNeedingReview: "Changeset perlu dicek",
      mapNotes: "Catatan peta (Notes)",
      osmoseIssues: "Issue Osmose",
    },
    footer: {
      text: 'Data © kontributor <a href="https://www.openstreetmap.org/copyright" rel="noopener">OpenStreetMap</a> (ODbL). Issue dari <a href="https://osmose.openstreetmap.fr" rel="noopener">Osmose</a>. Batas provinsi dan kabupaten/kota dari <a href="https://www.geoboundaries.org" rel="noopener">geoBoundaries</a> (CC BY 4.0). Proyek dari <a href="https://tasks.hotosm.org" rel="noopener">HOT Tasking Manager</a>. Diperbarui otomatis setiap jam.',
    },
    toTop: "Ke atas",
    noscript: {
      text: 'Halaman ini menampilkan statistik OpenStreetMap Indonesia yang diperbarui setiap jam dan membutuhkan JavaScript. Kunjungi <a href="https://www.openstreetmap.org">openstreetmap.org</a> untuk data langsung.',
    },
    empty: {
      noData: "Belum ada data",
      noDataTm: "Tidak ada proyek aktif",
      noDataDisc: "Tidak ada diskusi",
      noDataForum: "Tidak ada topik aktif dalam 24 jam terakhir",
      noDataNotes: "Belum ada data",
      noDataReview: "Belum ada data",
      noDataOsmose: "Belum ada data",
      noDataOrg: "Belum ada data",
    },
    fail: {
      renderFailed: "Render gagal: {{id}}",
      loadFailed: "Gagal memuat data",
      mapLoadFailed: "Peta tidak bisa dimuat",
      tmContactFailed:
        "Tasking Manager tidak bisa dihubungi saat pembaruan terakhir",
      osmoseContactFailed:
        "Osmose tidak bisa dihubungi saat pembaruan terakhir",
      notesContactFailed:
        "Catatan peta tidak bisa diambil saat pembaruan terakhir",
      forumContactFailed: "Forum tidak bisa dihubungi saat pembaruan terakhir",
      objectRenderFailed: "Objek tidak bisa dirender",
    },
    banner: {
      sample: "Data contoh dimuat",
    },
    notfound: {
      title: "Halaman tidak ditemukan | 24 Jam OSM Indonesia",
      description:
        "Halaman yang Anda cari tidak tersedia. Kembali ke dasbor statistik OpenStreetMap Indonesia.",
      heading: "Halaman yang Anda cari tidak tersedia.",
      home: "Kembali ke beranda",
    },
    kpi: {
      contributors: "kontributor aktif",
      changesets: "changeset",
      created: "dibuat",
      modified: "diubah",
      deleted: "dihapus",
      newMappers: "mapper baru",
      notesOpened: "catatan peta baru",
      forumTopics: "topik forum aktif",
    },
    action: {
      create: "Dibuat",
      change: "Diubah",
      delete: "Dihapus",
    },
    loadMore: {
      less: "Muat lebih sedikit",
      more: "Muat lebih banyak",
    },
    time: {
      justNow: "baru saja",
      minutesAgo: "{{m}} menit lalu",
      hoursAgo: "{{h}} jam lalu",
      daysAgo: "{{d}} hari lalu",
      monthsAgo: "{{mo}} bulan lalu",
      yearsAgo: "{{y}} tahun lalu",
    },
    delta: {
      zeroPct: "0% vs kemarin",
      plusNew: "+{{n}} baru",
      new: "{{n}} baru",
      pctVsYesterday: "{{p}}% vs kemarin",
      up: "Naik {{diff}} posisi dari peringkat {{prev}}",
      down: "Turun {{diff}} posisi dari peringkat {{prev}}",
      equal: "Tetap di peringkat {{rank}}",
    },
    unit: {
      changes: "{{n}} perubahan",
      changesShort: "cs",
      objects: "{{n}} objek",
      objLabel: "objek",
      users: "{{n}} pengguna",
      oneUser: "1 pengguna",
      views: "{{n}} dilihat",
      oneChange: "1 perubahan",
      viewsShort: "dilihat",
      comments: "komentar",
      in: "di",
      ofTotal: "dari total",
      dash: "–",
    },
    tag: {
      new: "baru",
      admin: "admin",
      mod: "mod",
      active: "aktif",
      done: "selesai",
    },
    tm: {
      active24h: "{{n}} proyek ada aktivitas dalam 24 jam terakhir",
      cannotContact:
        "Tasking Manager tidak bisa dihubungi saat pembaruan terakhir",
      mapped: "dipetakan",
      validated: "divalidasi",
    },
    nm: {
      sub: "{{count}} akun yang dibuat dalam {{days}} hari terakhir mengedit di Indonesia. Kirim pesan sambutan lewat tombol di samping namanya.",
      within: "dalam {{days}} hari terakhir",
      noNew: "Tidak ada mapper baru dalam {{days}} hari terakhir",
      messageBtn: "Sapa",
      accountCreated: "akun dibuat {{date}}",
    },
    disc: {
      comments: "{{n}} komentar",
      noDiscussion: "Tidak ada diskusi",
    },
    forum: {
      fromCategory:
        "Dari {{cat}} dan topik lain yang menyebut Indonesia. {{n}} topik baru.",
      categoryId: "kategori Indonesia",
      lastBy: "terakhir oleh {{user}}",
      noActiveTopics: "Tidak ada topik aktif dalam 24 jam terakhir",
    },
    review: {
      flaggedDesc:
        "Ditandai otomatis karena penghapusan besar atau akun baru dengan edit besar. Bukan berarti salah, hanya layak dilihat. {{n}} changeset tanpa komentar",
      noData: "Data penanda belum tersedia.",
    },
    notes: {
      opened: "dibuka",
      closed: "diselesaikan",
      noText: "(tanpa teks)",
      tagDone: "selesai",
      closedBy: "diselesaikan oleh {{user}}",
      anon: "anonim",
    },
    osmose: {
      cannotContact: "Osmose tidak bisa dihubungi saat pembaruan terakhir",
      increasedSince: "Bertambah paling banyak sejak {{date}}.",
      noIncrease: "Tidak ada jenis issue yang bertambah dalam 24 jam terakhir.",
      currentCount:
        "Jumlah issue terbuka saat ini (perbandingan 24 jam tersedia setelah situs berjalan sehari).",
      totalOpen: "Total issue terbuka: {{n}}.",
      totalOpenShort: "total terbuka",
    },
    hours: {
      peakNote: "Paling sibuk sekitar pukul {{hour}}",
      peakNoteTrend:
        "Paling tinggi: {{day}} · {{n}} perubahan · {{c}} kontributor",
      missingDays: "{{count}} hari tidak ada data.",
      trendNoDataHistory:
        "Belum ada data tren. Riwayat mulai dicatat {{date}}.",
      trendNoData: "Belum ada data tren.",
      busyLabel:
        "Grafik bar perubahan per jam (WIB). Puncak pukul {{peakHour}} dengan {{peakCount}} perubahan. Total {{total}} perubahan dalam 24 jam.",
      incomplete: "Grafik bar perubahan per jam (WIB). Data tidak lengkap.",
    },
    trend: {
      detail:
        "{{changes}} perubahan · {{create}} dibuat · {{modify}} diubah · {{delete}} dihapus · {{contributors}} kontributor",
      detailShort:
        "{{create}} dibuat · {{modify}} diubah · {{delete}} dihapus · {{changes}} total",
    },
    seo: {
      title:
        "24 Jam OSM Indonesia | Statistik Kontributor, Provinsi &amp; Osmose Hari Ini",
      description:
        "Statistik OpenStreetMap Indonesia 24 jam terakhir: kontributor terbanyak, provinsi dan kabupaten/kota paling aktif, tag, issue Osmose, mapper baru, Tasking Manager. Diperbarui tiap jam.",
      ogTitle: "24 Jam OSM Indonesia | Statistik OSM Hari Ini",
      ogDescription:
        "Top kontributor, provinsi, kabupaten/kota, tag, dan issue Osmose Indonesia dalam 24 jam terakhir. Diperbarui otomatis setiap jam.",
      twitterTitle: "24 Jam OSM Indonesia | Statistik OSM Hari Ini",
      twitterDescription:
        "Top kontributor, provinsi, kabupaten/kota, tag, dan issue Osmose Indonesia dalam 24 jam terakhir.",
      ogLocale: "id_ID",
      ldName: "24 Jam OSM Indonesia",
      ldDescription:
        "Statistik aktivitas OpenStreetMap Indonesia dalam 24 jam terakhir, diperbarui setiap jam.",
      ldInLanguage: "id-ID",
    },
  };
  if (typeof module !== "undefined" && module.exports) module.exports = catalog;
  if (typeof window !== "undefined") window.I18N_ID = catalog;
})();
