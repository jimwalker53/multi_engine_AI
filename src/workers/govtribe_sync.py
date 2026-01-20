"""GovTribe data synchronization worker for enrichment."""

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session
from sqlalchemy import select

from config import get_settings
from src.clients import GovTribeClient
from src.models import Award, Vendor, Person, Agency, PersonAwardRelationship
from .base import BaseSyncWorker

logger = logging.getLogger(__name__)


class GovTribeSyncWorker(BaseSyncWorker):
    """
    Worker for enriching data with GovTribe API.

    Adds POC information, competitive history, and
    enhanced award metadata.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        sync_pocs: bool = True,
        sync_vendors: bool = True,
        sync_competitive_history: bool = True,
        max_records: Optional[int] = None,
    ):
        """
        Initialize the worker.

        Args:
            api_key: GovTribe API key
            sync_pocs: Whether to sync POC data
            sync_vendors: Whether to sync vendor enrichment
            sync_competitive_history: Whether to sync competition data
            max_records: Maximum records to process
        """
        super().__init__("govtribe")
        settings = get_settings()

        api_key = api_key or settings.govtribe_api_key
        if not api_key:
            raise ValueError("GovTribe API key is required")

        self.client = GovTribeClient(api_key=api_key)
        self.sync_pocs = sync_pocs
        self.sync_vendors = sync_vendors
        self.sync_competitive_history = sync_competitive_history
        self.max_records = max_records

    def _execute(self, session: Session) -> None:
        """Execute the sync process."""
        if self.sync_pocs:
            self._sync_award_pocs(session)

        if self.sync_vendors:
            self._sync_vendor_enrichment(session)

        if self.sync_competitive_history:
            self._sync_competitive_history(session)

    def _sync_award_pocs(self, session: Session) -> None:
        """
        Sync POC information for awards.

        Fetches COs, CORs, and other contacts from GovTribe.
        """
        self.logger.info("Syncing award POCs from GovTribe")

        # Get awards needing POC enrichment (no recent GovTribe sync)
        awards = session.execute(
            select(Award).where(
                Award.govtribe_id.isnot(None),
                Award.last_govtribe_sync.is_(None),
            ).limit(self.max_records or 500)
        ).scalars().all()

        for award in awards:
            try:
                self._enrich_award_pocs(session, award)
                self._increment_stat("records_processed")
            except Exception as e:
                self.logger.warning(f"Failed to enrich POCs for award {award.piid}: {e}")
                self._add_error(f"Award {award.piid}: {str(e)[:100]}")

    def _enrich_award_pocs(self, session: Session, award: Award) -> None:
        """
        Enrich a single award with POC data.

        Args:
            session: Database session
            award: Award to enrich
        """
        if not award.govtribe_id:
            return

        pocs = self.client.get_award_pocs(award.govtribe_id)

        for poc_data in pocs:
            person = self._get_or_create_person(session, poc_data)
            if person:
                # Create relationship if not exists
                existing_rel = session.execute(
                    select(PersonAwardRelationship).where(
                        PersonAwardRelationship.person_id == person.id,
                        PersonAwardRelationship.award_id == award.id,
                    )
                ).scalar_one_or_none()

                if not existing_rel:
                    rel = PersonAwardRelationship(
                        person_id=person.id,
                        award_id=award.id,
                        role_on_award=poc_data.get("role"),
                        is_primary_contact=poc_data.get("isPrimary", False),
                    )
                    session.add(rel)

        award.last_govtribe_sync = datetime.now()
        self._increment_stat("records_updated")

    def _get_or_create_person(
        self, session: Session, poc_data: dict
    ) -> Optional[Person]:
        """Get or create a person record from POC data."""
        govtribe_id = poc_data.get("id")
        name = poc_data.get("name", "")
        email = poc_data.get("email")

        if not name:
            return None

        # Try to find existing person
        if govtribe_id:
            existing = session.execute(
                select(Person).where(Person.govtribe_id == govtribe_id)
            ).scalar_one_or_none()
            if existing:
                return existing

        if email:
            existing = session.execute(
                select(Person).where(Person.email == email)
            ).scalar_one_or_none()
            if existing:
                return existing

        # Parse name
        name_parts = name.split(" ", 1)
        first_name = name_parts[0] if name_parts else ""
        last_name = name_parts[1] if len(name_parts) > 1 else ""

        # Create new person
        person = Person(
            govtribe_id=govtribe_id,
            first_name=first_name,
            last_name=last_name,
            full_name=name,
            title=poc_data.get("title"),
            role=poc_data.get("role"),
            email=email,
            phone=poc_data.get("phone"),
            data_source="govtribe",
        )
        session.add(person)
        session.flush()
        return person

    def _sync_vendor_enrichment(self, session: Session) -> None:
        """
        Sync vendor data from GovTribe for competitive analysis.
        """
        self.logger.info("Syncing vendor enrichment from GovTribe")

        # Get vendors needing enrichment
        vendors = session.execute(
            select(Vendor).where(
                Vendor.uei.isnot(None),
                Vendor.total_awards_count.is_(None),
            ).limit(self.max_records or 200)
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
        Enrich a single vendor with GovTribe data.

        Args:
            session: Database session
            vendor: Vendor to enrich
        """
        if not vendor.uei:
            return

        gt_vendor = self.client.get_vendor_by_uei(vendor.uei)
        if not gt_vendor:
            return

        vendor.govtribe_id = gt_vendor.get("id")

        # Update competitive metrics
        metrics = gt_vendor.get("metrics", {})
        vendor.total_awards_count = metrics.get("totalAwards")
        vendor.total_awards_value = (
            Decimal(str(metrics.get("totalAwardValue", 0)))
            if metrics.get("totalAwardValue")
            else None
        )
        vendor.win_rate_overall = (
            Decimal(str(metrics.get("winRate", 0)))
            if metrics.get("winRate")
            else None
        )

        # Primary NAICS and agencies
        top_naics = gt_vendor.get("topNaics", [])
        vendor.primary_naics_codes = ",".join(
            [n.get("code", "") for n in top_naics[:5]]
        )

        top_agencies = gt_vendor.get("topAgencies", [])
        vendor.primary_agencies = ",".join(
            [a.get("name", "") for a in top_agencies[:5]]
        )

        self._increment_stat("records_updated")

    def _sync_competitive_history(self, session: Session) -> None:
        """
        Sync competitive history for awards.

        Updates competition extent, protest history, and
        incumbent duration.
        """
        self.logger.info("Syncing competitive history from GovTribe")

        # Get awards needing competitive analysis
        awards = session.execute(
            select(Award).where(
                Award.govtribe_id.isnot(None),
                Award.incumbent_duration_months.is_(None),
            ).limit(self.max_records or 500)
        ).scalars().all()

        for award in awards:
            try:
                self._enrich_competitive_history(session, award)
                self._increment_stat("records_processed")
            except Exception as e:
                self.logger.warning(
                    f"Failed to enrich competitive history for {award.piid}: {e}"
                )
                self._add_error(f"Award {award.piid}: {str(e)[:100]}")

    def _enrich_competitive_history(self, session: Session, award: Award) -> None:
        """
        Enrich award with competitive history.

        Args:
            session: Database session
            award: Award to enrich
        """
        if not award.govtribe_id:
            return

        award_data = self.client.get_award(award.govtribe_id)
        if not award_data:
            return

        # Update competition fields
        competition = award_data.get("competition", {})
        award.extent_competed = competition.get("extentCompeted")
        award.extent_competed_description = competition.get("extentCompetedDescription")
        award.number_of_offers = competition.get("numberOfOffers")

        # Incumbent info
        incumbent = award_data.get("incumbent", {})
        award.incumbent_duration_months = incumbent.get("durationMonths")

        # Predecessor contract
        predecessor = award_data.get("predecessor", {})
        award.predecessor_piid = predecessor.get("piid")
        award.is_recompete = predecessor.get("piid") is not None

        # Get modifications for more context
        mods = self.client.get_award_modifications(award.govtribe_id)
        if mods.get("data"):
            latest_mod = mods["data"][0]
            award.analyst_notes = (
                f"{award.analyst_notes or ''}\n"
                f"[GovTribe] Latest mod: {latest_mod.get('description', 'N/A')[:100]}"
            ).strip()

        award.last_govtribe_sync = datetime.now()
        self._increment_stat("records_updated")
