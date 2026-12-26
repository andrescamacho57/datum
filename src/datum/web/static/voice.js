/* voice.js: the microphone in the search box. A tap, and the browser types what it hears into the box.

   How it works: the browser itself turns speech into text (the Web Speech API). It is free and needs no key, and no
   recording ever reaches Datum. The browser asks for the microphone, and it decides where the speech is read: on the
   device, or by the browser maker's own service. The privacy page says so.

   What it does:
     1. The button is hidden in the page and is shown only by a browser that can listen, or on an iPhone or iPad (4). Without this file, or in a
        browser that can't, the page is the one it always was, and a phone's keyboard still has its own microphone.
     2. A tap starts it and the words appear as they are heard. It stops by itself a moment after the last word, or
        with a second tap. It never sends the form: one wrong letter can mean another company, so a person reads the
        words first and taps Search.
     3. New words take the place of what the box held, and only once something was heard. When a person types, it
        stops at once. Only on an iPhone or iPad does it move the keyboard's place on the page.
     4. On an iPhone or an iPad it doesn't listen at all. There the browser says that it listens and then often hears nothing, in
        Safari and in Chrome alike, and no simple repair is known (https://bugs.webkit.org/show_bug.cgi?id=321436, open in
        December 2026). So the tap opens the keyboard, and a line says to use the keyboard's own microphone, which works.

   What it may never do: read what the box holds, send a request, keep anything, or stop the form. It holds no
   sentence: each one stands on the button in the page, which took it from wording.py. */
(function () {
  "use strict";

  var Listener = window.SpeechRecognition || window.webkitSpeechRecognition;
  var button = document.querySelector(".mic");
  var APPLE = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);   // an iPad calls itself a Mac, and no Mac has a touch screen
  if (!button || !(APPLE || (Listener && window.isSecureContext))) { return; }

  var PAUSE = 2200;                                         // milliseconds without a new word before it stops: long enough for the breath between a name and its city, where a browser left alone stops and loses the city
  var LONGEST = 20000;                                      // it never listens longer than this, whatever it hears, and never waits longer for the browser to start
  var LAST_WORDS = 2500;                                    // how long the browser has to finish once it was told to stop. Some never say that they have
  var box = document.querySelector("#note");
  var says = document.querySelector(".heard");
  var name = button.querySelector(".unseen");
  var current = null;                                       // the one time it is listening now, or null

  // A browser writes a ZIP code said digit by digit as "3 2256" or "three two two five six", and house number 8586 as "85 86". The
  // search reads neither. So the last digits are joined when they make a ZIP code of Florida, which begins with 32, 33 or 34, and
  // so are the first ones when a street follows. "St" doesn't count as a street, because St Augustine and St Cloud are cities, and
  // neither does a street word right after the numbers, because "100 40 Street" is house 100. "24 7" and "1 800" begin names.
  var DIGITS = { zero: "0", oh: "0", one: "1", two: "2", three: "3", four: "4", five: "5", six: "6", seven: "7", eight: "8", nine: "9" };
  var STREETS = "(?:street|avenue|ave|road|rd|drive|dr|boulevard|blvd|parkway|pkwy|lane|ln|court|circle|highway|hwy|way|terrace|trail)\\b";
  var HOUSE = new RegExp("^(?!24 7 |1 8\\d\\d )\\d+(?: \\d+)+(?= (?!" + STREETS + ")[a-z].* " + STREETS + ")", "i");
  function tidy(words) {
    var parts = words.split(/\s+/), zip = "", from = parts.length;
    while (from > 0 && zip.length < 5) {
      var part = parts[from - 1].toLowerCase().replace(/[.,-]/g, "");
      var digits = DIGITS[part] || part;
      if (!/^\d+$/.test(digits)) { break; }
      zip = digits + zip;
      from -= 1;
    }
    if (/^3[234]\d{3}$/.test(zip) && from > 0) { parts.splice(from, parts.length, zip); }
    return parts.join(" ").replace(HOUSE, function (number) {
      var joined = number.replace(/ /g, "");
      return joined.length <= 5 ? joined : number;
    });
  }

  // Some phones give the same words again, longer each time, as if each were a new piece: "Publix", "Publix Super", "Publix Super
  // Markets". A piece that begins with everything so far, or with the piece before it, takes its place. Any other comes after them.
  function together(results) {
    var pieces = [];
    function begins(piece, words) { return piece.toLowerCase().indexOf(words.toLowerCase()) === 0; }
    Array.prototype.forEach.call(results, function (result) {
      var piece = result[0].transcript.trim();
      if (!piece) { return; }
      if (begins(piece, pieces.join(" "))) { pieces = [piece]; }
      else if (begins(piece, pieces[pieces.length - 1])) { pieces[pieces.length - 1] = piece; }
      else { pieces.push(piece); }
    });
    return pieces.join(" ");
  }

  function show(on) {
    button.classList.toggle("on", on);
    box.form.classList.toggle("listening", on);
    name.textContent = button.getAttribute(on ? "data-stop" : "data-start");
  }

  function listen() {
    var ear = new Listener();
    var heard = false, stopping = false, problem = "", quiet = 0;
    var longest = window.setTimeout(stop, LONGEST);

    function finish(message) {                              // the one way out. `current` makes it run once, and makes every later event of this ear count for nothing
      if (current !== ear) { return; }
      current = null;
      window.clearTimeout(quiet);
      window.clearTimeout(longest);
      show(false);
      says.textContent = message ? button.getAttribute(message) : "";
    }
    function done() { finish(heard ? "data-check" : problem || "data-nothing"); }
    function stop() {
      stopping = true;
      window.clearTimeout(quiet);
      quiet = window.setTimeout(function () { ear.abort(); done(); }, LAST_WORDS);
      ear.stop();
    }
    ear.halt = stop;
    ear.drop = function () { finish(""); ear.abort(); };    // somebody types, or sends the form, or leaves the page: nothing heard from now on may change the box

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
      var words = together(event.results);
      if (!words) { return; }
      heard = true;
      box.value = tidy(words).slice(0, box.maxLength);          // a script can write past the box's own limit, so it is kept here
      if (stopping) { return; }                             // the last words may still get better, but they don't make it listen longer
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

  if (APPLE) {
    var opened = false;
    button.addEventListener("click", function () {
      opened = true;
      says.textContent = button.getAttribute("data-keyboard");
      box.focus();                                          // this is what opens the keyboard
      box.select();                                         // so that a second try takes the place of the first, as it does elsewhere
    });
    box.addEventListener("input", function () {             // the first words are there, spoken or typed
      if (opened) { opened = false; says.textContent = button.getAttribute("data-check"); }   // once: a screen reader reads each change aloud
    });
    button.hidden = false;
    box.classList.add("beside-mic");
    return;
  }

  button.addEventListener("click", function () {
    if (current) { current.halt(); } else { listen(); }
  });
  function drop() { if (current) { current.drop(); } }
  box.addEventListener("input", drop);                      // a person typed: from here on the box is theirs. What this file writes makes no such event
  box.form.addEventListener("submit", drop);
  window.addEventListener("pagehide", drop);

  button.hidden = false;
  box.classList.add("beside-mic");                          // room for the button at the end of the box
}());
