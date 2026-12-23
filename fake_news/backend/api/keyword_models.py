
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    Index,
)

from api.database import Base


class KeywordSearchHistory(Base):
    """
    Stores the results of keyword-based news verification.
    Separate from the existing article analysis history.
    """

    __tablename__ = "keyword_search_history"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    keyword = Column(String(300), nullable=False)

    verdict = Column(
        String(30),
        nullable=False,
        default="UNVERIFIED",
    )

    result = Column(JSON, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )


class FactCheckRecord(Base):
    """
    Stores previously published fact-check records
    imported from the ClaimReview dataset.
    """

    __tablename__ = "fact_check_records"

    id = Column(Integer, primary_key=True, index=True)

    # Prevents duplicate records during repeated imports.
    record_key = Column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )

    claim_text = Column(Text, nullable=False)

    dataset_label = Column(String(50), nullable=True, index=True)

    review_url = Column(Text, nullable=True)

    fact_checker_name = Column(String(300), nullable=True)

    country = Column(String(100), nullable=True)

    language = Column(String(100), nullable=True, index=True)

    domain = Column(String(300), nullable=True)

    original_label = Column(Text, nullable=True)

    rating_value = Column(String(50), nullable=True)

    rating_name = Column(Text, nullable=True)

    date_published = Column(String(50), nullable=True)

    source_dataset = Column(
        String(100),
        nullable=False,
        default="ClaimReview",
    )

    imported_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


Index(
    "ix_fact_check_claim_language",
    FactCheckRecord.claim_text,
    FactCheckRecord.language,
)
