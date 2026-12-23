
import html
import re
import xml.etree.ElementTree as ET

import httpx


GOOGLE_NEWS_RSS_URL = "https://news.google.com/rss/search"


def _clean_html(value: str | None) -> str:
    """Remove basic HTML markup from RSS descriptions."""
    if not value:
        return ""

    value = html.unescape(value)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _unavailable_result(keyword: str, message: str):
    return {
        "keyword": keyword,
        "total_results": 0,
        "articles": [],
        "source": "Google News RSS",
        "status": "unavailable",
        "error": message,
    }


async def search_news(keyword: str, max_records: int = 10):
    """
    Retrieve recent news articles using Google News RSS.

    This service retrieves news metadata only.
    It does not determine whether a claim is true or false.
    """

    keyword = keyword.strip()

    if not keyword:
        raise ValueError("Search keyword cannot be empty.")

    if not isinstance(max_records, int) or not 1 <= max_records <= 50:
        raise ValueError("max_records must be between 1 and 50.")

    params = {
        "q": keyword,
        "hl": "en-IN",
        "gl": "IN",
        "ceid": "IN:en",
    }

    headers = {
        "User-Agent": "Mozilla/5.0 VerityAI/1.0"
    }

    try:
        async with httpx.AsyncClient(
            timeout=25.0,
            follow_redirects=True,
        ) as client:

            response = await client.get(
                GOOGLE_NEWS_RSS_URL,
                params=params,
                headers=headers,
            )

            response.raise_for_status()

        try:
            root = ET.fromstring(response.content)
        except ET.ParseError:
            return _unavailable_result(
                keyword,
                "Google News returned invalid RSS data.",
            )

        items = root.findall("./channel/item")

        articles = []

        for item in items[:max_records]:

            source_element = item.find("source")

            source_name = (
                source_element.text.strip()
                if source_element is not None
                and source_element.text
                else None
            )

            source_url = (
                source_element.get("url")
                if source_element is not None
                else None
            )

            articles.append({
                "title": item.findtext("title"),
                "url": item.findtext("link"),
                "description": _clean_html(
                    item.findtext("description")
                ),
                "publisher": source_name,
                "publisher_url": source_url,
                "published_at": item.findtext("pubDate"),
                "source": "Google News RSS",
            })

        return {
            "keyword": keyword,
            "total_results": len(articles),
            "articles": articles,
            "source": "Google News RSS",
            "status": "success",
            "error": None,
        }

    except httpx.TimeoutException:
        return _unavailable_result(
            keyword,
            "Google News RSS request timed out.",
        )

    except httpx.HTTPStatusError as error:
        return _unavailable_result(
            keyword,
            f"Google News returned HTTP {error.response.status_code}.",
        )

    except httpx.RequestError:
        return _unavailable_result(
            keyword,
            "Unable to connect to Google News.",
        )

    except Exception:
        return _unavailable_result(
            keyword,
            "An unexpected error occurred during news retrieval.",
        )
