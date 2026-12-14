"""Recurring operations found in the history, proposed as forecast items. Fixed rules only, no LLM.

An operation is proposed when, on the same account, the same merchant (``merchant_key``) and direction:
- it comes back every week, month or year, at least 3 weeks / 3 months / 2 years in a row, counted back
  from its latest occurrence;
- each time within a few days of the expected date (±1 day for a week, ±5 days for a month or a year);
- for a stable amount (±10 % of the latest one);
- and its latest occurrence is recent: less than 2 periods before the latest operation imported.

Suggestions are only proposals: the user adds them (possibly edited) or dismisses them. Nothing is applied
on its own. A dismissed suggestion, or one already added, is not proposed again.
"""

import datetime as dt
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass

from dateutil.relativedelta import relativedelta
from sqlalchemy import func
from sqlmodel import Session, col, select

from bankparse_api.categorize.merchant import merchant_key
from bankparse_api.models import Account, ForecastDismissal, ForecastItem, Transaction
from bankparse_api.queries import account_label


@dataclass(frozen=True)
class Rule:
    frequency: str
    step: relativedelta
    min_count: int
    tolerance_days: int


# Weekly first: a weekly series would otherwise also look monthly (an occurrence is always near a month ago).
RULES = (
    Rule("weekly", relativedelta(weeks=1), 3, 1),
    Rule("monthly", relativedelta(months=1), 3, 5),
    Rule("yearly", relativedelta(years=1), 2, 5),
)
AMOUNT_TOLERANCE = 0.10
RECENT_PERIODS = 2


@dataclass
class Suggestion:
    key: str
    label: str
    example_label: str
    amount_cents: int
    category: str | None
    account_id: int
    account_label: str
    frequency: str
    next_date: dt.date
    last_date: dt.date
    count: int  # occurrences found in a row


@dataclass
class _Op:
    day: dt.date
    cents: int
    label: str
    category: str | None


def _chain(ops: list[_Op], rule: Rule) -> list[_Op]:
    """The occurrences in a row, from the latest one backwards, each about one period before the next."""
    latest = ops[-1]
    chain = [latest]
    used = {id(latest)}
    current = latest
    while True:
        expected = current.day - rule.step
        candidates = [
            o
            for o in ops
            if id(o) not in used
            and abs((o.day - expected).days) <= rule.tolerance_days
            and abs(o.cents - latest.cents) <= AMOUNT_TOLERANCE * abs(latest.cents)
        ]
        if not candidates:
            return chain
        current = min(candidates, key=lambda o: abs((o.day - expected).days))
        chain.append(current)
        used.add(id(current))


def suggestion_key(account_id: int, merchant: str, sign: int, frequency: str) -> str:
    return f"{account_id}|{'+' if sign > 0 else '-'}|{frequency}|{merchant}"


def find_suggestions(session: Session, space_id: int | None) -> list[Suggestion]:
    stmt = select(Transaction, Account).join(Account, col(Transaction.account_id) == col(Account.id))
    if space_id is not None:
        stmt = stmt.where(Account.space_id == space_id)
    rows = session.exec(stmt.order_by(Transaction.operation_date, Transaction.id)).all()
    if not rows:
        return []
    latest_import = max(tx.operation_date for tx, _ in rows)

    hidden = set(
        session.exec(select(ForecastDismissal.key).where(ForecastDismissal.space_id == space_id)).all()
        if space_id is not None
        else session.exec(select(ForecastDismissal.key)).all()
    )
    added = select(ForecastItem.suggestion_key).where(col(ForecastItem.suggestion_key).is_not(None))
    if space_id is not None:
        added = added.where(ForecastItem.space_id == space_id)
    hidden |= set(session.exec(added).all())

    groups: dict[tuple[int, str, int], list[_Op]] = defaultdict(list)
    accounts: dict[int, Account] = {}
    for tx, acc in rows:
        if tx.amount_cents == 0:
            continue
        sign = 1 if tx.amount_cents > 0 else -1
        groups[(acc.id, merchant_key(tx.label), sign)].append(
            _Op(tx.operation_date, tx.amount_cents, tx.label, tx.category)
        )
        accounts[acc.id] = acc

    out = []
    for (account_id, merchant, sign), ops in groups.items():
        for rule in RULES:
            if len(ops) < rule.min_count:
                continue
            chain = _chain(ops, rule)
            if len(chain) < rule.min_count:
                continue
            latest = chain[0]
            if latest.day < latest_import - rule.step * RECENT_PERIODS:
                break  # stopped: not proposed
            key = suggestion_key(account_id, merchant, sign, rule.frequency)
            if key not in hidden:
                categories = Counter(o.category for o in chain if o.category)
                out.append(
                    Suggestion(
                        key=key,
                        label=merchant.capitalize(),
                        example_label=latest.label,
                        amount_cents=round(statistics.median(o.cents for o in chain)),
                        category=categories.most_common(1)[0][0] if categories else None,
                        account_id=account_id,
                        account_label=account_label(accounts[account_id]),
                        frequency=rule.frequency,
                        next_date=latest.day + rule.step,
                        last_date=latest.day,
                        count=len(chain),
                    )
                )
            break  # one frequency per merchant
    out.sort(key=lambda s: -abs(s.amount_cents))
    return out


def dismissed_count(session: Session, space_id: int) -> int:
    return session.exec(
        select(func.count()).select_from(ForecastDismissal).where(ForecastDismissal.space_id == space_id)
    ).one()
