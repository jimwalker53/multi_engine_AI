"""Award model - Core entity for federal contracts and task orders."""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .vendor import Vendor
    from .agency import Agency, ContractingOffice
    from .oem_tag import OEMTag
    from .person import Person


class Award(Base):
    """
    Federal contract award record.

    Combines data from USASpending, SAM.gov, and GovTribe to create
    a comprehensive view of federal contracts for capture planning.
    """

    __tablename__ = "awards"

    # Primary identifiers
    piid: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True, comment="Procurement Instrument Identifier"
    )
    parent_piid: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, index=True, comment="Parent award PIID (for task orders)"
    )
    fpds_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, unique=True, comment="FPDS unique identifier"
    )
    usaspending_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, unique=True, comment="USASpending generated unique award ID"
    )
    sam_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, comment="SAM.gov award identifier"
    )
    govtribe_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, comment="GovTribe award identifier"
    )

    # Award type and vehicle
    award_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True, comment="Contract type (IDV, BPA, DO, etc.)"
    )
    award_type_description: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, comment="Human-readable award type"
    )
    idv_type: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="IDV type if applicable (GWAC, FSS, BOA, etc.)"
    )
    vehicle_name: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, index=True, comment="Contract vehicle name (e.g., SEWP, OASIS)"
    )

    # Title and description
    title: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True, comment="Award title/description"
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="Detailed description or SOW summary"
    )

    # Agency relationships
    awarding_agency_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("agencies.id"), nullable=True
    )
    awarding_agency: Mapped[Optional["Agency"]] = relationship(
        "Agency", foreign_keys=[awarding_agency_id], back_populates="awarded_contracts"
    )
    funding_agency_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("agencies.id"), nullable=True
    )
    funding_agency: Mapped[Optional["Agency"]] = relationship(
        "Agency", foreign_keys=[funding_agency_id], back_populates="funded_contracts"
    )
    contracting_office_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("contracting_offices.id"), nullable=True
    )
    contracting_office: Mapped[Optional["ContractingOffice"]] = relationship(
        back_populates="awards"
    )

    # Prime vendor
    prime_vendor_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("vendors.id"), nullable=True, index=True
    )
    prime_vendor: Mapped[Optional["Vendor"]] = relationship(back_populates="prime_awards")

    # Classification codes
    naics_code: Mapped[Optional[str]] = mapped_column(
        String(10), nullable=True, index=True, comment="Primary NAICS code"
    )
    naics_description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    psc_code: Mapped[Optional[str]] = mapped_column(
        String(10), nullable=True, index=True, comment="Product Service Code"
    )
    psc_description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Small business and set-aside
    set_aside_type: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, index=True, comment="Set-aside type code"
    )
    set_aside_description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_small_business: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    small_business_flags: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, comment="JSON or comma-separated SB flags (8a, HUBZone, etc.)"
    )

    # Period of performance
    pop_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    pop_current_end_date: Mapped[Optional[date]] = mapped_column(
        Date, nullable=True, index=True, comment="Current POP end date"
    )
    pop_potential_end_date: Mapped[Optional[date]] = mapped_column(
        Date, nullable=True, index=True, comment="Potential end with all options"
    )
    ordering_period_end_date: Mapped[Optional[date]] = mapped_column(
        Date, nullable=True, comment="Ordering period end for IDVs"
    )

    # Financial values
    total_obligation: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 2), nullable=True, comment="Total obligated amount"
    )
    base_and_exercised_options: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 2), nullable=True, comment="Base + exercised options value"
    )
    total_ceiling: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 2), nullable=True, index=True, comment="Total potential ceiling"
    )
    current_value: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 2), nullable=True, comment="Current contract value"
    )

    # Place of performance
    pop_state: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)
    pop_city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    pop_zip: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pop_country: Mapped[Optional[str]] = mapped_column(String(3), default="USA", nullable=True)

    # Competition and procurement info
    solicitation_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    extent_competed: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="Competition extent code"
    )
    extent_competed_description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    number_of_offers: Mapped[Optional[int]] = mapped_column(nullable=True)
    is_competed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Incumbent tracking
    incumbent_duration_months: Mapped[Optional[int]] = mapped_column(
        nullable=True, comment="How long current vendor has held this contract"
    )
    predecessor_piid: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="Previous contract PIID if recompete"
    )
    is_recompete: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, comment="Flag if identified as recompete"
    )

    # CPARS tracking
    cpars_found: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, comment="Whether CPARS records were found"
    )
    cpars_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    cpars_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Scoring and prioritization
    capture_priority_score: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 4), nullable=True, index=True, comment="Computed capture priority 0-1"
    )
    score_reason_codes: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="JSON array of scoring factors"
    )
    last_scored_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    analyst_notes: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="LLM-generated or manual analyst notes"
    )

    # Data source tracking
    source_system: Mapped[str] = mapped_column(
        String(50), nullable=False, default="usaspending", comment="Primary data source"
    )
    last_usaspending_sync: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_sam_sync: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_govtribe_sync: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    oem_tags: Mapped[list["AwardOEMTag"]] = relationship(back_populates="award", cascade="all, delete-orphan")
    subcontractors: Mapped[list["AwardSubcontractor"]] = relationship(
        back_populates="award", cascade="all, delete-orphan"
    )
    contacts: Mapped[list["PersonAwardRelationship"]] = relationship(back_populates="award")

    __table_args__ = (
        UniqueConstraint("piid", "parent_piid", name="uq_award_piid_parent"),
        Index("ix_award_expiry", "pop_current_end_date", "pop_potential_end_date"),
        Index("ix_award_naics_psc", "naics_code", "psc_code"),
        Index("ix_award_score_expiry", "capture_priority_score", "pop_current_end_date"),
    )

    def __repr__(self) -> str:
        return f"<Award(piid={self.piid}, title={self.title[:50] if self.title else 'N/A'})>"

    @property
    def days_to_current_expiry(self) -> Optional[int]:
        """Calculate days until current POP end."""
        if self.pop_current_end_date:
            delta = self.pop_current_end_date - date.today()
            return delta.days
        return None

    @property
    def days_to_potential_expiry(self) -> Optional[int]:
        """Calculate days until potential POP end."""
        if self.pop_potential_end_date:
            delta = self.pop_potential_end_date - date.today()
            return delta.days
        return None

    @property
    def ceiling_utilization_pct(self) -> Optional[float]:
        """Calculate ceiling utilization percentage."""
        if self.total_ceiling and self.total_obligation and self.total_ceiling > 0:
            return float(self.total_obligation / self.total_ceiling * 100)
        return None


class AwardOEMTag(Base):
    """Many-to-many relationship between awards and OEM tags."""

    __tablename__ = "award_oem_tags"

    award_id: Mapped[int] = mapped_column(ForeignKey("awards.id"), nullable=False)
    oem_tag_id: Mapped[int] = mapped_column(ForeignKey("oem_tags.id"), nullable=False)
    confidence: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(3, 2), nullable=True, comment="Confidence score 0-1 for tag match"
    )
    source: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="Where tag was identified (description, SOW, etc.)"
    )
    matched_text: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True, comment="Text that triggered the match"
    )

    award: Mapped["Award"] = relationship(back_populates="oem_tags")
    oem_tag: Mapped["OEMTag"] = relationship(back_populates="award_associations")

    __table_args__ = (UniqueConstraint("award_id", "oem_tag_id", name="uq_award_oem_tag"),)


class AwardSubcontractor(Base):
    """Subcontractors on an award."""

    __tablename__ = "award_subcontractors"

    award_id: Mapped[int] = mapped_column(ForeignKey("awards.id"), nullable=False)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), nullable=False)
    role: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, comment="Role description (key sub, teaming partner, etc.)"
    )
    is_key_sub: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    subcontract_value: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)

    award: Mapped["Award"] = relationship(back_populates="subcontractors")
    vendor: Mapped["Vendor"] = relationship(back_populates="subcontract_awards")

    __table_args__ = (UniqueConstraint("award_id", "vendor_id", name="uq_award_subcontractor"),)
