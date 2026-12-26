/* voice.js: the microphone in the search box. A tap, and the browser types what it hears into the box.

   How it works: the browser itself turns speech into text (the Web Speech API). It is free and needs no key, and no
   recording ever reaches Datum. The browser asks for the microphone, and it decides where the speech is read: on the
   device, or by the browser maker's own service. The privacy page says so.

   What it does:
     1. The button is hidden in the page and is shown only by a browser that can listen. Without this file, or in a
        browser that can't, the page is the one it always was, and a phone's keyboard still has its own microphone.
     2. A tap starts it and the words appear as they are heard. It stops by itself a moment after the last word, or
        with a second tap. It never sends the form: one wrong letter can mean another company, so a person reads the
        words first and taps Search.
     3. New words take the place of what the box held, and only once something was heard.

   What it may never do: read what the box holds, send a request, keep anything, or stop the form. It holds no
   sentence: each one stands on the button in the page, which took it from wording.py. */
(function () {
  "use strict";

  var Listener = window.SpeechRecognition || window.webkitSpeechRecognition;
  var button = document.querySelector(".mic");
  if (!Listener || !button || !window.isSecureContext) { return; }

  var PAUSE = 2200;                                         // milliseconds without a new word before it stops: long enough for the breath between a name and its city, where a browser left alone stops and loses the city
  var LONGEST = 20000;                                      // it never listens longer than this, whatever it hears, and never waits longer for the browser to start
  var LAST_WORDS = 2500;                                    // how long the browser has to finish once it was told to stop. Some never say that they have
  var box = document.querySelector("#note");
  var search = box.form.querySelector("[data-busy]");
  var says = document.querySelector(".heard");
  var name = button.querySelector(".unseen");
  var current = null;                                       // the one time it is listening now, or null

  // A browser writes a ZIP code said digit by digit as "3 2256" or "three two two five six", and house number 8586 as "85 86". The
  // search reads neither. So the last five digits of a sentence are joined, and so are the numbers in front of a street.
  var DIGITS = { zero: "0", oh: "0", one: "1", two: "2", three: "3", four: "4", five: "5", six: "6", seven: "7", eight: "8", nine: "9" };
  var STREET = /^(\d+(?: \d+)+)(?= .*\b(?:street|st|avenue|ave|road|rd|drive|dr|boulevard|blvd|parkway|pkwy|lane|ln|court|ct|circle|cir|highway|hwy|way|place|pl|terrace|trail)\b)/i;
  function tidy(words) {
    var parts = words.split(/\s+/), zip = "", from = parts.length;
    while (from > 0 && zip.length < 5) {
      var part = parts[from - 1].toLowerCase().replace(/[.,-]/g, "");
      var digits = DIGITS[part] || part;
      if (!/^\d+$/.test(digits)) { break; }
      zip = digits + zip;
      from -= 1;
    }
    if (zip.length === 5 && from > 0) { parts.splice(from, parts.length, zip); }
    return parts.join(" ").replace(STREET, function (number) {
      var joined = number.replace(/ /g, "");
      return joined.length <= 5 ? joined : number;
    });
  }

  function show(on) {
    button.classList.toggle("on", on);
    box.form.classList.toggle("listening", on);
    name.textContent = button.getAttribute(on ? "data-stop" : "data-start");
  }

  function listen() {
    var ear = new Listener();
    var heard = false, problem = "", quiet = 0;
    var longest = window.setTimeout(stop, LONGEST);

    function finish(message) {                              // the one way out. `current` makes it run once, and makes every later event of this ear count for nothing
      if (current !== ear) { return; }
      current = null;
      window.clearTimeout(quiet);
      window.clearTimeout(longest);
      show(false);
      says.textContent = message ? button.getAttribute(message) : "";
    }
    function done() {
      if (current !== ear) { return; }
      finish(heard ? "data-check" : problem || "data-nothing");
      if (heard) { search.focus({ preventScroll: true }); }   // so that Enter searches, and does not start the microphone again
    }
    function stop() {
      window.clearTimeout(quiet);
      quiet = window.setTimeout(function () { ear.abort(); done(); }, LAST_WORDS);
      ear.stop();
    }
    ear.halt = stop;
    ear.drop = function () { finish(""); ear.abort(); };    // the form is on its way, or the page is: nothing heard from now on may change the box

    ear.lang = "en-US";
    ear.interimResults = true;                              // the words as they are heard, and not only at the end
    ear.continuous = true;                                  // a short pause doesn't end it: PAUSE does. Android ignores this and stops at its own pause
    ear.onstart = function () {
      if (current !== ear) { return; }
      says.textContent = button.getAttribute("data-listening");
      window.clearTimeout(longest);                         // the time somebody took to allow the microphone doesn't count
      longest = window.setTimeout(stop, LONGEST);
    };
    ear.onresult = function (event) {
      if (current !== ear) { return; }
      var words = Array.prototype.map.call(event.results, function (result) { return result[0].transcript.trim(); }).filter(Boolean).join(" ");
      if (!words) { return; }
      heard = true;
      box.value = tidy(words).slice(0, box.maxLength);          // a script can write past the box's own limit, so it is kept here
      window.clearTimeout(quiet);
      quiet = window.setTimeout(stop, PAUSE);
    };
    ear.onerror = function (event) {
      problem = { "not-allowed": "data-blocked", "audio-capture": "data-blocked", "no-speech": "data-nothing" }[event.error] || "data-unable";
    };
    ear.onend = done;                                       // comes after every error too

    current = ear;
    show(true);
    says.textContent = button.getAttribute("data-asking");
    try { ear.start(); } catch (error) { finish("data-unable"); }
  }

  button.addEventListener("click", function () {
    if (current) { current.halt(); } else { listen(); }
  });
  box.form.addEventListener("submit", function () { if (current) { current.drop(); } });
  window.addEventListener("pagehide", function () { if (current) { current.drop(); } });

  button.hidden = false;
  box.classList.add("beside-mic");                          // room for the button at the end of the box
}());
