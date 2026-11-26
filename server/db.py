from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
PARQUET_PATH = BASE_DIR / "data" / "processed_orders.parquet"


def _load_orders() -> pd.DataFrame:
    if not PARQUET_PATH.exists():
        return pd.DataFrame()
    return pd.read_parquet(PARQUET_PATH)


ORDERS_DF = _load_orders()


def get_order_record(order_id: str) -> dict:
    clean_id = order_id.strip().lstrip("#")
    if ORDERS_DF.empty:
        return {
            "found": False,
            "order_id": clean_id,
            "error": "Processed dataset missing. Run: python -m scripts.preprocess_flipkart",
        }

    matches = ORDERS_DF[ORDERS_DF["order_id"].astype(str).str.strip() == clean_id]
    if matches.empty:
        return {
            "found": False,
            "order_id": clean_id,
            "error": f"Order '{clean_id}' not found in processed orders.",
        }

    row = matches.iloc[0].to_dict()
    days_since = None
    order_dt = row.get("order_date")
    if pd.notna(order_dt):
        ts = pd.Timestamp(order_dt)
        if ts.tzinfo is None:
            ts = ts.tz_localize(timezone.utc)
        days_since = max(0, (datetime.now(timezone.utc) - ts.to_pydatetime()).days)

    return {
        "found": True,
        "order_id": clean_id,
        "ticket_count": int(row.get("ticket_count", 1)),
        "latest_category": str(row.get("latest_category", "General")),
        "latest_sub_category": str(row.get("latest_sub_category", "General")),
        "product_category": str(row.get("product_category", "General")),
        "item_price": None if pd.isna(row.get("item_price")) else float(row["item_price"]),
        "order_date": str(row.get("order_date_str", "Unknown")),
        "days_since_purchase": days_since,
        "customer_city": str(row.get("customer_city", "Unknown")),
        "latest_csat_score": None if pd.isna(row.get("latest_csat_score")) else float(row["latest_csat_score"]),
        "low_csat_flag": bool(row.get("low_csat_flag", False)),
        "latest_remarks": str(row.get("latest_remarks", "")),
    }