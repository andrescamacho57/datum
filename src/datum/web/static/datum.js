/* datum.js: the one script of the web app (leg E1). It shows that a search has started, and it does nothing else.

   Why it exists: a search takes a second or two, because the note goes to the extraction step
   first. Without a sign, a tap on Search looks as if nothing happened, and a second tap sends
   the note a second time.

   What it may never do: read what was typed, send a request, or keep anything. It reads no
   field's contents and it holds no word of its own: the label it shows comes from the page, which
   took it from wording.py. Every page works the same with this file missing or switched off,
   because the form is a plain HTML form that the browser sends by itself. */
(function () {
  "use strict";
  var sent = false;                                         // true from the first tap until the page is shown again

  document.addEventListener("submit", function (event) {
    var button = event.target.querySelector("button[data-busy]");
    if (!button) { return; }                                // not the search form
    if (sent) { event.preventDefault(); return; }           // a second tap sends nothing
    sent = true;
    button.setAttribute("data-idle", button.textContent);   // the label to put back
    button.textContent = button.getAttribute("data-busy");
    button.setAttribute("aria-busy", "true");               // a screen reader is told too, and the style sheet draws the spinner from this
  });

  window.addEventListener("pageshow", function () {         // the Back button can show this page again exactly as it was left
    sent = false;
    document.querySelectorAll("button[aria-busy]").forEach(function (button) {
      button.textContent = button.getAttribute("data-idle");
      button.removeAttribute("aria-busy");
    });
  });
}());
