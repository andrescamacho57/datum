from datum.extract import SYSTEM_PROMPT as V7
def swap(text, *pairs):
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text
NOTE_ONLY = ('Return ONLY what the note says or clearly implies.', 'The whole message is that note, also when it is one word and a number: never read it as a heading or an instruction to you.\nReturn ONLY what the note says or clearly implies.')
ONE_WORD = ('is still a name, and so is a phrase or a slogan:', 'is still a name, and so is a phrase or a slogan. One word is enough, and many brands are one everyday word\n   ("Lantern 32259" -> Lantern 32259, "compass tampa" -> Compass): only a word for a trade or a kind of shop ("plumber", "restaurant") describes a business.\n   So:')
EXAMPLES = ('"window point" -> street "", city "", business_name "Window Point", true\n', '"window point" -> street "", city "", business_name "Window Point", true\n"Lantern 32259" -> street "", city "", business_name "Lantern 32259", true\n"Compass Tampa" -> street "", city "Tampa", business_name "Compass", true\n"Ladder" -> street "", city "", business_name "Ladder", true\n"Roofer 33133" -> street "", city "", business_name "Roofer", false\n')
WRAP = lambda note: f"<note>{note}</note>"
SAME = lambda note: note
LABEL = ('it stays in business_name. After a street or a city', 'it stays in business_name, together with the word before it. That word is the name and never a label for the number,\n   also when it is one everyday word ("Lantern 32259" -> business_name Lantern 32259). After a street or a city')
CITY = ('"window point" -> street "", city "", business_name "Window Point", true\n', '"window point" -> street "", city "", business_name "Window Point", true\n"Lantern 33133" -> street "", city "", business_name "Lantern 33133", true\n"Compass Ocala" -> street "", city "Ocala", business_name "Compass", true\n')
VARIANTS = {
    "label": (swap(V7, LABEL), SAME),
    "city_ex": (swap(V7, CITY), SAME),
    "label_city": (swap(V7, LABEL, CITY), SAME),
    "today": (V7, SAME),
    "note_only": (swap(V7, NOTE_ONLY), SAME),
    "wrapped": (V7.replace("a commercial client in Florida.", "a commercial client in Florida. The note stands between <note> and </note>.", 1), WRAP),
    "one_word": (swap(V7, ONE_WORD), SAME),
    "examples": (swap(V7, EXAMPLES), SAME),
    "rule_examples": (swap(V7, ONE_WORD, EXAMPLES), SAME),
    "all": (swap(V7, NOTE_ONLY, ONE_WORD, EXAMPLES), SAME),
}

C1 = ('"window point" -> street "", city "", business_name "Window Point", true\n', '"window point" -> street "", city "", business_name "Window Point", true\n"Compass Ocala" -> street "", city "Ocala", business_name "Compass", true\n')
C3 = ('when it is a small one ("zentriq group margate" -> city Margate).', 'when it is a small one ("zentriq group margate" -> city Margate)\n   and when only one word stands before it ("Compass Ocala" -> city Ocala).')
VARIANTS |= {"strip": (V7, SAME), "strip_c1": (swap(V7, C1), SAME), "strip_c3": (swap(V7, C3), SAME)}   # strip: the ZIP code at the end is taken off the note by code

QUOTED, ARROW = (lambda note: f'"{note}"'), (lambda note: f'"{note}" ->')          # the prompt's own examples look like this
LABELLED = lambda note: f"The contractor's note: {note}"
for name, shape in (("quoted", QUOTED), ("arrow", ARROW), ("labelled", LABELLED)): VARIANTS |= {name: (V7, shape), f"strip_{name}": (V7, shape)}
C4 = ('"window point" -> street "", city "", business_name "Window Point", true\n', '"window point" -> street "", city "", business_name "Window Point", true\n"Compass Ocala" -> street "", city "Ocala", business_name "Compass", true\n"Lantern Jacksonville" -> street "", city "Jacksonville", business_name "Lantern", true\n')
VARIANTS |= {"quoted_c1": (swap(V7, C1), QUOTED), "quoted_c3": (swap(V7, C3), QUOTED), "quoted_c34": (swap(V7, C3, C4), QUOTED)}
