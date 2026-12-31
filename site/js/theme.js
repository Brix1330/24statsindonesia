(function () {
  var darkMedia = window.matchMedia("(prefers-color-scheme: dark)");
  var themeColor = function () {
    return darkMedia.matches ? "#000000" : "#f2f2f7";
  };

  var meta = document.querySelector('meta[name="theme-color"]:not([media])');
  if (meta) {
    var syncMeta = function () {
      meta.setAttribute("content", themeColor());
    };
    syncMeta();
    darkMedia.addEventListener("change", syncMeta);
  }

  var link = document.querySelector('link[rel="manifest"]');
  if (link) {
    var buildManifest = function () {
      return {
        name: "24 Jam OSM Indonesia",
        short_name: "24 Jam OSM",
        description:
          "Statistik OpenStreetMap Indonesia dalam 24 jam terakhir, diperbarui setiap jam.",
        lang: "id",
        start_url: ".",
        scope: ".",
        display: "minimal-ui",
        background_color: "#ffffff",
        theme_color: themeColor(),
        icons: [
          {
            src: "assets/favicon-192.webp",
            sizes: "192x192",
            type: "image/webp",
          },
          {
            src: "assets/favicon-512.webp",
            sizes: "512x512",
            type: "image/webp",
          },
        ],
      };
    };
    var applyManifest = function () {
      link.href = URL.createObjectURL(
        new Blob([JSON.stringify(buildManifest())], {
          type: "application/json",
        }),
      );
    };
    applyManifest();
    darkMedia.addEventListener("change", applyManifest);
  }
})();
