"""API routes for the Federal Contracts Catalog."""

from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_, or_
from sqlalchemy.orm import Session, joinedload

from config import get_settings
from src.models import (
    Award,
    Vendor,
    Person,
    Agency,
    OEMTag,
    get_session,
)
from src.services import ScoringService, LLMService

router = APIRouter()


# ============ Pydantic Models ============


class AwardSummary(BaseModel):
    """Summary view of an award for list endpoints."""

    id: int
    piid: str
    parent_piid: Optional[str] = None
    title: Optional[str] = None
    award_type: str
    agency_name: Optional[str] = None
    vendor_name: Optional[str] = None
    naics_code: Optional[str] = None
    psc_code: Optional[str] = None
    set_aside_type: Optional[str] = None
    pop_current_end_date: Optional[date] = None
    days_to_expiry: Optional[int] = None
    total_value: Optional[float] = None
    capture_priority_score: Optional[float] = None
    oem_tags: list[str] = []

    class Config:
        from_attributes = True


class AwardDetail(AwardSummary):
    """Detailed view of an award."""

    description: Optional[str] = None
    pop_start_date: Optional[date] = None
    pop_potential_end_date: Optional[date] = None
    total_obligation: Optional[float] = None
    total_ceiling: Optional[float] = None
    ceiling_utilization_pct: Optional[float] = None
    extent_competed: Optional[str] = None
    number_of_offers: Optional[int] = None
    incumbent_duration_months: Optional[int] = None
    is_recompete: bool = False
    cpars_found: bool = False
    analyst_notes: Optional[str] = None
    score_reasons: Optional[dict] = None
    contacts: list[dict] = []


class VendorSummary(BaseModel):
    """Summary view of a vendor."""

    id: int
    uei: Optional[str] = None
    legal_name: str
    state: Optional[str] = None
    is_small_business: bool = False
    socioeconomic_summary: Optional[str] = None
    total_awards_count: Optional[int] = None
    total_awards_value: Optional[float] = None

    class Config:
        from_attributes = True


class PaginatedResponse(BaseModel):
    """Paginated response wrapper."""

    items: list
    total: int
    page: int
    page_size: int
    pages: int


class CaptureBriefResponse(BaseModel):
    """Response for capture brief generation."""

    award_id: int
    piid: str
    brief: str


class QuestionResponse(BaseModel):
    """Response for question answering."""

    question: str
    answer: str


# ============ Award Endpoints ============


@router.get("/awards/expiring", response_model=PaginatedResponse)
def get_expiring_awards(
    months: int = Query(24, ge=1, le=60, description="Months ahead to search"),
    min_value: Optional[float] = Query(None, description="Minimum contract value"),
    naics: Optional[str] = Query(None, description="NAICS code filter"),
    psc: Optional[str] = Query(None, description="PSC code filter"),
    agency: Optional[str] = Query(None, description="Agency name/code filter"),
    oem: Optional[str] = Query(None, description="OEM tag filter"),
    set_aside: Optional[str] = Query(None, description="Set-aside type filter"),
    min_score: Optional[float] = Query(None, ge=0, le=1, description="Minimum priority score"),
    sort_by: str = Query("score", description="Sort field: score, expiry, value"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
):
    """
    Get contracts expiring within the specified time window.

    Returns prioritized list of expiring contracts with optional filters.
    """
    settings = get_settings()
    today = date.today()

    # Calculate end date
    end_date = date(
        today.year + (today.month + months - 1) // 12,
        (today.month + months - 1) % 12 + 1,
        1,
    )

    # Build query
    query = (
        select(Award)
        .options(
            joinedload(Award.awarding_agency),
            joinedload(Award.prime_vendor),
            joinedload(Award.oem_tags),
        )
        .where(
            Award.pop_current_end_date >= today,
            Award.pop_current_end_date <= end_date,
        )
    )

    # Apply filters
    if min_value:
        query = query.where(
            or_(Award.total_ceiling >= min_value, Award.total_obligation >= min_value)
        )

    if naics:
        query = query.where(Award.naics_code == naics)

    if psc:
        query = query.where(Award.psc_code == psc)

    if agency:
        query = query.join(Award.awarding_agency).where(
            or_(Agency.name.ilike(f"%{agency}%"), Agency.abbreviation.ilike(f"%{agency}%"))
        )

    if set_aside:
        query = query.where(Award.set_aside_type.ilike(f"%{set_aside}%"))

    if min_score:
        query = query.where(Award.capture_priority_score >= Decimal(str(min_score)))

    # OEM filter requires join
    if oem:
        query = query.join(Award.oem_tags).join(OEMTag).where(OEMTag.name.ilike(f"%{oem}%"))

    # Sorting
    if sort_by == "score":
        query = query.order_by(Award.capture_priority_score.desc().nullslast())
    elif sort_by == "expiry":
        query = query.order_by(Award.pop_current_end_date.asc())
    elif sort_by == "value":
        query = query.order_by(Award.total_ceiling.desc().nullslast())

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total = session.execute(count_query).scalar() or 0

    # Apply pagination
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size)

    awards = session.execute(query).unique().scalars().all()

    # Transform to response
    items = []
    for award in awards:
        items.append(
            AwardSummary(
                id=award.id,
                piid=award.piid,
                parent_piid=award.parent_piid,
                title=award.title,
                award_type=award.award_type,
                agency_name=award.awarding_agency.name if award.awarding_agency else None,
                vendor_name=award.prime_vendor.legal_name if award.prime_vendor else None,
                naics_code=award.naics_code,
                psc_code=award.psc_code,
                set_aside_type=award.set_aside_type,
                pop_current_end_date=award.pop_current_end_date,
                days_to_expiry=award.days_to_current_expiry,
                total_value=float(award.total_ceiling or award.total_obligation or 0),
                capture_priority_score=(
                    float(award.capture_priority_score) if award.capture_priority_score else None
                ),
                oem_tags=[tag.oem_tag.name for tag in award.oem_tags if tag.oem_tag],
            )
        )

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
    )


@router.get("/awards/{award_id}", response_model=AwardDetail)
def get_award_detail(award_id: int, session: Session = Depends(get_session)):
    """Get detailed information for a specific award."""
    award = session.execute(
        select(Award)
        .options(
            joinedload(Award.awarding_agency),
            joinedload(Award.prime_vendor),
            joinedload(Award.oem_tags),
            joinedload(Award.contacts),
        )
        .where(Award.id == award_id)
    ).unique().scalar_one_or_none()

    if not award:
        raise HTTPException(status_code=404, detail="Award not found")

    import json

    return AwardDetail(
        id=award.id,
        piid=award.piid,
        parent_piid=award.parent_piid,
        title=award.title,
        description=award.description,
        award_type=award.award_type,
        agency_name=award.awarding_agency.name if award.awarding_agency else None,
        vendor_name=award.prime_vendor.legal_name if award.prime_vendor else None,
        naics_code=award.naics_code,
        psc_code=award.psc_code,
        set_aside_type=award.set_aside_type,
        pop_start_date=award.pop_start_date,
        pop_current_end_date=award.pop_current_end_date,
        pop_potential_end_date=award.pop_potential_end_date,
        days_to_expiry=award.days_to_current_expiry,
        total_value=float(award.total_ceiling or award.total_obligation or 0),
        total_obligation=float(award.total_obligation) if award.total_obligation else None,
        total_ceiling=float(award.total_ceiling) if award.total_ceiling else None,
        ceiling_utilization_pct=award.ceiling_utilization_pct,
        capture_priority_score=(
            float(award.capture_priority_score) if award.capture_priority_score else None
        ),
        extent_competed=award.extent_competed_description or award.extent_competed,
        number_of_offers=award.number_of_offers,
        incumbent_duration_months=award.incumbent_duration_months,
        is_recompete=award.is_recompete,
        cpars_found=award.cpars_found,
        analyst_notes=award.analyst_notes,
        score_reasons=json.loads(award.score_reason_codes) if award.score_reason_codes else None,
        oem_tags=[tag.oem_tag.name for tag in award.oem_tags if tag.oem_tag],
        contacts=[
            {
                "name": rel.person.full_name,
                "role": rel.role_on_award or rel.person.role,
                "email": rel.person.email,
            }
            for rel in award.contacts
        ],
    )


@router.get("/awards/prioritized-targets", response_model=list[AwardSummary])
def get_prioritized_targets(
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session),
):
    """
    Get top prioritized capture targets.

    Returns the highest-scored expiring contracts for immediate BD attention.
    """
    today = date.today()

    awards = session.execute(
        select(Award)
        .options(
            joinedload(Award.awarding_agency),
            joinedload(Award.prime_vendor),
            joinedload(Award.oem_tags),
        )
        .where(
            Award.pop_current_end_date >= today,
            Award.capture_priority_score.isnot(None),
        )
        .order_by(Award.capture_priority_score.desc())
        .limit(limit)
    ).unique().scalars().all()

    return [
        AwardSummary(
            id=award.id,
            piid=award.piid,
            parent_piid=award.parent_piid,
            title=award.title,
            award_type=award.award_type,
            agency_name=award.awarding_agency.name if award.awarding_agency else None,
            vendor_name=award.prime_vendor.legal_name if award.prime_vendor else None,
            naics_code=award.naics_code,
            psc_code=award.psc_code,
            set_aside_type=award.set_aside_type,
            pop_current_end_date=award.pop_current_end_date,
            days_to_expiry=award.days_to_current_expiry,
            total_value=float(award.total_ceiling or award.total_obligation or 0),
            capture_priority_score=(
                float(award.capture_priority_score) if award.capture_priority_score else None
            ),
            oem_tags=[tag.oem_tag.name for tag in award.oem_tags if tag.oem_tag],
        )
        for award in awards
    ]


# ============ Vendor Endpoints ============


@router.get("/vendors/{uei}/portfolio")
def get_vendor_portfolio(uei: str, session: Session = Depends(get_session)):
    """
    Get a vendor's contract portfolio.

    Returns the vendor profile and their active/expiring contracts.
    """
    vendor = session.execute(
        select(Vendor).where(Vendor.uei == uei)
    ).scalar_one_or_none()

    if not vendor:
        raise HTTPException(status_code=404, detail="Vendor not found")

    # Get vendor's awards
    awards = session.execute(
        select(Award)
        .where(Award.prime_vendor_id == vendor.id)
        .order_by(Award.pop_current_end_date.desc())
        .limit(100)
    ).scalars().all()

    return {
        "vendor": VendorSummary(
            id=vendor.id,
            uei=vendor.uei,
            legal_name=vendor.legal_name,
            state=vendor.state,
            is_small_business=vendor.is_small_business,
            socioeconomic_summary=vendor.socioeconomic_summary,
            total_awards_count=vendor.total_awards_count,
            total_awards_value=float(vendor.total_awards_value) if vendor.total_awards_value else None,
        ),
        "awards": [
            {
                "piid": a.piid,
                "title": a.title,
                "agency": a.awarding_agency.name if a.awarding_agency else None,
                "value": float(a.total_ceiling or a.total_obligation or 0),
                "pop_end": a.pop_current_end_date.isoformat() if a.pop_current_end_date else None,
            }
            for a in awards
        ],
    }


# ============ AI/LLM Endpoints ============


@router.get("/awards/{award_id}/capture-brief", response_model=CaptureBriefResponse)
def generate_capture_brief(
    award_id: int,
    session: Session = Depends(get_session),
):
    """
    Generate an AI-powered capture brief for an award.

    Uses Claude to analyze the award and produce actionable BD intelligence.
    """
    award = session.execute(
        select(Award)
        .options(
            joinedload(Award.awarding_agency),
            joinedload(Award.prime_vendor),
            joinedload(Award.oem_tags),
            joinedload(Award.contacts),
        )
        .where(Award.id == award_id)
    ).unique().scalar_one_or_none()

    if not award:
        raise HTTPException(status_code=404, detail="Award not found")

    try:
        llm_service = LLMService()
        brief = llm_service.generate_capture_brief(award)

        return CaptureBriefResponse(
            award_id=award.id,
            piid=award.piid,
            brief=brief,
        )
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/ask", response_model=QuestionResponse)
def ask_question(
    question: str = Query(..., min_length=10, description="Question about contracts"),
):
    """
    Ask a natural language question about the contract data.

    Examples:
    - "Show me NOAA cyber/ICAM recompetes in FY27 with CyberArk in the stack"
    - "What are the largest expiring DHS contracts?"
    - "Which vendors have the most expiring small business set-asides?"
    """
    try:
        llm_service = LLMService()
        answer = llm_service.answer_question(question)

        return QuestionResponse(question=question, answer=answer)
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e))


# ============ Admin/Utility Endpoints ============


@router.post("/admin/rescore")
def trigger_rescore(session: Session = Depends(get_session)):
    """Trigger a full rescoring of all awards."""
    service = ScoringService()
    result = service.score_all_awards()
    return result


@router.get("/stats")
def get_system_stats(session: Session = Depends(get_session)):
    """Get system statistics."""
    today = date.today()

    total_awards = session.execute(select(func.count(Award.id))).scalar() or 0
    expiring_awards = session.execute(
        select(func.count(Award.id)).where(
            Award.pop_current_end_date >= today,
            Award.pop_current_end_date <= date(today.year + 2, today.month, today.day),
        )
    ).scalar() or 0
    scored_awards = session.execute(
        select(func.count(Award.id)).where(Award.capture_priority_score.isnot(None))
    ).scalar() or 0
    total_vendors = session.execute(select(func.count(Vendor.id))).scalar() or 0
    total_agencies = session.execute(select(func.count(Agency.id))).scalar() or 0

    return {
        "total_awards": total_awards,
        "expiring_awards_24mo": expiring_awards,
        "scored_awards": scored_awards,
        "total_vendors": total_vendors,
        "total_agencies": total_agencies,
    }
