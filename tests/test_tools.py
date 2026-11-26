from server.db import get_order_record
from server.handover import create_escalation_ticket
from server.rag_policy import query_policy_chunks


def test_known_order_lookup():
    res = get_order_record("0000a850-ca65-4eb1-ace1-9e34d5d1637a")
    assert res["found"] is True
    assert res["product_category"] == "Electronics"
    assert res["days_since_purchase"] is not None


def test_missing_date_order_lookup():
    res = get_order_record("00014938-9dd7-4e15-a881-f4b1f1db30aa")
    assert res["found"] is True
    assert res["days_since_purchase"] is None


def test_unknown_order_lookup():
    res = get_order_record("non-existent-id-000")
    assert res["found"] is False


def test_policy_rag_citations():
    citations = query_policy_chunks("electronics return window 30 days", n_results=2)
    assert len(citations) >= 1
    assert "section" in citations[0]
    assert citations[0]["source"] == "refund_policy.md"


def test_handover_ticket_creation():
    ticket = create_escalation_ticket(
        order_id="000390c7-7865-42f3-93d9-d61499f82bd8",
        conversation_summary="Customer reported unresolved issue on low-CSAT order.",
        customer_sentiment="Frustrated",
    )
    assert ticket["ticket_id"].startswith("TK-")
    assert ticket["order_id"] == "000390c7-7865-42f3-93d9-d61499f82bd8"