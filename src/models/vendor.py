"""Vendor model - Companies/contractors in the federal space."""

from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .award import Award, AwardSubcontractor
    from .oem_tag import OEMTag


class Vendor(Base):
    """
    Federal contractor/vendor record.

    Stores vendor information from SAM.gov, USASpending, and GovTribe
    with socioeconomic flags and competitive history.
    """

    __tablename__ = "vendors"

    # Primary identifiers
    uei: Mapped[Optional[str]] = mapped_column(
        String(12), nullable=True, unique=True, index=True, comment="Unique Entity Identifier"
    )
    duns: Mapped[Optional[str]] = mapped_column(
        String(13), nullable=True, index=True, comment="Legacy DUNS number"
    )
    cage_code: Mapped[Optional[str]] = mapped_column(
        String(10), nullable=True, index=True, comment="CAGE code"
    )
    sam_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, comment="SAM.gov ID")
    govtribe_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, comment="GovTribe vendor ID"
    )

    # Company information
    legal_name: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    doing_business_as: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    parent_company_name: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    parent_uei: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)

    # Location
    address_line1: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address_line2: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(2), nullable=True, index=True)
    zip_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    country: Mapped[Optional[str]] = mapped_column(String(3), default="USA", nullable=True)
    congressional_district: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # Contact info
    website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    primary_contact_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    primary_contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Socioeconomic flags
    is_small_business: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    is_8a: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_hubzone: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_woman_owned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_veteran_owned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_sdvosb: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_minority_owned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_disadvantaged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    socioeconomic_summary: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, comment="Comma-separated summary of flags"
    )

    # Business size
    employee_count: Mapped[Optional[int]] = mapped_column(nullable=True)
    annual_revenue: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)

    # SAM registration
    sam_registration_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    sam_expiration_date: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # Competitive history (aggregated)
    total_awards_count: Mapped[Optional[int]] = mapped_column(
        nullable=True, comment="Total federal awards won"
    )
    total_awards_value: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(18, 2), nullable=True, comment="Total value of federal awards"
    )
    win_rate_overall: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 4), nullable=True, comment="Historical win rate"
    )
    primary_naics_codes: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True, comment="Comma-separated top NAICS codes"
    )
    primary_agencies: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True, comment="Comma-separated top agency customers"
    )

    # Notes
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    prime_awards: Mapped[list["Award"]] = relationship(back_populates="prime_vendor")
    subcontract_awards: Mapped[list["AwardSubcontractor"]] = relationship(back_populates="vendor")
    oem_relationships: Mapped[list["VendorOEMRelationship"]] = relationship(
        back_populates="vendor", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_vendor_name_search", "legal_name"),
        Index("ix_vendor_small_business", "is_small_business", "state"),
    )

    def __repr__(self) -> str:
        return f"<Vendor(uei={self.uei}, name={self.legal_name[:50]})>"

    @property
    def socioeconomic_flags_list(self) -> list[str]:
        """Return list of active socioeconomic designations."""
        flags = []
        if self.is_small_business:
            flags.append("Small Business")
        if self.is_8a:
            flags.append("8(a)")
        if self.is_hubzone:
            flags.append("HUBZone")
        if self.is_woman_owned:
            flags.append("WOSB")
        if self.is_veteran_owned:
            flags.append("VOSB")
        if self.is_sdvosb:
            flags.append("SDVOSB")
        if self.is_minority_owned:
            flags.append("Minority")
        if self.is_disadvantaged:
            flags.append("Disadvantaged")
        return flags


class VendorOEMRelationship(Base):
    """Vendor partnerships with OEMs (e.g., authorized reseller, partner)."""

    __tablename__ = "vendor_oem_relationships"

    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), nullable=False)
    oem_tag_id: Mapped[int] = mapped_column(ForeignKey("oem_tags.id"), nullable=False)
    relationship_type: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, comment="Partner type (Gold Partner, Reseller, etc.)"
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    vendor: Mapped["Vendor"] = relationship(back_populates="oem_relationships")
    oem_tag: Mapped["OEMTag"] = relationship(back_populates="vendor_relationships")

    __table_args__ = (UniqueConstraint("vendor_id", "oem_tag_id", name="uq_vendor_oem"),)
