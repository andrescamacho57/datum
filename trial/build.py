"""python build.py NOTES_DIR   Draws chain-and-city notes and whole-name notes from datum_dev, read only."""
import collections, csv, os, random, re, sys
import psycopg
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from datum.name_lookup import core_key, town_key
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True); random.seed(int(os.environ.get("SEED", "26"))); N = float(os.environ.get("SIZE", "1"))
F = "id typed name city street zip_code name_with_zip right road".split()
c = psycopg.connect("dbname=datum_dev", options="-c default_transaction_read_only=on")
def write(name, rows):
    with open(f"{OUT}/{name}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, F, restval=""); w.writeheader(); w.writerows(rows)
    print(name, len(rows))
towns = {k for k, in c.execute("select key from company_name_words where kind='town'")}
print("towns", len(towns))
# 1. chains: a name on at least 6 places in 4 cities, with one city where it stands
places = collections.defaultdict(list)
for key, city, doc in c.execute("select name_key, city, document_number from company_places where city is not null and name_key <> ''"):
    places[key].append((city, doc))
chains = [k for k, v in places.items() if len(v) >= 6 and len({x[0] for x in v}) >= 4 and len(k) >= 4 and not k.split()[-1].isdigit()]
print("chains", len(chains))
random.shuffle(chains)
big = sorted(chains, key=lambda k: -len(places[k]))[:int(250 * N)]
split, whole = {"known": [], "nobody": []}, {"known": [], "nobody": []}
exact = lambda key: [d for d, n in c.execute("select document_number, entity_name from company_search where status_code='A' and entity_name ilike %s limit 4000", (key.split()[0] + "%",)).fetchall() + c.execute("select document_number, entity_name from company_search where status_code='A' and entity_name ilike %s limit 4000", ("THE " + key.split()[0] + "%",)).fetchall() if core_key(n).replace(" ", "") == core_key(key).replace(" ", "")]
for n, key in enumerate(big + [k for k in chains if k not in set(big)][:int(350 * N)]):
    city = random.choice(sorted({x[0] for x in places[key]}))
    if town_key(city) not in towns: continue
    here = [d for x, d in places[key] if x == city]
    docs = sorted({d for d in here if d})
    kind = "known" if docs else "nobody"
    right = docs or exact(key)
    name, town = key.title(), city.title()
    row = dict(id=f"c{n}", typed=f"{name} {town}", right=";".join(right))
    whole[kind].append({**row, "name": f"{name} {town}"}); split[kind].append({**row, "name": name, "city": town})
for kind in whole: write(f"chain_{kind}_whole", whole[kind]); write(f"chain_{kind}_split", split[kind])
# 2. companies whose own name ends in a town
def slip(w):
    i = random.randrange(1, len(w) - 1); return w[:i] + w[i+1:]
rows, slips, two, small = [], [], [], []
sample = c.execute("select document_number, entity_name, principal_city from company_search tablesample bernoulli (4) repeatable (26) where status_code='A'").fetchall()
random.shuffle(sample)
for doc, entity, city in sample:
    key = core_key(entity); w = key.split()
    end = next((" ".join(w[-s:]) for s in (3, 2, 1) if len(w) > s and town_key(" ".join(w[-s:])) in towns and not w[-1].isdigit() and len(" ".join(w[-s:])) > 3), None)
    if end and len(rows) < 1500 * N:
        rows.append(dict(id=doc, typed=key.title(), name=key.title(), right=doc))
        front = key[:-len(end)].split()
        long = [x for x in front if len(x) >= 5]
        if long and len(slips) < 800 * N:
            x = random.choice(long); slips.append(dict(id=doc, typed=f"{key.replace(x, slip(x), 1)}".title(), name=f"{key.replace(x, slip(x), 1)}".title(), right=doc))
    elif not end and city and town_key(city) in towns and len(w) >= 1 and not any(x.isdigit() for x in w) and len(small) < 1500 * N:   # an ordinary company, its city behind its name
        name, town = key.title(), city.title()
        small.append(dict(id=doc, typed=f"{name} {town}", name=f"{name} {town}", right=doc))
write("own_name_ends_in_town", rows); write("own_name_ends_in_town_slip", slips); write("company_and_city_whole", small)
known = [("Hertz Ocala","Hertz Ocala",""),("Hertz, Ocala","Hertz","Ocala"),("V Pizza Jacksonville","V Pizza Jacksonville",""),("Sonic Ocala","Sonic Ocala",""),("Guess Tampa","Guess Tampa",""),("Budget Jacksonville","Budget Jacksonville",""),
 ("Gap Ocala","Gap Ocala",""),("Enterprise Jacksonville","Enterprise Jacksonville",""),("Subway Tampa","Subway Tampa",""),("Best Buy Ocala","Best Buy Ocala",""),("Target Jacksonville","Target Jacksonville",""),("Avis Orlando","Avis Orlando",""),
 ("Hertz","Hertz",""),("Hertz Orlando","Hertz Orlando",""),("Publix St Augustine","Publix St Augustine",""),("Publix West Palm Beach","Publix West Palm Beach",""),("Budget, Jacksonville","Budget","Jacksonville"),("Enterprise, Jacksonville","Enterprise","Jacksonville"),("Sherwin Williams Ocala","Sherwin Williams Ocala",""),("Chick-fil-A Orlando","Chick-fil-A Orlando","")]
write("known", [dict(id=f"k{i}", typed=t, name=n, city=ci) for i, (t, n, ci) in enumerate(known, 1)])
print("\nHERTZ on record")
for q in ("select name_key, place_name, city, document_number, count(*) from company_places where string_to_array(name_key,' ') @> array['HERTZ'] and city in ('OCALA','ORLANDO','ESTERO') group by 1,2,3,4 order by 3,5 desc limit 25",
          "select document_number, entity_name, status_code, principal_city from company_search where entity_name ilike 'hertz%' or entity_name ilike 'the hertz%' order by 3,1 limit 40"):
    for r in c.execute(q): print("  ", r)
