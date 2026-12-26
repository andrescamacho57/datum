"""fit_name_ranking.py: learn the weights of the search's last step (src/datum/name_ranking.py) from notes whose company is known.

    notes with their company ──▶ the app's search ──▶ measures of every name ──▶ weights ──▶ name_ranking_weights.json

    python evals/fit_name_ranking.py practice.csv near.csv:0.5            # scores the fit and writes nothing
    python evals/fit_name_ranking.py practice.csv near.csv:0.5 --write    # writes the weights file too

Each file holds what the extraction step read from each note, and the company that is right:
document_number, business_name, city, zip_code, street, name_with_zip. A note about a chain can
have several right companies, the ones with the nearest shops: their numbers stand in the first
column with a space between them. Such a file needs a column named `chain` too, with the chain's
name. A number behind the file is how much its notes count (1 when
left out). The files hold real companies, so they are never
committed: the repo is public.

The method is a conditional logit. Each note is a choice among the names the search found, and
the weights are moved until the right company gets the highest sum as often as they can, with a
small pull toward 0 so that no weight grows on a handful of notes.

The score is held out BY COMPANY: the notes are cut into five parts, no company and no chain
stands in two of them, and each part is scored with weights that never saw it. A fit scored on its own notes looks
better than it is. Before new weights go live, score them once on notes that nobody has used.

numpy and scipy do the fitting. They are not in requirements.txt, because the app only reads the
weights: `pip install numpy scipy` in an environment of your own.
"""

import argparse
import csv
import json
import os
import sys
import zlib
from dataclasses import dataclass
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from datum import name_ranking as ranking  # noqa: E402  (the path line above has to come first)
from datum.models import Extracted  # noqa: E402
from datum.places import PostgresPlaces, with_sites  # noqa: E402
from datum.search import PostgresBackend, name_or_zip_code, search_pool  # noqa: E402

PARTS = 5
PULL = 2.0                                  # how strongly the weights are held near 0
NAMES = [*ranking.MEASURES, *("*".join(pair) for pair in ranking.TOGETHER)]


@dataclass(frozen=True)
class Choice:
    """One note: every name that was found for it, and which company is right."""

    right: frozenset[str]                   # one company, or for a chain the ones with the nearest shops
    found: list                             # of ranking.Weighed
    counts: float = 1.0
    part: int = 0                           # which part of the held-out scoring it is in


def parts_of(rows: list[dict]) -> list[int]:
    """The part each note is in. Notes that share a company or a chain, also by way of other notes, are in one part."""
    leader: dict[str, str] = {}

    def lead(name: str) -> str:
        while leader.setdefault(name, name) != name:
            name = leader[name]
        return name

    names = []
    for row in rows:
        companies = row["document_number"].split()
        if len(companies) > 1 and not row.get("chain"):
            raise ValueError(f"a note with several right companies needs its chain, or notes about one chain land in two parts: {' '.join(companies)}")
        names.append([*companies, *(["chain " + row["chain"]] if row.get("chain") else [])])
        for name in names[-1][1:]:
            first, second = sorted((lead(names[-1][0]), lead(name)))
            leader[second] = first
    return [zlib.crc32(lead(own[0]).encode()) % PARTS for own in names]


def file_and_count(argument: str) -> tuple[str, float]:
    """ "near.csv:0.5" is near.csv, counting half."""
    path, colon, count = argument.rpartition(":")
    return (path, float(count)) if colon and count.replace(".", "", 1).isdigit() else (argument, 1.0)


def place_of(choice: Choice, weights) -> int:
    """The place of the first right company in the order these weights give, from 1, or 0 when none is there."""
    return next((at for at, one in enumerate(ranking.in_order(choice.found, weights), start=1) if one.row.document_number in choice.right), 0)


WORKERS = 4
own: dict = {}                              # each worker's own connection, which it can't share with the others


def connect() -> None:
    import psycopg
    own["conn"] = psycopg.connect(os.environ.get("DATUM_PG_DSN", "dbname=datum_dev"), autocommit=True)


def measured(note: tuple[dict, float, int]) -> Choice:
    """What the app's own search finds for a note, up to the step whose weights are fitted."""
    (row, counts, part), conn = note, own["conn"]
    backend, places, lookup = PostgresBackend(conn), PostgresPlaces(conn), ranking.PostgresNameLookup(conn)
    read = Extracted(is_specific=True, **{name: row.get(name, "") for name in ("business_name", "city", "zip_code", "street", "name_with_zip")})
    pool = []
    if read.business_name:
        name, zip_code = name_or_zip_code(backend, read.business_name, read.zip_code, read.name_with_zip)
        pool = with_sites(places, search_pool(backend, name, read.city, zip_code=zip_code), name, read.city, zip_code, read.street).pool[:ranking.FROM_BEFORE]
    typed = ranking.read_fields(lookup, read.business_name, read.city, read.zip_code, read.street, read.name_with_zip)
    return Choice(frozenset(row["document_number"].split()), ranking.weigh(lookup, typed, [ranking.row_of(one.company) for one in pool], [one.company.document_number for one in pool]), counts, part)


def fit(choices: list[Choice]):
    """The weights under which the right companies get the most of the choice."""
    import numpy as np
    from scipy.optimize import minimize

    usable = [one for one in choices if 0 < sum(name.row.document_number in one.right for name in one.found) < len(one.found)]
    values = np.array([name.values for one in usable for name in one.found])
    right = np.array([name.row.document_number in one.right for one in usable for name in one.found])
    taken_off = np.array([ranking.NOT_ACTIVE * (not name.row.active) for one in usable for name in one.found])
    sizes, counts = np.array([len(one.found) for one in usable]), np.array([one.counts for one in usable])
    starts, note = np.r_[0, np.cumsum(sizes)[:-1]], np.repeat(np.arange(len(sizes)), sizes)
    spread = values.std(axis=0)
    spread[spread == 0] = 1                 # a measure that never changed gets no weight
    values = values / spread

    def shares(sums):
        """The log of each note's total, and each name's share of it."""
        most = np.maximum.reduceat(sums, starts)
        parts = np.exp(sums - most[note])
        total = np.add.reduceat(parts, starts)
        return most + np.log(total), parts / total[note]

    def loss(weights):
        sums = values @ weights - taken_off
        all_names, share = shares(sums)
        right_names, right_share = shares(np.where(right, sums, -1e30))
        return (counts * (all_names - right_names)).sum() + PULL * weights @ weights / 2, values.T @ ((share - right_share) * counts[note]) + PULL * weights

    bounds = [(0, None) if name == "todayrr" else (None, None) for name in NAMES]     # the bare place on the list from before can only help a company; its pairs with other measures are free
    found = minimize(loss, np.zeros(len(NAMES)), jac=True, method="L-BFGS-B", bounds=bounds, options={"maxiter": 3000, "maxfun": 5000})
    if not found.success:                   # half-fitted weights would look like any others
        raise RuntimeError(f"the fit did not finish: {found.message}")
    return found.x / spread


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fit the weights of the search's last step.")
    parser.add_argument("files", nargs="+", metavar="FILE[:COUNT]")
    parser.add_argument("--write", action="store_true", help="write src/datum/name_ranking_weights.json")
    args = parser.parse_args(argv)
    sets: dict[str, list[Choice]] = {}
    files = {}
    for argument in args.files:
        path, count = file_and_count(argument)
        with open(path, encoding="utf-8", newline="") as file:
            files[path] = [(row, count) for row in csv.DictReader(file)]
    parts = iter(parts_of([row for notes in files.values() for row, _ in notes]))
    with Pool(WORKERS, connect) as workers:
        for path, notes in files.items():
            sets[path] = workers.map(measured, [(row, count, next(parts)) for row, count in notes], chunksize=8)
    held_out = [fit([one for choices in sets.values() for one in choices if one.part != part]) for part in range(PARTS)]
    for path, choices in sets.items():
        places = [place_of(one, held_out[one.part]) for one in choices]
        print(f"{path}: {len(places)} notes, right company first {sum(place == 1 for place in places)}, among the first five {sum(1 <= place <= 5 for place in places)}")
    if args.write:
        weights = fit([one for choices in sets.values() for one in choices])
        ranking.WEIGHTS_FILE.write_text(json.dumps({"about": "Fitted by evals/fit_name_ranking.py. Do not edit by hand.", "weights": {name: round(float(one), 4) for name, one in zip(NAMES, weights)}}, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {ranking.WEIGHTS_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
