from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_CSV = BASE_DIR / "data" / "Customer_support_data.csv"
PROCESSED_PARQUET = BASE_DIR / "data" / "processed_orders.parquet"


def _clean_col(col: str) -> str:
    return col.strip().lower().replace("-", "_").replace(" ", "_")


def _clean_text(series: pd.Series, fallback: str = "Unknown") -> pd.Series:
    return (
        series.fillna("")
        .astype(str)
        .str.strip()
        .replace({"": fallback, "nan": fallback, "None": fallback, "N/A": fallback})
    )


def preprocess_flipkart(raw_path: Path = RAW_CSV, out_path: Path = PROCESSED_PARQUET) -> pd.DataFrame:
    if not raw_path.exists():
        raise FileNotFoundError(f"Missing raw file: {raw_path}")

    df = pd.read_csv(raw_path, dtype=str, low_memory=False)
    df.columns = [_clean_col(c) for c in df.columns]

    df["order_id"] = (
        df.get("order_id", pd.Series(dtype=str))
        .fillna("")
        .astype(str)
        .str.strip()
        .str.lstrip("#")
    )
    df = df[df["order_id"] != ""].copy()

    df["category"] = _clean_text(df.get("category", pd.Series("General", index=df.index)), "General")
    df["sub_category"] = _clean_text(df.get("sub_category", pd.Series("General", index=df.index)), "General")
    df["product_category"] = _clean_text(
        df.get("product_category", pd.Series("General", index=df.index)), "General"
    )
    df["customer_city"] = _clean_text(
        df.get("customer_city", pd.Series("Unknown", index=df.index)), "Unknown"
    )
    df["channel_name"] = _clean_text(
        df.get("channel_name", pd.Series("Unknown", index=df.index)), "Unknown"
    )
    df["customer_remarks"] = _clean_text(
        df.get("customer_remarks", pd.Series("", index=df.index)), ""
    )

    df["item_price"] = pd.to_numeric(df.get("item_price"), errors="coerce")
    df["csat_score"] = pd.to_numeric(df.get("csat_score"), errors="coerce")

    df["order_date_parsed"] = pd.to_datetime(df.get("order_date_time"), dayfirst=True, errors="coerce")
    df["issue_reported_parsed"] = pd.to_datetime(df.get("issue_reported_at"), dayfirst=True, errors="coerce")
    df["issue_responded_parsed"] = pd.to_datetime(df.get("issue_responded"), dayfirst=True, errors="coerce")

    delta_mins = (df["issue_responded_parsed"] - df["issue_reported_parsed"]).dt.total_seconds() / 60.0
    df["response_time_mins"] = delta_mins.round(2)
    df.loc[df["response_time_mins"] < 0, "response_time_mins"] = None

    df = df.sort_values(by=["issue_reported_parsed", "order_date_parsed"], na_position="last")

    grouped = df.groupby("order_id", as_index=False).agg(
        ticket_count=("order_id", "count"),
        latest_category=("category", "last"),
        latest_sub_category=("sub_category", "last"),
        product_category=("product_category", "last"),
        item_price=("item_price", "median"),
        customer_city=("customer_city", "last"),
        channel_name=("channel_name", "last"),
        latest_csat_score=("csat_score", "last"),
        avg_csat_score=("csat_score", "mean"),
        avg_response_time_mins=("response_time_mins", "mean"),
        order_date=("order_date_parsed", "max"),
        latest_issue_reported=("issue_reported_parsed", "max"),
        latest_remarks=("customer_remarks", lambda s: " | ".join([x for x in s if x])[-500:]),
    )

    grouped["avg_csat_score"] = grouped["avg_csat_score"].round(2)
    grouped["avg_response_time_mins"] = grouped["avg_response_time_mins"].round(2)
    grouped["low_csat_flag"] = grouped["latest_csat_score"].fillna(5) <= 2
    grouped["order_date_str"] = grouped["order_date"].dt.strftime("%Y-%m-%d").fillna("Unknown")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    grouped.to_parquet(out_path, index=False)
    print(f"Saved {len(grouped)} processed orders to {out_path}")
    return grouped


if __name__ == "__main__":
    preprocess_flipkart()