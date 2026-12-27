"""The full before-and-after test, through the real page. No model call, no internet, and nothing is written to the database.

    python run.py NOTES OUT ROOT TAG [every nth note]    answers of one version of the code -> OUT/TAG.json
"""
import csv, glob, html, json, logging, os, re, sys, time
from multiprocessing import get_context

NOTES, OUT, ROOT, TAG = sys.argv[1:5] if len(sys.argv) > 4 else ("", "", "", "")
STEP = int(sys.argv[5]) if len(sys.argv) > 5 else 1
S = {}


def start():
    sys.path.insert(0, ROOT + "/src")
    from fastapi.testclient import TestClient
    from datum.web import app, limits
    assert os.path.realpath(app.__file__).startswith(os.path.realpath(ROOT)), f"the wrong code is loaded: {app.__file__}"
    if fake := os.environ.get("FULL_TEST_FAKE"):          # a small copy in memory, to try this script without the database
        sys.path.insert(0, os.path.dirname(fake)); import importlib
        backends = importlib.import_module(os.path.basename(fake)[:-3]).open_backends
    else:
        import psycopg
        from datum.web.ahead import Connections, Helpers
        connect = lambda: psycopg.connect(os.environ.get("FULL_TEST_DSN", "dbname=datum_dev"), prepare_threshold=None, connect_timeout=5, options="-c default_transaction_read_only=on" + (f" -c search_path={os.environ['SCHEMA']},public" if os.environ.get("SCHEMA") else "") + "")
        backends = Helpers(Connections(connect)).open_backends          # as the live site opens them
    S["log"] = []

    class Keep(logging.Handler):
        def emit(self, record): S["log"].append(record.getMessage())
    logging.getLogger().addHandler(Keep()); logging.getLogger().setLevel(logging.WARNING)
    S["fired"] = []
    caps = limits.caps_from(limits.Settings(10**9, 10, 10**9, ""))
    S["page"] = TestClient(app.create_app("", lambda note: S["read"], backends, caps=caps, public=True, local_only=False))


def words(piece): return html.unescape(re.sub(r"\s+", " ", re.sub(r"<(script|style|svg).*?</\1>|<[^>]+>", " ", piece, flags=re.S))).strip()


def one(job):
    name, r = job
    S["read"] = dict(business_name=r["name"], city=r["city"], street=r["street"], zip_code=r["zip_code"], name_with_zip=r["name_with_zip"], is_specific=True)
    S["log"].clear(); S["fired"].clear(); began = time.perf_counter()
    reply = S["page"].post("/search", data={"note": "a note"}); ms = (time.perf_counter() - began) * 1000
    cards = re.findall(r"<article.*?</article>", reply.text, re.S)
    links = [re.search(r'/company/([A-Z0-9]+)\?from=', card) for card in cards]
    docs = list(dict.fromkeys(link[1] for link in links if link))      # the list itself, without the box above it
    part = re.search(r'<section class="chain-box">.*?</section>', reply.text, re.S); box = part and re.search(r'/company/([A-Z0-9]+)', part[0])
    kind = "" if not part else "brand" if "at=b" in part[0] else "chain"
    rows = [(m and m[1], bool(m), words(li)) for li in re.findall(r"<li.*?</li>", part[0] if part else "", re.S) for m in [re.search(r"/company/([A-Z0-9]+)\?", li)]]
    seen = [m[1] for m in re.finditer(r"/company/([A-Z0-9]+)\?", part[0].split("<details")[0])] if part else []
    opened = 0
    for href, street in re.findall(r'<a href="(/company/[A-Z0-9]+\?from=[^"]*?at=b\d+)"><span class="choice-street[^>]*>(.*?)</span>', part[0] if part else "", re.S):
        opened += 1; report = S["page"].get(html.unescape(href))
        if report.status_code != 200 or words(street) not in words(report.text): S["log"].append("BROKEN ROW")
    S["fired"] += ["box"] if box else []
    front = {}                                             # what each card puts under the name first: the place a contractor reads
    for link, card in zip(links, cards):
        if link and (site := re.search(r'<div class="site.*?</div>', card, re.S)): front.setdefault(link[1], words(site[0])[:700])
    # Each answer to "which one do you mean?" must open a report, with that street on it.
    asked, broken = 0, []
    for card in cards:
        for href, street in re.findall(r'<a href="(/company/[A-Z0-9]+\?from=[^"]*?at=\d+)"><span class="choice-street[^>]*>(.*?)</span>', card, re.S):
            asked += 1; report = S["page"].get(html.unescape(href))
            if report.status_code != 200 or words(street) not in words(report.text): broken.append(words(street))
    title = re.search(r"<h1[^>]*>(.*?)</h1>", reply.text, re.S)
    return dict(kind=kind, seen=seen, rows=rows, opened=opened, set=name, id=r["id"], typed=r["typed"], right=[d for d in r["right"].split(";") if d], road=r["road"], docs=docs, box=box[1] if box else "", in_box=words(part[0])[:400] if part else "", names=[words(n[1]) for c in cards if (n := re.search(r"<h2[^>]*>(.*?)</h2>", c, re.S))][:5],
                front=front, asked=asked, broken=broken, ms=ms, code=reply.status_code, log=list(S["log"]), fired=sorted(set(S["fired"])), title=title and words(title[1]))


def ready():
    """The search must be the live one: without its lookup tables it quietly falls back to an older order."""
    if os.environ.get("FULL_TEST_FAKE"): return
    import psycopg
    with psycopg.connect(os.environ.get("FULL_TEST_DSN", "dbname=datum_dev")) as conn:
        for table in ("company_search", "company_places", "company_name_words", "company_name_places", "company_zip_middles"):
            if not conn.execute("select to_regclass(%s)", (table,)).fetchone()[0] or not conn.execute(f"select 1 from {table} limit 1").fetchone():
                sys.exit(f"STOP: the table {table} is missing or empty in this database")


def jobs(): return [(os.path.basename(f)[:-4], r) for f in sorted(glob.glob(NOTES + "/*.csv")) for r in list(csv.DictReader(open(f)))[::STEP if os.path.basename(f)[:4] not in ("know", "road") else 1]]


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); began, all_jobs = time.time(), jobs()
    again = os.environ.get("FULL_TEST_ONLY")               # a file with [set, id] pairs: these alone, one at a time
    if again:
        wanted = {tuple(pair) for pair in json.load(open(again))}; all_jobs = [job for job in all_jobs if (job[0], job[1]["id"]) in wanted]
    if part := os.environ.get("FULL_TEST_LIST"):          # the same, with all the workers
        wanted = {tuple(pair) for pair in json.load(open(part))}; all_jobs = [job for job in all_jobs if (job[0], job[1]["id"]) in wanted]
    ready()
    check = get_context("spawn").Process(target=start); check.start(); check.join()
    if check.exitcode: sys.exit("STOP: the test can't start, see the error above")      # Pool would restart a broken worker forever
    done = []
    with get_context("spawn").Pool(1 if again else int(os.environ.get("FULL_TEST_WORKERS", "4")), start) as pool:
        for answer in pool.imap(one, all_jobs, chunksize=1 if again else 4):
            done.append(answer)
            if len(done) % 500 == 0: print(f"  {TAG}: {len(done)} of {len(all_jobs)}, {time.time() - began:.0f} s", flush=True)
    json.dump(done, open(f"{OUT}/{TAG}.json", "w")); print(f"{TAG}: {len(done)} searches in {time.time() - began:.0f} s", flush=True)
