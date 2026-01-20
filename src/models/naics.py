"""NAICS and PSC code reference tables."""

from typing import Optional

from sqlalchemy import Boolean, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class NAICSCode(Base):
    """
    NAICS (North American Industry Classification System) code reference.

    Used for filtering and classifying contracts by industry.
    """

    __tablename__ = "naics_codes"

    # Code and hierarchy
    code: Mapped[str] = mapped_column(
        String(10), nullable=False, unique=True, index=True, comment="NAICS code (2-6 digits)"
    )
    parent_code: Mapped[Optional[str]] = mapped_column(
        String(10), nullable=True, comment="Parent NAICS code"
    )
    level: Mapped[int] = mapped_column(
        nullable=False, default=6, comment="Hierarchy level (2, 3, 4, 5, or 6 digits)"
    )

    # Description
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Small business size standards
    size_standard_type: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="Revenue or employees"
    )
    size_standard_value: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, comment="Threshold value"
    )

    # Target flags
    is_target_naics: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True, comment="Flag for NAICS you target"
    )
    priority: Mapped[Optional[int]] = mapped_column(nullable=True, comment="Priority tier")

    # Notes
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<NAICSCode(code={self.code}, title={self.title[:50]})>"


class PSCCode(Base):
    """
    PSC (Product Service Code) reference table.

    Used for filtering and classifying contracts by type of product/service.
    """

    __tablename__ = "psc_codes"

    # Code and hierarchy
    code: Mapped[str] = mapped_column(
        String(10), nullable=False, unique=True, index=True, comment="PSC code"
    )
    parent_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    level: Mapped[int] = mapped_column(nullable=False, default=4, comment="Code hierarchy level")

    # Description
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Classification
    psc_group: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, index=True, comment="PSC group (R&D, Services, Products)"
    )
    is_services: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_products: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_r_and_d: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Target flags
    is_target_psc: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True, comment="Flag for PSCs you target"
    )
    priority: Mapped[Optional[int]] = mapped_column(nullable=True)

    # Notes
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (Index("ix_psc_group_target", "psc_group", "is_target_psc"),)

    def __repr__(self) -> str:
        return f"<PSCCode(code={self.code}, title={self.title[:50]})>"
