"""OEM/Technology tagging service."""

import json
import logging
import re
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models import Award, AwardOEMTag, OEMTag, get_session_factory

logger = logging.getLogger(__name__)


class OEMTaggerService:
    """
    Service for tagging awards with OEM/technology identifiers.

    Scans award descriptions and metadata to identify technology
    stack components (e.g., CyberArk, SailPoint, AWS).
    """

    # Default OEM configurations with keywords
    DEFAULT_OEM_CONFIGS = [
        {
            "name": "CyberArk",
            "category": "IAM",
            "keywords": ["cyberark", "privileged access", "pam", "conjur", "endpoint privilege"],
        },
        {
            "name": "SailPoint",
            "category": "IAM",
            "keywords": ["sailpoint", "identitynow", "identity governance", "iga"],
        },
        {
            "name": "Okta",
            "category": "IAM",
            "keywords": ["okta", "identity cloud", "workforce identity"],
        },
        {
            "name": "Ping Identity",
            "category": "IAM",
            "keywords": ["ping identity", "pingfederate", "pingone", "pingaccess"],
        },
        {
            "name": "AWS",
            "category": "Cloud",
            "keywords": ["amazon web services", "aws", "ec2", "s3", "lambda", "cloudformation"],
        },
        {
            "name": "Azure",
            "category": "Cloud",
            "keywords": ["microsoft azure", "azure cloud", "azure ad", "azure devops"],
        },
        {
            "name": "GCP",
            "category": "Cloud",
            "keywords": ["google cloud", "gcp", "bigquery", "cloud run"],
        },
        {
            "name": "ServiceNow",
            "category": "ITSM",
            "keywords": ["servicenow", "service-now", "itsm", "itom", "itbm"],
        },
        {
            "name": "Splunk",
            "category": "Security",
            "keywords": ["splunk", "siem", "security information", "phantom"],
        },
        {
            "name": "Palo Alto",
            "category": "Security",
            "keywords": ["palo alto", "prisma", "cortex", "pan-os", "panorama"],
        },
        {
            "name": "CrowdStrike",
            "category": "Security",
            "keywords": ["crowdstrike", "falcon", "endpoint detection", "edr"],
        },
        {
            "name": "Tenable",
            "category": "Security",
            "keywords": ["tenable", "nessus", "vulnerability management", "tenable.io"],
        },
        {
            "name": "Tanium",
            "category": "Security",
            "keywords": ["tanium", "endpoint management", "real-time visibility"],
        },
        {
            "name": "VMware",
            "category": "Infrastructure",
            "keywords": ["vmware", "vsphere", "vsan", "nsx", "horizon"],
        },
        {
            "name": "Red Hat",
            "category": "Infrastructure",
            "keywords": ["red hat", "rhel", "openshift", "ansible", "jboss"],
        },
        {
            "name": "Salesforce",
            "category": "CRM",
            "keywords": ["salesforce", "sfdc", "force.com", "sales cloud"],
        },
        {
            "name": "Microsoft 365",
            "category": "Productivity",
            "keywords": ["microsoft 365", "office 365", "m365", "o365", "teams", "sharepoint"],
        },
    ]

    def __init__(self):
        """Initialize the tagger service."""
        self._session_factory = get_session_factory()
        self._oem_patterns: dict[int, list[re.Pattern]] = {}

    def ensure_oem_tags_exist(self, session: Session) -> None:
        """
        Ensure default OEM tags exist in the database.

        Args:
            session: Database session
        """
        for config in self.DEFAULT_OEM_CONFIGS:
            existing = session.execute(
                select(OEMTag).where(OEMTag.name == config["name"])
            ).scalar_one_or_none()

            if not existing:
                tag = OEMTag(
                    name=config["name"],
                    display_name=config["name"],
                    category=config["category"],
                    keywords=",".join(config["keywords"]),
                    is_target_oem=True,
                )
                session.add(tag)
                logger.info(f"Created OEM tag: {config['name']}")

        session.commit()

    def get_oem_patterns(self, session: Session) -> dict[int, list[re.Pattern]]:
        """
        Get compiled regex patterns for all OEM tags.

        Args:
            session: Database session

        Returns:
            Dict mapping OEM tag ID to list of patterns
        """
        if self._oem_patterns:
            return self._oem_patterns

        tags = session.execute(select(OEMTag)).scalars().all()

        for tag in tags:
            patterns = []

            # Build patterns from keywords
            if tag.keywords:
                for keyword in tag.keyword_list:
                    # Word boundary matching, case insensitive
                    pattern = re.compile(
                        rf"\b{re.escape(keyword)}\b",
                        re.IGNORECASE,
                    )
                    patterns.append(pattern)

            # Add any custom regex patterns
            if tag.regex_patterns:
                try:
                    custom_patterns = json.loads(tag.regex_patterns)
                    for pat_str in custom_patterns:
                        patterns.append(re.compile(pat_str, re.IGNORECASE))
                except (json.JSONDecodeError, re.error):
                    logger.warning(f"Invalid regex patterns for OEM tag {tag.name}")

            self._oem_patterns[tag.id] = patterns

        return self._oem_patterns

    def tag_award(
        self,
        session: Session,
        award: Award,
        min_confidence: float = 0.5,
    ) -> list[AwardOEMTag]:
        """
        Tag an award with matching OEM technologies.

        Args:
            session: Database session
            award: Award to tag
            min_confidence: Minimum confidence threshold

        Returns:
            List of created AwardOEMTag associations
        """
        patterns = self.get_oem_patterns(session)
        created_tags = []

        # Combine text fields for scanning
        searchable_text = " ".join(filter(None, [
            award.title,
            award.description,
            award.naics_description,
            award.psc_description,
        ])).lower()

        if not searchable_text.strip():
            return []

        for oem_tag_id, tag_patterns in patterns.items():
            matches = []

            for pattern in tag_patterns:
                found = pattern.findall(searchable_text)
                if found:
                    matches.extend(found)

            if matches:
                # Calculate confidence based on number and quality of matches
                confidence = min(1.0, len(matches) * 0.2 + 0.3)

                if confidence >= min_confidence:
                    # Check if tag already exists
                    existing = session.execute(
                        select(AwardOEMTag).where(
                            AwardOEMTag.award_id == award.id,
                            AwardOEMTag.oem_tag_id == oem_tag_id,
                        )
                    ).scalar_one_or_none()

                    if not existing:
                        tag_assoc = AwardOEMTag(
                            award_id=award.id,
                            oem_tag_id=oem_tag_id,
                            confidence=Decimal(str(round(confidence, 2))),
                            source="description_scan",
                            matched_text=", ".join(set(matches[:5])),
                        )
                        session.add(tag_assoc)
                        created_tags.append(tag_assoc)

        return created_tags

    def tag_all_awards(self, batch_size: int = 100) -> dict[str, Any]:
        """
        Tag all untagged awards in the database.

        Args:
            batch_size: Number of awards to process per batch

        Returns:
            Statistics about the tagging run
        """
        stats = {
            "awards_processed": 0,
            "tags_created": 0,
            "errors": [],
        }

        session = self._session_factory()

        try:
            # Ensure OEM tags exist
            self.ensure_oem_tags_exist(session)

            offset = 0

            while True:
                # Get awards without OEM tags
                awards = session.execute(
                    select(Award)
                    .outerjoin(AwardOEMTag)
                    .where(AwardOEMTag.id.is_(None))
                    .offset(offset)
                    .limit(batch_size)
                ).scalars().all()

                if not awards:
                    break

                for award in awards:
                    try:
                        tags = self.tag_award(session, award)
                        stats["awards_processed"] += 1
                        stats["tags_created"] += len(tags)
                    except Exception as e:
                        logger.error(f"Error tagging award {award.piid}: {e}")
                        stats["errors"].append(f"{award.piid}: {str(e)[:100]}")

                session.commit()
                offset += batch_size
                logger.info(f"Processed {stats['awards_processed']} awards")

        finally:
            session.close()

        return stats
