"""The accounts chosen in the side panel (``account_id``) scope every page: summary, files, categories, runs."""

from datetime import date
from decimal import Decimal

import pytest
from bankparse.models import Account, BalanceSnapshot, ParsedStatement, Transaction
from bankparse_api import ingest

CHECKING, SAVINGS = "11111111111", "22222222222"


def statement(number: str, label: str, ops: list[tuple[date, str, str]]) -> ParsedStatement:
    return ParsedStatement(
        bank="Crédit Mutuel",
        bank_code="CM",
        owner="Jane Doe",
        statement_date=date(2025, 1, 31),
        accounts=[Account(number, label)],
        transactions=[Transaction(number, d, d, lbl, Decimal(a)) for d, lbl, a in ops],
        balances=[BalanceSnapshot(number, date(2025, 1, 31), Decimal(100))],
    )


STATEMENTS = {
    b"%PDF-checking": statement(CHECKING, "COMPTE", [(date(2025, 1, 5), "CARTE BOULANGERIE", "-4.00"),
                                                     (date(2025, 1, 6), "VIR SALAIRE", "2000.00")]),
    b"%PDF-savings": statement(SAVINGS, "LIVRET", [(date(2025, 1, 20), "VIR EPARGNE", "150.00")]),
}


@pytest.fixture
def two_accounts(client, monkeypatch):
    monkeypatch.setattr(ingest.bankparse, "parse", lambda content: STATEMENTS[content])
    for name, content in (("c.pdf", b"%PDF-checking"), ("s.pdf", b"%PDF-savings")):
        r = client.post("/api/uploads", files=[("files", (name, content, "application/pdf"))])
        assert r.status_code == 200 and r.json()[0]["status"] == "imported", r.text
    ids = {a["account_number"]: a["id"] for a in client.get("/api/accounts").json()}
    return ids[CHECKING], ids[SAVINGS]


def test_summary_files_and_categories_follow_the_chosen_accounts(client, two_accounts):
    checking, savings = two_accounts
    whole = client.get("/api/summary").json()
    assert (whole["accounts"], whole["transactions"], whole["files"]) == (2, 3, 2)
    only = client.get("/api/summary", params={"account_id": [savings]}).json()
    assert (only["accounts"], only["transactions"], only["files"]) == (1, 1, 1)
    assert only["months"] == [{"month": "2025-01", "credit": 150.0, "debit": 0.0}]

    files = {f["filename"]: f["account_ids"] for f in client.get("/api/files").json()}
    assert files == {"c.pdf": [checking], "s.pdf": [savings]}

    tx = client.get("/api/transactions", params={"account_id": [checking]}).json()["items"]
    for t in tx:
        assert client.patch(f"/api/transactions/{t['id']}/category", json={"category": "Alimentation"}).status_code == 200
    counts = lambda params: {
        c["name"]: c["transaction_count"] for c in client.get("/api/categories", params=params).json()
    }
    assert counts({})["Alimentation"] == 2
    assert counts({"account_id": [savings]})["Alimentation"] == 0


def test_categorization_counts_only_the_chosen_accounts(client, two_accounts):
    _, savings = two_accounts
    assert client.get("/api/categorize/count").json()["count"] == 3
    assert client.get("/api/categorize/count", params={"account_id": [savings]}).json()["count"] == 1
