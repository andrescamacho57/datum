"""report_fixtures.py: reads tests/fixtures/report/ into the objects the report builder works with.

It is a helper and holds no test. The tests of the report builder, of the terminal command
and of the web app all import it, so the three build their reports from the same rows.
The folder's README says where each row came from and which values are invented.
"""

import csv                                  # reads the three fixture files
from datetime import date, datetime, timezone   # turns the dates and fetch times in the files into Python values
from pathlib import Path                    # file paths

from datum import wording
from datum.places import Place, Sign, TaxRecord
from datum.report_builder import FakeReportBackend, FlagRow, ReportBuilder, SourceRow, TradeNameRow
from datum.search import Company, TradeName

FOLDER = Path(__file__).parent / "fixtures" / "report"
CASES = Path(__file__).parent / "fixtures" / "report_cases"   # real companies Andres named; its README says what was left out
BUILT_ON = date(2026, 11, 24)               # the day every fixture report is "built", so that "New company" gives the same answer on any day

LIEN_COMPANY = "T26000000001"               # one open federal lien and one closed one
LICENSE_COMPANY = "T26000000002"            # an inactive license, and an open lien with a certificate of discharge
INACTIVE_COMPANY = "T26000000003"           # inactive with the state, and no linked record
NEW_COMPANY = "T26000000004"                # on record since 2026-06-15, which is within 12 months of BUILT_ON
NO_FLAG_COMPANY = "T26000000005"            # active, on record since 2015, no linked record
GAPS_COMPANY = "T26000000006"               # no date, no address, and an entity-type code with no label
EMRO = "P94000000900"                       # real: E.M.R.O. CORPORATION, INC., registered to trade under SINSATIONS (G19000058120)


def rows_of(name: str, folder: Path = FOLDER) -> list[dict]:
    with (folder / name).open(newline="") as handle:
        return list(csv.DictReader(handle))


def a_day(text: str) -> date | None:
    return date.fromisoformat(text) if text else None


def load_companies(folder: Path = FOLDER) -> list[Company]:
    return [
        Company(
            document_number=row["document_number"], entity_name=row["entity_name"], name_key=row["name_key"],
            status_code=row["status_code"] or None, filing_type=row["filing_type"] or None, file_date=a_day(row["file_date"]),
            principal_address_1=row["principal_address_1"] or None, principal_city=row["principal_city"] or None,
            principal_state=row["principal_state"] or None, principal_zip=row["principal_zip"] or None,
            published_on=a_day(row["published_on"]), source_url=row["source_url"],
            fetched_at=datetime.fromisoformat(row["fetched_at"]), fetched_at_is_approximate=row["fetched_at_is_approximate"] == "True",
        )
        for row in rows_of("company_search.csv", folder)
    ]


def load_flags() -> list[FlagRow]:
    return [
        FlagRow(
            document_number=row["document_number"], flag_type=row["flag_type"], fact_date=a_day(row["fact_date"]),
            status=row["status"], status_note=row["status_note"] or None, source=row["source"],
            source_record_id=row["source_record_id"], source_url=row["source_url"], citation=row["citation"],
            fetched_at=datetime.fromisoformat(row["fetched_at"]), caveat=row["caveat"],
            is_shown=row["is_shown"] == "True", fetched_at_is_approximate=row["fetched_at_is_approximate"] == "True",
        )
        for row in rows_of("company_flags.csv")
    ]


def load_sources() -> list[SourceRow]:
    return [
        SourceRow(
            source=row["source"], label=row["label"], is_shown=row["is_shown"] == "True", data_through=a_day(row["data_through"]),
            data_through_note=row["data_through_note"], source_url=row["source_url"], fetched_at=datetime.fromisoformat(row["fetched_at"]),
            fetched_at_is_approximate=row["fetched_at_is_approximate"] == "True", list_order=int(row["list_order"]),
        )
        for row in rows_of("source_coverage.csv")
    ]


def load_case_trade_names() -> list[TradeName]:
    """The real cases' rows of company_trade_names, in the search's shape."""
    return [
        TradeName(
            document_number=row["document_number"], trade_name=row["trade_name"], registration_number=row["registration_number"],
            status=row["status"], filed_date=a_day(row["filed_date"]), expiration_date=a_day(row["expiration_date"]),
            source_url=row["source_url"], fetched_at=datetime.fromisoformat(row["fetched_at"]),
            fetched_at_is_approximate=row["fetched_at_is_approximate"] == "True", registration_county=row["registration_county"] or None,
            mailing_city=row["mailing_city"] or None, mailing_zip=row["mailing_zip"] or None,
        )
        for row in rows_of("company_trade_names.csv", CASES)
    ]


def case_report_trade_names() -> dict[str, list[TradeNameRow]]:
    """The same rows as a report backend reads them: per company, only those the report's query would return."""
    names: dict[str, list[TradeNameRow]] = {}
    for row, linked in zip(load_case_trade_names(), (r["linked_by_document_number"] == "True" for r in rows_of("company_trade_names.csv", CASES))):
        if row.status == "active" and linked and row.expiration_date is not None:   # the WHERE clause of PostgresReportBackend.TRADE_NAMES_SQL
            names.setdefault(row.document_number, []).append(
                TradeNameRow(row.registration_number, row.trade_name, row.source_url, row.fetched_at, row.fetched_at_is_approximate, row.expiration_date),
            )
    return names


def backend(extra_flags: list[FlagRow] | None = None) -> FakeReportBackend:
    """The fixture rows behind a fake backend. extra_flags lets a test add rows a real backend would never hold."""
    return FakeReportBackend(load_companies(), load_flags() + list(extra_flags or []), load_sources())


def builder(extra_flags: list[FlagRow] | None = None) -> ReportBuilder:
    return ReportBuilder(backend(extra_flags), today=lambda: BUILT_ON)


def a_tax_record(name: str, code: str, number: str | None = None, street: str = "100 INVENTED PLAZA", city: str | None = "BOYNTON BEACH", place_id: str = "tax-1") -> TaxRecord:
    """An invented account of the tax roll with the county's code for the kind of business."""
    return TaxRecord(place_id, name, street, city, "Invented", code, number, wording.TAX_ROLL_PAGE, f"Invented County business property tax account {place_id}, 2026 roll",
                     datetime(2026, 12, 24, 4, 3, tzinfo=timezone.utc), True)


def a_location(place_id: str, name: str, number: str | None = None, street: str = "100 INVENTED PLAZA", unit: str | None = None, zip5: str | None = "33426",
               city: str | None = "BOYNTON BEACH", at: tuple = (26.53, -80.07)) -> Place:
    """An invented location on record (leg N2): a store permit, or an account of the tax roll when its id begins with "tax"."""
    tax = place_id.startswith("tax")
    return Place(place_id, "tax_roll" if tax else "fdacs", name, " ".join(Sign.read(name).words), street, unit, street.split()[0], city, zip5, "record" if zip5 else None, *at, number,
                 "https://floridarevenue.com/property/Pages/invented" if tax else f"https://gis.fdacs.gov/{place_id}",
                 f"Invented County business property tax account {place_id}, 2026 roll" if tax else f"Florida food store permit {place_id}",
                 datetime(2026, 12, 24, 4, 3, tzinfo=timezone.utc), tax)
