"""Person model - Agency POCs, COs, CORs, program managers."""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .award import Award
    from .agency import Agency, ContractingOffice


class Person(Base):
    """
    Government personnel involved in contracting.

    Tracks COs, CORs, program managers, and other POCs from
    GovTribe, SAM.gov, and manual enrichment.
    """

    __tablename__ = "persons"

    # Identifiers
    govtribe_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, unique=True, comment="GovTribe federal people ID"
    )
    sam_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Name
    first_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    last_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    suffix: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Role and title
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    role: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, index=True, comment="CO, COR, PM, Program Lead, etc."
    )
    role_description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Contact information
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    linkedin_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Agency association
    agency_id: Mapped[Optional[int]] = mapped_column(ForeignKey("agencies.id"), nullable=True)
    agency: Mapped[Optional["Agency"]] = relationship(back_populates="personnel")
    contracting_office_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("contracting_offices.id"), nullable=True
    )
    contracting_office: Mapped[Optional["ContractingOffice"]] = relationship(
        back_populates="personnel"
    )

    # Data quality flags
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    data_source: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="Source of POC data (GovTribe, SAM, manual)"
    )

    # Notes
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    award_relationships: Mapped[list["PersonAwardRelationship"]] = relationship(
        back_populates="person", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_person_name_search", "last_name", "first_name"),
        Index("ix_person_agency_role", "agency_id", "role"),
    )

    def __repr__(self) -> str:
        return f"<Person(name={self.full_name}, role={self.role})>"


class PersonAwardRelationship(Base):
    """Links persons to awards with their specific role on that award."""

    __tablename__ = "person_award_relationships"

    person_id: Mapped[int] = mapped_column(ForeignKey("persons.id"), nullable=False)
    award_id: Mapped[int] = mapped_column(ForeignKey("awards.id"), nullable=False)
    role_on_award: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, comment="Role specific to this award"
    )
    is_primary_contact: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    person: Mapped["Person"] = relationship(back_populates="award_relationships")
    award: Mapped["Award"] = relationship(back_populates="contacts")

    __table_args__ = (UniqueConstraint("person_id", "award_id", name="uq_person_award"),)
