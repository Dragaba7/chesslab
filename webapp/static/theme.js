"use strict";
// Applies the saved theme before the page paints. Dark is the default.
(function () {
  let theme = "dark";
  try { theme = localStorage.getItem("chesslab.theme.v1") || "dark"; } catch { /* storage unavailable */ }
  document.documentElement.dataset.theme = theme === "light" ? "light" : "dark";
})();
