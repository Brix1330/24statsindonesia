(function () {
  var darkMedia = window.matchMedia("(prefers-color-scheme: dark)");
  var themeColor = function () {
    return darkMedia.matches ? "#000000" : "#f2f2f7";
  };
  var manifestLink = document.querySelector('link[rel="manifest"]');
  if (!manifestLink) {
    return;
  }
  var manifestHref = function () {
    return darkMedia.matches ? "site.dark.webmanifest" : "site.webmanifest";
  };
  var sync = function () {
    var meta = document.querySelector('meta[name="theme-color"]:not([media])');
    if (meta) {
      meta.setAttribute("content", themeColor());
    }
    manifestLink.href = manifestHref();
  };
  sync();
  darkMedia.addEventListener("change", sync);
})();
