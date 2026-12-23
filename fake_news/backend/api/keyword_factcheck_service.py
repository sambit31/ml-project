
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv


# Load the backend .env file reliably.
BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

GOOGLE_FACT_CHECK_URL = (
    "https://factchecktools.googleapis.com/v1alpha1/claims:search"
)


async def search_fact_checks(
    keyword: str,
    page_size: int = 10,
) -> dict:
    """
    Search Google's database of previously fact-checked claims.

    This service retrieves existing fact-checks.
    It does not independently determine whether a claim is true or false.
    """

    keyword = keyword.strip()

    if not keyword:
        raise ValueError("Search keyword cannot be empty.")

    if not isinstance(page_size, int) or not 1 <= page_size <= 100:
        raise ValueError("page_size must be between 1 and 100.")

    api_key = os.getenv("GOOGLE_FACT_CHECK_API_KEY")

    if not api_key:
        return {
            "status": "unavailable",
            "keyword": keyword,
            "total_results": 0,
            "fact_checks": [],
            "error": "Google Fact Check API key is not configured.",
        }

    params = {
        "query": keyword,
        "languageCode": "en",
        "pageSize": page_size,
        "key": api_key,
    }

    try:
        timeout = httpx.Timeout(25.0)

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                GOOGLE_FACT_CHECK_URL,
                params=params,
            )

            response.raise_for_status()
            data = response.json()

        if not isinstance(data, dict):
            raise ValueError("Unexpected API response format.")

        claims = data.get("claims", [])

        if not isinstance(claims, list):
            claims = []

        results = []

        for claim in claims:
            if not isinstance(claim, dict):
                continue

            reviews = claim.get("claimReview", [])

            if not isinstance(reviews, list):
                reviews = []

            for review in reviews:
                if not isinstance(review, dict):
                    continue

                publisher = review.get("publisher") or {}

                if not isinstance(publisher, dict):
                    publisher = {}

                results.append({
                    "claim": claim.get("text"),
                    "claimant": claim.get("claimant"),
                    "claim_date": claim.get("claimDate"),
                    "review_title": review.get("title"),
                    "rating": review.get("textualRating"),
                    "publisher": publisher.get("name"),
                    "publisher_site": publisher.get("site"),
                    "review_url": review.get("url"),
                    "review_date": review.get("reviewDate"),
                    "language": review.get("languageCode"),
                })

        return {
            "status": "success",
            "keyword": keyword,
            "total_results": len(results),
            "fact_checks": results,
            "error": None,
            "next_page_token": data.get("nextPageToken"),
            "source": "Google Fact Check Tools API",
        }

    except httpx.TimeoutException:
        message = "Google Fact Check API request timed out."

    except httpx.HTTPStatusError as error:
        status_code = error.response.status_code

        if status_code in (401, 403):
            message = (
                "Google API authentication or permission failed. "
                "Check the API key and API configuration."
            )
        elif status_code == 429:
            message = "Google API quota or rate limit reached."
        else:
            message = f"Google API returned HTTP {status_code}."

    except httpx.RequestError:
        message = "Could not connect to Google Fact Check API."

    except ValueError:
        message = "Google API returned an invalid response."

    return {
        "status": "unavailable",
        "keyword": keyword,
        "total_results": 0,
        "fact_checks": [],
        "error": message,
        "source": "Google Fact Check Tools API",
    }
