from datetime import datetime, timezone
import uuid


def create_escalation_ticket(
    order_id: str,
    conversation_summary: str,
    customer_sentiment: str,
) -> dict:
    ticket_id = f"TK-{uuid.uuid4().hex[:6].upper()}"
    return {
        "ticket_id": ticket_id,
        "order_id": order_id.strip().lstrip("#"),
        "status": "Handed over to human specialist",
        "sentiment": customer_sentiment,
        "summary": conversation_summary,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }