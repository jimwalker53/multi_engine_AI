"""GovTribe API client for enhanced federal data and POCs."""

import logging
from datetime import date
from typing import Any, Generator, Optional

from .base import BaseAPIClient

logger = logging.getLogger(__name__)


class GovTribeClient(BaseAPIClient):
    """
    Client for GovTribe API.

    Provides enhanced federal data including:
    - Opportunities with enriched metadata
    - Award details and history
    - Vendor profiles and competitive analysis
    - Federal personnel (POCs, COs, CORs)
    - Agency buying patterns

    API Documentation: https://api.govtribe.com/docs
    """

    DEFAULT_BASE_URL = "https://api.govtribe.com/v1"

    def __init__(self, api_key: str, timeout: float = 60.0):
        """
        Initialize GovTribe client.

        Args:
            api_key: GovTribe API key (required)
            timeout: Request timeout in seconds
        """
        super().__init__(
            base_url=self.DEFAULT_BASE_URL,
            api_key=api_key,
            timeout=timeout,
        )

    def _default_headers(self) -> dict[str, str]:
        """Get headers with GovTribe authorization."""
        headers = super()._default_headers()
        # GovTribe uses Bearer token
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
            del headers["X-Api-Key"]  # Remove generic key header
        return headers

    # ========== Opportunities ==========

    def search_opportunities(
        self,
        query: Optional[str] = None,
        status: Optional[str] = None,
        notice_type: Optional[str] = None,
        agency_id: Optional[str] = None,
        naics_code: Optional[str] = None,
        psc_code: Optional[str] = None,
        set_aside: Optional[str] = None,
        posted_after: Optional[date] = None,
        response_deadline_after: Optional[date] = None,
        page: int = 1,
        per_page: int = 100,
    ) -> dict[str, Any]:
        """
        Search opportunities with GovTribe enrichment.

        Args:
            query: Full-text search query
            status: Opportunity status (active, closed, etc.)
            notice_type: Notice type filter
            agency_id: GovTribe agency ID
            naics_code: NAICS code filter
            psc_code: PSC code filter
            set_aside: Set-aside type
            posted_after: Posted after date
            response_deadline_after: Deadline after date
            page: Page number
            per_page: Results per page

        Returns:
            Opportunities with metadata
        """
        params = {
            "page": page,
            "per_page": per_page,
        }

        if query:
            params["q"] = query
        if status:
            params["status"] = status
        if notice_type:
            params["notice_type"] = notice_type
        if agency_id:
            params["agency_id"] = agency_id
        if naics_code:
            params["naics"] = naics_code
        if psc_code:
            params["psc"] = psc_code
        if set_aside:
            params["set_aside"] = set_aside
        if posted_after:
            params["posted_after"] = posted_after.isoformat()
        if response_deadline_after:
            params["response_deadline_after"] = response_deadline_after.isoformat()

        return self._get("/opportunities", params=params)

    def get_opportunity(self, opportunity_id: str) -> dict[str, Any]:
        """
        Get detailed opportunity information.

        Args:
            opportunity_id: GovTribe opportunity ID

        Returns:
            Full opportunity details with attachments, history
        """
        return self._get(f"/opportunities/{opportunity_id}")

    def get_opportunity_vendors(self, opportunity_id: str) -> dict[str, Any]:
        """
        Get vendors associated with an opportunity (interested, awarded, etc.).

        Args:
            opportunity_id: GovTribe opportunity ID

        Returns:
            Vendor associations
        """
        return self._get(f"/opportunities/{opportunity_id}/vendors")

    # ========== Awards ==========

    def search_awards(
        self,
        query: Optional[str] = None,
        vendor_id: Optional[str] = None,
        agency_id: Optional[str] = None,
        naics_code: Optional[str] = None,
        psc_code: Optional[str] = None,
        award_type: Optional[str] = None,
        awarded_after: Optional[date] = None,
        awarded_before: Optional[date] = None,
        pop_end_after: Optional[date] = None,
        pop_end_before: Optional[date] = None,
        min_value: Optional[float] = None,
        page: int = 1,
        per_page: int = 100,
    ) -> dict[str, Any]:
        """
        Search federal awards.

        Args:
            query: Full-text search
            vendor_id: GovTribe vendor ID
            agency_id: GovTribe agency ID
            naics_code: NAICS code
            psc_code: PSC code
            award_type: Award type filter
            awarded_after: Award date start
            awarded_before: Award date end
            pop_end_after: POP end after (for expiring contracts)
            pop_end_before: POP end before
            min_value: Minimum award value
            page: Page number
            per_page: Results per page

        Returns:
            Award search results
        """
        params = {
            "page": page,
            "per_page": per_page,
        }

        if query:
            params["q"] = query
        if vendor_id:
            params["vendor_id"] = vendor_id
        if agency_id:
            params["agency_id"] = agency_id
        if naics_code:
            params["naics"] = naics_code
        if psc_code:
            params["psc"] = psc_code
        if award_type:
            params["award_type"] = award_type
        if awarded_after:
            params["awarded_after"] = awarded_after.isoformat()
        if awarded_before:
            params["awarded_before"] = awarded_before.isoformat()
        if pop_end_after:
            params["pop_end_after"] = pop_end_after.isoformat()
        if pop_end_before:
            params["pop_end_before"] = pop_end_before.isoformat()
        if min_value:
            params["min_value"] = min_value

        return self._get("/awards", params=params)

    def search_awards_paginated(
        self,
        max_results: Optional[int] = None,
        per_page: int = 100,
        **kwargs,
    ) -> Generator[dict[str, Any], None, None]:
        """
        Search awards with automatic pagination.

        Args:
            max_results: Maximum total results
            per_page: Results per page
            **kwargs: Additional search parameters

        Yields:
            Individual award records
        """
        page = 1
        total_returned = 0

        while True:
            response = self.search_awards(page=page, per_page=per_page, **kwargs)
            awards = response.get("data", [])

            if not awards:
                break

            for award in awards:
                yield award
                total_returned += 1
                if max_results and total_returned >= max_results:
                    return

            # Check pagination
            meta = response.get("meta", {})
            if page >= meta.get("total_pages", 1):
                break

            page += 1
            logger.info(f"Fetching page {page}, total fetched: {total_returned}")

    def get_award(self, award_id: str) -> dict[str, Any]:
        """
        Get detailed award information.

        Args:
            award_id: GovTribe award ID

        Returns:
            Full award details
        """
        return self._get(f"/awards/{award_id}")

    def get_award_modifications(self, award_id: str) -> dict[str, Any]:
        """
        Get modification history for an award.

        Args:
            award_id: GovTribe award ID

        Returns:
            Modification history
        """
        return self._get(f"/awards/{award_id}/modifications")

    def get_expiring_awards(
        self,
        months_ahead: int = 24,
        naics_codes: Optional[list[str]] = None,
        min_value: Optional[float] = None,
    ) -> Generator[dict[str, Any], None, None]:
        """
        Get awards expiring within specified months.

        Args:
            months_ahead: Months ahead to search
            naics_codes: Filter by NAICS codes
            min_value: Minimum award value

        Yields:
            Expiring award records
        """
        today = date.today()
        end_date = date(
            today.year + (today.month + months_ahead - 1) // 12,
            (today.month + months_ahead - 1) % 12 + 1,
            1,
        )

        base_params = {
            "pop_end_after": today,
            "pop_end_before": end_date,
            "min_value": min_value,
        }

        if naics_codes:
            for naics in naics_codes:
                yield from self.search_awards_paginated(
                    naics_code=naics,
                    **base_params,
                )
        else:
            yield from self.search_awards_paginated(**base_params)

    # ========== Vendors ==========

    def search_vendors(
        self,
        query: Optional[str] = None,
        uei: Optional[str] = None,
        duns: Optional[str] = None,
        cage_code: Optional[str] = None,
        state: Optional[str] = None,
        is_small_business: Optional[bool] = None,
        page: int = 1,
        per_page: int = 100,
    ) -> dict[str, Any]:
        """
        Search vendor profiles.

        Args:
            query: Full-text search
            uei: Unique Entity Identifier
            duns: DUNS number
            cage_code: CAGE code
            state: State code
            is_small_business: Small business filter
            page: Page number
            per_page: Results per page

        Returns:
            Vendor search results
        """
        params = {
            "page": page,
            "per_page": per_page,
        }

        if query:
            params["q"] = query
        if uei:
            params["uei"] = uei
        if duns:
            params["duns"] = duns
        if cage_code:
            params["cage"] = cage_code
        if state:
            params["state"] = state
        if is_small_business is not None:
            params["small_business"] = str(is_small_business).lower()

        return self._get("/vendors", params=params)

    def get_vendor(self, vendor_id: str) -> dict[str, Any]:
        """
        Get detailed vendor profile.

        Args:
            vendor_id: GovTribe vendor ID

        Returns:
            Full vendor details
        """
        return self._get(f"/vendors/{vendor_id}")

    def get_vendor_by_uei(self, uei: str) -> Optional[dict[str, Any]]:
        """
        Get vendor by UEI.

        Args:
            uei: Unique Entity Identifier

        Returns:
            Vendor details or None
        """
        response = self.search_vendors(uei=uei, per_page=1)
        vendors = response.get("data", [])
        return vendors[0] if vendors else None

    def get_vendor_awards(
        self, vendor_id: str, page: int = 1, per_page: int = 100
    ) -> dict[str, Any]:
        """
        Get awards for a vendor.

        Args:
            vendor_id: GovTribe vendor ID
            page: Page number
            per_page: Results per page

        Returns:
            Vendor's awards
        """
        return self._get(
            f"/vendors/{vendor_id}/awards",
            params={"page": page, "per_page": per_page},
        )

    def get_vendor_competitors(self, vendor_id: str) -> dict[str, Any]:
        """
        Get competitor analysis for a vendor.

        Args:
            vendor_id: GovTribe vendor ID

        Returns:
            Competitor data
        """
        return self._get(f"/vendors/{vendor_id}/competitors")

    # ========== Federal People (POCs) ==========

    def search_people(
        self,
        query: Optional[str] = None,
        agency_id: Optional[str] = None,
        role: Optional[str] = None,
        page: int = 1,
        per_page: int = 100,
    ) -> dict[str, Any]:
        """
        Search federal personnel.

        Args:
            query: Name or title search
            agency_id: GovTribe agency ID
            role: Role filter (CO, COR, PM, etc.)
            page: Page number
            per_page: Results per page

        Returns:
            Personnel search results
        """
        params = {
            "page": page,
            "per_page": per_page,
        }

        if query:
            params["q"] = query
        if agency_id:
            params["agency_id"] = agency_id
        if role:
            params["role"] = role

        return self._get("/people", params=params)

    def get_person(self, person_id: str) -> dict[str, Any]:
        """
        Get detailed person profile.

        Args:
            person_id: GovTribe person ID

        Returns:
            Full person details
        """
        return self._get(f"/people/{person_id}")

    def get_person_awards(self, person_id: str) -> dict[str, Any]:
        """
        Get awards associated with a person.

        Args:
            person_id: GovTribe person ID

        Returns:
            Associated awards
        """
        return self._get(f"/people/{person_id}/awards")

    def get_award_pocs(self, award_id: str) -> list[dict[str, Any]]:
        """
        Get POCs for a specific award.

        Args:
            award_id: GovTribe award ID

        Returns:
            List of POCs
        """
        response = self._get(f"/awards/{award_id}/people")
        return response.get("data", [])

    # ========== Agencies ==========

    def search_agencies(
        self,
        query: Optional[str] = None,
        tier: Optional[str] = None,
        page: int = 1,
        per_page: int = 100,
    ) -> dict[str, Any]:
        """
        Search federal agencies.

        Args:
            query: Agency name search
            tier: Agency tier (toptier, subtier)
            page: Page number
            per_page: Results per page

        Returns:
            Agency search results
        """
        params = {
            "page": page,
            "per_page": per_page,
        }

        if query:
            params["q"] = query
        if tier:
            params["tier"] = tier

        return self._get("/agencies", params=params)

    def get_agency(self, agency_id: str) -> dict[str, Any]:
        """
        Get detailed agency profile.

        Args:
            agency_id: GovTribe agency ID

        Returns:
            Full agency details
        """
        return self._get(f"/agencies/{agency_id}")

    def get_agency_buying_patterns(self, agency_id: str) -> dict[str, Any]:
        """
        Get agency buying patterns and trends.

        Args:
            agency_id: GovTribe agency ID

        Returns:
            Buying patterns analysis
        """
        return self._get(f"/agencies/{agency_id}/buying-patterns")

    def get_agency_offices(self, agency_id: str) -> dict[str, Any]:
        """
        Get contracting offices for an agency.

        Args:
            agency_id: GovTribe agency ID

        Returns:
            List of contracting offices
        """
        return self._get(f"/agencies/{agency_id}/offices")
