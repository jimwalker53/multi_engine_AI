"""Agency and Contracting Office models."""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .award import Award
    from .person import Person


class Agency(Base):
    """
    Federal agency record.

    Tracks awarding and funding agencies with their codes and hierarchy.
    """

    __tablename__ = "agencies"

    # Identifiers
    agency_code: Mapped[str] = mapped_column(
        String(10), nullable=False, unique=True, index=True, comment="Agency code (e.g., 069 for VA)"
    )
    toptier_code: Mapped[Optional[str]] = mapped_column(
        String(10), nullable=True, comment="Top-tier agency code"
    )
    subtier_code: Mapped[Optional[str]] = mapped_column(
        String(10), nullable=True, comment="Sub-tier agency code"
    )
    cgac_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, comment="CGAC code")
    fpds_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, comment="FPDS code")

    # Names
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    abbreviation: Mapped[Optional[str]] = mapped_column(String(20), nullable=True, index=True)
    toptier_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    subtier_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Hierarchy
    parent_agency_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("agencies.id"), nullable=True
    )
    parent_agency: Mapped[Optional["Agency"]] = relationship(
        "Agency", remote_side="Agency.id", back_populates="child_agencies"
    )
    child_agencies: Mapped[list["Agency"]] = relationship(
        "Agency", back_populates="parent_agency"
    )

    # Type flags
    is_toptier: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_awarding_agency: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_funding_agency: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Target agency flags for filtering
    is_target_agency: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True, comment="Flag for agencies you target"
    )
    priority_tier: Mapped[Optional[int]] = mapped_column(
        nullable=True, comment="Priority tier 1-3 for targeting"
    )

    # Notes
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    awarded_contracts: Mapped[list["Award"]] = relationship(
        "Award", foreign_keys="Award.awarding_agency_id", back_populates="awarding_agency"
    )
    funded_contracts: Mapped[list["Award"]] = relationship(
        "Award", foreign_keys="Award.funding_agency_id", back_populates="funding_agency"
    )
    contracting_offices: Mapped[list["ContractingOffice"]] = relationship(back_populates="agency")
    personnel: Mapped[list["Person"]] = relationship(back_populates="agency")

    def __repr__(self) -> str:
        return f"<Agency(code={self.agency_code}, name={self.name})>"


class ContractingOffice(Base):
    """
    Contracting office within an agency.

    Tracks the specific offices that issue contracts.
    """

    __tablename__ = "contracting_offices"

    # Identifiers
    office_code: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True, comment="AAC or office code"
    )
    fpds_office_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Names
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    abbreviation: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Parent agency
    agency_id: Mapped[int] = mapped_column(ForeignKey("agencies.id"), nullable=False)
    agency: Mapped["Agency"] = relationship(back_populates="contracting_offices")

    # Location
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(2), nullable=True)
    zip_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # Contact
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Flags
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Notes
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    awards: Mapped[list["Award"]] = relationship(back_populates="contracting_office")
    personnel: Mapped[list["Person"]] = relationship(back_populates="contracting_office")

    __table_args__ = (Index("ix_office_agency", "agency_id", "office_code"),)

    def __repr__(self) -> str:
        return f"<ContractingOffice(code={self.office_code}, name={self.name})>"
