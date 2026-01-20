"""Score history model - Track scoring changes over time."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ScoreHistory(Base):
    """
    Historical record of capture priority scores.

    Tracks how scores change over time for trend analysis
    and audit purposes.
    """

    __tablename__ = "score_history"

    # Award reference
    award_id: Mapped[int] = mapped_column(
        ForeignKey("awards.id"), nullable=False, index=True
    )

    # Score details
    score: Mapped[Decimal] = mapped_column(
        Numeric(5, 4), nullable=False, comment="Capture priority score 0-1"
    )
    previous_score: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 4), nullable=True, comment="Previous score for delta tracking"
    )
    score_delta: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 4), nullable=True, comment="Change from previous score"
    )

    # Scoring factors
    reason_codes: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="JSON array of scoring factors"
    )

    # Individual factor scores for analysis
    time_to_expiry_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    value_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    naics_match_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    oem_match_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    agency_fit_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)
    competition_factor: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 4), nullable=True)

    # Scoring run metadata
    scoring_version: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True, comment="Version of scoring algorithm"
    )
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, comment="When score was computed"
    )
    scoring_run_id: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="Batch run identifier"
    )

    # Notes
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_score_history_award_date", "award_id", "scored_at"),
        Index("ix_score_history_run", "scoring_run_id"),
    )

    def __repr__(self) -> str:
        return f"<ScoreHistory(award_id={self.award_id}, score={self.score}, at={self.scored_at})>"
