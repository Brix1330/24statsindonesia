import { minify } from "@node-minify/core";
import { lightningCss } from "@node-minify/lightningcss";
import { minifyHtml } from "@node-minify/minify-html";
import { oxc } from "@node-minify/oxc";

// Minify site assets on GitHub Pages CI/CD. Compressors are not saved to the repo;
// minified output only exists in the uploaded artifact and is not committed.
await minify({
  compressor: oxc,
  input: "site/js/app.js",
  output: "site/js/app.min.js",
});
await minify({
  compressor: lightningCss,
  input: "site/css/styles.css",
  output: "site/css/styles.min.css",
});
await minify({
  compressor: minifyHtml,
  input: "site/index.html",
  output: "site/index.html",
});

console.log("Site minified: app.min.js, styles.min.css, index.html");
