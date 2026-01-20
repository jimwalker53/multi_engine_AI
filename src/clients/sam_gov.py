"""SAM.gov API client for contract opportunities and entity data."""

import logging
from datetime import date, datetime
from typing import Any, Generator, Optional

from .base import BaseAPIClient

logger = logging.getLogger(__name__)


class SAMGovClient(BaseAPIClient):
    """
    Client for SAM.gov APIs.

    Provides access to:
    - Contract Opportunities (replacing FBO)
    - Entity Management (vendor registration)
    - Contract Data (FPDS replacement)

    API Documentation: https://open.gsa.gov/api/
    """

    # Base URLs for different SAM.gov APIs
    OPPORTUNITIES_BASE_URL = "https://api.sam.gov/opportunities/v2"
    ENTITY_BASE_URL = "https://api.sam.gov/entity-information/v3"
    CONTRACT_BASE_URL = "https://api.sam.gov/prod/federalcontractdata/v1"

    def __init__(self, api_key: str, timeout: float = 60.0):
        """
        Initialize SAM.gov client.

        Args:
            api_key: SAM.gov API key (required)
            timeout: Request timeout in seconds
        """
        super().__init__(
            base_url=self.OPPORTUNITIES_BASE_URL,
            api_key=api_key,
            timeout=timeout,
        )
        self._opportunities_base = self.OPPORTUNITIES_BASE_URL
        self._entity_base = self.ENTITY_BASE_URL
        self._contract_base = self.CONTRACT_BASE_URL

    def _default_headers(self) -> dict[str, str]:
        """Get headers with SAM.gov API key format."""
        headers = super()._default_headers()
        # SAM.gov uses api_key query param typically, but some endpoints use header
        return headers

    # ========== Contract Opportunities API ==========

    def search_opportunities(
        self,
        keyword: Optional[str] = None,
        posted_from: Optional[date] = None,
        posted_to: Optional[date] = None,
        naics_code: Optional[str] = None,
        psc_code: Optional[str] = None,
        set_aside: Optional[str] = None,
        notice_type: Optional[str] = None,
        agency: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        """
        Search contract opportunities.

        Args:
            keyword: Search keyword
            posted_from: Start date for posting
            posted_to: End date for posting
            naics_code: NAICS code filter
            psc_code: PSC code filter
            set_aside: Set-aside type
            notice_type: Notice type (presolicitation, solicitation, award, etc.)
            agency: Agency name or code
            limit: Results per page
            offset: Result offset

        Returns:
            Opportunities matching criteria
        """
        params = {
            "api_key": self.api_key,
            "limit": limit,
            "offset": offset,
        }

        if keyword:
            params["keyword"] = keyword
        if posted_from:
            params["postedFrom"] = posted_from.strftime("%m/%d/%Y")
        if posted_to:
            params["postedTo"] = posted_to.strftime("%m/%d/%Y")
        if naics_code:
            params["ncode"] = naics_code
        if psc_code:
            params["psc"] = psc_code
        if set_aside:
            params["typeOfSetAside"] = set_aside
        if notice_type:
            params["noticeType"] = notice_type
        if agency:
            params["organizationId"] = agency

        # Use opportunities base URL
        old_base = self.client.base_url
        self._client._base_url = self._opportunities_base

        try:
            return self._get("/search", params=params)
        finally:
            self._client._base_url = old_base

    def search_opportunities_paginated(
        self,
        max_results: Optional[int] = None,
        limit: int = 100,
        **kwargs,
    ) -> Generator[dict[str, Any], None, None]:
        """
        Search opportunities with automatic pagination.

        Args:
            max_results: Maximum total results
            limit: Results per page
            **kwargs: Additional search parameters

        Yields:
            Individual opportunity records
        """
        offset = 0
        total_returned = 0

        while True:
            response = self.search_opportunities(limit=limit, offset=offset, **kwargs)
            opportunities = response.get("opportunitiesData", [])

            if not opportunities:
                break

            for opp in opportunities:
                yield opp
                total_returned += 1
                if max_results and total_returned >= max_results:
                    return

            # Check if more results exist
            total_records = response.get("totalRecords", 0)
            if offset + limit >= total_records:
                break

            offset += limit
            logger.info(f"Fetching offset {offset}, total fetched: {total_returned}")

    def get_opportunity(self, opportunity_id: str) -> dict[str, Any]:
        """
        Get details for a specific opportunity.

        Args:
            opportunity_id: Opportunity notice ID

        Returns:
            Opportunity details
        """
        params = {"api_key": self.api_key}
        return self._get(f"/opportunities/{opportunity_id}", params=params)

    def get_recompete_opportunities(
        self,
        months_ahead: int = 12,
        naics_codes: Optional[list[str]] = None,
    ) -> Generator[dict[str, Any], None, None]:
        """
        Find sources sought and presolicitations that may indicate recompetes.

        Args:
            months_ahead: How far ahead to look
            naics_codes: Filter by NAICS codes

        Yields:
            Potential recompete opportunities
        """
        posted_from = date.today()

        for naics in naics_codes or [None]:
            for notice_type in ["p", "r", "s"]:  # presol, sources sought, special notice
                yield from self.search_opportunities_paginated(
                    posted_from=posted_from,
                    naics_code=naics,
                    notice_type=notice_type,
                    max_results=500,
                )

    # ========== Entity Management API ==========

    def search_entities(
        self,
        uei: Optional[str] = None,
        cage_code: Optional[str] = None,
        legal_business_name: Optional[str] = None,
        dba_name: Optional[str] = None,
        physical_state: Optional[str] = None,
        naics_code: Optional[str] = None,
        page: int = 0,
        size: int = 100,
    ) -> dict[str, Any]:
        """
        Search SAM.gov entity registrations.

        Args:
            uei: Unique Entity Identifier
            cage_code: CAGE code
            legal_business_name: Company legal name
            dba_name: Doing business as name
            physical_state: State code
            naics_code: NAICS code
            page: Page number (0-indexed)
            size: Results per page

        Returns:
            Entity search results
        """
        params = {
            "api_key": self.api_key,
            "page": page,
            "size": size,
            "registrationStatus": "A",  # Active registrations
        }

        if uei:
            params["ueiSAM"] = uei
        if cage_code:
            params["cageCode"] = cage_code
        if legal_business_name:
            params["legalBusinessName"] = legal_business_name
        if dba_name:
            params["dbaName"] = dba_name
        if physical_state:
            params["physicalAddressStateOrProvinceCode"] = physical_state
        if naics_code:
            params["naicsCode"] = naics_code

        # Use entity base URL
        old_base = self.client.base_url
        self._client._base_url = self._entity_base

        try:
            return self._get("/entities", params=params)
        finally:
            self._client._base_url = old_base

    def get_entity_by_uei(self, uei: str) -> Optional[dict[str, Any]]:
        """
        Get entity details by UEI.

        Args:
            uei: Unique Entity Identifier

        Returns:
            Entity details or None if not found
        """
        response = self.search_entities(uei=uei, size=1)
        entities = response.get("entityData", [])
        return entities[0] if entities else None

    def get_entity_socioeconomic(self, uei: str) -> dict[str, Any]:
        """
        Get socioeconomic certifications for an entity.

        Args:
            uei: Unique Entity Identifier

        Returns:
            Socioeconomic data
        """
        entity = self.get_entity_by_uei(uei)
        if not entity:
            return {}

        certifications = entity.get("certifications", {})
        business_types = entity.get("coreData", {}).get("businessTypes", {})

        return {
            "uei": uei,
            "is_small_business": business_types.get("smallBusiness", {}).get("isSmallBusiness"),
            "is_8a": certifications.get("sba8AProgram", {}).get("certification", {}).get("type"),
            "is_hubzone": certifications.get("hubZone", {}).get("certification", {}).get("type"),
            "is_wosb": certifications.get("wosb", {}).get("certification", {}).get("type"),
            "is_vosb": certifications.get("vosb", {}).get("certification", {}).get("type"),
            "is_sdvosb": certifications.get("sdvosb", {}).get("certification", {}).get("type"),
            "naics_codes": business_types.get("naics", []),
            "psc_codes": business_types.get("psc", []),
        }

    # ========== Contract Data API ==========

    def search_contract_awards(
        self,
        vendor_name: Optional[str] = None,
        uei: Optional[str] = None,
        agency_code: Optional[str] = None,
        naics_code: Optional[str] = None,
        award_date_from: Optional[date] = None,
        award_date_to: Optional[date] = None,
        page: int = 0,
        size: int = 100,
    ) -> dict[str, Any]:
        """
        Search federal contract awards (FPDS data via SAM).

        Args:
            vendor_name: Contractor name
            uei: Unique Entity Identifier
            agency_code: Awarding agency code
            naics_code: NAICS code
            award_date_from: Start date for awards
            award_date_to: End date for awards
            page: Page number
            size: Results per page

        Returns:
            Contract award records
        """
        params = {
            "api_key": self.api_key,
            "page": page,
            "size": size,
        }

        if vendor_name:
            params["vendorName"] = vendor_name
        if uei:
            params["recipientUEI"] = uei
        if agency_code:
            params["awardingAgencyCode"] = agency_code
        if naics_code:
            params["NAICSCode"] = naics_code
        if award_date_from:
            params["awardDateFrom"] = award_date_from.isoformat()
        if award_date_to:
            params["awardDateTo"] = award_date_to.isoformat()

        # Use contract data base URL
        old_base = self.client.base_url
        self._client._base_url = self._contract_base

        try:
            return self._get("/contracts", params=params)
        finally:
            self._client._base_url = old_base

    def get_award_by_piid(self, piid: str, agency_code: str) -> Optional[dict[str, Any]]:
        """
        Get specific award by PIID.

        Args:
            piid: Procurement Instrument Identifier
            agency_code: Awarding agency code

        Returns:
            Award details or None
        """
        params = {
            "api_key": self.api_key,
            "piid": piid,
            "awardingAgencyCode": agency_code,
        }

        old_base = self.client.base_url
        self._client._base_url = self._contract_base

        try:
            response = self._get("/contracts", params=params)
            awards = response.get("contractData", [])
            return awards[0] if awards else None
        finally:
            self._client._base_url = old_base
