"""Capture priority scoring service."""

import json
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import get_settings
from src.models import Award, ScoreHistory, get_session_factory

logger = logging.getLogger(__name__)


class ScoringService:
    """
    Service for computing capture priority scores.

    Implements a configurable rules-based scoring engine that
    evaluates awards based on:
    - Time to expiry
    - Contract value (ceiling and obligations)
    - NAICS/PSC alignment with target list
    - OEM tag matches
    - Agency fit
    - Competition history
    """

    def __init__(self, config: Optional[dict[str, Any]] = None):
        """
        Initialize the scoring service.

        Args:
            config: Optional custom scoring configuration
        """
        self.settings = get_settings()
        self._session_factory = get_session_factory()

        # Default scoring weights (sum to 1.0)
        self.weights = config.get("weights", {}) if config else {}
        self.weights.setdefault("time_to_expiry", 0.25)
        self.weights.setdefault("value", 0.20)
        self.weights.setdefault("naics_match", 0.15)
        self.weights.setdefault("oem_match", 0.15)
        self.weights.setdefault("agency_fit", 0.15)
        self.weights.setdefault("competition", 0.10)

        # Target lists
        self.target_naics = set(self.settings.naics_list)
        self.target_pscs = set(self.settings.psc_list)
        self.target_agencies = set(self.settings.agency_list)

        # Scoring parameters
        self.min_value = self.settings.min_contract_value
        self.max_months = self.settings.default_expiry_window_months
        self.scoring_version = "1.0.0"

    def score_award(self, award: Award) -> tuple[Decimal, dict[str, Any]]:
        """
        Compute capture priority score for a single award.

        Args:
            award: Award to score

        Returns:
            Tuple of (score, reason_codes)
        """
        factors = {}
        reasons = []

        # 1. Time to expiry factor (0-1, higher = sooner expiry)
        time_factor = self._compute_time_factor(award)
        factors["time_to_expiry"] = time_factor
        if time_factor > 0.7:
            reasons.append(f"High urgency: {award.days_to_current_expiry or 'N/A'} days to expiry")
        elif time_factor > 0.4:
            reasons.append(f"Moderate timeline: {award.days_to_current_expiry or 'N/A'} days")

        # 2. Value factor (0-1, based on contract size)
        value_factor = self._compute_value_factor(award)
        factors["value"] = value_factor
        if value_factor > 0.7:
            ceiling = award.total_ceiling or award.total_obligation or 0
            reasons.append(f"High value: ${float(ceiling):,.0f}")

        # 3. NAICS/PSC match factor
        naics_factor = self._compute_naics_factor(award)
        factors["naics_match"] = naics_factor
        if naics_factor > 0.5:
            reasons.append(f"Target NAICS: {award.naics_code}")

        # 4. OEM tag match factor
        oem_factor = self._compute_oem_factor(award)
        factors["oem_match"] = oem_factor
        if oem_factor > 0.5:
            oem_names = [tag.oem_tag.name for tag in award.oem_tags[:3]]
            reasons.append(f"OEM match: {', '.join(oem_names)}")

        # 5. Agency fit factor
        agency_factor = self._compute_agency_factor(award)
        factors["agency_fit"] = agency_factor
        if agency_factor > 0.5:
            agency_name = award.awarding_agency.name if award.awarding_agency else "Unknown"
            reasons.append(f"Target agency: {agency_name}")

        # 6. Competition factor
        competition_factor = self._compute_competition_factor(award)
        factors["competition"] = competition_factor
        if competition_factor > 0.6:
            reasons.append("Favorable competition dynamics")

        # Compute weighted score
        score = Decimal("0")
        for factor_name, factor_value in factors.items():
            weight = Decimal(str(self.weights.get(factor_name, 0)))
            score += weight * Decimal(str(factor_value))

        # Clamp to 0-1
        score = max(Decimal("0"), min(Decimal("1"), score))

        reason_data = {
            "factors": {k: float(v) for k, v in factors.items()},
            "reasons": reasons,
            "weights": self.weights,
        }

        return score, reason_data

    def _compute_time_factor(self, award: Award) -> float:
        """Compute time-to-expiry factor (0-1)."""
        days = award.days_to_current_expiry
        if days is None:
            days = award.days_to_potential_expiry

        if days is None:
            return 0.0

        if days < 0:
            return 0.0  # Already expired

        # Convert to months
        months = days / 30.0
        max_months = float(self.max_months)

        if months > max_months:
            return 0.0

        # Linear decay: closer expiry = higher score
        # 0 months = 1.0, max_months = 0.0
        return max(0.0, 1.0 - (months / max_months))

    def _compute_value_factor(self, award: Award) -> float:
        """Compute contract value factor (0-1)."""
        value = float(award.total_ceiling or award.total_obligation or 0)

        if value < self.min_value:
            return 0.0

        # Log scale for value scoring
        # $100K = 0.2, $1M = 0.5, $10M = 0.8, $100M = 1.0
        import math
        log_value = math.log10(max(value, 1))
        log_min = math.log10(self.min_value)
        log_max = 8  # $100M

        return min(1.0, max(0.0, (log_value - log_min) / (log_max - log_min)))

    def _compute_naics_factor(self, award: Award) -> float:
        """Compute NAICS/PSC alignment factor (0-1)."""
        score = 0.0

        # NAICS match
        if award.naics_code and award.naics_code in self.target_naics:
            score += 0.7

        # PSC match
        if award.psc_code and award.psc_code in self.target_pscs:
            score += 0.3

        return min(1.0, score)

    def _compute_oem_factor(self, award: Award) -> float:
        """Compute OEM tag alignment factor (0-1)."""
        if not award.oem_tags:
            return 0.0

        # Count target OEM matches
        target_matches = sum(
            1 for tag in award.oem_tags
            if tag.oem_tag and tag.oem_tag.is_target_oem
        )

        if target_matches == 0:
            return 0.0

        # Scale: 1 match = 0.5, 2+ matches = 0.8+
        return min(1.0, 0.3 + (target_matches * 0.25))

    def _compute_agency_factor(self, award: Award) -> float:
        """Compute agency fit factor (0-1)."""
        if not award.awarding_agency:
            return 0.3  # Unknown agency, neutral score

        agency = award.awarding_agency

        # Check if target agency
        if agency.is_target_agency:
            return 0.9

        # Check agency code against target list
        if agency.agency_code in self.target_agencies:
            return 0.8

        if agency.abbreviation and agency.abbreviation in self.target_agencies:
            return 0.8

        # Check priority tier
        if agency.priority_tier:
            return 0.5 + (0.15 * (4 - agency.priority_tier))  # Tier 1 = 0.95, Tier 3 = 0.65

        return 0.3  # Default for non-target agencies

    def _compute_competition_factor(self, award: Award) -> float:
        """Compute competition dynamics factor (0-1)."""
        score = 0.5  # Neutral start

        # Full and open competition is harder
        if award.is_competed:
            score -= 0.1
        else:
            score += 0.2  # Sole source/limited competition

        # Number of offers
        if award.number_of_offers:
            if award.number_of_offers == 1:
                score += 0.2  # Single bidder
            elif award.number_of_offers <= 3:
                score += 0.1  # Limited competition
            elif award.number_of_offers > 10:
                score -= 0.2  # Heavy competition

        # Small business set-aside
        if award.set_aside_type:
            score += 0.1  # Set-asides may have less competition

        # Long incumbent duration can be harder to displace
        if award.incumbent_duration_months:
            if award.incumbent_duration_months > 60:  # 5+ years
                score -= 0.1
            elif award.incumbent_duration_months < 24:  # Less than 2 years
                score += 0.1

        return max(0.0, min(1.0, score))

    def score_all_awards(self, batch_size: int = 100) -> dict[str, Any]:
        """
        Score all awards in the database.

        Args:
            batch_size: Number of awards to process per batch

        Returns:
            Statistics about the scoring run
        """
        run_id = str(uuid4())[:8]
        stats = {
            "run_id": run_id,
            "started_at": datetime.now().isoformat(),
            "awards_scored": 0,
            "errors": [],
        }

        session = self._session_factory()

        try:
            # Get awards that need scoring
            offset = 0

            while True:
                awards = session.execute(
                    select(Award)
                    .where(Award.pop_current_end_date >= date.today())
                    .offset(offset)
                    .limit(batch_size)
                ).scalars().all()

                if not awards:
                    break

                for award in awards:
                    try:
                        self._score_and_save(session, award, run_id)
                        stats["awards_scored"] += 1
                    except Exception as e:
                        logger.error(f"Error scoring award {award.piid}: {e}")
                        stats["errors"].append(f"{award.piid}: {str(e)[:100]}")

                session.commit()
                offset += batch_size
                logger.info(f"Scored {stats['awards_scored']} awards")

        finally:
            stats["completed_at"] = datetime.now().isoformat()
            session.close()

        return stats

    def _score_and_save(
        self, session: Session, award: Award, run_id: str
    ) -> None:
        """Score an award and save the result."""
        previous_score = award.capture_priority_score

        score, reason_data = self.score_award(award)

        # Update award
        award.capture_priority_score = score
        award.score_reason_codes = json.dumps(reason_data)
        award.last_scored_at = datetime.now()

        # Create score history record
        history = ScoreHistory(
            award_id=award.id,
            score=score,
            previous_score=previous_score,
            score_delta=score - previous_score if previous_score else None,
            reason_codes=json.dumps(reason_data),
            time_to_expiry_factor=Decimal(str(reason_data["factors"]["time_to_expiry"])),
            value_factor=Decimal(str(reason_data["factors"]["value"])),
            naics_match_factor=Decimal(str(reason_data["factors"]["naics_match"])),
            oem_match_factor=Decimal(str(reason_data["factors"]["oem_match"])),
            agency_fit_factor=Decimal(str(reason_data["factors"]["agency_fit"])),
            competition_factor=Decimal(str(reason_data["factors"]["competition"])),
            scoring_version=self.scoring_version,
            scored_at=datetime.now(),
            scoring_run_id=run_id,
        )
        session.add(history)
