"""Prévisions: occurrence dates, projected balance and suggestions of recurring operations."""

from datetime import date

import conftest
import pytest
from bankparse_api.forecast.schedule import last_occurrence, occurrence_dates
from conftest import tx


def upload(client, content: bytes):
    r = client.post("/api/uploads", files=[("files", ("s.pdf", content, "application/pdf"))])
    assert r.status_code == 200, r.text
    return r.json()[0]


# ---------------------------------------------------------------- schedule
def test_occurrence_dates():
    assert list(occurrence_dates(date(2025, 1, 31), "monthly", date(2025, 4, 30))) == [
        date(2025, 1, 31), date(2025, 2, 28), date(2025, 3, 31), date(2025, 4, 30)
    ]  # end of month kept, no drift after February
    assert list(occurrence_dates(date(2025, 1, 1), "weekly", date(2026, 1, 1), occurrences=3)) == [
        date(2025, 1, 1), date(2025, 1, 8), date(2025, 1, 15)
    ]
    assert list(occurrence_dates(date(2025, 1, 15), "quarterly", date(2030, 1, 1), end_date=date(2025, 10, 1))) == [
        date(2025, 1, 15), date(2025, 4, 15), date(2025, 7, 15)
    ]
    assert list(occurrence_dates(date(2025, 6, 1), "once", date(2025, 5, 1))) == []
    assert last_occurrence(date(2025, 1, 31), "monthly", occurrences=2) == date(2025, 2, 28)
    assert last_occurrence(date(2025, 1, 15), "yearly", end_date=date(2027, 1, 1)) == date(2026, 1, 15)
    assert last_occurrence(date(2025, 1, 15), "monthly") is None


# ---------------------------------------------------------------- items and projection
@pytest.fixture
def space(client, fake_parser):
    """Statement A: balance 1000 € on 2025-01-12 on the only account."""
    upload(client, b"%PDF-A")
    [space] = client.get("/api/spaces").json()
    [account] = client.get("/api/accounts").json()
    return space["id"], account["id"]


def add(client, space_id, **body):
    return client.post("/api/forecast/items", params={"space_id": space_id}, json=body)


def projection(client, space_id, end="2025-12-31", **params):
    r = client.get("/api/forecast/projection", params={"space_id": space_id, "end_date": end, **params})
    assert r.status_code == 200, r.text
    return r.json()


def test_projection_from_the_latest_balance(client, space):
    space_id, account_id = space
    empty = projection(client, space_id)
    assert (empty["start_date"], empty["start_balance"], empty["end_balance"]) == ("2025-01-12", 1000.0, 1000.0)

    rent = add(client, space_id, label="Loyer", amount=-500, category="Logement", account_id=account_id,
               start_date="2025-01-12", frequency="monthly", occurrences=12)
    assert rent.status_code == 201, rent.text
    assert rent.json()["last_date"] == "2025-12-12" and rent.json()["account_label"]
    bonus = add(client, space_id, label="Prime", amount=300, start_date="2025-03-01").json()
    add(client, space_id, label="Déjà dans le relevé", amount=-50, start_date="2025-01-05")

    p = projection(client, space_id)
    # The rent of 2025-01-12 is the balance date: already in the statement. Then 11 rents, and the bonus.
    assert (p["income"], p["expense"]) == (300.0, -5500.0)
    assert p["end_balance"] == 1000 + 300 - 5500
    assert (p["min_balance"], p["min_balance_date"]) == (-4200.0, "2025-12-12")
    assert p["points"][0] == {"date": "2025-01-12", "balance": 1000.0}
    assert p["points"][-1] == {"date": "2025-12-31", "balance": -4200.0}
    assert {c["category"]: c["total"] for c in p["by_category"]} == {"Logement": -5500.0, "Sans catégorie": 300.0}
    assert {i["item_id"]: i["count"] for i in p["by_item"]} == {rent.json()["id"]: 11, bonus["id"]: 1}

    # One account selected: the items for every account no longer count.
    assert projection(client, space_id, account_id=[account_id])["end_balance"] == 1000 - 5500
    # Shorter horizon.
    assert projection(client, space_id, end="2025-02-28")["end_balance"] == 1000 - 500


def test_item_validation_update_and_delete(client, space):
    space_id, _ = space
    base = {"label": "Voyage", "amount": -800, "start_date": "2025-07-01"}
    assert add(client, space_id, **{**base, "amount": 0}).status_code == 422
    both = add(client, space_id, **base | {"frequency": "monthly", "end_date": "2026-01-01", "occurrences": 3})
    assert both.status_code == 422
    assert add(client, space_id, **base | {"frequency": "monthly", "end_date": "2025-01-01"}).status_code == 422
    assert add(client, space_id, **base | {"category": "Nope"}).status_code == 400
    assert add(client, space_id, **base | {"account_id": 999}).status_code == 400
    assert client.post("/api/forecast/items", params={"space_id": 999}, json=base).status_code == 404

    # A one-off item ignores the end fields.
    once = add(client, space_id, **base | {"occurrences": 4}).json()
    assert (once["occurrences"], once["last_date"]) == (None, "2025-07-01")

    updated = client.put(f"/api/forecast/items/{once['id']}", json=base | {"amount": -900, "frequency": "yearly"})
    assert updated.status_code == 200 and updated.json()["amount"] == -900 and updated.json()["last_date"] is None
    assert client.delete(f"/api/forecast/items/{once['id']}").status_code == 204
    assert client.delete(f"/api/forecast/items/{once['id']}").status_code == 404
    assert client.get("/api/forecast/items", params={"space_id": space_id}).json() == []


def test_items_follow_their_account_to_another_user(client, space):
    space_id, account_id = space
    add(client, space_id, label="Loyer", amount=-500, account_id=account_id, start_date="2025-02-12")
    other = client.post("/api/spaces", json={"name": "Alex Martin"}).json()["id"]
    assert client.patch(f"/api/accounts/{account_id}", json={"space_id": other}).status_code == 200
    assert client.get("/api/forecast/items", params={"space_id": space_id}).json() == []
    [item] = client.get("/api/forecast/items", params={"space_id": other}).json()
    assert item["account_id"] == account_id


# ---------------------------------------------------------------- suggestions
def history():
    ops = []
    for month, (salary_day, rent_amount) in enumerate([(28, "-700.00"), (27, "-700.00"), (28, "-710.00")], start=1):
        ops.append(tx(date(2025, month, salary_day), "VIR SALAIRE ACME", "2000.00"))
        ops.append(tx(date(2025, month, 5), f"PRLV SEPA LOYER REF{month}", rent_amount))
    ops += [  # monthly but the amount varies too much: not proposed
        tx(date(2025, 1, 15), "CARTE X1234 CARREFOUR", "-50.00"),
        tx(date(2025, 2, 15), "CARTE X1234 CARREFOUR", "-120.00"),
        tx(date(2025, 3, 15), "CARTE X1234 CARREFOUR", "-80.00"),
    ]
    ops += [tx(date(2025, 2, 10), "PRLV NETFLIX", "-13.49"), tx(date(2025, 3, 10), "PRLV NETFLIX", "-13.49")]  # 2 only
    ops += [tx(date(2025, 3, d), "CARTE BOULANGERIE", "-5.20") for d in (3, 10, 17, 24)]  # weekly
    ops += [tx(date(2024, m, 2), "PRLV ABONNEMENT GYM", "-30.00") for m in (1, 2, 3, 4)]  # stopped a year ago
    return ops


@pytest.fixture
def with_history(client, fake_parser, monkeypatch):
    monkeypatch.setattr(conftest, "STATEMENTS", dict(conftest.STATEMENTS) | {b"%PDF-H": history()})
    upload(client, b"%PDF-H")
    return client.get("/api/spaces").json()[0]["id"]


def suggestions(client, space_id):
    r = client.get("/api/forecast/suggestions", params={"space_id": space_id})
    assert r.status_code == 200, r.text
    return r.json()


def test_suggestions_follow_the_fixed_rules(client, with_history):
    found = {s["label"]: s for s in suggestions(client, with_history)["items"]}
    assert set(found) == {"Salaire acme", "Loyer", "Boulangerie"}
    salary, rent, bread = found["Salaire acme"], found["Loyer"], found["Boulangerie"]
    assert (salary["frequency"], salary["amount"], salary["next_date"], salary["count"]) == (
        "monthly", 2000.0, "2025-04-28", 3
    )
    assert (rent["amount"], rent["next_date"]) == (-700.0, "2025-04-05")  # median, within ±10 %
    assert (bread["frequency"], bread["next_date"], bread["count"]) == ("weekly", "2025-03-31", 4)
    assert suggestions(client, with_history)["items"][0]["label"] == "Salaire acme"  # biggest first


def test_suggestions_are_only_proposals(client, with_history):
    space_id = with_history
    rent = next(s for s in suggestions(client, space_id)["items"] if s["label"] == "Loyer")
    assert client.get("/api/forecast/items", params={"space_id": space_id}).json() == []  # nothing applied

    # Dismissed: hidden until restored.
    assert client.post("/api/forecast/suggestions/dismiss", json={"space_id": space_id, "key": rent["key"]}).status_code == 204
    after = suggestions(client, space_id)
    assert rent["key"] not in {s["key"] for s in after["items"]} and after["dismissed"] == 1
    assert client.delete("/api/forecast/suggestions/dismissed", params={"space_id": space_id}).status_code == 204
    assert rent["key"] in {s["key"] for s in suggestions(client, space_id)["items"]}

    # Added (here with a different amount): no longer proposed.
    body = {"label": "Loyer", "amount": -720, "account_id": rent["account_id"], "start_date": rent["next_date"],
            "frequency": "monthly", "suggestion_key": rent["key"]}
    assert add(client, space_id, **body).status_code == 201
    assert rent["key"] not in {s["key"] for s in suggestions(client, space_id)["items"]}
