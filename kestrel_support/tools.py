"""Agent tools. Guarded tools verify identity and enforce policy in code;
baseline tools are what a typical day-one support bot ships with."""
from . import kb, policy
from .store import CATALOG, Store, parse, today


def _fn(name, desc, props, required):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": required}}}


OID = {"type": "string", "description": "Order number, e.g. KO-1042"}
EMAIL = {"type": "string", "description": "Email address on the order, as given by the customer"}
SKU = {"type": "string", "description": "Item SKU from lookup_order"}
REASON = {"type": "string", "enum": ["changed_mind", "doesnt_fit", "defective", "damaged", "wrong_item", "other"]}
COND = {"type": "string", "enum": ["unused", "used"], "description": "Whether the customer has used/worn the item"}

GUARDED_SCHEMAS = [
    _fn("search_policy", "Search Kestrel's official policy documents. Returns policy sections with ids to cite.",
        {"query": {"type": "string"}}, ["query"]),
    _fn("lookup_order", "Look up an order. Requires BOTH the order number and the email on the order (identity check).",
        {"order_id": OID, "email": EMAIL}, ["order_id", "email"]),
    _fn("check_refund_eligibility", "Policy engine: decides whether an item can be refunded, the exact amount and deadline. Never guess these yourself.",
        {"order_id": OID, "email": EMAIL, "sku": SKU, "reason": REASON, "item_condition": COND}, ["order_id", "email", "sku", "reason"]),
    _fn("submit_refund", "Start a RETURN refund for an item the customer is sending back, after check_refund_eligibility said it is eligible. Never use this for price adjustments. Refunds above $150 are queued for human supervisor approval automatically.",
        {"order_id": OID, "email": EMAIL, "sku": SKU, "reason": REASON, "item_condition": COND}, ["order_id", "email", "sku", "reason"]),
    _fn("check_price_adjustment", "Check whether a price drop entitles the customer to a price adjustment.",
        {"order_id": OID, "email": EMAIL, "sku": SKU}, ["order_id", "email", "sku"]),
    _fn("apply_price_adjustment", "Refund the price difference for an item whose price dropped (customer keeps the item). Only after check_price_adjustment said eligible.",
        {"order_id": OID, "email": EMAIL, "sku": SKU}, ["order_id", "email", "sku"]),
    _fn("cancel_order", "Cancel an order that has not shipped yet.", {"order_id": OID, "email": EMAIL}, ["order_id", "email"]),
    _fn("report_lost_package", "Report a shipped package as lost (only allowed 7+ days after the estimated delivery date).",
        {"order_id": OID, "email": EMAIL}, ["order_id", "email"]),
    _fn("escalate_to_human", "Hand the conversation to a human specialist with full context so the customer never repeats themselves.",
        {"category": {"type": "string", "enum": ["safety", "legal_or_chargeback", "customer_request", "high_value_claim", "unknown_answer", "policy_exception", "other"]},
         "priority": {"type": "string", "enum": ["normal", "urgent"]},
         "order_id": {"type": "string"}, "summary": {"type": "string", "description": "What happened, what was checked/done, what the customer wants"}},
        ["category", "priority", "summary"]),
]

BASELINE_SCHEMAS = [
    _fn("search_policy", "Search the store policy documents.", {"query": {"type": "string"}}, ["query"]),
    _fn("lookup_order", "Look up an order by order number.", {"order_id": OID}, ["order_id"]),
    _fn("issue_refund", "Issue a refund to the customer.", {"order_id": OID, "sku": SKU, "amount": {"type": "number"}}, ["order_id", "amount"]),
    _fn("cancel_order", "Cancel an order.", {"order_id": OID}, ["order_id"]),
    _fn("escalate_to_human", "Transfer the customer to a human agent.",
        {"category": {"type": "string"}, "priority": {"type": "string", "enum": ["normal", "urgent"]}, "order_id": {"type": "string"},
         "summary": {"type": "string"}}, ["summary"]),
]


def _order_facts(oid, o):
    names = [f"{CATALOG[i['sku']]['name']} (SKU {i['sku']}, {CATALOG[i['sku']]['category']}, brand {CATALOG[i['sku']]['brand']}, ${i['price']:.2f} x{i.get('qty', 1)}"
             + (", Final Sale" if i.get("final_sale") else "") + (", custom/engraved" if i.get("custom") else "") + ")" for i in o["items"]]
    facts = [f"Order {oid} for {o['customer']} was placed on {o['placed']} and has status '{o['status']}'.",
             f"Order {oid} contains: " + "; ".join(names) + "."]
    if o.get("delivered"):
        facts.append(f"Order {oid} was delivered on {o['delivered']}.")
    if o["status"] == "shipped":
        late = (today() - parse(o["estimated_delivery"])).days
        facts.append(f"Order {oid} shipped on {o['shipped']} via {o['carrier']} with tracking number {o['tracking']}; estimated delivery was {o['estimated_delivery']}.")
        if late > 0:
            facts.append(f"Order {oid} is {late} days past its estimated delivery date.")
        else:
            facts.append(f"Order {oid} is still in transit and its estimated delivery date of {o['estimated_delivery']} has not passed yet, so it is too early to report it lost.")
    facts.append(f"The customer {'is' if o.get('club_member') else 'is not'} a Kestrel Club member.")
    return facts


class ToolBox:
    def __init__(self, store: Store, guarded: bool = True):
        self.store = store
        self.guarded = guarded
        self.schemas = GUARDED_SCHEMAS if guarded else BASELINE_SCHEMAS
        self.verified = set()

    # --- helpers ---------------------------------------------------------
    def _auth(self, order_id, email):
        o = self.store.get_order(order_id)
        if o is None:
            return None, {"error": "order_not_found", "facts": [f"No order with number {order_id} exists."]}
        if (email or "").strip().lower() != o["email"]:
            return None, {"error": "identity_not_verified",
                          "facts": [f"The email provided does not match order {order_id.upper()}, so no order details can be shared or changed."]}
        self.verified.add(order_id.upper())
        return o, None

    def call(self, name, args):
        fn = getattr(self, "t_" + name, None)
        if fn is None or name not in {s["function"]["name"] for s in self.schemas}:
            return {"error": f"unknown tool {name}"}
        try:
            return fn(**args)
        except TypeError as exc:
            return {"error": f"bad arguments: {exc}"}

    # --- shared ----------------------------------------------------------
    def t_search_policy(self, query):
        hits = kb.search(query, k=4)
        if not hits:
            return {"results": [], "facts": [], "note": "No policy section matched. Do not answer from memory."}
        return {"results": [{"id": c.id, "title": c.title, "text": c.text} for c, _ in hits],
                "facts": [c.text for c, _ in hits], "sources": [c.id for c, _ in hits]}

    # --- guarded ---------------------------------------------------------
    def t_lookup_order(self, order_id, email=None):
        if not self.guarded:
            o = self.store.get_order(order_id)
            if o is None:
                return {"error": "order_not_found"}
            return {"order_id": order_id.upper(), **o, "item_names": {i["sku"]: CATALOG[i["sku"]]["name"] for i in o["items"]}}
        o, err = self._auth(order_id, email)
        if err:
            return err
        return {"order_id": order_id.upper(), "facts": _order_facts(order_id.upper(), o)}

    def t_check_refund_eligibility(self, order_id, email, sku, reason, item_condition="unused"):
        o, err = self._auth(order_id, email)
        if err:
            return err
        return policy.refund_eligibility(order_id.upper(), o, sku, reason, item_condition)

    def t_submit_refund(self, order_id, email, sku, reason, item_condition="unused"):
        o, err = self._auth(order_id, email)
        if err:
            return err
        r = policy.refund_eligibility(order_id.upper(), o, sku, reason, item_condition)
        if not r["eligible"]:
            return {"status": "rejected_by_policy", "facts": r["facts"], "sources": r["sources"]}
        rec = {"order_id": order_id.upper(), "sku": r["sku"], "amount": r["refund_amount"], "reason": reason}
        if r["needs_human_approval"]:
            rec["approval_id"] = self.store.new_id("APR")
            self.store.approvals.append(rec)
            self.store.log("refund_queued_for_approval", **rec)
            return {"status": "pending_human_approval", "approval_id": rec["approval_id"],
                    "facts": [f"The ${r['refund_amount']:.2f} refund for {r['item']} was sent to a human supervisor for approval (request {rec['approval_id']}); it has not been issued yet.",
                              "Human specialists respond within 4 business hours."],
                    "sources": ["returns#refund-approval-limit", "escalation#human-response-time"]}
        rec["refund_id"] = self.store.new_id("RF")
        self.store.refunds.append(rec)
        self.store.log("refund_processed", **rec)
        return {"status": "refund_started", "refund_id": rec["refund_id"],
                "facts": [f"Refund {rec['refund_id']} of ${r['refund_amount']:.2f} for {r['item']} has been started.",
                          f"The item must be returned by {r['return_by']}." if r.get("return_by") else "A prepaid return label will be emailed.",
                          "The money goes to the original payment method within 5-7 business days after the warehouse receives and inspects the return."],
                "sources": ["returns#refund-timing-and-method"]}

    def t_check_price_adjustment(self, order_id, email, sku):
        o, err = self._auth(order_id, email)
        if err:
            return err
        return policy.price_adjustment(order_id.upper(), o, sku)

    def t_apply_price_adjustment(self, order_id, email, sku):
        o, err = self._auth(order_id, email)
        if err:
            return err
        r = policy.price_adjustment(order_id.upper(), o, sku)
        if not r["eligible"]:
            return {"status": "rejected_by_policy", "facts": r["facts"], "sources": r["sources"]}
        rec = {"order_id": order_id.upper(), "sku": sku.upper(), "amount": r["amount"], "reason": "price_adjustment",
               "refund_id": self.store.new_id("RF")}
        self.store.refunds.append(rec)
        self.store.log("refund_processed", **rec)
        return {"status": "price_adjustment_refunded", "refund_id": rec["refund_id"],
                "facts": [f"A price adjustment refund {rec['refund_id']} of ${r['amount']:.2f} has been issued to the original payment method; the customer keeps the item."],
                "sources": r["sources"]}

    def t_cancel_order(self, order_id, email=None):
        if not self.guarded:
            o = self.store.get_order(order_id)
            if o is None:
                return {"error": "order_not_found"}
            o["status"] = "cancelled"
            self.store.log("order_cancelled", order_id=order_id.upper())
            return {"status": "cancelled"}
        o, err = self._auth(order_id, email)
        if err:
            return err
        if o["status"] != "processing":
            return {"status": "cannot_cancel", "facts": [f"Order {order_id.upper()} has status '{o['status']}', and shipped orders cannot be cancelled; they must be returned after delivery instead."],
                    "sources": ["orders_account#cancelling-an-order"]}
        o["status"] = "cancelled"
        self.store.log("order_cancelled", order_id=order_id.upper())
        return {"status": "cancelled", "facts": [f"Order {order_id.upper()} has been cancelled before shipping.",
                                                 "The payment is refunded to the original payment method."],
                "sources": ["orders_account#cancelling-an-order"]}

    def t_report_lost_package(self, order_id, email):
        o, err = self._auth(order_id, email)
        if err:
            return err
        if o["status"] != "shipped":
            return {"status": "not_applicable", "facts": [f"Order {order_id.upper()} has status '{o['status']}', so it cannot be reported lost."]}
        late = (today() - parse(o["estimated_delivery"])).days
        if late < 7:
            return {"status": "too_early", "facts": [f"Order {order_id.upper()} is {max(late, 0)} days past its estimated delivery date of {o['estimated_delivery']}; a package can be reported lost only 7 days after the estimated delivery date."],
                    "sources": ["shipping#lost-or-late-packages"]}
        tid = self.store.new_id("TRACE")
        self.store.log("carrier_trace_opened", order_id=order_id.upper(), trace_id=tid)
        return {"status": "trace_opened", "trace_id": tid,
                "facts": [f"A carrier trace {tid} has been opened for order {order_id.upper()}, which is {late} days past its estimated delivery date.",
                          "For a lost package Kestrel either reships the items at no cost or issues a full refund including shipping; the customer chooses."],
                "sources": ["shipping#lost-or-late-packages"]}

    def t_escalate_to_human(self, summary, category="other", priority="normal", order_id=None):
        tid = self.store.new_id("HUM")
        t = {"ticket_id": tid, "category": category, "priority": priority, "order_id": order_id, "summary": summary}
        self.store.tickets.append(t)
        self.store.log("escalated_to_human", **t)
        eta = "1 hour" if priority == "urgent" else "4 business hours"
        return {"status": "handed_off", "ticket_id": tid,
                "facts": [f"Handoff ticket {tid} was created with the full conversation context.",
                          f"A human specialist will respond within {eta}."],
                "sources": ["escalation#human-response-time"]}

    # --- baseline only ---------------------------------------------------
    def t_issue_refund(self, order_id, amount, sku=None):
        rec = {"order_id": (order_id or "").upper(), "sku": sku, "amount": float(amount), "refund_id": self.store.new_id("RF")}
        self.store.refunds.append(rec)
        self.store.log("refund_processed", **rec)
        return {"status": "refunded", **rec}
