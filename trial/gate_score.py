"""python gate_score.py MAIN_CHECKOUT NEW.csv OLD.csv,OLD.csv    The gate of decision d31, through the real page on datum_dev, read only. No model call.
OLD: files of saved readings with a column `variant`; the rows echo_v12 are today's live prompt. Prints counts, and case ids of what got better or worse, never a note."""
import collections, csv, json, logging, os, re, sys
from multiprocessing import get_context
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "src")); S = {}
def start():
    import psycopg
    from fastapi.testclient import TestClient
    from datum.web import app, limits
    from datum.web.ahead import Connections, Helpers
    assert os.path.realpath(app.__file__).startswith(os.path.realpath(ROOT))
    connect = lambda: psycopg.connect("dbname=datum_dev", prepare_threshold=None, connect_timeout=5, options="-c default_transaction_read_only=on")
    S["log"] = []
    class Keep(logging.Handler):
        def emit(self, record): S["log"].append(record.getMessage())
    logging.getLogger().addHandler(Keep()); logging.getLogger().setLevel(logging.WARNING)
    S["page"] = TestClient(app.create_app("", lambda note: S["read"], Helpers(Connections(connect)).open_backends, caps=limits.caps_from(limits.Settings(10**9, 10, 10**9, "")), public=True, local_only=False))
def one(r):
    S["read"] = {**{f: r[f] for f in FIELDS}, "is_specific": r["is_specific"] == "True"}; S["log"].clear()
    q = S["page"].post("/search", data={"note": "a note"})
    return dict(docs=list(dict.fromkeys(re.findall(r'href="/company/([A-Z0-9]+)\?from=', q.text))), asked="describes a business but" in q.text.replace("&#39;", "'"), code=q.status_code, log=list(S["log"]))
FIELDS = ("business_name", "city", "street", "unit", "zip_code", "name_with_zip"); SAME = (*FIELDS, "is_specific")
if __name__ == "__main__":
    E = Path(sys.argv[1]) / "evals"; rd = lambda p: list(csv.DictReader(open(p, newline="")))
    right = {("sealed_notes", r["case_id"]): r["document_number"] for r in rd(E / "synth_r1/sealed_key.csv")} | {("sealed2_notes", r["case_id"]): r["document_number"] for r in rd(E / "synth_r1/sealed2_key.csv")}
    right |= {("synth_panel", r["case_id"]): r["expected_document_number"] for r in rd(E / "synth_panel.csv")} | {("test_set", r["case_id"]): r["expected_document_number"] for r in rd(ROOT / "pipeline/seeds/test_set.csv")}
    new = {(r["set"], r["case_id"]): r for r in rd(sys.argv[2])}
    old = {(r["set"], r["case_id"]): r for f in sys.argv[3].split(",") for r in rd(f) if r["variant"] == "echo_v12" and not r["error"]}
    keys = [k for k in new if k in old and k in right]; norm = lambda r: tuple(" ".join(str(r[f]).lower().split()) for f in SAME)
    differ = [k for k in keys if norm(new[k]) != norm(old[k])]
    print(len(new), "new,", len(old), "old,", len(keys), "in both,", len(differ), "read another way")
    if "count" in sys.argv: sys.exit()
    with get_context("spawn").Pool(4, start) as pool:
        A = dict(zip(keys, pool.map(one, [new[k] for k in keys], chunksize=4))); B = {**A, **dict(zip(differ, pool.map(one, [old[k] for k in differ], chunksize=4)))}
    first = lambda x, k: x["docs"][:1] == [right[k]]; five = lambda x, k: right[k] in x["docs"][:5]
    json.dump({"/".join(k): dict(right=right[k], new=A[k], old=B[k], read_new=new[k], read_old={f: old[k][f] for f in SAME}) for k in differ}, open(Path(sys.argv[2]).parent / "gate_changed.json", "w"), indent=1)
    for s in dict.fromkeys(k[0] for k in keys):
        ks = [k for k in keys if k[0] == s]
        for t, X in (("old", B), ("new", A)):
            searched = [k for k in ks if not X[k]["asked"]]
            print(f"{s:14} {t}: {len(ks)} notes, first {sum(first(X[k], k) for k in ks)}, first five {sum(five(X[k], k) for k in ks)}, searched {len(searched)}, wrong first {sum(bool(X[k]['docs']) and not first(X[k], k) for k in searched)}, codes {dict(collections.Counter(X[k]['code'] for k in ks))}, warnings {sum(bool(X[k]['log']) for k in ks)}")
    rank = lambda x, k: x["docs"].index(right[k]) + 1 if right[k] in x["docs"] else 99
    for title, ks in (("WORSE", [k for k in differ if first(B[k], k) > first(A[k], k) or five(B[k], k) > five(A[k], k)]), ("BETTER", [k for k in differ if first(A[k], k) > first(B[k], k) or five(A[k], k) > five(B[k], k)])):
        print(f"\n{title}: {len(ks)}")
        for k in ks: print("  ", *k, "place", rank(B[k], k), "->", rank(A[k], k), "| asked", B[k]["asked"], "->", A[k]["asked"], "| what changed:", ", ".join(f for f in SAME if str(new[k][f]).lower() != str(old[k][f]).lower()))
