"""USASpending.gov API client for federal award data."""

import logging
from datetime import date, datetime
from typing import Any, Generator, Optional

from .base import BaseAPIClient

logger = logging.getLogger(__name__)


class USASpendingClient(BaseAPIClient):
    """
    Client for USASpending.gov API v2.

    Provides access to federal award, subaward, and spending data.
    Uses POST endpoints for advanced filtering as per API best practices.

    API Documentation: https://api.usaspending.gov/
    """

    DEFAULT_BASE_URL = "https://api.usaspending.gov/api/v2"

    def __init__(self, api_key: Optional[str] = None, timeout: float = 60.0):
        """
        Initialize USASpending client.

        Args:
            api_key: Optional API key (not required for USASpending)
            timeout: Request timeout in seconds
        """
        super().__init__(
            base_url=self.DEFAULT_BASE_URL,
            api_key=api_key,
            timeout=timeout,
        )

    def search_awards(
        self,
        filters: dict[str, Any],
        fields: Optional[list[str]] = None,
        page: int = 1,
        limit: int = 100,
        sort: str = "Award Amount",
        order: str = "desc",
    ) -> dict[str, Any]:
        """
        Search awards using the advanced search endpoint.

        Args:
            filters: Filter criteria dictionary
            fields: Fields to return (default: all common fields)
            page: Page number (1-indexed)
            limit: Results per page (max 100)
            sort: Sort field
            order: Sort order ("asc" or "desc")

        Returns:
            API response with results and pagination info
        """
        if fields is None:
            fields = self._default_award_fields()

        payload = {
            "filters": filters,
            "fields": fields,
            "page": page,
            "limit": limit,
            "sort": sort,
            "order": order,
        }

        return self._post("/search/spending_by_award/", data=payload)

    def search_awards_paginated(
        self,
        filters: dict[str, Any],
        fields: Optional[list[str]] = None,
        max_results: Optional[int] = None,
        limit: int = 100,
    ) -> Generator[dict[str, Any], None, None]:
        """
        Search awards with automatic pagination.

        Args:
            filters: Filter criteria dictionary
            fields: Fields to return
            max_results: Maximum total results to return (None for all)
            limit: Results per page

        Yields:
            Individual award records
        """
        page = 1
        total_returned = 0

        while True:
            response = self.search_awards(
                filters=filters,
                fields=fields,
                page=page,
                limit=limit,
            )

            results = response.get("results", [])
            if not results:
                break

            for award in results:
                yield award
                total_returned += 1
                if max_results and total_returned >= max_results:
                    return

            # Check if more pages exist
            has_next = response.get("page_metadata", {}).get("hasNext", False)
            if not has_next:
                break

            page += 1
            logger.info(f"Fetching page {page}, total fetched: {total_returned}")

    def get_expiring_contracts(
        self,
        months_ahead: int = 24,
        naics_codes: Optional[list[str]] = None,
        psc_codes: Optional[list[str]] = None,
        agencies: Optional[list[str]] = None,
        min_value: Optional[float] = None,
        award_types: Optional[list[str]] = None,
    ) -> Generator[dict[str, Any], None, None]:
        """
        Get contracts expiring within specified months.

        Args:
            months_ahead: Number of months ahead to search
            naics_codes: Filter by NAICS codes
            psc_codes: Filter by PSC codes
            agencies: Filter by agency codes/names
            min_value: Minimum award value
            award_types: Filter by award types

        Yields:
            Expiring contract records
        """
        # Calculate date range
        today = date.today()
        end_date = date(
            today.year + (today.month + months_ahead - 1) // 12,
            (today.month + months_ahead - 1) % 12 + 1,
            1,
        )

        # Build filters
        filters: dict[str, Any] = {
            "time_period": [
                {
                    "date_type": "action_date",
                    "start_date": "2020-01-01",  # Historical start
                    "end_date": today.isoformat(),
                }
            ],
            "award_type_codes": award_types or ["A", "B", "C", "D", "IDV_A", "IDV_B", "IDV_C"],
        }

        # Add optional filters
        if naics_codes:
            filters["naics_codes"] = naics_codes

        if psc_codes:
            filters["psc_codes"] = psc_codes

        if agencies:
            filters["agencies"] = [
                {"type": "awarding", "tier": "toptier", "name": agency}
                for agency in agencies
            ]

        if min_value:
            filters["award_amounts"] = [{"lower_bound": min_value}]

        # Fetch and filter by expiry date
        for award in self.search_awards_paginated(filters=filters, max_results=10000):
            # Filter by period of performance end date
            pop_end = award.get("Period of Performance Current End Date")
            if pop_end:
                try:
                    end_dt = datetime.strptime(pop_end, "%Y-%m-%d").date()
                    if today <= end_dt <= end_date:
                        yield award
                except ValueError:
                    logger.warning(f"Invalid date format: {pop_end}")
                    continue

    def get_award_details(self, award_id: str) -> dict[str, Any]:
        """
        Get detailed information for a specific award.

        Args:
            award_id: USASpending generated_unique_award_id

        Returns:
            Detailed award information
        """
        return self._get(f"/awards/{award_id}/")

    def get_subawards(
        self, award_id: str, page: int = 1, limit: int = 100
    ) -> dict[str, Any]:
        """
        Get subawards for a prime award.

        Args:
            award_id: Prime award ID
            page: Page number
            limit: Results per page

        Returns:
            Subaward records
        """
        payload = {
            "award_id": award_id,
            "page": page,
            "limit": limit,
        }
        return self._post("/subawards/", data=payload)

    def get_recipient_profile(self, recipient_id: str) -> dict[str, Any]:
        """
        Get recipient (vendor) profile.

        Args:
            recipient_id: USASpending recipient ID (DUNS-based hash)

        Returns:
            Recipient profile information
        """
        return self._get(f"/recipient/{recipient_id}/")

    def search_recipients(
        self,
        keyword: str,
        page: int = 1,
        limit: int = 50,
    ) -> dict[str, Any]:
        """
        Search for recipients by keyword.

        Args:
            keyword: Search term (company name, DUNS, etc.)
            page: Page number
            limit: Results per page

        Returns:
            Matching recipient records
        """
        payload = {
            "keyword": keyword,
            "page": page,
            "limit": limit,
        }
        return self._post("/recipient/duns/", data=payload)

    def get_agency_awards(
        self,
        agency_id: str,
        fiscal_year: Optional[int] = None,
    ) -> dict[str, Any]:
        """
        Get agency award summary.

        Args:
            agency_id: Agency toptier code
            fiscal_year: Fiscal year (default: current)

        Returns:
            Agency award summary
        """
        if fiscal_year is None:
            fiscal_year = date.today().year

        return self._get(
            f"/agency/{agency_id}/awards/",
            params={"fiscal_year": fiscal_year},
        )

    def _default_award_fields(self) -> list[str]:
        """Return default fields to request for awards."""
        return [
            "Award ID",
            "generated_unique_award_id",
            "Recipient Name",
            "Recipient DUNS Number",
            "Recipient UEI",
            "Award Amount",
            "Total Outlays",
            "Description",
            "Start Date",
            "End Date",
            "Period of Performance Start Date",
            "Period of Performance Current End Date",
            "Period of Performance Potential End Date",
            "Awarding Agency",
            "Awarding Agency Code",
            "Awarding Sub Agency",
            "Awarding Office Name",
            "Awarding Office Code",
            "Funding Agency",
            "Funding Agency Code",
            "NAICS Code",
            "NAICS Description",
            "PSC Code",
            "PSC Description",
            "Award Type",
            "Award Type Code",
            "IDV Type",
            "IDV Type Code",
            "Contract Award Type",
            "Set Aside Type",
            "Extent Competed",
            "Number of Offers Received",
            "recipient_id",
            "prime_award_recipient_id",
            "Ordering Period End Date",
            "parent_award_piid",
            "piid",
        ]
