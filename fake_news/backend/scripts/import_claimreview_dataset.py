
import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

# Make the backend directory importable.
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

import ijson
from langdetect import detect, DetectorFactory
from sqlalchemy.dialects.sqlite import insert

from api.database import SessionLocal
from api.keyword_models import FactCheckRecord


DetectorFactory.seed = 42

ZIP_PATH = BACKEND_DIR / "data" / "external" / "2026_11_26.zip"
JSON_PATH = "2026_11_26/claim_reviews.json"

BATCH_SIZE = 500


def create_record_key(claim, review_url, original_label, date):
    raw = "|".join([
        claim or "",
        review_url or "",
        original_label or "",
        date or "",
    ])

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


def extract_records(item):
    checker = item.get("fact_checker") or {}

    claim_texts = item.get("claim_text") or []

    if isinstance(claim_texts, str):
        claim_texts = [claim_texts]

    english_claims = []

    for claim in claim_texts:
        if not isinstance(claim, str) or not claim.strip():
            continue

        try:
            if len(claim.strip()) >= 20 and detect(claim.strip()) == "en":
                english_claims.append(claim.strip())
        except Exception:
            continue

    if not english_claims:
        return []

    reviews = item.get("reviews") or []
    extracted = []

    for claim in english_claims:
        for review in reviews:
            if not isinstance(review, dict):
                continue

            rating = review.get("review_rating") or {}

            if not isinstance(rating, dict):
                rating = {}

            original_label = review.get("original_label")
            date = review.get("date_published")
            review_url = item.get("review_url")

            extracted.append({
                "record_key": create_record_key(
                    claim,
                    review_url,
                    original_label,
                    date,
                ),
                "claim_text": claim,
                "dataset_label": (
                    review.get("label") or item.get("label")
                ),
                "review_url": review_url,
                "fact_checker_name": checker.get("name"),
                "country": checker.get("country"),
                "language": "English",
                "domain": checker.get("domain"),
                "original_label": original_label,
                "rating_value": (
                    str(rating["ratingValue"])
                    if rating.get("ratingValue") is not None
                    else None
                ),
                "rating_name": rating.get("alternateName"),
                "date_published": date,
                "source_dataset": "ClaimReview",
            })

    return extracted


def main():
    parser = argparse.ArgumentParser(
        description="Import English ClaimReview records into VerityAI."
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect records without writing to the database.",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=1000,
        help="Maximum source records to inspect during dry-run.",
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=BATCH_SIZE,
    )

    args = parser.parse_args()

    if not ZIP_PATH.exists():
        raise FileNotFoundError(f"Dataset ZIP not found: {ZIP_PATH}")

    if args.batch_size < 1 or args.limit < 1:
        raise ValueError("Batch size and limit must be positive.")

    processed = 0
    english_records = 0
    prepared_records = 0
    inserted_records = 0
    batch = []

    session = SessionLocal()

    try:
        with zipfile.ZipFile(ZIP_PATH, "r") as archive:
            with archive.open(JSON_PATH, "r") as stream:

                for item in ijson.items(stream, "item"):
                    processed += 1

                    extracted = extract_records(item)

                    if extracted:
                        english_records += 1
                        prepared_records += len(extracted)

                        if args.dry_run and english_records <= 5:
                            sample = extracted[0]
                            print("\nSAMPLE CLAIM:")
                            print(sample["claim_text"][:250])
                            print("Original rating:", sample["original_label"])
                            print("Publisher:", sample["fact_checker_name"])
                            print("Source:", sample["review_url"])

                        if not args.dry_run:
                            batch.extend(extracted)

                    if not args.dry_run and len(batch) >= args.batch_size:
                        statement = (
                            insert(FactCheckRecord)
                            .values(batch)
                            .on_conflict_do_nothing(
                                index_elements=["record_key"]
                            )
                        )

                        result = session.execute(statement)
                        session.commit()

                        inserted_records += result.rowcount or 0
                        batch.clear()

                    if args.dry_run and processed >= args.limit:
                        break

                    if processed % 10000 == 0:
                        print(f"Scanned {processed:,} source records...")

        if not args.dry_run and batch:
            statement = (
                insert(FactCheckRecord)
                .values(batch)
                .on_conflict_do_nothing(
                    index_elements=["record_key"]
                )
            )

            result = session.execute(statement)
            session.commit()

            inserted_records += result.rowcount or 0

        print("\n========== IMPORT REPORT ==========")
        print("Source records scanned:", processed)
        print("English source records:", english_records)
        print("Prepared fact-check records:", prepared_records)

        if args.dry_run:
            print("MODE: DRY RUN - Database unchanged")
        else:
            print("New records inserted:", inserted_records)

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()


if __name__ == "__main__":
    main()
