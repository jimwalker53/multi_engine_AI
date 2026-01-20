"""LLM service for AI-powered analysis and briefs."""

import json
import logging
from datetime import date
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import get_settings
from src.models import Award, get_session_factory

logger = logging.getLogger(__name__)


class LLMService:
    """
    Service for LLM-powered analysis and question answering.

    Uses Claude (via Anthropic API) for:
    - Generating capture briefs
    - Answering ad-hoc questions about the data
    - Producing analyst notes
    """

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the LLM service.

        Args:
            api_key: Anthropic API key (defaults to settings)
        """
        self.settings = get_settings()
        self.api_key = api_key or self.settings.anthropic_api_key
        self._session_factory = get_session_factory()
        self._client = None

    @property
    def client(self):
        """Get Anthropic client (lazy initialization)."""
        if self._client is None:
            if not self.api_key:
                raise ValueError("Anthropic API key is required")

            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                raise ImportError("anthropic package is required for LLM features")

        return self._client

    def generate_capture_brief(self, award: Award) -> str:
        """
        Generate a capture brief for an award.

        Args:
            award: Award to analyze

        Returns:
            Markdown-formatted capture brief
        """
        # Build context for the LLM
        context = self._build_award_context(award)

        prompt = f"""You are a federal government business development analyst. Generate a concise capture brief for the following contract opportunity. Focus on actionable intelligence for the BD team.

CONTRACT DATA:
{json.dumps(context, indent=2)}

Generate a brief with these sections:
1. **Executive Summary** (2-3 sentences)
2. **Opportunity Overview** (key facts)
3. **Incumbent Analysis** (strengths/weaknesses, duration)
4. **Competitive Landscape** (competition history, barriers to entry)
5. **Technology Stack** (identified OEMs/technologies)
6. **Capture Considerations** (risks, differentiators needed, timing)
7. **Recommended Next Steps** (3-5 specific actions)

Keep the brief under 500 words. Use bullet points where appropriate."""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=1500,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.content[0].text
        except Exception as e:
            logger.error(f"Error generating capture brief: {e}")
            return f"Error generating brief: {str(e)}"

    def answer_question(self, question: str, context_limit: int = 20) -> str:
        """
        Answer an ad-hoc question about the contract data.

        Args:
            question: User's question
            context_limit: Max number of awards to include in context

        Returns:
            Answer from the LLM
        """
        # Fetch relevant context based on the question
        context = self._get_relevant_context(question, context_limit)

        prompt = f"""You are a federal government contracts analyst assistant. Answer the following question based on the contract database context provided.

QUESTION: {question}

CONTRACT DATABASE CONTEXT:
{json.dumps(context, indent=2)}

Provide a clear, concise answer. If you need to reference specific contracts, use their PIIDs. If the data doesn't contain enough information to fully answer, say so and explain what additional data would be needed."""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=2000,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.content[0].text
        except Exception as e:
            logger.error(f"Error answering question: {e}")
            return f"Error processing question: {str(e)}"

    def generate_analyst_note(self, award: Award) -> str:
        """
        Generate a short analyst note for an award.

        Args:
            award: Award to analyze

        Returns:
            Brief analyst note (1-2 paragraphs)
        """
        context = self._build_award_context(award)

        prompt = f"""As a federal BD analyst, write a brief (2-3 sentence) analyst note for this contract opportunity. Focus on the most important capture consideration.

CONTRACT: {json.dumps(context, indent=2)}

Write only the note, no headers or formatting."""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=200,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.content[0].text
        except Exception as e:
            logger.error(f"Error generating analyst note: {e}")
            return ""

    def _build_award_context(self, award: Award) -> dict[str, Any]:
        """Build context dictionary for an award."""
        context = {
            "piid": award.piid,
            "title": award.title,
            "description": award.description[:1000] if award.description else None,
            "award_type": award.award_type_description or award.award_type,
            "agency": award.awarding_agency.name if award.awarding_agency else None,
            "contracting_office": (
                award.contracting_office.name if award.contracting_office else None
            ),
            "incumbent": award.prime_vendor.legal_name if award.prime_vendor else None,
            "incumbent_socioeconomic": (
                award.prime_vendor.socioeconomic_summary if award.prime_vendor else None
            ),
            "naics_code": award.naics_code,
            "naics_description": award.naics_description,
            "psc_code": award.psc_code,
            "set_aside": award.set_aside_description or award.set_aside_type,
            "pop_start": award.pop_start_date.isoformat() if award.pop_start_date else None,
            "pop_current_end": (
                award.pop_current_end_date.isoformat() if award.pop_current_end_date else None
            ),
            "pop_potential_end": (
                award.pop_potential_end_date.isoformat() if award.pop_potential_end_date else None
            ),
            "days_to_expiry": award.days_to_current_expiry,
            "total_value": float(award.total_ceiling or 0),
            "total_obligated": float(award.total_obligation or 0),
            "ceiling_utilization_pct": award.ceiling_utilization_pct,
            "competition": {
                "extent_competed": award.extent_competed_description,
                "number_of_offers": award.number_of_offers,
                "is_competed": award.is_competed,
            },
            "incumbent_duration_months": award.incumbent_duration_months,
            "is_recompete": award.is_recompete,
            "oem_tags": [tag.oem_tag.name for tag in award.oem_tags if tag.oem_tag],
            "capture_priority_score": float(award.capture_priority_score or 0),
            "pocs": [
                {
                    "name": rel.person.full_name,
                    "role": rel.role_on_award or rel.person.role,
                    "email": rel.person.email,
                }
                for rel in award.contacts[:5]
            ],
        }
        return context

    def _get_relevant_context(self, question: str, limit: int) -> dict[str, Any]:
        """
        Get relevant contract data based on the question.

        Uses simple keyword matching for now; could be enhanced
        with embeddings/semantic search.
        """
        session = self._session_factory()

        try:
            # Extract potential filters from the question
            question_lower = question.lower()

            # Base query
            query = select(Award).where(
                Award.pop_current_end_date >= date.today()
            )

            # Add filters based on question content
            # Look for agency mentions
            agency_keywords = ["noaa", "dhs", "dod", "va", "hhs", "treasury", "doj"]
            for kw in agency_keywords:
                if kw in question_lower:
                    query = query.join(Award.awarding_agency).where(
                        Award.awarding_agency.has(name=kw.upper())
                    )
                    break

            # Look for technology mentions
            tech_keywords = ["cyber", "icam", "iam", "cloud", "aws", "azure"]
            tech_filter = None
            for kw in tech_keywords:
                if kw in question_lower:
                    tech_filter = kw
                    break

            # Look for fiscal year mentions
            import re
            fy_match = re.search(r"fy\s*(\d{2,4})", question_lower)
            if fy_match:
                year = int(fy_match.group(1))
                if year < 100:
                    year += 2000
                # FY ends in September
                query = query.where(
                    Award.pop_current_end_date >= date(year - 1, 10, 1),
                    Award.pop_current_end_date <= date(year, 9, 30),
                )

            # Execute query
            awards = session.execute(
                query.order_by(Award.capture_priority_score.desc()).limit(limit)
            ).scalars().all()

            # Filter by tech if needed
            if tech_filter:
                filtered_awards = []
                for award in awards:
                    text = f"{award.title or ''} {award.description or ''}".lower()
                    if tech_filter in text:
                        filtered_awards.append(award)
                awards = filtered_awards[:limit]

            # Build context
            context = {
                "query": question,
                "result_count": len(awards),
                "awards": [self._build_award_context(a) for a in awards],
            }

            return context

        finally:
            session.close()

    def batch_generate_notes(self, batch_size: int = 50) -> dict[str, Any]:
        """
        Generate analyst notes for awards missing them.

        Args:
            batch_size: Number of awards to process

        Returns:
            Statistics about the generation run
        """
        stats = {
            "processed": 0,
            "generated": 0,
            "errors": [],
        }

        session = self._session_factory()

        try:
            awards = session.execute(
                select(Award)
                .where(
                    Award.analyst_notes.is_(None),
                    Award.capture_priority_score > 0.5,
                )
                .order_by(Award.capture_priority_score.desc())
                .limit(batch_size)
            ).scalars().all()

            for award in awards:
                stats["processed"] += 1
                try:
                    note = self.generate_analyst_note(award)
                    if note:
                        award.analyst_notes = f"[AI] {note}"
                        stats["generated"] += 1
                except Exception as e:
                    stats["errors"].append(f"{award.piid}: {str(e)[:100]}")

            session.commit()

        finally:
            session.close()

        return stats
