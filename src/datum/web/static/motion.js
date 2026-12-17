/* motion.js: the home page's movement as it scrolls (leg H1). No library, and nothing from another site.

   What it does, all of it decoration:
     1. Reveal: a section's heading and cards fade up the first time they come onto the screen.
     2. Parallax: in the hero, the two hills, the search box and the heading drift apart a little as the page scrolls.
     3. Typing: the search box shows an example being typed, as its placeholder. The examples come from the
        page, which took them from site_text.py. This file holds no word of its own.
     4. Progress: a thin line across the top grows with the scroll.
     5. Steps: a line draws itself across the four steps as they come into view.

   When it does nothing: someone who asked their device for less motion (prefers-reduced-motion) gets none of
   it, and neither does a browser too old to watch the screen (IntersectionObserver). The page is then exactly
   the page a browser with scripts switched off shows, which is complete: this file adds no content.

   If the device is asked for less motion while the page is open, the typing stops and its placeholder is taken
   away, the numbers stop changing, and the style sheet stands everything still.

   What it may never do: read what was typed, send a request, keep anything, stop the form, or change what the
   form sends. It never reads a field's contents and never listens for a key or a submit. It does write the
   search box's placeholder, which is not what was typed, and it sets four numbers that static/datum.css turns
   into movement, one of which moves the form a few pixels up the screen. */
(function () {
  "use strict";

  var root = document.documentElement;
  var less = window.matchMedia("(prefers-reduced-motion: reduce)");   // asked again before every later change, in case the setting is turned on while the page is open
  if (less.matches || !("IntersectionObserver" in window)) { return; }
  root.classList.add("motion");                            // from here on the style sheet's rules for movement apply

  // 1. Reveal. Each piece waits a little longer than the one before it in its row, up to five.
  var pieces = document.querySelectorAll(".band .head, .band .card, .band .fine, .faq details, .portrait, .closing");
  var watcher = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) { entry.target.classList.add("in"); watcher.unobserve(entry.target); }
    });
  }, { threshold: 0.15, rootMargin: "0px 0px -6% 0px" });
  pieces.forEach(function (piece) {
    var place = Array.prototype.indexOf.call(piece.parentElement.children, piece);
    piece.classList.add("reveal");
    piece.style.setProperty("--d", (Math.min(place, 5) * 0.09) + "s");
    watcher.observe(piece);
  });
  window.setTimeout(function () {                          // a piece already on the screen is never left hidden, whatever the watcher did
    pieces.forEach(function (piece) {
      if (piece.getBoundingClientRect().top < window.innerHeight) { piece.classList.add("in"); }
    });
  }, 1200);

  // 4. Progress: the line is made here, so a page with no script has no empty element.
  var line = document.createElement("div");
  line.className = "progress";
  line.setAttribute("aria-hidden", "true");
  document.body.appendChild(line);

  // 2, 4 and 5. One reading of the scroll per frame, written as three numbers from 0 to 1.
  var steps = document.querySelector(".steps");
  var waiting = false;
  function measure() {
    waiting = false;
    if (less.matches) { return; }
    var most = root.scrollHeight - window.innerHeight;
    root.style.setProperty("--sp", most > 0 ? (window.scrollY / most).toFixed(4) : "0");
    root.style.setProperty("--p", Math.min(1, window.scrollY / 600).toFixed(4));
    if (steps) {
      var top = steps.getBoundingClientRect().top;
      root.style.setProperty("--steps", Math.max(0, Math.min(1, (window.innerHeight * 0.85 - top) / (window.innerHeight * 0.5))).toFixed(3));
    }
  }
  window.addEventListener("scroll", function () {
    if (!waiting) { waiting = true; window.requestAnimationFrame(measure); }
  }, { passive: true });
  measure();

  // 3. Typing. The examples are on the page, in data-typing, with a bar between them.
  var land = document.querySelector("[data-typing]");
  var box = land && land.querySelector("#note");
  var examples = land ? land.getAttribute("data-typing").split("|").filter(Boolean) : [];
  if (box && examples.length) {
    var which = 0, shown = 0, erasing = false;
    (function type() {
      if (less.matches) { box.removeAttribute("placeholder"); return; }   // less motion was asked for since the page opened: the typing ends, for good
      var text = examples[which];
      shown += erasing ? -1 : 1;
      box.setAttribute("placeholder", text.slice(0, shown) || " ");
      var pause = erasing ? 28 : 70;
      if (!erasing && shown === text.length) { erasing = true; pause = 1600; }
      else if (erasing && shown === 0) { erasing = false; which = (which + 1) % examples.length; pause = 350; }
      window.setTimeout(type, pause);
    }());
  }
}());
