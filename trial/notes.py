"""Notes for the trial: (group, note, the name it should give without its ZIP code, city). Brands are split in two halves: the prompt is tuned on `seen` and judged on `new`."""
SEEN = "Target Subway Walmart Staples Shell Sonic Enterprise Express Ross Michaels Publix Hertz Checkers Metro Chase Buckle Costco Gap Sprint Marshalls".split()
NEW = "Budget National Regal Wawa Aldi Burlington Cricket Guess Coach Crunch Fossil Vans Journeys Panera Chipotle Popeyes Verizon Avis Torrid Champs Vision Anchor Office Friday's Best".split()
ZIPS = "32259 33133 32801 33602 32210 34470".split()
CITIES = [("Jacksonville", "Jacksonville"), ("tampa", "Tampa"), ("Ocala", "Ocala")]
def brands(group, names):
    for i, b in enumerate(names):
        z, (c, city) = ZIPS[i % 6], CITIES[i % 3]
        yield from [(f"{group} Brand ZIP", f"{b} {z}", b, "", z), (f"{group} brand zip", f"{b.lower()} {z}", b, "", z), (f"{group} Brand City", f"{b} {c}", b, city, ""), (f"{group} Brand alone", b, b, "", "")]
MORE = [("two words", n, b, c, z) for n, b, c, z in [("V Pizza Jacksonville", "V Pizza", "Jacksonville", ""), ("V Pizza 32259", "V Pizza", "", "32259"), ("Chick-fil-A 32259", "Chick-fil-A", "", "32259"), ("Outback Tampa", "Outback", "Tampa", ""),
        ("Circle K 33133", "Circle K", "", "33133"), ("McDonald's Ocala", "McDonald's", "Ocala", ""), ("Best Buy 33602", "Best Buy", "", "33602"), ("Home Depot 32801", "Home Depot", "", "32801"), ("Foot Locker 32210", "Foot Locker", "", "32210")]]
PAIRS = "V Pizza,Best Buy,Circle K,Foot Locker,Home Depot,Dollar Tree,Burger King,Taco Bell,Pizza Hut,Planet Fitness,Ace Hardware,Dollar General".split(",")
MORE += [("two words", f"{b} {c}", b, c, "") for b, c in zip(PAIRS, "Jacksonville Ocala Tampa Orlando Naples Sarasota Miami Pensacola Destin Gainesville Lakeland Clearwater".split())]
# These only describe somebody. The app must go on asking: is_specific false.
ASK = ["plumber 32259", "Plumber 32259", "Roofer Jacksonville", "painter 33133", "Electrician Tampa", "a restaurant in Ocala", "the pool guy", "handyman 32210", "Locksmith 33602", "the fence guy 32801",
       "somebody who does floors", "Dentist Ocala", "Landscaper 34470", "nail salon 33133", "the guy with the truck", "olga vantreight, he does painting", "pat quilfern, he does roofing", "Contractor 32801", "general contractor tampa", "gas station 32259"]
# Names that can also be read as a label for the number after them, as "Target 32259" is (name "32259", and Target lost).
LABEL = {"seen": "Target Focus Destination Zone Objective Prospect".split(), "new": "Access Mission Post Station Scope Goal Central Direct".split()}
LABELS = [(f"{half} label ZIP", f"{shape(w)} {z}", w, "", z) for half, words in LABEL.items() for i, w in enumerate(words) for z in (ZIPS[i % 6], ZIPS[(i + 3) % 6]) for shape in (str, str.upper)]
LABELS += [(f"{half} label alone", w, w, "", "") for half, words in LABEL.items() for w in words]
NOTES = [*LABELS, *brands("seen", SEEN), *brands("new", NEW), *MORE, *[("describes", n, None, "", "") for n in ASK]]
