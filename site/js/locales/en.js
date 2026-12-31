// Katalog bahasa English. Buka dengan require() di Node untuk tes.
(function () {
  const catalog = {
    ui: {
      language: "Language",
      langId: "ID",
      langEn: "EN",
      ariaLanguage: "Choose language",
    },
    nav: {
      ringkasan: "Summary",
      aktivitas: "Activity",
      komunitas: "Community",
      kualitas: "Data quality",
    },
    skip: {
      toStats: "Skip to statistics",
    },
    rail: {
      ariaLabel: "Navigate sections",
    },
    brand: {
      title: "24 {{unit}} <span>OSM</span> Indonesia",
      unit: "Hour",
    },
    meta: {
      loading: "Last 24 hours statistics — loading data…",
      window: "Last 24-hour window",
      updated: "updated {{ago}}",
      accountCreated: "account created {{date}}",
    },
    map: {
      title: "Edit distribution map",
      listSummary: "Edit locations list",
      noData: "No edit distribution data yet",
      cannotLoad: "Map cannot be loaded",
      toast: "Press Shift + Scroll to zoom",
    },
    section: {
      aktivitas: { title: "Activity" },
      komunitas: { title: "Community" },
      kualitas: { title: "Data quality" },
    },
    card: {
      topContributors: "Top 10 contributors",
      topProvinces: "Top 10 provinces",
      topRegencies: "Top 10 regencies/cities",
      topAdders: "Top 10 most additions",
      topModifiers: "Top 10 most modifications",
      topDeleters: "Top 10 most deletions",
      busyHours: "Busiest hours (WIB)",
      trend7Days: "7-day trend",
      objectsTouched: "Objects touched",
      tagsTouched: "Most touched tags",
      editorsUsed: "Editors used",
      hashtags: "Campaigns and hashtags",
      taskingManager: "Tasking Manager projects",
      newMappers: "New mappers",
      changesetDiscussion: "Changeset discussion",
      forumTopics: "OSM forum topics",
      organisedEditing: "Organized editing",
      changesetsNeedingReview: "Changesets needing review",
      mapNotes: "Map notes",
      osmoseIssues: "Osmose issues",
    },
    footer: {
      text: 'Data © contributors <a href="https://www.openstreetmap.org/copyright" rel="noopener">OpenStreetMap</a> (ODbL). Issues from <a href="https://osmose.openstreetmap.fr" rel="noopener">Osmose</a>. Province and regency/city boundaries from <a href="https://www.geoboundaries.org" rel="noopener">geoBoundaries</a> (CC BY 4.0). Project from <a href="https://tasks.hotosm.org" rel="noopener">HOT Tasking Manager</a>. Updated automatically every hour.',
    },
    toTop: "Back to top",
    noscript: {
      text: 'This page displays OpenStreetMap Indonesia statistics updated every hour and requires JavaScript. Visit <a href="https://www.openstreetmap.org">openstreetmap.org</a> for live data.',
    },
    empty: {
      noData: "No data yet",
      noDataTm: "No active projects",
      noDataDisc: "No discussion",
      noDataForum: "No active topics in the last 24 hours",
      noDataNotes: "No data",
      noDataReview: "No data",
      noDataOsmose: "No data",
      noDataOrg: "No data",
    },
    fail: {
      renderFailed: "Render failed: {{id}}",
      loadFailed: "Failed to load data",
      mapLoadFailed: "Map cannot be loaded",
      tmContactFailed: "Tasking Manager could not be contacted at last update",
      osmoseContactFailed: "Osmose could not be contacted at last update",
      notesContactFailed: "Map notes could not be retrieved at last update",
      forumContactFailed: "Forum could not be contacted at last update",
      objectRenderFailed: "Objects could not be rendered",
    },
    banner: {
      sample: "Sample data loaded",
    },
    notfound: {
      title: "Page not found | 24h OSM Indonesia",
      description:
        "The page you're looking for is not available. Return to the OSM Indonesia statistics dashboard.",
      heading: "The page you're looking for is not available.",
      home: "Back to home",
    },
    kpi: {
      contributors: "active contributors",
      changesets: "changesets",
      created: "created",
      modified: "modified",
      deleted: "deleted",
      newMappers: "new mappers",
      notesOpened: "new map notes",
      forumTopics: "active forum topics",
    },
    action: {
      create: "Created",
      change: "Modified",
      delete: "Deleted",
    },
    loadMore: {
      less: "Show fewer",
      more: "Show more",
    },
    time: {
      justNow: "just now",
      minutesAgo: "{{m}} minutes ago",
      hoursAgo: "{{h}} hours ago",
      daysAgo: "{{d}} days ago",
      monthsAgo: "{{mo}} months ago",
      yearsAgo: "{{y}} years ago",
    },
    delta: {
      zeroPct: "0% vs yesterday",
      plusNew: "+{{n}} new",
      new: "{{n}} new",
      pctVsYesterday: "{{p}}% vs yesterday",
      up: "Up {{diff}} positions from rank {{prev}}",
      down: "Down {{diff}} positions from rank {{prev}}",
      equal: "Stayed at rank {{rank}}",
    },
    unit: {
      changes: "{{n}} changes",
      changesShort: "cs",
      objects: "{{n}} objects",
      objLabel: "objects",
      users: "{{n}} users",
      oneUser: "1 user",
      views: "{{n}} views",
      oneChange: "1 change",
      viewsShort: "views",
      comments: "comments",
      in: "in",
      ofTotal: "of total",
      dash: "–",
    },
    tag: {
      new: "new",
      admin: "admin",
      mod: "mod",
      active: "active",
      done: "done",
    },
    tm: {
      active24h: "{{n}} projects active in the last 24 hours",
      cannotContact: "Tasking Manager could not be contacted at last update",
      mapped: "mapped",
      validated: "validated",
    },
    nm: {
      sub: "{{count}} accounts created in the last {{days}} days editing in Indonesia. Send a welcome message via the button next to their name.",
      within: "in the last {{days}} days",
      noNew: "No new mappers in the last {{days}} days",
      messageBtn: "Message",
      accountCreated: "account created {{date}}",
    },
    disc: {
      comments: "{{n}} comments",
      noDiscussion: "No discussion",
    },
    forum: {
      fromCategory:
        "From {{cat}} and other topics mentioning Indonesia. {{n}} new topics.",
      categoryId: "Indonesia category",
      lastBy: "last by {{user}}",
      noActiveTopics: "No active topics in the last 24 hours",
    },
    review: {
      flaggedDesc:
        "Automatically flagged for large deletions or new accounts with large edits. Not necessarily wrong, just worth a look. {{n}} changesets without comment",
      noData: "Review data not yet available.",
    },
    notes: {
      opened: "opened",
      closed: "closed",
      noText: "(no text)",
      tagDone: "done",
      closedBy: "closed by {{user}}",
      anon: "anon",
    },
    osmose: {
      cannotContact: "Osmose could not be contacted at last update",
      increasedSince: "Increased the most since {{date}}.",
      noIncrease: "No issue type increased in the last 24 hours.",
      currentCount:
        "Current number of open issues (24-hour comparison available after the site has been running for a day).",
      totalOpen: "Total open issues: {{n}}.",
      totalOpenShort: "total open",
    },
    hours: {
      peakNote: "Busiest around {{hour}}",
      peakNoteTrend: "Peak: {{day}} · {{n}} changes · {{c}} contributors",
      missingDays: "{{count}} days with no data.",
      trendNoDataHistory: "No trend data yet. Recording started {{date}}.",
      trendNoData: "No trend data yet.",
      busyLabel:
        "Bar chart of changes per hour (WIB). Peak at {{peakHour}} with {{peakCount}} changes. Total {{total}} changes in 24 hours.",
      incomplete: "Bar chart of changes per hour (WIB). Data incomplete.",
    },
    trend: {
      detail:
        "{{changes}} changes · {{create}} created · {{modify}} modified · {{delete}} deleted · {{contributors}} contributors",
      detailShort:
        "{{create}} created · {{modify}} modified · {{delete}} deleted · {{changes}} total",
    },
    seo: {
      title: "24h OSM Indonesia | Contributor, Province & Osmose Statistics",
      description:
        "OpenStreetMap Indonesia statistics for the last 24 hours: top contributors, most active provinces and regencies/cities, tags, Osmose issues, new mappers, Tasking Manager. Updated hourly.",
      ogTitle: "24h OSM Indonesia | OSM Statistics Today",
      ogDescription:
        "Top contributors, provinces, regencies/cities, tags, and Osmose issues in Indonesia in the last 24 hours. Updated automatically every hour.",
      twitterTitle: "24h OSM Indonesia | OSM Statistics Today",
      twitterDescription:
        "Top contributors, provinces, regencies/cities, tags, and Osmose issues in Indonesia in the last 24 hours.",
      ogLocale: "en_US",
      ldName: "24h OSM Indonesia",
      ldDescription:
        "OpenStreetMap Indonesia activity statistics for the last 24 hours, updated hourly.",
      ldInLanguage: "en-US",
    },
  };
  if (typeof module !== "undefined" && module.exports) module.exports = catalog;
  if (typeof window !== "undefined") window.I18N_EN = catalog;
})();
