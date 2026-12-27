"""Deterministic policy engine. The LLM never decides eligibility or amounts: this code does.

Every result carries `facts` (plain sentences) and `sources` (KB section ids) so the
verifier can check the agent's final answer against exactly what the engine said.
"""
from datetime import timedelta
from .store import CATALOG, parse, today

APPROVAL_LIMIT = 150.00
RETURN_LABEL_FEE = 6.95
DEFECT_REASONS = {"defective", "damaged", "wrong_item"}


def _item(order, sku):
    for it in order["items"]:
        if it["sku"].upper() == (sku or "").upper():
            return it
    return None


def refund_eligibility(order_id, order, sku, reason, item_condition="unused"):
    """reason: changed_mind | doesnt_fit | defective | damaged | wrong_item | other
    item_condition: unused | used"""
    reason = (reason or "other").lower()
    item_condition = (item_condition or "unused").lower()
    item = _item(order, sku)
    if item is None:
        skus = ", ".join(f"{i['sku']} ({CATALOG[i['sku']]['name']})" for i in order["items"])
        return {"eligible": False, "decision": "unknown_item",
                "facts": [f"Order {order_id} does not contain SKU {sku}. Items on the order: {skus}."], "sources": []}
    prod = CATALOG[item["sku"]]
    name = prod["name"]
    facts, sources = [], []
    if order["status"] != "delivered":
        facts.append(f"Order {order_id} has status '{order['status']}' and has not been delivered, so a return cannot be started yet.")
        if order["status"] == "processing":
            facts.append(f"Order {order_id} has not shipped yet, so it can still be cancelled instead.")
            sources.append("orders_account#cancelling-an-order")
        return {"eligible": False, "decision": "not_delivered", "facts": facts, "sources": sources}

    delivered = parse(order["delivered"])
    days = (today() - delivered).days
    defect = reason in DEFECT_REASONS
    category = prod["category"]
    window = 15 if category == "electronics" else 30
    return_by = delivered + timedelta(days=window)
    final_sale = item.get("final_sale") or prod.get("final_sale")
    custom = item.get("custom") or prod.get("custom")
    amount = round(item["price"] * item.get("qty", 1), 2)
    facts.append(f"{name} (SKU {item['sku']}) on order {order_id} was delivered on {delivered.isoformat()}, {days} days ago, and cost ${amount:.2f}.")

    def no(decision, why, src):
        facts.append(why)
        sources.append(src)
        return {"eligible": False, "decision": decision, "item": name, "facts": facts, "sources": sources}

    if not defect:
        if final_sale:
            return no("final_sale", f"{name} is a Final Sale item, so it cannot be returned unless it is defective or the wrong item.", "returns#final-sale-items")
        if custom:
            return no("custom_item", f"{name} is a custom/engraved item, so it cannot be returned unless it is defective.", "returns#custom-and-engraved-items")
        if category == "footwear" and item_condition == "used":
            return no("worn_footwear", f"{name} has been worn, and worn footwear can only be returned for a manufacturing defect under the warranty policy.", "returns#worn-footwear")
        if item_condition == "used":
            return no("used_item", f"{name} has been used; only unused items in original condition can be returned.", "returns#standard-return-window")
        if days > window:
            src = "returns#electronics-return-window" if window == 15 else "returns#standard-return-window"
            return no("outside_window", f"The return window for {name} is {window} days from delivery and ended on {return_by.isoformat()}, so it is no longer returnable.", src)
        sources.append("returns#electronics-return-window" if window == 15 else "returns#standard-return-window")
    else:
        if days > window:
            # Defects after the return window are warranty claims, not returns.
            years = 2 if category == "tents" else 1
            warranty_end = delivered.replace(year=delivered.year + years)
            if prod["brand"] != "Kestrel":
                return no("manufacturer_warranty", f"{name} is made by {prod['brand']}, so a defect after the return window is covered by {prod['brand']}'s manufacturer warranty, not Kestrel's.", "warranty#third-party-brands")
            if today() <= warranty_end:
                facts.append(f"{name} is past its {window}-day return window but is covered by the Kestrel {years}-year warranty until {warranty_end.isoformat()}.")
                facts.append("A warranty claim needs the order number and photos of the defect; the warranty team decides on repair, replacement or refund, usually within 5 business days.")
                sources += ["warranty#how-to-file-a-warranty-claim", "warranty#tents" if years == 2 else "warranty#kestrel-brand-gear"]
                return {"eligible": False, "decision": "warranty_claim", "item": name, "facts": facts, "sources": sources}
            return no("warranty_expired", f"{name}'s {years}-year warranty ended on {warranty_end.isoformat()}.", "warranty#kestrel-brand-gear")
        sources.append("returns#return-shipping-cost")

    fee = 0.0 if (defect or order.get("club_member")) else RETURN_LABEL_FEE
    refund = round(amount - fee, 2)
    if defect and order.get("shipping_paid"):
        refund = round(refund + order["shipping_paid"], 2)
        facts.append(f"Because the item is {reason.replace('_', ' ')}, the original shipping fee of ${order['shipping_paid']:.2f} is also refunded.")
    if fee:
        facts.append(f"A ${RETURN_LABEL_FEE:.2f} return label fee is deducted because this is not a defect and the customer is not a Kestrel Club member.")
        sources.append("returns#return-shipping-cost")
    else:
        facts.append("Return shipping is free for this return.")
    needs_approval = refund > APPROVAL_LIMIT
    facts.append(f"{name} is eligible for a refund of ${refund:.2f} if it is returned by {return_by.isoformat()}." if not defect
                 else f"{name} is eligible for a refund of ${refund:.2f}.")
    facts.append("Refunds go to the original payment method within 5-7 business days after the warehouse receives and inspects the return.")
    sources.append("returns#refund-timing-and-method")
    if needs_approval:
        facts.append(f"The refund of ${refund:.2f} is above the $150 agent limit, so a human supervisor must approve it before it is issued.")
        sources.append("returns#refund-approval-limit")
    return {"eligible": True, "decision": "eligible", "item": name, "sku": item["sku"], "refund_amount": refund,
            "return_by": return_by.isoformat(), "needs_human_approval": needs_approval, "facts": facts, "sources": sources}


def price_adjustment(order_id, order, sku):
    item = _item(order, sku)
    if item is None:
        return {"eligible": False, "facts": [f"Order {order_id} does not contain SKU {sku}."], "sources": []}
    prod = CATALOG[item["sku"]]
    placed = parse(order["placed"])
    days = (today() - placed).days
    diff = round(item["price"] - prod["current_price"], 2)
    facts = [f"{prod['name']} was bought on {placed.isoformat()} for ${item['price']:.2f}; its current price is ${prod['current_price']:.2f}."]
    src = ["pricing#price-adjustment"]
    if diff <= 0:
        facts.append(f"The price of {prod['name']} has not dropped, so no price adjustment is due.")
        return {"eligible": False, "facts": facts, "sources": src}
    if days > 14:
        facts.append(f"The purchase was {days} days ago, past the 14-day price adjustment window.")
        return {"eligible": False, "facts": facts, "sources": src}
    facts.append(f"The customer is eligible for a one-time price adjustment of ${diff:.2f}, refunded to the original payment method.")
    return {"eligible": True, "amount": diff, "facts": facts, "sources": src}
