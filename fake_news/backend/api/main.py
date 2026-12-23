
import sys
import ipaddress
import socket

from io import BytesIO
from pathlib import Path
from unittest import result
from urllib.parse import urljoin, urlparse

import httpx
import joblib
import trafilatura

from fastapi import FastAPI, HTTPException, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pypdf import PdfReader
from starlette.concurrency import run_in_threadpool
from api.keyword_relevance_service import (
    classify_factcheck_relevance,
    classify_news_relevance,
)
from api.keyword_news_service import search_news
from sqlalchemy.orm import Session
from api.keyword_relevance_service import (
    classify_factcheck_relevance,
    classify_news_relevance,
)
from api.evidence_prediction_service import predict_evidence_relationship
from api.database import Base, engine, get_db
from api import models
from api import keyword_models
from api.models import User
from api.auth import router as auth_router, get_optional_current_user
from api.history import router as history_router, save_analysis
from api.keyword_factcheck_service import search_fact_checks
# --------------------------------------------------
# PATH CONFIGURATION
# --------------------------------------------------

BACKEND_DIR = Path(__file__).resolve().parents[1]
ML_DIR = BACKEND_DIR / "ml"

MODEL_PATH = ML_DIR / "artifacts" / "fake_news_pipeline.joblib"

# Required to load the preprocessing function
# stored inside the trained sklearn pipeline.
sys.path.insert(0, str(ML_DIR))


# --------------------------------------------------
# LOAD TRAINED MODEL
# --------------------------------------------------

if not MODEL_PATH.exists():
    raise FileNotFoundError(f"Model not found: {MODEL_PATH}")

model = joblib.load(MODEL_PATH)

print("Fake news detection model loaded successfully!")


# --------------------------------------------------
# APPLICATION CONFIGURATION
# --------------------------------------------------

app = FastAPI(
    title="Fake News Detection API",
    description=(
        "Fake news classification using LinearSVC "
        "and evidence-based AI fact-checking."
    ),
    version="1.2.0"
)
# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

Base.metadata.create_all(bind=engine)


# --------------------------------------------------
# AUTHENTICATION ROUTER
# --------------------------------------------------

app.include_router(auth_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(history_router)


# --------------------------------------------------
# LIMITS
# --------------------------------------------------

MAX_PDF_SIZE = 10 * 1024 * 1024
MAX_PDF_PAGES = 30
MAX_URL_SIZE = 8 * 1024 * 1024

MIN_ARTICLE_LENGTH = 30
MIN_FACT_CHECK_LENGTH = 50


# --------------------------------------------------
# REQUEST SCHEMAS
# --------------------------------------------------

class PredictionRequest(BaseModel):
    title: str = Field(default="", max_length=500)
    text: str = Field(
        min_length=MIN_ARTICLE_LENGTH,
        max_length=100000
    )


class URLRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)

class KeywordSearchRequest(BaseModel):
    keyword: str = Field(min_length=2, max_length=300)
    
class EvidencePredictionRequest(BaseModel):
    claim: str = Field(min_length=2, max_length=2000)
    evidence: str = Field(min_length=2, max_length=10000)
# --------------------------------------------------
# ML PREDICTION FUNCTION
# --------------------------------------------------


# --------------------------------------------------
# ML PREDICTION FUNCTION
# --------------------------------------------------

DECISION_THRESHOLD = -0.50


def classify_article(title: str, text: str, source: str):

    title = (title or "").strip()
    text = (text or "").strip()

    article = f"{title} {text}".strip()

    if len(article) < MIN_ARTICLE_LENGTH:
        raise HTTPException(
            status_code=422,
            detail="Not enough article text was extracted for prediction."
        )

    try:
        # Get LinearSVC decision score.
        decision_score = float(
            model.decision_function([article])[0]
        )

        # Project label convention:
        # 0 = Fake
        # 1 = Real

        prediction = (
            1 if decision_score >= DECISION_THRESHOLD else 0
        )

        if prediction == 0:
            result = "FAKE"
            explanation = (
                "The machine-learning model classified "
                "this article as Fake."
            )
        else:
            result = "REAL"
            explanation = (
                "The machine-learning model classified "
                "this article as Real."
            )

        return {
            "success": True,
            "source": source,
            "title": title,
            "prediction": result,
            "label": prediction,
            "decision_score": round(decision_score, 4),
            "decision_threshold": DECISION_THRESHOLD,
            "explanation": explanation,
            "extracted_text_length": len(text),
            "disclaimer": (
                "This is a machine-learning classification, "
                "not independent verification of the article's truth. "
                "The decision score is not a probability."
            )
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Prediction failed: {str(error)}"
        )

# --------------------------------------------------
# COMBINED ML + FACT-CHECK ANALYSIS
# --------------------------------------------------

def analyze_article(title: str, text: str, source: str):
    """
    First performs the existing ML prediction.
    Then performs evidence-based fact-checking.

    Fact-checking errors do not remove a successful
    ML prediction.
    """

    # STEP 1: Existing ML prediction
    result = classify_article(
        title=title,
        text=text,
        source=source
    )

    # STEP 2: Check whether enough text exists
    if len(text.strip()) < MIN_FACT_CHECK_LENGTH:

        result["fact_check"] = {
            "status": "skipped",
            "message": (
                "Fact-checking requires at least "
                f"{MIN_FACT_CHECK_LENGTH} characters of article text."
            ),
            "summary": {
                "total_claims": 0,
                "supported": 0,
                "contradicted": 0,
                "insufficient_evidence": 0
            },
            "claims": []
        }

        return result

    # STEP 3: Run the existing fact-checking pipeline
    try:

        # Import lazily so a missing fact-checking dependency
        # does not prevent the API from loading.
        from api.article_fact_check import fact_check_article

        article_text = f"{title}\n{text}".strip()

        fact_check_result = fact_check_article(
            article_text=article_text,
            max_claims=5,
            max_search_results=5,
            max_pages_per_claim=3
        )

        fact_check_result["status"] = "completed"

        result["fact_check"] = fact_check_result

    except Exception as error:

        print(
            "Fact-checking could not be completed:",
            type(error).__name__,
            str(error)
        )

        result["fact_check"] = {
            "status": "unavailable",
            "message": (
                "Fact-checking could not be completed. "
                "The ML prediction is still available."
            ),
            "summary": {
                "total_claims": 0,
                "supported": 0,
                "contradicted": 0,
                "insufficient_evidence": 0
            },
            "claims": []
        }

    return result


# --------------------------------------------------
# URL VALIDATION
# --------------------------------------------------

def validate_public_url(url: str):

    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise HTTPException(
            status_code=400,
            detail="Only HTTP and HTTPS URLs are supported."
        )

    hostname = parsed.hostname

    if not hostname:
        raise HTTPException(
            status_code=400,
            detail="Invalid URL."
        )

    if hostname.lower() == "localhost":
        raise HTTPException(
            status_code=400,
            detail="Local URLs are not allowed."
        )

    try:

        addresses = socket.getaddrinfo(hostname, None)

        for address in addresses:

            ip = ipaddress.ip_address(address[4][0])

            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_reserved
                or ip.is_multicast
                or ip.is_unspecified
            ):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Private or local network URLs "
                        "are not allowed."
                    )
                )

    except HTTPException:
        raise

    except (socket.gaierror, ValueError):
        raise HTTPException(
            status_code=400,
            detail="Unable to resolve the website address."
        )


# --------------------------------------------------
# ROOT ENDPOINT
# --------------------------------------------------

@app.get("/")
def home():

    return {
        "message": "Fake News Detection API is running",
        "version": "1.2.0"
    }


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "model_loaded": model is not None,
        "model_name": "LinearSVC",
        "fact_checking": "integrated"
    }


# --------------------------------------------------
# TEXT ANALYSIS
# --------------------------------------------------


@app.post("/predict")
def predict_news(
    request: PredictionRequest,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    result = analyze_article(
        title=request.title,
        text=request.text,
        source="text"
    )

    if current_user:
        save_analysis(
            db=db,
            user=current_user,
            result=result,
            source="text",
            input_text=request.text,
        )

    return result



# --------------------------------------------------
# PDF ANALYSIS
# --------------------------------------------------

@app.post("/analyze-pdf")
async def analyze_pdf(
    file: UploadFile = File(...),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a PDF file."
        )

    file_bytes = await file.read(MAX_PDF_SIZE + 1)

    if len(file_bytes) > MAX_PDF_SIZE:
        raise HTTPException(
            status_code=413,
            detail="PDF file is too large. Maximum size is 10 MB."
        )

    if not file_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded PDF is empty."
        )

    try:
        pdf = PdfReader(BytesIO(file_bytes), strict=False)

        if pdf.is_encrypted:
            raise HTTPException(
                status_code=400,
                detail="Password-protected PDFs are not supported."
            )

        if len(pdf.pages) > MAX_PDF_PAGES:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"PDF cannot contain more than "
                    f"{MAX_PDF_PAGES} pages."
                )
            )

        extracted_pages = []

        for page in pdf.pages:
            page_text = page.extract_text() or ""

            if page_text.strip():
                extracted_pages.append(page_text)

        extracted_text = "\n".join(extracted_pages).strip()

        if not extracted_text:
            raise HTTPException(
                status_code=422,
                detail=(
                    "No readable text found. This may be a scanned PDF. "
                    "OCR support is not implemented yet."
                )
            )

        title = Path(file.filename).stem

        result = await run_in_threadpool(
            analyze_article,
            title,
            extracted_text,
            "pdf"
        )

        result["filename"] = file.filename
        result["pages"] = len(pdf.pages)

        if current_user:
            save_analysis(
                db=db,
                user=current_user,
                result=result,
                source="pdf",
                input_text=extracted_text,
                filename=file.filename,
            )

        return result

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Could not read PDF: {str(error)}"
        )

    finally:
        await file.close()

# --------------------------------------------------
# NEWS URL ANALYSIS
# --------------------------------------------------

# --------------------------------------------------
# NEWS URL ANALYSIS
# --------------------------------------------------

@app.post("/analyze-url")
async def analyze_url(
    request: URLRequest,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):

    validate_public_url(request.url)

    try:
        async with httpx.AsyncClient(
            timeout=20.0,
            follow_redirects=True,
            max_redirects=5,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 "
                    "(compatible; NewsArticleAnalyzer/1.0)"
                )
            }
        ) as client:

            async with client.stream("GET", request.url) as response:
                response.raise_for_status()

                content_type = response.headers.get(
                    "content-type", ""
                ).lower()

                if "text/html" not in content_type:
                    raise HTTPException(
                        status_code=415,
                        detail=(
                            "The URL does not point to "
                            "an HTML webpage."
                        )
                    )

                chunks = []
                total_size = 0

                async for chunk in response.aiter_bytes():
                    total_size += len(chunk)

                    if total_size > MAX_URL_SIZE:
                        raise HTTPException(
                            status_code=413,
                            detail="Webpage is too large to process."
                        )

                    chunks.append(chunk)

                html_content = b"".join(chunks).decode(
                    response.encoding or "utf-8",
                    errors="replace"
                )

        extracted_text = trafilatura.extract(
            html_content,
            include_comments=False,
            include_tables=True,
            favor_precision=True
        )

        if not extracted_text:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Could not extract the article text. "
                    "The website may block automated access or use "
                    "a format that is not supported."
                )
            )

        metadata = trafilatura.extract_metadata(html_content)

        title = (
            metadata.title
            if metadata and metadata.title
            else ""
        )

        result = await run_in_threadpool(
            analyze_article,
            title,
            extracted_text,
            "url"
        )

        result["url"] = request.url

        if current_user:
            save_analysis(
                db=db,
                user=current_user,
                result=result,
                source="url",
                input_text=extracted_text,
                input_url=request.url,
            )

        return result

    except HTTPException:
        raise

    except httpx.HTTPStatusError as error:
        raise HTTPException(
            status_code=502,
            detail=(
                f"Website returned HTTP status "
                f"{error.response.status_code}."
            )
        )

    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Unable to connect to the news website."
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"URL analysis failed: {str(error)}"
        )


def determine_factcheck_verdict(fact_checks: list) -> str:
    """
    Interpret original publisher fact-check ratings.
    Only explicit, recognized ratings are considered.
    """

    recognized_verdicts = set()

    false_ratings = {
        "false",
        "incorrect",
        "fake",
        "misleading",
        "pants on fire",
        "not true",
        "inaccurate",
        "mostly false",
        "largely false",
    }

    true_ratings = {
        "true",
        "correct",
        "accurate",
        "mostly true",
        "largely true",
    }

    mixed_ratings = {
        "partly true",
        "partially true",
        "half true",
        "half-true",
        "partly false",
        "mixed",
    }

    for item in fact_checks:
        rating = (item.get("rating") or "").strip().lower()

        if not rating:
            continue

        if rating in mixed_ratings:
            recognized_verdicts.add("MIXED")

        elif rating in false_ratings:
            recognized_verdicts.add("LIKELY FALSE")

        elif rating in true_ratings:
            recognized_verdicts.add("LIKELY TRUE")

    if len(recognized_verdicts) == 1:
        return recognized_verdicts.pop()

    return "UNVERIFIED"

async def extract_evidence_page(url: str) -> dict:
    """
    Extract readable text from a published fact-check webpage.
    This function does not run either fake-news model.
    """

    try:
        # Validate the URL before making an external request.
        validate_public_url(url)

        async with httpx.AsyncClient(
            timeout=15.0,
            follow_redirects=True,
            max_redirects=3,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 "
                    "(compatible; VerityAI/1.0)"
                )
            }
        ) as client:

            async with client.stream("GET", url) as response:
                response.raise_for_status()

                content_type = response.headers.get(
                    "content-type", ""
                ).lower()

                if "text/html" not in content_type:
                    return {
                        "status": "error",
                        "error": "The source is not an HTML webpage."
                    }

                chunks = []
                total_size = 0
                max_size = 2 * 1024 * 1024  # 2 MB

                async for chunk in response.aiter_bytes():
                    total_size += len(chunk)

                    if total_size > max_size:
                        return {
                            "status": "error",
                            "error": "The webpage exceeds the 2 MB limit."
                        }

                    chunks.append(chunk)

                html_content = b"".join(chunks).decode(
                    response.encoding or "utf-8",
                    errors="replace"
                )

        extracted_text = trafilatura.extract(
            html_content,
            include_comments=False,
            include_tables=True,
            favor_precision=True
        )

        if not extracted_text:
            return {
                "status": "error",
                "error": "Could not extract readable webpage text."
            }

        metadata = trafilatura.extract_metadata(html_content)

        return {
            "status": "success",
            "title": (
                metadata.title
                if metadata and metadata.title
                else ""
            ),
            "text": extracted_text[:10000]
        }

    except HTTPException as error:
        return {
            "status": "error",
            "error": str(error.detail)
        }

    except httpx.HTTPStatusError as error:
        return {
            "status": "error",
            "error": (
                f"Website returned HTTP {error.response.status_code}."
            )
        }

    except httpx.RequestError:
        return {
            "status": "error",
            "error": "Could not connect to the source webpage."
        }

    except Exception as error:
        return {
            "status": "error",
            "error": str(error)
        }

@app.post("/keyword-search")
async def keyword_search(
    request: KeywordSearchRequest,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
):
    keyword = request.keyword.strip()

    if len(keyword) < 2:
        raise HTTPException(
            status_code=422,
            detail="Please enter at least 2 characters."
        )

    try:
        # ----------------------------------------
        # 1. GOOGLE FACT CHECK SEARCH
        # ----------------------------------------

        google_result = await search_fact_checks(
            keyword=keyword,
            page_size=10,
        )

        fact_checks = google_result.get("fact_checks", [])

        classified_fact_checks = (
            classify_factcheck_relevance(keyword, fact_checks)
            if google_result.get("status") == "success"
            else []
        )

        direct_matches = [
            item for item in classified_fact_checks
            if item.get("relevance") == "DIRECT MATCH"
        ]

        related_matches = [
            item for item in classified_fact_checks
            if item.get("relevance") == "RELATED MATCH"
        ]

        # Preliminary verdict from direct fact-check matches only.
        verdict = (
            determine_factcheck_verdict(direct_matches)
            if direct_matches
            else "UNVERIFIED"
        )
# Final user-friendly verdict for System 2.
           # Final user-friendly verdict for System 2.
        if verdict == "LIKELY TRUE":
            final_verdict = "TRUE"
        elif verdict == "LIKELY FALSE":
            final_verdict = "FALSE"
        else:
            final_verdict = "UNVERIFIED"
        # ----------------------------------------
        # 2. GOOGLE NEWS RSS SEARCH
        # ----------------------------------------

        news_result = await search_news(
            keyword=keyword,
            max_records=10,
        )

      
        # ----------------------------------------
        # 3. AUTOMATIC EVIDENCE EXTRACTION + ML
        # ----------------------------------------

        evidence_assessments = []
        extraction_errors = []
        processed_urls = set()

        # ----------------------------------------
        # A. PRIORITY: PUBLISHED FACT-CHECK REVIEWS
        # ----------------------------------------

        evidence_candidates = (
            direct_matches
            if direct_matches
            else related_matches
        )

        for item in evidence_candidates:

            if len(evidence_assessments) >= 3:
                break

            review_url = item.get("review_url")

            if not review_url or review_url in processed_urls:
                continue

            processed_urls.add(review_url)

            page = await extract_evidence_page(review_url)

            if page.get("status") != "success":
                extraction_errors.append({
                    "url": review_url,
                    "error": page.get("error"),
                    "source_type": "fact_check"
                })
                continue

            claim_text = (
                item.get("claim") or keyword
            ).strip()

            evidence_text = page.get("text", "")

            prediction_result = await run_in_threadpool(
                predict_evidence_relationship,
                claim_text,
                evidence_text
            )

            evidence_assessments.append({
                "claim": claim_text,
                "publisher": item.get("publisher"),
                "publisher_rating": item.get("rating"),
                "review_title": item.get("review_title"),
                "review_url": review_url,
                "relevance": item.get("relevance"),
                "page_title": page.get("title"),
                "evidence_excerpt": evidence_text[:1200],
                "prediction": prediction_result.get("prediction"),
                "prediction_status": prediction_result.get("status"),
                "model_name": prediction_result.get("model_name"),
                "warning": prediction_result.get("warning"),
                "evidence_source": "published_fact_check"
            })

        # ----------------------------------------
        # B. FALLBACK: RELEVANT GOOGLE NEWS ARTICLES
        # ----------------------------------------

        news_relevance_results = []

        # Use news only if no fact-check webpage was successfully analyzed.
        if not evidence_assessments:

            news_articles = news_result.get("articles", [])

            if news_articles:
                news_relevance_results = classify_news_relevance(
                    keyword,
                    news_articles
                )

            relevant_news = [
                article
                for article in news_relevance_results
                if article.get("relevance") in (
                    "DIRECT MATCH",
                    "RELATED MATCH"
                )
            ]

            for article in relevant_news:

                if len(evidence_assessments) >= 3:
                    break

                article_url = article.get("url")

                if not article_url or article_url in processed_urls:
                    continue

                processed_urls.add(article_url)

                page = await extract_evidence_page(article_url)

                if page.get("status") != "success":
                    extraction_errors.append({
                        "url": article_url,
                        "error": page.get("error"),
                        "source_type": "google_news"
                    })
                    continue

                # The searched keyword is the claim being assessed.
                claim_text = keyword

                evidence_text = page.get("text", "")

                prediction_result = await run_in_threadpool(
                    predict_evidence_relationship,
                    claim_text,
                    evidence_text
                )

                evidence_assessments.append({
                    "claim": claim_text,
                    "publisher": article.get("publisher"),
                    "publisher_rating": None,
                    "review_title": article.get("title"),
                    "review_url": article_url,
                    "relevance": article.get("relevance"),
                    "page_title": page.get("title"),
                    "evidence_excerpt": evidence_text[:1200],
                    "prediction": prediction_result.get("prediction"),
                    "prediction_status": prediction_result.get("status"),
                    "model_name": prediction_result.get("model_name"),
                    "warning": prediction_result.get("warning"),
                    "evidence_source": "google_news_article"
                })

        # ----------------------------------------
        # C. BUILD EVIDENCE ANALYSIS RESPONSE
        # ----------------------------------------

        successful_predictions = [
            item for item in evidence_assessments
            if item.get("prediction_status") == "success"
        ]

        if evidence_assessments:

            evidence_analysis = {
                "status": (
                    "success"
                    if successful_predictions
                    else "unavailable"
                ),
                "model_name": "LogisticRegression",
                "assessment_count": len(evidence_assessments),
                "successful_predictions": len(successful_predictions),
                "assessments": evidence_assessments,
                "extraction_errors": extraction_errors,
                "news_relevance_results": news_relevance_results,
                "warning": (
                    "Experimental ML predictions only. "
                    "They are not proof of a claim's truth. "
                    "Google News articles are not publisher fact-check reviews. "
                    "Publisher ratings and ML predictions are displayed separately."
                )
            }

        elif evidence_candidates or news_result.get("articles"):

            evidence_analysis = {
                "status": "unavailable",
                "model_name": "LogisticRegression",
                "assessment_count": 0,
                "successful_predictions": 0,
                "assessments": [],
                "extraction_errors": extraction_errors,
                "news_relevance_results": news_relevance_results,
                "message": (
                    "Relevant sources were found, but their webpage "
                    "text could not be extracted for ML analysis."
                )
            }

        else:

            evidence_analysis = {
                "status": "skipped",
                "model_name": "LogisticRegression",
                "assessment_count": 0,
                "successful_predictions": 0,
                "assessments": [],
                "extraction_errors": extraction_errors,
                "news_relevance_results": [],
                "message": (
                    "No relevant fact-check reviews or news articles "
                    "were available for automatic evidence analysis."
                )
            }


        # ----------------------------------------
        # 3. COMBINED RESPONSE
        # ----------------------------------------

        result = {
            "keyword": keyword,

            # Existing fact-check fields retained.
            "status": google_result.get("status"),
            "verdict": verdict,
            "final_verdict": final_verdict,
            "total_results": len(classified_fact_checks),
            "direct_matches": len(direct_matches),
            "related_matches": len(related_matches),
            "fact_checks": classified_fact_checks,
            "source": google_result.get("source"),
            "error": google_result.get("error"),
            "next_page_token": google_result.get("next_page_token"),

            # New news-search fields.
            "news_status": news_result.get("status"),
            "news_total_results": news_result.get("total_results", 0),
            "news_articles": news_result.get("articles", []),
            "news_source": news_result.get("source"),
            "news_error": news_result.get("error"),
            "evidence_analysis": evidence_analysis,
            # Search explanation.
            "message": (
                "No direct fact-check matches were found. "
                "The verdict remains UNVERIFIED."
                if google_result.get("status") == "success"
                and not direct_matches
                else None
            ),
        }

        # ----------------------------------------
        # 4. SAVE AUTHENTICATED USER HISTORY
        # ----------------------------------------

        if current_user is not None:

            history = keyword_models.KeywordSearchHistory(
                user_id=current_user.id,
                keyword=keyword,
                verdict=final_verdict,
                result=result,
            )

            try:
                db.add(history)
                db.commit()
                result["history_saved"] = True

            except Exception:
                db.rollback()
                result["history_saved"] = False

        else:
            result["history_saved"] = False

        return result

    except HTTPException:
        raise

    except Exception as error:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Keyword search failed: {str(error)}"
        )


@app.post("/evidence-predict")
async def evidence_predict(request: EvidencePredictionRequest):
    result = predict_evidence_relationship(
        claim=request.claim,
        evidence=request.evidence,
    )

    return {
        "system": "System 2 - Evidence Relationship Classification",
        **result,
    }