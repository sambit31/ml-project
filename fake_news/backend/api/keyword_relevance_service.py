
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


DIRECT_MATCH_THRESHOLD = 0.35
RELATED_MATCH_THRESHOLD = 0.10


def calculate_relevance_score(keyword: str, text: str) -> float:
    """Calculate similarity between a keyword and a text."""

    if not text.strip():
        return 0.0

    try:
        vectorizer = TfidfVectorizer(
            lowercase=True,
            stop_words="english",
            ngram_range=(1, 2),
        )

        vectors = vectorizer.fit_transform([keyword, text])

        score = cosine_similarity(
            vectors[0:1],
            vectors[1:2],
        )[0][0]

        return float(score)

    except ValueError:
        return 0.0


def get_relevance_label(score: float) -> str:
    """Convert similarity score into a relevance category."""

    if score >= DIRECT_MATCH_THRESHOLD:
        return "DIRECT MATCH"

    if score >= RELATED_MATCH_THRESHOLD:
        return "RELATED MATCH"

    return "NOT RELEVANT"


def classify_factcheck_relevance(keyword: str, fact_checks: list) -> list:
    """Classify Google Fact Check results by keyword relevance."""

    classified_results = []

    for item in fact_checks:
        claim = item.get("claim") or ""
        review_title = item.get("review_title") or ""

        review_text = f"{claim} {review_title}".strip()

        score = calculate_relevance_score(keyword, review_text)
        relevance = get_relevance_label(score)

        classified_results.append({
            **item,
            "relevance": relevance,
            "relevance_score": round(score, 3),
        })

    return classified_results


def classify_news_relevance(keyword: str, articles: list) -> list:
    """Classify Google News articles by keyword relevance."""

    classified_results = []

    for item in articles:
        title = item.get("title") or ""
        description = item.get("description") or ""

        article_text = f"{title} {description}".strip()

        score = calculate_relevance_score(keyword, article_text)
        relevance = get_relevance_label(score)

        classified_results.append({
            **item,
            "relevance": relevance,
            "relevance_score": round(score, 3),
        })

    return classified_results
