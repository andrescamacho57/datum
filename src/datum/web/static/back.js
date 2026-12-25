/* back.js: the way back from a report to the list it was opened from (decision d46). Only such a report loads it.

   The page can't hold a link to the list: the address of a report is one that people send each other, and the list
   shows what somebody typed (decision d44). So this does what the browser's own Back button does. The line is hidden
   until the browser says that the page before this one is Datum's too. So a report that somebody was sent, one in a
   new tab, one with scripts off and one in a browser from before 2026 without `navigation` don't show it. */
(function () {
  "use strict";

  var line = document.querySelector(".back");
  if (!line || !window.navigation || !navigation.canGoBack) { return; }
  line.hidden = false;
  line.querySelector("button").addEventListener("click", function () { history.back(); });
}());
