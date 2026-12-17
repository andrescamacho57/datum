/* datum.js: the script of the search form (leg E1), on every page that has the form. Since leg H1 the home page also loads motion.js. It changes the Search button's label while a search runs, and it does nothing else.

   Why it exists: a search takes a second or two, because the note goes to the extraction step
   first. Without a sign, a tap on Search looks as if nothing happened.

   What it may never do: read what was typed, send a request, keep anything, or stop the form
   from being sent. It reads no field's contents and it holds no word of its own: the label it
   shows comes from the page, which took it from wording.py. Every page works the same with this
   file missing or switched off, because the form is a plain HTML form that the browser sends by
   itself. A second tap sends the form a second time, as it does with no script. */
(function () {
  "use strict";

  document.addEventListener("submit", function (event) {
    var button = event.target.querySelector("button[data-busy]");
    if (!button) { return; }                                // not the search form
    if (!button.hasAttribute("data-idle")) {
      button.setAttribute("data-idle", button.textContent); // the label to put back, kept the first time only
    }
    button.textContent = button.getAttribute("data-busy");
    button.setAttribute("aria-busy", "true");               // a screen reader is told too, and the style sheet draws the spinner from this
  });

  window.addEventListener("pageshow", function () {         // the Back button can show this page again exactly as it was left
    document.querySelectorAll("button[aria-busy]").forEach(function (button) {
      button.textContent = button.getAttribute("data-idle");
      button.removeAttribute("aria-busy");
    });
  });
}());
