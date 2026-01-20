"""Email service for sending summaries and alerts."""

import logging
from datetime import date, datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Optional

import aiosmtplib
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select

from config import get_settings
from src.models import Award, get_session_factory

logger = logging.getLogger(__name__)


class EmailService:
    """
    Service for sending email summaries and alerts.

    Generates and sends:
    - Daily/weekly priority target summaries
    - New opportunity alerts
    - Score change notifications
    """

    def __init__(self):
        """Initialize the email service."""
        self.settings = get_settings()
        self._session_factory = get_session_factory()

        # Initialize Jinja2 environment
        self.template_env = Environment(
            loader=FileSystemLoader("templates"),
            autoescape=select_autoescape(["html", "xml"]),
        )

    async def send_email(
        self,
        to: str,
        subject: str,
        html_body: str,
        text_body: Optional[str] = None,
    ) -> bool:
        """
        Send an email.

        Args:
            to: Recipient email address
            subject: Email subject
            html_body: HTML content
            text_body: Plain text content (optional)

        Returns:
            True if sent successfully
        """
        if not self.settings.smtp_user or not self.settings.smtp_password:
            logger.warning("SMTP credentials not configured, skipping email")
            return False

        msg = MIMEMultipart("alternative")
        msg["From"] = self.settings.email_from
        msg["To"] = to
        msg["Subject"] = subject

        # Add text part
        if text_body:
            msg.attach(MIMEText(text_body, "plain"))

        # Add HTML part
        msg.attach(MIMEText(html_body, "html"))

        try:
            await aiosmtplib.send(
                msg,
                hostname=self.settings.smtp_host,
                port=self.settings.smtp_port,
                username=self.settings.smtp_user,
                password=self.settings.smtp_password,
                start_tls=True,
            )
            logger.info(f"Email sent to {to}: {subject}")
            return True
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return False

    def generate_weekly_summary(self, top_n: int = 50) -> dict[str, Any]:
        """
        Generate weekly summary of top priority targets.

        Args:
            top_n: Number of top targets to include

        Returns:
            Summary data including awards and statistics
        """
        session = self._session_factory()

        try:
            # Get top priority awards expiring in next 24 months
            today = date.today()
            future_date = date(
                today.year + 2,
                today.month,
                min(today.day, 28),
            )

            awards = session.execute(
                select(Award)
                .where(
                    Award.pop_current_end_date >= today,
                    Award.pop_current_end_date <= future_date,
                    Award.capture_priority_score.isnot(None),
                )
                .order_by(Award.capture_priority_score.desc())
                .limit(top_n)
            ).scalars().all()

            # Build summary data
            summary = {
                "generated_at": datetime.now().isoformat(),
                "period_start": today.isoformat(),
                "period_end": future_date.isoformat(),
                "total_awards": len(awards),
                "awards": [],
                "by_agency": {},
                "by_naics": {},
                "total_value": 0,
            }

            for award in awards:
                award_data = {
                    "piid": award.piid,
                    "title": award.title[:100] if award.title else "N/A",
                    "agency": award.awarding_agency.name if award.awarding_agency else "Unknown",
                    "vendor": award.prime_vendor.legal_name if award.prime_vendor else "Unknown",
                    "naics": award.naics_code,
                    "value": float(award.total_ceiling or award.total_obligation or 0),
                    "expiry_date": award.pop_current_end_date.isoformat() if award.pop_current_end_date else "N/A",
                    "days_to_expiry": award.days_to_current_expiry,
                    "score": float(award.capture_priority_score or 0),
                    "oem_tags": [tag.oem_tag.name for tag in award.oem_tags if tag.oem_tag],
                }
                summary["awards"].append(award_data)

                # Aggregate by agency
                agency_name = award_data["agency"]
                if agency_name not in summary["by_agency"]:
                    summary["by_agency"][agency_name] = {"count": 0, "value": 0}
                summary["by_agency"][agency_name]["count"] += 1
                summary["by_agency"][agency_name]["value"] += award_data["value"]

                # Aggregate by NAICS
                naics = award.naics_code or "Unknown"
                if naics not in summary["by_naics"]:
                    summary["by_naics"][naics] = {"count": 0, "value": 0}
                summary["by_naics"][naics]["count"] += 1
                summary["by_naics"][naics]["value"] += award_data["value"]

                summary["total_value"] += award_data["value"]

            return summary

        finally:
            session.close()

    def render_weekly_summary_html(self, summary: dict[str, Any]) -> str:
        """
        Render weekly summary as HTML.

        Args:
            summary: Summary data from generate_weekly_summary

        Returns:
            HTML string
        """
        # Use inline template for simplicity
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                .header {{ background: #1a365d; color: white; padding: 20px; }}
                .content {{ padding: 20px; }}
                table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
                th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
                th {{ background: #f5f5f5; }}
                .score-high {{ color: #22543d; font-weight: bold; }}
                .score-medium {{ color: #744210; }}
                .value {{ text-align: right; }}
                .summary-box {{ background: #f7fafc; padding: 15px; margin: 10px 0; border-radius: 5px; }}
            </style>
        </head>
        <body>
            <div class="header">
                <h1>Federal Contracts Capture Targets</h1>
                <p>Weekly Summary - Generated {summary['generated_at'][:10]}</p>
            </div>
            <div class="content">
                <div class="summary-box">
                    <strong>Summary:</strong> {summary['total_awards']} priority targets |
                    Total Value: ${summary['total_value']:,.0f} |
                    Period: {summary['period_start']} to {summary['period_end']}
                </div>

                <h2>Top Priority Targets</h2>
                <table>
                    <tr>
                        <th>Score</th>
                        <th>PIID</th>
                        <th>Agency</th>
                        <th>Incumbent</th>
                        <th>Value</th>
                        <th>Days to Expiry</th>
                        <th>NAICS</th>
                        <th>OEM Tags</th>
                    </tr>
        """

        for award in summary["awards"][:25]:  # Top 25 in email
            score = award["score"]
            score_class = "score-high" if score > 0.7 else "score-medium" if score > 0.4 else ""
            oem_tags = ", ".join(award["oem_tags"][:3]) if award["oem_tags"] else "-"

            html += f"""
                    <tr>
                        <td class="{score_class}">{score:.2f}</td>
                        <td>{award['piid']}</td>
                        <td>{award['agency']}</td>
                        <td>{award['vendor'][:30]}</td>
                        <td class="value">${award['value']:,.0f}</td>
                        <td>{award['days_to_expiry'] or 'N/A'}</td>
                        <td>{award['naics'] or '-'}</td>
                        <td>{oem_tags}</td>
                    </tr>
            """

        html += """
                </table>

                <h2>By Agency</h2>
                <table>
                    <tr>
                        <th>Agency</th>
                        <th>Count</th>
                        <th>Total Value</th>
                    </tr>
        """

        for agency, data in sorted(
            summary["by_agency"].items(),
            key=lambda x: x[1]["value"],
            reverse=True,
        )[:10]:
            html += f"""
                    <tr>
                        <td>{agency}</td>
                        <td>{data['count']}</td>
                        <td class="value">${data['value']:,.0f}</td>
                    </tr>
            """

        html += """
                </table>

                <p style="color: #666; font-size: 12px;">
                    This report was generated automatically by the Federal Contracts Catalog system.
                    For questions, contact your BD team.
                </p>
            </div>
        </body>
        </html>
        """

        return html

    async def send_weekly_summary(self, to: Optional[str] = None) -> bool:
        """
        Generate and send the weekly summary email.

        Args:
            to: Recipient email (defaults to configured EMAIL_TO)

        Returns:
            True if sent successfully
        """
        to = to or self.settings.email_to

        summary = self.generate_weekly_summary()
        html = self.render_weekly_summary_html(summary)

        subject = f"Weekly Capture Targets Summary - {summary['generated_at'][:10]}"

        return await self.send_email(to=to, subject=subject, html_body=html)
