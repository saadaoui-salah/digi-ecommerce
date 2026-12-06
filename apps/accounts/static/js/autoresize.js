/* Auto-resize every textarea: autoResize="true". Keeps its current height as a minimum. */
(function () {
  "use strict";

  function resize(ta) {
    var min = parseInt(ta.getAttribute("data-autoresize-min") || "0", 10);
    ta.style.height = "auto";
    ta.style.height = Math.max(ta.scrollHeight, min) + "px";
  }

  function init(root) {
    var areas = (root || document).querySelectorAll("textarea");
    Array.prototype.forEach.call(areas, function (ta) {
      if (ta.getAttribute("data-autoresize-init") === "1") return;
      ta.setAttribute("data-autoresize-init", "1");
      ta.setAttribute("autoResize", "true");
      ta.setAttribute("rows", "30");
      if (!ta.hasAttribute("data-autoresize-min")) {
        ta.setAttribute("data-autoresize-min", String(ta.offsetHeight || 0));
      }
      resize(ta);
      ta.addEventListener("input", function () { resize(ta); });
    });
  }

  function start() { init(document); }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }

  // Admin inlines insert new textareas dynamically.
  document.addEventListener("formset:added", function (e) {
    init((e && e.target) || document);
  });
})();
