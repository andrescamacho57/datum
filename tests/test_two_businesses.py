"""test_two_businesses.py: a note that names the business that pays and another one at the job site gets a question, and no company.

A review of Dec 26, 2026 typed such notes, and each time Datum looked up one of the two and
said nothing of the other. No test here calls the model: a stand-in answers with the reply
the test is about, and scripts/read_two_businesses.py asks the real one.

Run from ~/datum:  pytest
"""

import json
import re
import sys

import pytest

import report_fixtures as fx
from datum import wording
from datum.models import read_extracted, read_payer_and_site
from test_extract import Client, Reply, extract   # noqa: F401   `extract` is the fixture that imports extract.py without a key
from test_web import client_for, make
from test_web_sites import cards, words

NOTE = "Bill to Quil Fern Company. Job site is Zentriq Plumbing at 5840 Fern Rd suite 4, Ocala FL 34470."


@pytest.fixture
def two(extract, monkeypatch):   # noqa: F811
    monkeypatch.delitem(sys.modules, "datum.extract_two", raising=False)
    monkeypatch.setitem(sys.modules, "datum.extract", extract)
    import datum.extract_two as module
    yield module
    sys.modules.pop("datum.extract_two", None)


def part(name="", street="", city="", zip_code=""):
    return {"street": street, "city": city, "zip_code": zip_code, "business_name": name}


def reply(payer, job_site):
    return Reply(json.dumps({"typed": "a copy that must not travel", "payer": payer, "job_site": job_site}))


# --- Which notes are read this way ---------------------------------------------------------------

@pytest.mark.parametrize("note", [
    NOTE, "Job site is Zentriq Plumbing at 5840 Fern Rd. Bill to Quil Fern Company.", "Quil Fern is paying. Zentriq Plumbing is the job site. Ocala FL.",
    "Bill to: Quil Fern, 12 Oak Ave Miami. Service at: Zentriq Plumbing, 5840 Fern Rd", "invoice quil fern, jobsite zentriq plumbing ocala", "GC is Quil Fern, project at Zentriq Plaza",
    "Job site: 5840 Fern Rd, Ocala. Bill Quil Fern Company, Inc.", "Factura a Quil Fern. Lugar de trabajo: Zentriq Plumbing, 5840 Fern Rd", "Quil Fern nos paga, la obra es en Zentriq Plumbing",
    "hired by Quil Fern, work at Zentriq Plumbing", "Send the invoice to Quil Fern. Service address 5840 Fern Rd",
])
def test_a_note_with_words_for_the_payer_and_for_the_job_site_is_read_in_two_parts(two, note):
    assert two.names_payer_and_site(note)


@pytest.mark.parametrize("note", [
    "Bill to Quil Fern Company in Ocala FL.", "job site 5840 fern rd ocala", "bill's plumbing ocala", "Bill Reyes Roofing 12 Oak Ave", "site work solutions llc", "job site services inc ocala",
    "quil fern invoice factoring", "jobsite supply 5840 fern rd", "la obra construction miami", "service at your door plumbing", "pay less plumbing", "general contractor quil fern ocala", "",
])
def test_every_other_note_is_read_as_before(two, note):
    client = Client(Reply('{"business_name": "Quil Fern", "city": "", "street": "", "is_specific": true}'))
    assert two.names_payer_and_site(note) is False
    assert two.extract_note(client, note)["business_name"] == "Quil Fern"
    (request,) = client.asked
    assert request["system"] == two.extract_fields.__globals__["SYSTEM_PROMPT"]


# --- The reading ---------------------------------------------------------------------------------

def test_one_call_reads_both_parts_and_the_copy_of_the_note_goes_no_further(two):
    client = Client(reply(part("Quil Fern Company"), part("Zentriq Plumbing", "5840 Fern Rd", "Ocala", "34470")))
    read = two.extract_note(client, NOTE)
    assert len(client.asked) == 1 and client.asked[0]["model"] == "claude-haiku-5-5" and "travel" not in str(read)      # rule W6: one extraction call, and then the note is dropped
    both = read_payer_and_site(read)
    assert (both.payer.business_name, both.payer.street, both.payer.zip_code) == ("Quil Fern Company", "", "")
    assert (both.job_site.business_name, both.job_site.street, both.job_site.city, both.job_site.zip_code, both.job_site.unit) == ("Zentriq Plumbing", "5840 Fern Rd", "Ocala", "34470", "suite 4")
    assert both.two_businesses


@pytest.mark.parametrize("made_up", ["32256", "5840", "FL 34470"])
def test_a_zip_code_that_is_not_in_the_note_is_none(two, made_up):
    read = two.extract_note(Client(reply(part("Quil Fern Company"), part("Zentriq Plumbing", zip_code=made_up))), NOTE)
    assert read["job_site"]["zip_code"] == ""


@pytest.mark.parametrize("text", ["{}", "[]", '{"typed": "", "payer": {}, "job_site": {}}', '{"typed": "", "payer": null, "job_site": null}', "no json",
                                  json.dumps({"typed": "", "payer": part(), "job_site": {**part(), "street": 4}}), json.dumps({"typed": "", "payer": part(), "job_site": part(), "more": ""})])
def test_a_faulty_reply_is_refused(two, text):
    with pytest.raises(ValueError):
        two.extract_note(Client(Reply(text)), NOTE)


@pytest.mark.parametrize("payer, job_site, one", [
    (part("Quil Fern"), part(street="5 Fern Rd"), "payer"), (part(), part("Zentriq", "5 Fern Rd"), "job_site"), (part("QUIL FERN."), part("Quil Fern", "5 Fern Rd"), "job_site"),
    (part("Quil Fern", "9 Oak Ave"), part("Quil Fern"), "payer"), (part(), part(street="5 Fern Rd"), "job_site"), (part(), part(), "job_site"),
])
def test_a_note_with_one_business_is_searched_for_that_one(payer, job_site, one):
    both = read_payer_and_site({"payer": {**payer, "is_specific": True}, "job_site": {**job_site, "is_specific": True}})
    assert not both.two_businesses and both.the_one_named is getattr(both, one)


# --- The pages -----------------------------------------------------------------------------------

OWN = {"business_name": "Invented Air Conditioning", "city": "Boynton Beach", "street": "", "is_specific": True}


def asked_for(payer, job_site):
    """A browser on an app that reads any note but the first as an ordinary one, and the page that answers the first."""
    replies = iter([{"payer": {"is_specific": bool(payer["business_name"]), **payer}, "job_site": {"is_specific": bool(job_site["business_name"]), **job_site}}])
    app, notes = make(extract=lambda note: next(replies, dict(OWN)), companies=fx.load_companies())
    browser = client_for(app)
    return browser, browser.post("/search", data={"note": "a note"}).text


def test_the_page_asks_which_business_and_shows_no_company():
    browser, page = asked_for(part("Invented Air Conditioning", "", "Boynton Beach"), part("Quil Fern <Company>", "5840 Fern Rd", "Ocala", "34470"))
    text = words(page)
    assert "Which business should Datum check? Your note names two businesses, and Datum checks one at a time." in text
    assert text.index("Who pays Invented Air Conditioning Boynton Beach Check this business") < text.index("Job site Quil Fern &lt;Company&gt; 5840 Fern Rd, Ocala, 34470 Check this business")
    assert "/company/" not in page and "Document number" not in text and len(cards(page)) == 0
    sent = re.findall(r'<input type="hidden" name="note" value="([^"]*)">', page)
    assert sent == ["Invented Air Conditioning, Boynton Beach", "Quil Fern &lt;Company&gt;, 5840 Fern Rd, Ocala, 34470"]
    assert "/company/" in browser.post("/search", data={"note": sent[0]}).text              # and one tap searches that business alone


def test_the_back_button_returns_to_the_question():
    app, _ = make(extract=lambda note: {"payer": {**part("Quil Fern"), "is_specific": True}, "job_site": {**part("Zentriq"), "is_specific": True}})
    answer = client_for(app).post("/search", data={"note": "a note"}, follow_redirects=False)
    assert answer.status_code == 303 and re.fullmatch(r"/results/[\w-]+", answer.headers["location"]) and "Quil" not in answer.headers["location"]


def test_a_payer_with_only_an_address_for_the_job_site_is_searched_without_it_and_the_page_says_so():
    _, page = asked_for({**part("Invented Air Conditioning"), "city": "Boynton Beach"}, part(street="5840 Fern Rd", city="Ocala"))
    text = words(page)
    assert "The job site you gave, 5840 Fern Rd, Ocala, is not part of this search." in text and "INVENTED AIR CONDITIONING, LLC" in text and "may be different" not in cards(page)[0]


@pytest.mark.parametrize("job_site", [part("Invented Air Conditioning", city="Boynton Beach"), part(street="1 Invented Way", city="Boynton Beach"), part("Xylo Zephyr Roofing", "610 Anvil St", "Fort Myers")])
def test_a_payer_that_was_not_read_is_never_left_out_silently(job_site):
    """The model lost the payer once in 120 readings: "Project: Lanternfish Brewing, 610 Anvil St, Fort Myers. General contractor: Sable Creek Construction, Cape Coral"."""
    _, page = asked_for(part(), job_site)
    assert words(page).count(wording.PAYER_NOT_READ) == 1 and wording.WHICH_BUSINESS_HEADING not in page


def test_one_business_in_both_parts_is_searched_with_no_remark():
    _, page = asked_for(part("Invented Air Conditioning"), part("Invented Air Conditioning", city="Boynton Beach"))
    assert "job site" not in page.lower()


def test_an_ordinary_note_says_nothing_of_a_job_site():
    app, _ = make(extract=lambda note: dict(OWN), companies=fx.load_companies())
    page = client_for(app).post("/search", data={"note": "a note"}).text
    assert "job site" not in page.lower() and wording.WHICH_BUSINESS_HEADING not in page


def test_a_reply_with_two_parts_is_checked_like_any_other():
    assert read_payer_and_site(dict(OWN)) is None and read_extracted(dict(OWN)).business_name == "Invented Air Conditioning"
    with pytest.raises((KeyError, TypeError, AttributeError)):
        read_payer_and_site({"payer": part("A")})
