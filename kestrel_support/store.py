"""In-memory store for orders, refunds, the human-approval queue and handoff tickets.

Every conversation/eval scenario gets a fresh Store so runs never leak state.
"""
import copy
import itertools
import json
from datetime import date, datetime
from .config import DATA, SETTINGS

_ORDERS = json.loads((DATA / "orders.json").read_text())
CATALOG = json.loads((DATA / "catalog.json").read_text())


def today() -> date:
    return datetime.strptime(SETTINGS.as_of_date, "%Y-%m-%d").date()


def parse(d: str) -> date:
    return datetime.strptime(d, "%Y-%m-%d").date()


class Store:
    _ids = itertools.count(1)

    def __init__(self):
        self.orders = copy.deepcopy(_ORDERS)
        self.refunds = []          # processed refunds
        self.approvals = []        # pending human approvals
        self.tickets = []          # human handoffs
        self.actions = []          # audit log of state-changing actions

    def new_id(self, prefix: str) -> str:
        return f"{prefix}-{next(self._ids):04d}"

    def get_order(self, order_id: str):
        if not order_id:
            return None
        return self.orders.get(order_id.strip().upper())

    def log(self, kind: str, **data):
        self.actions.append({"kind": kind, **data})

    def snapshot(self):
        return {"refunds": self.refunds, "approvals": self.approvals,
                "tickets": self.tickets, "actions": self.actions}
