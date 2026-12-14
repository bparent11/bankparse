"""Projected balance: the latest statement balances plus the forecast items' occurrences.

- Start: the latest balance read on the statements, per account. The projection starts at the most recent of
  these dates (``start_date``).
- Only occurrences after the balance date count: an item linked to an account counts after that account's
  balance date, an item for every account after ``start_date``. What is already in a statement is never
  counted twice, and nothing is matched against real operations.
- An item linked to an account counts when that account is selected; an item for every account counts only
  when every account is selected (no account filter).
"""

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field

from sqlmodel import Session, col, select

from bankparse_api.forecast.schedule import occurrence_dates
from bankparse_api.models import Account, Balance, ForecastItem
from bankparse_api.queries import account_label

NO_CATEGORY = "Sans catégorie"


@dataclass
class StartBalance:
    account_id: int
    label: str
    bank_code: str
    amount_cents: int | None  # None: no balance read on the statements yet
    date: dt.date | None


@dataclass
class Projection:
    start_date: dt.date
    end_date: dt.date
    start_cents: int  # sum of the selected accounts' latest balances
    end_cents: int
    income_cents: int  # occurrences counted in the projection
    expense_cents: int
    accounts: list[StartBalance]
    points: list[tuple[dt.date, int]]  # balance after each day with occurrences (start and end included)
    min_point: tuple[dt.date, int]
    by_category: dict[str, int] = field(default_factory=dict)
    by_item: dict[int, tuple[int, int]] = field(default_factory=dict)  # item id -> (count, total cents)


def start_balances(session: Session, space_id: int | None, account_ids: list[int] | None) -> list[StartBalance]:
    stmt = select(Account)
    if space_id is not None:
        stmt = stmt.where(Account.space_id == space_id)
    out = []
    for acc in session.exec(stmt.order_by(Account.bank_code, Account.label)).all():
        if account_ids is not None and acc.id not in account_ids:
            continue
        last = session.exec(
            select(Balance).where(Balance.account_id == acc.id).order_by(col(Balance.date).desc())
        ).first()
        out.append(
            StartBalance(
                account_id=acc.id,
                label=account_label(acc),
                bank_code=acc.bank_code,
                amount_cents=last.amount_cents if last else None,
                date=last.date if last else None,
            )
        )
    return out


def space_items(session: Session, space_id: int | None) -> list[ForecastItem]:
    stmt = select(ForecastItem)
    if space_id is not None:
        stmt = stmt.where(ForecastItem.space_id == space_id)
    return list(session.exec(stmt.order_by(ForecastItem.start_date, ForecastItem.id)).all())


def project(
    session: Session,
    space_id: int | None,
    end_date: dt.date,
    account_ids: list[int] | None = None,
    today: dt.date | None = None,
) -> Projection:
    accounts = start_balances(session, space_id, account_ids)
    space_accounts = {a.account_id for a in start_balances(session, space_id, None)}
    dated = [a for a in accounts if a.date is not None]
    start_date = max((a.date for a in dated), default=today or dt.date.today())
    start_cents = sum(a.amount_cents for a in dated)
    cutoff_of = {a.account_id: a.date or start_date for a in accounts}

    events: list[tuple[dt.date, int, ForecastItem]] = []
    for item in space_items(session, space_id):
        account = item.account_id if item.account_id in space_accounts else None  # deleted account: every account
        if account is None:
            if account_ids is not None:
                continue
            cutoff = start_date
        elif account in cutoff_of:
            cutoff = cutoff_of[account]
        else:
            continue  # linked to an account that is not selected
        for day in occurrence_dates(item.start_date, item.frequency, end_date, item.end_date, item.occurrences):
            if day > cutoff:
                events.append((day, item.amount_cents, item))

    by_day: dict[dt.date, int] = defaultdict(int)
    by_category: dict[str, int] = defaultdict(int)
    by_item: dict[int, tuple[int, int]] = {}
    for day, cents, item in events:
        by_day[max(day, start_date)] += cents  # linked items between their balance and start_date: at the start
        by_category[item.category or NO_CATEGORY] += cents
        count, total = by_item.get(item.id, (0, 0))
        by_item[item.id] = (count + 1, total + cents)

    balance = start_cents + by_day.pop(start_date, 0)
    points = [(start_date, balance)]
    for day in sorted(by_day):
        balance += by_day[day]
        points.append((day, balance))
    if end_date > points[-1][0]:
        points.append((end_date, balance))

    return Projection(
        start_date=start_date,
        end_date=max(end_date, start_date),
        start_cents=start_cents,
        end_cents=balance,
        income_cents=sum(c for _, c, _ in events if c > 0),
        expense_cents=sum(c for _, c, _ in events if c < 0),
        accounts=accounts,
        points=points,
        min_point=min(points, key=lambda p: (p[1], p[0])),
        by_category=dict(by_category),
        by_item=by_item,
    )
