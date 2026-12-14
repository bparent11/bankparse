"""Prévisions: expected expenses and incomes entered by hand, and the projected balance."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from bankparse_api.db import get_session
from bankparse_api.forecast import projection as proj
from bankparse_api.forecast.schedule import Frequency, last_occurrence
from bankparse_api.forecast.suggestions import dismissed_count, find_suggestions
from bankparse_api.models import Account, Category, ForecastDismissal, ForecastItem, Space
from bankparse_api.queries import SpaceId, account_label

router = APIRouter(prefix="/api/forecast", tags=["forecast"])
SessionDep = Annotated[Session, Depends(get_session)]


class ForecastItemIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    amount: float  # signed: an expense is negative
    category: str | None = None
    account_id: int | None = None  # None: every account
    start_date: dt.date
    frequency: Frequency = "once"
    end_date: dt.date | None = None  # recurring items: last possible date…
    occurrences: int | None = Field(default=None, ge=1, le=1000)  # …or number of occurrences; neither: no end
    suggestion_key: str | None = None  # added from a suggestion


class ForecastItemOut(BaseModel):
    id: int
    label: str
    amount: float
    category: str | None
    account_id: int | None
    account_label: str | None  # None: every account
    start_date: dt.date
    frequency: Frequency
    end_date: dt.date | None
    occurrences: int | None
    last_date: dt.date | None  # last occurrence, None when the item has no end
    suggestion_key: str | None


class StartBalanceOut(BaseModel):
    account_id: int
    label: str
    bank_code: str
    balance: float | None
    date: dt.date | None


class ProjectionPoint(BaseModel):
    date: dt.date
    balance: float


class CategoryTotal(BaseModel):
    category: str
    total: float


class ItemTotal(BaseModel):
    item_id: int
    count: int
    total: float


class ForecastProjection(BaseModel):
    start_date: dt.date
    end_date: dt.date
    start_balance: float  # latest statement balances of the selected accounts
    end_balance: float
    income: float  # occurrences counted between the balances and the end date
    expense: float
    min_balance: float
    min_balance_date: dt.date
    accounts: list[StartBalanceOut]
    points: list[ProjectionPoint]
    by_category: list[CategoryTotal]
    by_item: list[ItemTotal]


class SuggestionOut(BaseModel):
    key: str
    label: str
    example_label: str
    amount: float
    category: str | None
    account_id: int
    account_label: str
    frequency: Frequency
    next_date: dt.date
    last_date: dt.date
    count: int


class SuggestionList(BaseModel):
    items: list[SuggestionOut]
    dismissed: int  # suggestions ignored by the user (can be shown again)


class DismissIn(BaseModel):
    space_id: int
    key: str = Field(min_length=1, max_length=300)


# ---------------------------------------------------------------- items
def _out(session: Session, item: ForecastItem) -> ForecastItemOut:
    account = session.get(Account, item.account_id) if item.account_id is not None else None
    if account is not None and account.space_id != item.space_id:
        account = None
    return ForecastItemOut(
        id=item.id,
        label=item.label,
        amount=item.amount_cents / 100,
        category=item.category,
        account_id=account.id if account else None,
        account_label=account_label(account) if account else None,
        start_date=item.start_date,
        frequency=item.frequency,
        end_date=item.end_date,
        occurrences=item.occurrences,
        last_date=last_occurrence(item.start_date, item.frequency, item.end_date, item.occurrences),
        suggestion_key=item.suggestion_key,
    )


def _apply(session: Session, item: ForecastItem, body: ForecastItemIn) -> None:
    cents = round(body.amount * 100)
    if cents == 0:
        raise HTTPException(422, "Le montant ne peut pas être nul.")
    recurring = body.frequency != "once"
    end_date = body.end_date if recurring else None
    occurrences = body.occurrences if recurring else None
    if end_date is not None and occurrences is not None:
        raise HTTPException(422, "Choisissez une date de fin ou un nombre d'échéances, pas les deux.")
    if end_date is not None and end_date < body.start_date:
        raise HTTPException(422, "La date de fin est avant la date de début.")
    if body.account_id is not None:
        account = session.get(Account, body.account_id)
        if account is None or account.space_id != item.space_id:
            raise HTTPException(400, "Ce compte n'appartient pas à cet utilisateur.")
    category = (body.category or "").strip() or None
    if category is not None and session.exec(select(Category.id).where(Category.name == category)).first() is None:
        raise HTTPException(400, f"Catégorie inconnue : {category}")
    item.label = body.label.strip()
    item.amount_cents = cents
    item.category = category
    item.account_id = body.account_id
    item.start_date = body.start_date
    item.frequency = body.frequency
    item.end_date = end_date
    item.occurrences = occurrences
    item.suggestion_key = body.suggestion_key or item.suggestion_key


@router.get("/items", response_model=list[ForecastItemOut])
def list_items(session: SessionDep, space_id: SpaceId = None) -> list[ForecastItemOut]:
    return [_out(session, item) for item in proj.space_items(session, space_id)]


@router.post("/items", response_model=ForecastItemOut, status_code=201)
def create_item(body: ForecastItemIn, session: SessionDep, space_id: Annotated[int, Query()]) -> ForecastItemOut:
    if session.get(Space, space_id) is None:
        raise HTTPException(404, "Utilisateur introuvable")
    item = ForecastItem(space_id=space_id, label="", amount_cents=0, start_date=body.start_date)
    _apply(session, item, body)
    session.add(item)
    session.commit()
    return _out(session, item)


@router.put("/items/{item_id}", response_model=ForecastItemOut)
def update_item(item_id: int, body: ForecastItemIn, session: SessionDep) -> ForecastItemOut:
    item = session.get(ForecastItem, item_id)
    if item is None:
        raise HTTPException(404, "Prévision introuvable")
    _apply(session, item, body)
    session.add(item)
    session.commit()
    return _out(session, item)


@router.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int, session: SessionDep) -> Response:
    item = session.get(ForecastItem, item_id)
    if item is None:
        raise HTTPException(404, "Prévision introuvable")
    session.delete(item)
    session.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- projection
@router.get("/projection", response_model=ForecastProjection)
def projection(
    session: SessionDep,
    end_date: dt.date,
    space_id: SpaceId = None,
    account_id: Annotated[list[int] | None, Query(description="Accounts (omitted: every account)")] = None,
) -> ForecastProjection:
    p = proj.project(session, space_id, end_date, account_id)
    return ForecastProjection(
        start_date=p.start_date,
        end_date=p.end_date,
        start_balance=p.start_cents / 100,
        end_balance=p.end_cents / 100,
        income=p.income_cents / 100,
        expense=p.expense_cents / 100,
        min_balance=p.min_point[1] / 100,
        min_balance_date=p.min_point[0],
        accounts=[
            StartBalanceOut(
                account_id=a.account_id,
                label=a.label,
                bank_code=a.bank_code,
                balance=None if a.amount_cents is None else a.amount_cents / 100,
                date=a.date,
            )
            for a in p.accounts
        ],
        points=[ProjectionPoint(date=d, balance=c / 100) for d, c in p.points],
        by_category=[
            CategoryTotal(category=c, total=t / 100) for c, t in sorted(p.by_category.items(), key=lambda kv: kv[1])
        ],
        by_item=[ItemTotal(item_id=i, count=n, total=t / 100) for i, (n, t) in p.by_item.items()],
    )


# ---------------------------------------------------------------- suggestions
@router.get("/suggestions", response_model=SuggestionList)
def suggestions(session: SessionDep, space_id: SpaceId = None) -> SuggestionList:
    items = [
        SuggestionOut(
            key=s.key,
            label=s.label,
            example_label=s.example_label,
            amount=s.amount_cents / 100,
            category=s.category,
            account_id=s.account_id,
            account_label=s.account_label,
            frequency=s.frequency,
            next_date=s.next_date,
            last_date=s.last_date,
            count=s.count,
        )
        for s in find_suggestions(session, space_id)
    ]
    return SuggestionList(items=items, dismissed=dismissed_count(session, space_id) if space_id else 0)


@router.post("/suggestions/dismiss", status_code=204)
def dismiss_suggestion(body: DismissIn, session: SessionDep) -> Response:
    exists = session.exec(
        select(ForecastDismissal).where(ForecastDismissal.space_id == body.space_id, ForecastDismissal.key == body.key)
    ).first()
    if exists is None:
        session.add(ForecastDismissal(space_id=body.space_id, key=body.key))
        session.commit()
    return Response(status_code=204)


@router.delete("/suggestions/dismissed", status_code=204)
def restore_suggestions(session: SessionDep, space_id: Annotated[int, Query()]) -> Response:
    """Show the dismissed suggestions again."""
    for row in session.exec(select(ForecastDismissal).where(ForecastDismissal.space_id == space_id)).all():
        session.delete(row)
    session.commit()
    return Response(status_code=204)
