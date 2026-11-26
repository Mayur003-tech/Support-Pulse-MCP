from fastmcp import FastMCP
from server.db import get_order_record
from server.handover import create_escalation_ticket
from server.rag_policy import query_policy_chunks

mcp = FastMCP("SupportPulseTools")


@mcp.tool()
def check_order_status(order_id: str) -> dict:
    """Look up processed order details, ticket history, CSAT flag, and customer remarks for an order ID."""
    return get_order_record(order_id)


@mcp.tool()
def check_refund_eligibility(order_id: str) -> dict:
    """Check refund eligibility for an order ID and retrieve matching refund policy citations."""
    order = get_order_record(order_id)
    if not order.get("found"):
        return {"eligible": False, "reason": order.get("error", "Order not found"), "citations": []}

    category = order.get("product_category", "General")
    days = order.get("days_since_purchase")
    citations = query_policy_chunks(
        f"refund return eligibility for {category} category and {order.get('latest_category')} issue"
    )

    if "final sale" in category.lower():
        eligible = False
        reason = "Final Sale items are ineligible for standard refunds unless defective."
    elif days is None:
        eligible = "Needs Manual Review"
        reason = "Order purchase date is missing in historical support logs; policy clauses retrieved."
    elif days <= 30:
        eligible = True
        reason = f"Order is within the 30-day return window ({days} days since purchase)."
    else:
        eligible = False
        reason = f"Order exceeds the 30-day return window ({days} days since purchase)."

    return {
        "order_id": order["order_id"],
        "eligible": eligible,
        "reason": reason,
        "product_category": category,
        "days_since_purchase": days,
        "low_csat_flag": order.get("low_csat_flag", False),
        "citations": citations,
    }


@mcp.tool()
def handover_to_human(
    order_id: str,
    conversation_summary: str,
    customer_sentiment: str,
) -> dict:
    """Escalate a frustrated customer, low-CSAT order, or policy exception case to a human agent."""
    return create_escalation_ticket(
        order_id=order_id,
        conversation_summary=conversation_summary,
        customer_sentiment=customer_sentiment,
    )


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8000) #