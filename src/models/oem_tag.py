"""OEM Tag model - Technology/vendor tags for filtering."""

from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .award import AwardOEMTag
    from .vendor import VendorOEMRelationship


class OEMTag(Base):
    """
    OEM/Technology tag for identifying tech stacks in contracts.

    Used to filter and prioritize contracts based on technology alignment
    (e.g., CyberArk, SailPoint, AWS, ServiceNow).
    """

    __tablename__ = "oem_tags"

    # Name and category
    name: Mapped[str] = mapped_column(
        String(100), nullable=False, unique=True, index=True, comment="OEM/Technology name"
    )
    display_name: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, comment="Display-friendly name"
    )
    category: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, index=True, comment="Category (IAM, Cloud, Security, etc.)"
    )
    subcategory: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Keywords for matching
    keywords: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="Comma-separated keywords for text matching"
    )
    regex_patterns: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="JSON array of regex patterns for advanced matching"
    )
    product_identifiers: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True, comment="Product names/SKUs to match"
    )

    # Flags
    is_target_oem: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, index=True, comment="Flag for OEMs you partner with"
    )
    is_competitor_oem: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, comment="Flag for competitor technologies"
    )
    priority: Mapped[Optional[int]] = mapped_column(
        nullable=True, comment="Priority for filtering/scoring"
    )

    # Notes
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    award_associations: Mapped[list["AwardOEMTag"]] = relationship(back_populates="oem_tag")
    vendor_relationships: Mapped[list["VendorOEMRelationship"]] = relationship(
        back_populates="oem_tag"
    )

    __table_args__ = (Index("ix_oem_category_target", "category", "is_target_oem"),)

    def __repr__(self) -> str:
        return f"<OEMTag(name={self.name}, category={self.category})>"

    @property
    def keyword_list(self) -> list[str]:
        """Return keywords as a list."""
        if self.keywords:
            return [kw.strip() for kw in self.keywords.split(",") if kw.strip()]
        return []
