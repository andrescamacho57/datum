"""python brand_notes.py NOTES    Made-up searches: a brand that several companies run and a ZIP code. The right company is the one of the shop that is meant. Names come from the database, never from this file."""
import csv, math, os, random, sys
import psycopg
random.seed(69)
with psycopg.connect(os.environ.get("FULL_TEST_DSN", "dbname=datum_dev"), options="-c default_transaction_read_only=on" + (f" -c search_path={os.environ['SCHEMA']},public" if os.environ.get("SCHEMA") else "")) as conn:
    shops = conn.execute("""with names as (select name_key from company_places where document_number is not null and zip5 is not null and name_key <> '' group by name_key
                              having count(distinct document_number) >= 2 and count(distinct (house_number, street)) >= 4)
                            select name_key, zip5, document_number, street from company_places join names using (name_key) where document_number is not null and zip5 is not null order by place_id""").fetchall()
    middles = {z: (a, b) for z, a, b in conn.execute("select zip5, latitude, longitude from company_zip_middles order by zip5")}
def miles(a, b): return 69 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0])))
by_name = {}
for shop in shops: by_name.setdefault(shop[0], []).append(shop)
names = sorted(by_name)
print(len(names), "names with two or more companies and four or more addresses,", len(shops), "records")
def write(file, rows):
    with open(f"{sys.argv[1]}/{file}.csv", "w") as out:
        w = csv.writer(out); w.writerow("id typed name city street zip_code name_with_zip right road".split())
        for at, (name, zip_code, right) in enumerate(rows): w.writerow([f"b{at}", f"{name.title()} {zip_code}", name.title(), "", "", zip_code, "", right, ""])
write("brandin", [(n, s[1], s[2]) for n in random.sample(names, min(500, len(names))) for s in [random.choice(by_name[n])]])
near = []                                                  # a ZIP code without a shop of that name: the closest one is meant
for n in random.sample(names, min(700, len(names))):
    have = {s[1] for s in by_name[n] if s[1] in middles}
    around = have and [z for z in middles if z not in have and miles(middles[z], middles[random.choice(sorted(have))]) < 15]
    if around:
        z = random.choice(around); low = min(miles(middles[z], middles[h]) for h in have)
        near.append((n, z, ";".join(sorted({s[2] for s in by_name[n] if s[1] in middles and miles(middles[z], middles[s[1]]) <= low + .01}))))
write("brandnear", near[:500]); print("made", len(near[:500]), "near searches")
