import os
import json
import datetime
import requests
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from dotenv import load_dotenv
from google.oauth2 import service_account
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    DateRange, Dimension, Metric, RunReportRequest, FilterExpression, Filter
)

load_dotenv()

GA4_PROPERTY_ID = os.getenv("GA4_PROPERTY_ID")
GA4_CLIENT_EMAIL = os.getenv("GA4_CLIENT_EMAIL")
GA4_PRIVATE_KEY = (os.getenv("GA4_PRIVATE_KEY") or "").replace("\\n", "\n")
CLARITY_API_TOKEN = os.getenv("CLARITY_API_TOKEN")
INSIGHTS_FILE = "data/daily_insights.json"


def fetch_ga4_data():
    if not (GA4_PROPERTY_ID and GA4_CLIENT_EMAIL and GA4_PRIVATE_KEY):
        return {"error": "Missing GA4 credentials", "traffic": [], "conversions": []}

    creds_info = {
        "type": "service_account",
        "client_email": GA4_CLIENT_EMAIL,
        "private_key": GA4_PRIVATE_KEY,
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    credentials = service_account.Credentials.from_service_account_info(creds_info)
    client = BetaAnalyticsDataClient(credentials=credentials)

    # 1. 채널/소재별 세션 및 평균 체류시간 (최근 7일)
    traffic_req = RunReportRequest(
        property=f"properties/{GA4_PROPERTY_ID}",
        dimensions=[
            Dimension(name="sessionSourceMedium"),
            Dimension(name="sessionManualAdContent"),
        ],
        metrics=[
            Metric(name="sessions"),
            Metric(name="averageSessionDuration"),
        ],
        date_ranges=[DateRange(start_date="7daysAgo", end_date="today")],
        limit=25,
    )
    traffic_res = client.run_report(traffic_req)
    traffic_rows = []
    for row in traffic_res.rows:
        traffic_rows.append({
            "source_medium": row.dimension_values[0].value,
            "utm_content": row.dimension_values[1].value,
            "sessions": int(row.metric_values[0].value),
            "avg_duration_sec": round(float(row.metric_values[1].value), 1),
        })

    conv_rows = []

    # 2-A. 실제 오픈마켓 아웃바운드 클릭 이벤트 (select_item: 소스/매체, 소재, 상품ID, 쇼핑몰별)
    select_item_req = RunReportRequest(
        property=f"properties/{GA4_PROPERTY_ID}",
        dimensions=[
            Dimension(name="sessionSourceMedium"),
            Dimension(name="sessionManualAdContent"),
            Dimension(name="itemId"),
            Dimension(name="itemName"),
        ],
        metrics=[Metric(name="itemsClickedInList")],
        dimension_filter=FilterExpression(
            filter=Filter(
                field_name="eventName",
                string_filter=Filter.StringFilter(value="select_item"),
            )
        ),
        date_ranges=[DateRange(start_date="7daysAgo", end_date="today")],
        limit=50,
    )
    select_item_res = client.run_report(select_item_req)
    for row in select_item_res.rows:
        clicks = int(row.metric_values[0].value)
        if clicks <= 0:
            continue
        conv_rows.append({
            "event_name": "select_item",
            "source_medium": row.dimension_values[0].value,
            "utm_content": row.dimension_values[1].value,
            "item_id": row.dimension_values[2].value,
            "item_name": row.dimension_values[3].value,
            "outbound_clicks": clicks,
        })

    # 2-B. 기존/커스텀 오픈마켓 클릭 전환 이벤트 (outbound_market_click) 병행 수집
    outbound_req = RunReportRequest(
        property=f"properties/{GA4_PROPERTY_ID}",
        dimensions=[
            Dimension(name="sessionSourceMedium"),
            Dimension(name="sessionManualAdContent"),
        ],
        metrics=[Metric(name="eventCount")],
        dimension_filter=FilterExpression(
            filter=Filter(
                field_name="eventName",
                string_filter=Filter.StringFilter(value="outbound_market_click"),
            )
        ),
        date_ranges=[DateRange(start_date="7daysAgo", end_date="today")],
        limit=25,
    )
    outbound_res = client.run_report(outbound_req)
    for row in outbound_res.rows:
        clicks = int(row.metric_values[0].value)
        if clicks <= 0:
            continue
        conv_rows.append({
            "event_name": "outbound_market_click",
            "source_medium": row.dimension_values[0].value,
            "utm_content": row.dimension_values[1].value,
            "item_id": "(not set)",
            "item_name": "(not set)",
            "outbound_clicks": clicks,
        })

    return {"traffic": traffic_rows, "conversions": conv_rows}


def sanitize_clarity_url(raw_url):
    """Clarity Url 값에서 utm_* 파라미터만 남기고 mcp_token·fbclid 등 추적 파라미터를 제거."""
    if not isinstance(raw_url, str) or "?" not in raw_url:
        return raw_url
    parts = urlsplit(raw_url)
    if parts.scheme not in ("http", "https"):
        return raw_url
    utm_params = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower().startswith("utm_")
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(utm_params), parts.fragment))


def sanitize_clarity_data(obj):
    """Clarity 응답 내 모든 Url/url 필드의 쿼리스트링을 정규화."""
    if isinstance(obj, dict):
        return {
            k: (sanitize_clarity_url(v) if k.lower() == "url" else sanitize_clarity_data(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [sanitize_clarity_data(item) for item in obj]
    return obj


def fetch_clarity_data():
    if not CLARITY_API_TOKEN:
        return {"error": "Missing CLARITY_API_TOKEN"}

    url = "https://www.clarity.ms/export-data/api/v1/project-live-insights"
    headers = {"Authorization": f"Bearer {CLARITY_API_TOKEN}"}
    params = {"numOfDays": 3, "dimension1": "URL"}

    try:
        res = requests.get(url, headers=headers, params=params, timeout=30)
        res.raise_for_status()
        return sanitize_clarity_data(res.json())
    except Exception as e:
        return {"error": str(e)}


def main():
    os.makedirs("data", exist_ok=True)
    insights = {
        "updated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "ga4": fetch_ga4_data(),
        "clarity": fetch_clarity_data(),
    }
    with open(INSIGHTS_FILE, "w", encoding="utf-8") as f:
        json.dump(insights, f, ensure_ascii=False, indent=2)
    print(f"Saved insights to {INSIGHTS_FILE}")


if __name__ == "__main__":
    main()
