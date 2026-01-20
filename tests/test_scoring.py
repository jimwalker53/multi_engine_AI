"""Tests for the scoring service."""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from src.services.scoring import ScoringService


class TestScoringService:
    """Tests for ScoringService."""

    def setup_method(self):
        """Set up test fixtures."""
        self.service = ScoringService()

    def create_mock_award(
        self,
        days_to_expiry: int = 180,
        total_ceiling: float = 1_000_000,
        naics_code: str = "541512",
        is_competed: bool = True,
        number_of_offers: int = 5,
        oem_tags: list = None,
        awarding_agency: MagicMock = None,
    ) -> MagicMock:
        """Create a mock award for testing."""
        award = MagicMock()

        # Set expiry date
        expiry_date = date.today() + timedelta(days=days_to_expiry)
        award.pop_current_end_date = expiry_date
        award.pop_potential_end_date = expiry_date
        award.days_to_current_expiry = days_to_expiry
        award.days_to_potential_expiry = days_to_expiry

        # Financial
        award.total_ceiling = Decimal(str(total_ceiling))
        award.total_obligation = Decimal(str(total_ceiling * 0.6))

        # Classification
        award.naics_code = naics_code
        award.psc_code = "D302"

        # Competition
        award.is_competed = is_competed
        award.number_of_offers = number_of_offers
        award.set_aside_type = None
        award.incumbent_duration_months = 36

        # OEM tags
        if oem_tags:
            award.oem_tags = [
                MagicMock(oem_tag=MagicMock(name=tag, is_target_oem=True))
                for tag in oem_tags
            ]
        else:
            award.oem_tags = []

        # Agency
        if awarding_agency:
            award.awarding_agency = awarding_agency
        else:
            award.awarding_agency = MagicMock(
                is_target_agency=False,
                agency_code="999",
                abbreviation="TEST",
                priority_tier=None,
            )

        return award

    def test_score_award_basic(self):
        """Test basic award scoring."""
        award = self.create_mock_award()
        score, reasons = self.service.score_award(award)

        assert 0 <= score <= 1
        assert "factors" in reasons
        assert "reasons" in reasons
        assert len(reasons["factors"]) == 6

    def test_time_to_expiry_factor(self):
        """Test that closer expiry dates score higher."""
        award_soon = self.create_mock_award(days_to_expiry=30)
        award_later = self.create_mock_award(days_to_expiry=365)

        score_soon, _ = self.service.score_award(award_soon)
        score_later, _ = self.service.score_award(award_later)

        assert score_soon > score_later

    def test_value_factor(self):
        """Test that higher value contracts score higher."""
        award_high = self.create_mock_award(total_ceiling=10_000_000)
        award_low = self.create_mock_award(total_ceiling=500_000)

        score_high, _ = self.service.score_award(award_high)
        score_low, _ = self.service.score_award(award_low)

        assert score_high > score_low

    def test_naics_match_factor(self):
        """Test NAICS code matching."""
        # 541512 is in default target list
        award_match = self.create_mock_award(naics_code="541512")
        award_no_match = self.create_mock_award(naics_code="999999")

        score_match, reasons_match = self.service.score_award(award_match)
        score_no_match, reasons_no_match = self.service.score_award(award_no_match)

        assert reasons_match["factors"]["naics_match"] > reasons_no_match["factors"]["naics_match"]

    def test_oem_tag_factor(self):
        """Test OEM tag matching."""
        award_with_tags = self.create_mock_award(oem_tags=["CyberArk", "AWS"])
        award_no_tags = self.create_mock_award(oem_tags=[])

        score_with, reasons_with = self.service.score_award(award_with_tags)
        score_without, reasons_without = self.service.score_award(award_no_tags)

        assert reasons_with["factors"]["oem_match"] > reasons_without["factors"]["oem_match"]

    def test_agency_fit_factor(self):
        """Test agency fit scoring."""
        target_agency = MagicMock(
            is_target_agency=True,
            agency_code="070",
            abbreviation="DHS",
            priority_tier=1,
        )
        non_target_agency = MagicMock(
            is_target_agency=False,
            agency_code="999",
            abbreviation="TEST",
            priority_tier=None,
        )

        award_target = self.create_mock_award(awarding_agency=target_agency)
        award_non_target = self.create_mock_award(awarding_agency=non_target_agency)

        _, reasons_target = self.service.score_award(award_target)
        _, reasons_non_target = self.service.score_award(award_non_target)

        assert reasons_target["factors"]["agency_fit"] > reasons_non_target["factors"]["agency_fit"]

    def test_competition_factor(self):
        """Test competition scoring."""
        award_single_bid = self.create_mock_award(is_competed=False, number_of_offers=1)
        award_heavy_comp = self.create_mock_award(is_competed=True, number_of_offers=15)

        _, reasons_single = self.service.score_award(award_single_bid)
        _, reasons_heavy = self.service.score_award(award_heavy_comp)

        # Single bidder should have higher competition factor (easier to win)
        assert reasons_single["factors"]["competition"] > reasons_heavy["factors"]["competition"]

    def test_expired_contract_scores_zero_time_factor(self):
        """Test that expired contracts get zero time factor."""
        award = self.create_mock_award(days_to_expiry=-30)
        award.days_to_current_expiry = -30

        _, reasons = self.service.score_award(award)

        assert reasons["factors"]["time_to_expiry"] == 0.0

    def test_score_bounds(self):
        """Test that scores are always between 0 and 1."""
        # Best case scenario
        best_award = self.create_mock_award(
            days_to_expiry=30,
            total_ceiling=100_000_000,
            naics_code="541512",
            oem_tags=["CyberArk", "AWS", "Azure"],
            is_competed=False,
            number_of_offers=1,
        )
        best_award.awarding_agency.is_target_agency = True

        # Worst case scenario
        worst_award = self.create_mock_award(
            days_to_expiry=800,
            total_ceiling=10_000,
            naics_code="999999",
            oem_tags=[],
            is_competed=True,
            number_of_offers=20,
        )

        best_score, _ = self.service.score_award(best_award)
        worst_score, _ = self.service.score_award(worst_award)

        assert 0 <= best_score <= 1
        assert 0 <= worst_score <= 1
        assert best_score > worst_score


class TestScoringWeights:
    """Tests for scoring weight configuration."""

    def test_custom_weights(self):
        """Test that custom weights are applied."""
        custom_weights = {
            "time_to_expiry": 0.5,
            "value": 0.3,
            "naics_match": 0.1,
            "oem_match": 0.05,
            "agency_fit": 0.03,
            "competition": 0.02,
        }

        service = ScoringService(config={"weights": custom_weights})

        assert service.weights["time_to_expiry"] == 0.5
        assert service.weights["value"] == 0.3

    def test_default_weights_sum_to_one(self):
        """Test that default weights sum to 1.0."""
        service = ScoringService()

        total = sum(service.weights.values())
        assert abs(total - 1.0) < 0.001  # Allow small floating point error
