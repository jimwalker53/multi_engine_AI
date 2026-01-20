"""SAM.gov data synchronization worker."""

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy.orm import Session
from sqlalchemy import select

from config import get_settings
from src.clients import SAMGovClient
from src.models import Award, Vendor, Agency
from .base import BaseSyncWorker

logger = logging.getLogger(__name__)


class SAMSyncWorker(BaseSyncWorker):
    """
    Worker for syncing data from SAM.gov.

    Enriches existing awards with SAM data and pulls
    recompete indicators from contract opportunities.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        sync_entities: bool = True,
        sync_opportunities: bool = True,
        max_records: Optional[int] = None,
    ):
        """
        Initialize the worker.

        Args:
            api_key: SAM.gov API key
            sync_entities: Whether to sync entity (vendor) data
            sync_opportunities: Whether to sync opportunity data
            max_records: Maximum records to process
        """
        super().__init__("sam_gov")
        settings = get_settings()

        api_key = api_key or settings.sam_gov_api_key
        if not api_key:
            raise ValueError("SAM.gov API key is required")

        self.client = SAMGovClient(api_key=api_key)
        self.sync_entities = sync_entities
        self.sync_opportunities = sync_opportunities
        self.max_records = max_records
        self.naics_codes = settings.naics_list

    def _execute(self, session: Session) -> None:
        """Execute the sync process."""
        if self.sync_entities:
            self._sync_vendor_entities(session)

        if self.sync_opportunities:
            self._sync_recompete_opportunities(session)

    def _sync_vendor_entities(self, session: Session) -> None:
        """
        Sync vendor entity data from SAM.gov.

        Updates vendors with socioeconomic certifications and
        registration status.
        """
        self.logger.info("Syncing vendor entities from SAM.gov")

        # Get vendors that need SAM enrichment
        vendors = session.execute(
            select(Vendor).where(
                Vendor.uei.isnot(None),
                Vendor.sam_registration_status.is_(None),
            ).limit(self.max_records or 1000)
        ).scalars().all()

        for vendor in vendors:
            try:
                self._enrich_vendor(session, vendor)
                self._increment_stat("records_processed")
            except Exception as e:
                self.logger.warning(f"Failed to enrich vendor {vendor.uei}: {e}")
                self._add_error(f"Vendor {vendor.uei}: {str(e)[:100]}")

    def _enrich_vendor(self, session: Session, vendor: Vendor) -> None:
        """
        Enrich a single vendor with SAM.gov data.

        Args:
            session: Database session
            vendor: Vendor to enrich
        """
        if not vendor.uei:
            return

        entity_data = self.client.get_entity_by_uei(vendor.uei)
        if not entity_data:
            self.logger.debug(f"No SAM entity found for UEI: {vendor.uei}")
            return

        # Extract core data
        core_data = entity_data.get("coreData", {})
        entity_info = core_data.get("entityInformation", {})
        physical_address = core_data.get("physicalAddress", {})
        business_types = core_data.get("businessTypes", {})

        # Update vendor fields
        vendor.sam_id = entity_data.get("entityRegistration", {}).get("samRegistrationId")
        vendor.cage_code = entity_info.get("cageCode")
        vendor.legal_name = entity_info.get("legalBusinessName", vendor.legal_name)
        vendor.doing_business_as = entity_info.get("dbaName")

        # Address
        vendor.address_line1 = physical_address.get("addressLine1")
        vendor.address_line2 = physical_address.get("addressLine2")
        vendor.city = physical_address.get("city")
        vendor.state = physical_address.get("stateOrProvinceCode")
        vendor.zip_code = physical_address.get("zipCode")
        vendor.country = physical_address.get("countryCode", "USA")
        vendor.congressional_district = physical_address.get("congressionalDistrict")

        # Registration status
        registration = entity_data.get("entityRegistration", {})
        vendor.sam_registration_status = registration.get("registrationStatus")
        vendor.sam_expiration_date = registration.get("registrationExpirationDate")

        # Socioeconomic certifications
        self._update_socioeconomic_flags(vendor, entity_data)

        self._increment_stat("records_updated")

    def _update_socioeconomic_flags(self, vendor: Vendor, entity_data: dict) -> None:
        """Update vendor socioeconomic flags from SAM data."""
        business_types = entity_data.get("coreData", {}).get("businessTypes", {})
        certifications = entity_data.get("certifications", {})

        # Small business
        sb_types = business_types.get("sbaBusinessTypeList", [])
        vendor.is_small_business = any(
            bt.get("sbaBusinessTypeCode") == "SB" for bt in sb_types
        )

        # 8(a)
        sba_8a = certifications.get("sba8AProgram", {})
        vendor.is_8a = sba_8a.get("certification", {}).get("type") is not None

        # HUBZone
        hubzone = certifications.get("hubZone", {})
        vendor.is_hubzone = hubzone.get("certification", {}).get("type") is not None

        # Woman-owned
        wosb = certifications.get("wosb", {})
        vendor.is_woman_owned = wosb.get("certification", {}).get("type") is not None

        # Veteran-owned
        vosb = certifications.get("vosb", {})
        vendor.is_veteran_owned = vosb.get("certification", {}).get("type") is not None

        # SDVOSB
        sdvosb = certifications.get("sdvosb", {})
        vendor.is_sdvosb = sdvosb.get("certification", {}).get("type") is not None

        # Build summary
        flags = vendor.socioeconomic_flags_list
        vendor.socioeconomic_summary = ", ".join(flags) if flags else None

    def _sync_recompete_opportunities(self, session: Session) -> None:
        """
        Sync contract opportunities that may indicate recompetes.

        Looks for sources sought and presolicitations that
        match existing awards.
        """
        self.logger.info("Syncing recompete opportunities from SAM.gov")

        records_processed = 0

        for opp in self.client.get_recompete_opportunities(
            months_ahead=12,
            naics_codes=self.naics_codes,
        ):
            try:
                self._process_opportunity(session, opp)
                records_processed += 1
                self._increment_stat("records_processed")

                if self.max_records and records_processed >= self.max_records:
                    break

            except Exception as e:
                self.logger.warning(f"Failed to process opportunity: {e}")
                self._add_error(f"Opportunity error: {str(e)[:100]}")

    def _process_opportunity(self, session: Session, opp_data: dict) -> None:
        """
        Process a single opportunity and link to existing awards.

        Args:
            session: Database session
            opp_data: Opportunity data from SAM.gov
        """
        # Extract key fields
        title = opp_data.get("title", "")
        description = opp_data.get("description", "")
        naics = opp_data.get("naicsCode")
        agency_name = opp_data.get("fullParentPathName", "").split(".")[0]
        solicitation_number = opp_data.get("solicitationNumber")

        # Try to find related awards
        # This is a simplified matching - could be enhanced with fuzzy matching
        if solicitation_number:
            # Look for awards with matching solicitation
            related_awards = session.execute(
                select(Award).where(Award.solicitation_id == solicitation_number)
            ).scalars().all()

            for award in related_awards:
                award.is_recompete = True
                award.analyst_notes = (
                    f"{award.analyst_notes or ''}\n"
                    f"[SAM] Potential recompete indicator found: {title[:100]}"
                ).strip()
                self._increment_stat("records_updated")
