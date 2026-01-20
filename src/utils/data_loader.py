"""Data loading utilities for reference data."""

import logging
from typing import Optional

from sqlalchemy.orm import Session

from src.models import NAICSCode, PSCCode, Agency, OEMTag

logger = logging.getLogger(__name__)


# Common IT/professional services NAICS codes
DEFAULT_NAICS_CODES = [
    ("541512", "Computer Systems Design Services", "IT consulting and custom programming"),
    ("541513", "Computer Facilities Management Services", "Data center and IT operations"),
    ("541519", "Other Computer Related Services", "Disaster recovery, IT support"),
    ("541611", "Administrative Management Consulting", "Management consulting"),
    ("541690", "Other Scientific and Technical Consulting", "Technical advisory"),
    ("518210", "Data Processing, Hosting, and Related Services", "Cloud and hosting"),
    ("541330", "Engineering Services", "Systems engineering"),
    ("541511", "Custom Computer Programming Services", "Software development"),
    ("541715", "R&D in Physical, Engineering, and Life Sciences", "R&D services"),
    ("561210", "Facilities Support Services", "Integrated facility management"),
]

# Common IT services PSC codes
DEFAULT_PSC_CODES = [
    ("D302", "IT and Telecom - Systems Development", True, False),
    ("D306", "IT and Telecom - Systems Analysis", True, False),
    ("D307", "IT and Telecom - IT Strategy and Architecture", True, False),
    ("D308", "IT and Telecom - Programming", True, False),
    ("D310", "IT and Telecom - Cyber Security", True, False),
    ("D399", "IT and Telecom - Other Services", True, False),
    ("R408", "Support - Program Management/Support", True, False),
    ("R425", "Support - Engineering/Technical", True, False),
    ("R499", "Support - Other", True, False),
    ("D301", "IT and Telecom - Facility Operation and Maintenance", True, False),
]

# Major federal agencies
DEFAULT_AGENCIES = [
    ("012", "Department of Agriculture", "USDA"),
    ("013", "Department of Commerce", "DOC"),
    ("014", "Department of the Interior", "DOI"),
    ("015", "Department of Justice", "DOJ"),
    ("016", "Department of Labor", "DOL"),
    ("019", "Department of State", "DOS"),
    ("020", "Department of the Treasury", "Treasury"),
    ("021", "Department of the Army", "Army"),
    ("057", "Department of the Air Force", "Air Force"),
    ("017", "Department of the Navy", "Navy"),
    ("069", "Department of Veterans Affairs", "VA"),
    ("070", "Department of Homeland Security", "DHS"),
    ("075", "Department of Health and Human Services", "HHS"),
    ("089", "Department of Energy", "DOE"),
    ("097", "Department of Defense", "DOD"),
    ("047", "General Services Administration", "GSA"),
    ("028", "Social Security Administration", "SSA"),
    ("080", "National Aeronautics and Space Administration", "NASA"),
    ("049", "National Science Foundation", "NSF"),
]


def load_naics_codes(session: Session, target_codes: Optional[list[str]] = None) -> int:
    """
    Load NAICS reference codes into the database.

    Args:
        session: Database session
        target_codes: List of codes to mark as targets

    Returns:
        Number of codes loaded
    """
    target_set = set(target_codes or [])
    count = 0

    for code, title, description in DEFAULT_NAICS_CODES:
        existing = session.query(NAICSCode).filter(NAICSCode.code == code).first()

        if not existing:
            naics = NAICSCode(
                code=code,
                title=title,
                description=description,
                level=len(code),
                is_target_naics=code in target_set or not target_set,
            )
            session.add(naics)
            count += 1
        elif code in target_set:
            existing.is_target_naics = True

    session.commit()
    logger.info(f"Loaded {count} NAICS codes")
    return count


def load_psc_codes(session: Session, target_codes: Optional[list[str]] = None) -> int:
    """
    Load PSC reference codes into the database.

    Args:
        session: Database session
        target_codes: List of codes to mark as targets

    Returns:
        Number of codes loaded
    """
    target_set = set(target_codes or [])
    count = 0

    for code, title, is_services, is_products in DEFAULT_PSC_CODES:
        existing = session.query(PSCCode).filter(PSCCode.code == code).first()

        if not existing:
            psc = PSCCode(
                code=code,
                title=title,
                is_services=is_services,
                is_products=is_products,
                level=len(code),
                is_target_psc=code in target_set or not target_set,
            )
            session.add(psc)
            count += 1
        elif code in target_set:
            existing.is_target_psc = True

    session.commit()
    logger.info(f"Loaded {count} PSC codes")
    return count


def load_target_agencies(session: Session, target_codes: Optional[list[str]] = None) -> int:
    """
    Load agency reference data into the database.

    Args:
        session: Database session
        target_codes: List of agency codes to mark as targets

    Returns:
        Number of agencies loaded
    """
    target_set = set(target_codes or [])
    count = 0

    for code, name, abbreviation in DEFAULT_AGENCIES:
        existing = session.query(Agency).filter(Agency.agency_code == code).first()

        if not existing:
            agency = Agency(
                agency_code=code,
                name=name,
                abbreviation=abbreviation,
                toptier_code=code,
                is_toptier=True,
                is_target_agency=code in target_set or abbreviation in target_set or not target_set,
            )
            session.add(agency)
            count += 1
        elif code in target_set or abbreviation in target_set:
            existing.is_target_agency = True

    session.commit()
    logger.info(f"Loaded {count} agencies")
    return count
