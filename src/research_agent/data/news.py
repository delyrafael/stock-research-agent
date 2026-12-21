"""Google News RSS (headlines only) and the alternative.me Fear & Greed Index."""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import httpx

from research_agent.data.http import get
from research_agent.errors import DataUnavailable
from research_agent.models import AssetType, FearGreed, Lang, NewsItem, SourceRef

NEWS_SOURCE = "Google News RSS"
RSS_URL = "https://news.google.com/rss/search"
FNG_SOURCE = "alternative.me Fear & Greed Index"
FNG_URL = "https://api.alternative.me/fng/"
MAX_ITEMS = 15
WINDOW = timedelta(days=7)


def news_query(symbol: str, name: str, asset_type: AssetType) -> str:
    code = symbol.removesuffix(".JK")
    if asset_type == "idx":
        return f"{code} saham"
    if asset_type == "us":
        return f"{code} stock"
    return f"{name} crypto"


def parse_rss(xml_text: str, now: datetime, limit: int = MAX_ITEMS) -> list[NewsItem]:
    """Items from the last 7 days, newest first, at most ``limit``."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise DataUnavailable(NEWS_SOURCE, "invalid RSS") from exc
    items: dict[str, NewsItem] = {}
    for node in root.iter("item"):
        url = (node.findtext("link") or "").strip()
        title = (node.findtext("title") or "").strip()
        pub = node.findtext("pubDate")
        if not url.startswith(("http://", "https://")) or not title or not pub:
            continue
        try:
            published = parsedate_to_datetime(pub).astimezone(UTC)
        except (TypeError, ValueError):
            continue
        if now - published > WINDOW or published > now + timedelta(hours=1):
            continue
        source = node.find("source")
        publisher = (source.text or "").strip() if source is not None else ""
        if publisher and title.endswith(f" - {publisher}"):
            title = title[: -len(publisher) - 3]
        item_id = hashlib.sha1(url.encode()).hexdigest()[:10]
        items[item_id] = NewsItem(
            id=item_id, title=title, published_at=published, url=url, publisher=publisher
        )
    return sorted(items.values(), key=lambda i: i.published_at, reverse=True)[:limit]


async def fetch_news(
    client: httpx.AsyncClient, query: str, lang: Lang, asset_type: AssetType,
    limit: int = MAX_ITEMS,
) -> tuple[list[NewsItem], SourceRef]:
    hl, gl = ("id", "ID") if asset_type == "idx" or lang == "id" else ("en-US", "US")
    ceid = f"{gl}:{hl.split('-')[0]}"
    params = {"q": f"{query} when:7d", "hl": hl, "gl": gl, "ceid": ceid}
    resp = await get(client, NEWS_SOURCE, RSS_URL, params=params)
    if resp.status_code != 200:
        raise DataUnavailable(NEWS_SOURCE, f"HTTP {resp.status_code}")
    items = parse_rss(resp.text, datetime.now(UTC), limit)
    url = f"{RSS_URL}?q={quote_plus(params['q'])}&hl={hl}&gl={gl}&ceid={ceid}"
    return items, SourceRef(name=NEWS_SOURCE, url=url)


async def fetch_fear_greed(client: httpx.AsyncClient) -> tuple[FearGreed, SourceRef]:
    resp = await get(client, FNG_SOURCE, FNG_URL, params={"limit": 1})
    if resp.status_code != 200:
        raise DataUnavailable(FNG_SOURCE, f"HTTP {resp.status_code}")
    try:
        row = resp.json()["data"][0]
        fg = FearGreed(value=int(row["value"]), classification=row["value_classification"])
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise DataUnavailable(FNG_SOURCE, "unexpected response") from exc
    return fg, SourceRef(name=FNG_SOURCE, url="https://alternative.me/crypto/fear-and-greed-index/")
