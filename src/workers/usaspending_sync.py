"""USASpending data synchronization worker."""

import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session
from sqlalchemy import select

from config import get_settings
from src.clients import USASpendingClient
from src.models import Award, Agency, Vendor
from .base import BaseSyncWorker

logger = logging.getLogger(__name__)


class USASpendingSyncWorker(BaseSyncWorker):
    """
    Worker for syncing data from USASpending.gov.

    Fetches expiring contracts and updates the local database
    with award, vendor, and agency information.
    """

    def __init__(
        self,
        months_ahead: int = 24,
        naics_codes: Optional[list[str]] = None,
        min_value: Optional[float] = None,
        max_records: Optional[int] = None,
    ):
        """
        Initialize the worker.

        Args:
            months_ahead: How many months ahead to look for expiring contracts
            naics_codes: Filter by specific NAICS codes
            min_value: Minimum contract value
            max_records: Maximum records to process (for testing)
        """
        super().__init__("usaspending")
        settings = get_settings()

        self.months_ahead = months_ahead
        self.naics_codes = naics_codes or settings.naics_list
        self.min_value = min_value or settings.min_contract_value
        self.max_records = max_records

        self.client = USASpendingClient()

    def _execute(self, session: Session) -> None:
        """Execute the sync process."""
        self.logger.info(
            f"Fetching expiring contracts: {self.months_ahead} months, "
            f"NAICS: {self.naics_codes}, min_value: ${self.min_value:,.0f}"
        )

        records_processed = 0

        for award_data in self.client.get_expiring_contracts(
            months_ahead=self.months_ahead,
            naics_codes=self.naics_codes,
            min_value=self.min_value,
        ):
            try:
                self._process_award(session, award_data)
                records_processed += 1
                self._increment_stat("records_processed")

                if records_processed % 100 == 0:
                    self.logger.info(f"Processed {records_processed} records")
                    session.commit()  # Commit in batches

                if self.max_records and records_processed >= self.max_records:
                    self.logger.info(f"Reached max records limit: {self.max_records}")
                    break

            except Exception as e:
                self.logger.error(f"Error processing award: {e}")
                self._add_error(f"Award processing error: {str(e)[:200]}")

    def _process_award(self, session: Session, data: dict[str, Any]) -> Award:
        """
        Process and upsert a single award record.

        Args:
            session: Database session
            data: Raw award data from USASpending

        Returns:
            Created or updated Award object
        """
        piid = data.get("piid") or data.get("Award ID")
        parent_piid = data.get("parent_award_piid")
        usaspending_id = data.get("generated_unique_award_id")

        if not piid:
            raise ValueError("Award missing PIID")

        # Check for existing award
        existing = session.execute(
            select(Award).where(
                Award.piid == piid,
                Award.parent_piid == parent_piid,
            )
        ).scalar_one_or_none()

        # Get or create vendor
        vendor = self._get_or_create_vendor(session, data)

        # Get or create agency
        agency = self._get_or_create_agency(session, data)

        # Parse dates
        pop_start = self._parse_date(data.get("Period of Performance Start Date"))
        pop_current_end = self._parse_date(data.get("Period of Performance Current End Date"))
        pop_potential_end = self._parse_date(data.get("Period of Performance Potential End Date"))
        ordering_end = self._parse_date(data.get("Ordering Period End Date"))

        # Parse financial values
        total_obligation = self._parse_decimal(data.get("Award Amount"))
        total_ceiling = self._parse_decimal(data.get("Award Amount"))  # Will be updated from SAM

        award_values = {
            "piid": piid,
            "parent_piid": parent_piid,
            "usaspending_id": usaspending_id,
            "award_type": data.get("Award Type Code", ""),
            "award_type_description": data.get("Award Type"),
            "idv_type": data.get("IDV Type Code"),
            "title": data.get("Description", "")[:500] if data.get("Description") else None,
            "description": data.get("Description"),
            "naics_code": data.get("NAICS Code"),
            "naics_description": data.get("NAICS Description"),
            "psc_code": data.get("PSC Code"),
            "psc_description": data.get("PSC Description"),
            "set_aside_type": data.get("Set Aside Type"),
            "is_small_business": bool(data.get("Set Aside Type")),
            "pop_start_date": pop_start,
            "pop_current_end_date": pop_current_end,
            "pop_potential_end_date": pop_potential_end,
            "ordering_period_end_date": ordering_end,
            "total_obligation": total_obligation,
            "total_ceiling": total_ceiling,
            "current_value": total_obligation,
            "extent_competed": data.get("Extent Competed"),
            "number_of_offers": data.get("Number of Offers Received"),
            "is_competed": data.get("Extent Competed") not in [None, "", "NOT COMPETED"],
            "source_system": "usaspending",
            "last_usaspending_sync": datetime.now(),
        }

        if vendor:
            award_values["prime_vendor_id"] = vendor.id
        if agency:
            award_values["awarding_agency_id"] = agency.id

        if existing:
            # Update existing record
            for key, value in award_values.items():
                setattr(existing, key, value)
            self._increment_stat("records_updated")
            return existing
        else:
            # Create new record
            award = Award(**award_values)
            session.add(award)
            self._increment_stat("records_created")
            return award

    def _get_or_create_vendor(
        self, session: Session, data: dict[str, Any]
    ) -> Optional[Vendor]:
        """Get or create vendor from award data."""
        uei = data.get("Recipient UEI")
        duns = data.get("Recipient DUNS Number")
        name = data.get("Recipient Name")

        if not name:
            return None

        # Try to find existing vendor
        if uei:
            existing = session.execute(
                select(Vendor).where(Vendor.uei == uei)
            ).scalar_one_or_none()
            if existing:
                return existing

        if duns:
            existing = session.execute(
                select(Vendor).where(Vendor.duns == duns)
            ).scalar_one_or_none()
            if existing:
                return existing

        # Create new vendor
        vendor = Vendor(
            uei=uei,
            duns=duns,
            legal_name=name[:500],
            is_small_business=bool(data.get("Set Aside Type")),
        )
        session.add(vendor)
        session.flush()  # Get ID
        return vendor

    def _get_or_create_agency(
        self, session: Session, data: dict[str, Any]
    ) -> Optional[Agency]:
        """Get or create agency from award data."""
        agency_code = data.get("Awarding Agency Code")
        agency_name = data.get("Awarding Agency")

        if not agency_code:
            return None

        # Try to find existing agency
        existing = session.execute(
            select(Agency).where(Agency.agency_code == agency_code)
        ).scalar_one_or_none()

        if existing:
            return existing

        # Create new agency
        agency = Agency(
            agency_code=agency_code,
            name=agency_name or agency_code,
            toptier_code=agency_code,
            is_toptier=True,
        )
        session.add(agency)
        session.flush()
        return agency

    def _parse_date(self, date_str: Optional[str]) -> Optional[date]:
        """Parse date string to date object."""
        if not date_str:
            return None
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            try:
                return datetime.strptime(date_str, "%m/%d/%Y").date()
            except ValueError:
                return None

    def _parse_decimal(self, value: Any) -> Optional[Decimal]:
        """Parse value to Decimal."""
        if value is None:
            return None
        try:
            return Decimal(str(value))
        except (ValueError, TypeError):
            return None
