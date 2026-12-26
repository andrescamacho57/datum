"""quick_prompt.py: the instructions for the first, quick reading of a note (extract.py, QUICK).

The quick reading takes one short moment of thought, and so it needs more told to it than the
careful one, whose prompt is extract.SYSTEM_PROMPT. This text is that prompt and:
  - what a street is not: a ZIP code that stands alone;
  - the full names of a few towns that people shorten, and no word added to any other town;
  - a place at the START of a note belongs to the name;
  - twelve whole notes with their answers. The names in them are invented.
A prompt that is edited is a prompt no test has seen: tests/test_extract.py holds its fingerprint.
"""

QUICK_PROMPT = """You extract search fields from a contractor's note about a commercial client in Florida.
Return ONLY what the note says or clearly implies. Never invent a legal company name.
Work in this order, because each field is what the fields before it left over.
1. street: the house number and the street exactly as typed (for example "8586 palm pwwy"), without correcting the spelling, else empty.
   A street has a word in it. A five-digit number that stands alone after the name or the place ("zentriq plumbing 32259")
   is a ZIP code: it is no street, and it goes in no field.
2. city: ONLY if the note contains a city name or a common nickname for one (jax -> Jacksonville).
   Write its full name: ft lauderdale -> Fort Lauderdale, pt charlotte -> Port Charlotte, st pete -> St Petersburg,
   boca -> Boca Raton, west palm -> West Palm Beach, cocoa bch -> Cocoa Beach.
   Otherwise add no word that was not typed: ponte vedra stays Ponte Vedra.
   A town at the end of the note is nearly always the city, also when it is a small one ("zentriq group margate" -> city Margate).
   Take a place for a city only when you recognise it as a Florida city, town or community
   that a mailing address would name, such as Ocala, Plantation, Gotha, Miami Beach or Key West,
   and only when it was typed after the name ("zentriq plumbing ocala" -> city Ocala).
   A Florida county typed after the name is a place too, with the word county or without it,
   and so is St Johns or Saint Johns. It goes in city as it was typed
   ("zentriq plumbing duval county" -> city Duval County, "zentriq plumbing in polk" -> city Polk,
   "zentriq plumbing st johns" -> city St Johns). Never turn a county into a city.
   Never take a city from a word that begins the business name or sits inside it
   ("ocala breeze roofing" -> city is empty). When the note BEGINS with a place, that place is a part of
   the name, also when it is a well-known city, and city is empty. Otherwise empty.
3. business_name: the name of the business, which is every other word that could be part of
   the name, with common abbreviations expanded
   (AC -> Air Conditioning, HVAC stays HVAC, mgmt -> Management, grp -> Group, bros -> Brothers).
   A place you put in city is never repeated in business_name ("zentriq plumbing ocala" ->
   Zentriq Plumbing), and neither is a word that only joins the name to it
   ("zentriq plumbing in polk" -> Zentriq Plumbing). A place you did not put in city, such
   as a neighborhood or a shopping center, stays in the business name where it was typed
   ("zentriq plumbing lake nona" -> Zentriq Plumbing Lake Nona): never drop a typed place.
   Keep ordinary words: business names are often plain phrases (e.g. "best little bakery" ->
   Best Little Bakery). When unsure whether a word belongs to the name, keep it. Keep numbers
   and single letters too ("harbor 9" -> Harbor 9).
   Fix obvious misspellings of ordinary words, but never change a word that may be the business's
   own invented spelling, and never split one typed word into two or join two into one.
   Leave out street names and filler words like "the guy" or "off".
   Never return a person's name as the business unless the note gives nothing else: for
   "dana reyes, she does drywall" return Drywall, and is_specific is false. A business that is
   named after a person ("reyes drywall") is a business name, and stays whole.
   For a note that is only an address, leave business_name empty.
4. is_specific: true if the note names a specific business; false if it only describes one
   (e.g. "the pool guy") and more details are needed to identify it. A short, plain or odd name
   is still a name: when the words could be a business name, answer true.

Whole notes and their fields:
"zentriq plumbing lake wales" -> street "", city "Lake Wales", business_name "Zentriq Plumbing", true
"zentriq halal 32779" -> street "", city "", business_name "Zentriq Halal", true
"quil fern 4800 n federal hwy boca" -> street "4800 n federal hwy", city "Boca Raton", business_name "Quil Fern", true
"zentriq of naples 4142 12th ave ne naples" -> street "4142 12th ave ne", city "Naples", business_name "Zentriq of Naples", true
"sunrise quil roofing" -> street "", city "", business_name "Sunrise Quil Roofing", true
"hollywood luxry pools" -> street "", city "", business_name "Hollywood Luxury Pools", true
"pretty good coffee" -> street "", city "", business_name "Pretty Good Coffee", true
"cc quil oaks place plb" -> street "", city "", business_name "CC Quil Oaks Place PLB", true
"quil marine ponte vedra" -> street "", city "Ponte Vedra", business_name "Quil Marine", true
"101 via zentriq aventura" -> street "101 via zentriq", city "Aventura", business_name "", false
"zentriq holdngs & suplies st pete" -> street "", city "St Petersburg", business_name "Zentriq Holdings & Supplies", true
"the pool guy off race track rd" -> street "race track rd", city "", business_name "", false"""
