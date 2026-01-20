"""CLI for the Federal Contracts Catalog."""

import asyncio
import json
import logging
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

from config import get_settings

app = typer.Typer(
    name="fcc",
    help="Federal Contracts Catalog - CLI for managing federal contract data",
)
console = Console()


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", help="Host to bind to"),
    port: int = typer.Option(8000, help="Port to bind to"),
    reload: bool = typer.Option(False, help="Enable auto-reload for development"),
):
    """Start the API server."""
    import uvicorn
    from src.api import create_app

    console.print(f"[bold green]Starting Federal Contracts Catalog API[/bold green]")
    console.print(f"Server: http://{host}:{port}")
    console.print(f"API Docs: http://{host}:{port}/api/docs")

    uvicorn.run(
        "src.api:create_app",
        host=host,
        port=port,
        reload=reload,
        factory=True,
    )


@app.command()
def init_db():
    """Initialize the database schema."""
    from src.models import init_db as _init_db

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task(description="Initializing database...", total=None)
        _init_db()

    console.print("[bold green]Database initialized successfully[/bold green]")


@app.command()
def sync(
    source: str = typer.Argument(..., help="Data source: usaspending, sam, govtribe, all"),
    max_records: Optional[int] = typer.Option(None, help="Max records to process"),
):
    """Run data synchronization from external sources."""
    from src.workers import USASpendingSyncWorker, SAMSyncWorker, GovTribeSyncWorker

    settings = get_settings()

    sources_to_run = []
    if source == "all":
        sources_to_run = ["usaspending", "sam", "govtribe"]
    else:
        sources_to_run = [source]

    for src in sources_to_run:
        console.print(f"\n[bold blue]Starting {src} sync...[/bold blue]")

        try:
            if src == "usaspending":
                worker = USASpendingSyncWorker(max_records=max_records)
            elif src == "sam":
                if not settings.sam_gov_api_key:
                    console.print("[yellow]Skipping SAM - no API key configured[/yellow]")
                    continue
                worker = SAMSyncWorker(max_records=max_records)
            elif src == "govtribe":
                if not settings.govtribe_api_key:
                    console.print("[yellow]Skipping GovTribe - no API key configured[/yellow]")
                    continue
                worker = GovTribeSyncWorker(max_records=max_records)
            else:
                console.print(f"[red]Unknown source: {src}[/red]")
                continue

            result = worker.run()

            console.print(f"[green]Completed {src} sync[/green]")
            console.print(f"  Records processed: {result.get('records_processed', 0)}")
            console.print(f"  Records created: {result.get('records_created', 0)}")
            console.print(f"  Records updated: {result.get('records_updated', 0)}")
            if result.get("errors"):
                console.print(f"  [yellow]Errors: {len(result['errors'])}[/yellow]")

        except Exception as e:
            console.print(f"[red]Error running {src} sync: {e}[/red]")


@app.command()
def score(
    batch_size: int = typer.Option(100, help="Batch size for scoring"),
):
    """Run capture priority scoring on all awards."""
    from src.services import ScoringService

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task(description="Scoring awards...", total=None)

        service = ScoringService()
        result = service.score_all_awards(batch_size=batch_size)

    console.print("[bold green]Scoring completed[/bold green]")
    console.print(f"  Awards scored: {result.get('awards_scored', 0)}")
    if result.get("errors"):
        console.print(f"  [yellow]Errors: {len(result['errors'])}[/yellow]")


@app.command()
def tag_oems(
    batch_size: int = typer.Option(100, help="Batch size for tagging"),
):
    """Run OEM/technology tagging on awards."""
    from src.services import OEMTaggerService

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task(description="Tagging awards with OEMs...", total=None)

        service = OEMTaggerService()
        result = service.tag_all_awards(batch_size=batch_size)

    console.print("[bold green]OEM tagging completed[/bold green]")
    console.print(f"  Awards processed: {result.get('awards_processed', 0)}")
    console.print(f"  Tags created: {result.get('tags_created', 0)}")


@app.command()
def send_summary(
    to: Optional[str] = typer.Option(None, help="Email recipient (defaults to config)"),
):
    """Generate and send the weekly summary email."""
    from src.services import EmailService

    service = EmailService()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task(description="Generating and sending summary...", total=None)

        success = asyncio.run(service.send_weekly_summary(to=to))

    if success:
        console.print("[bold green]Summary email sent successfully[/bold green]")
    else:
        console.print("[yellow]Email not sent - check SMTP configuration[/yellow]")


@app.command()
def ask(
    question: str = typer.Argument(..., help="Question about the contract data"),
):
    """Ask a natural language question about the contract data."""
    from src.services import LLMService

    settings = get_settings()

    if not settings.anthropic_api_key:
        console.print("[red]ANTHROPIC_API_KEY not configured[/red]")
        raise typer.Exit(1)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task(description="Thinking...", total=None)

        service = LLMService()
        answer = service.answer_question(question)

    console.print("\n[bold]Answer:[/bold]")
    console.print(answer)


@app.command()
def brief(
    award_id: int = typer.Argument(..., help="Award ID to generate brief for"),
):
    """Generate an AI-powered capture brief for an award."""
    from src.services import LLMService
    from src.models import Award, get_session_factory
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    settings = get_settings()

    if not settings.anthropic_api_key:
        console.print("[red]ANTHROPIC_API_KEY not configured[/red]")
        raise typer.Exit(1)

    session = get_session_factory()()

    try:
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
            console.print(f"[red]Award not found: {award_id}[/red]")
            raise typer.Exit(1)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            progress.add_task(description="Generating capture brief...", total=None)

            service = LLMService()
            brief = service.generate_capture_brief(award)

        console.print(f"\n[bold]Capture Brief - {award.piid}[/bold]")
        console.print("-" * 60)
        console.print(brief)

    finally:
        session.close()


@app.command()
def list_awards(
    months: int = typer.Option(24, help="Expiry window in months"),
    limit: int = typer.Option(20, help="Number of results"),
    naics: Optional[str] = typer.Option(None, help="NAICS code filter"),
    min_score: Optional[float] = typer.Option(None, help="Minimum priority score"),
):
    """List top priority expiring contracts."""
    from datetime import date
    from decimal import Decimal
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload
    from src.models import Award, get_session_factory

    session = get_session_factory()()

    try:
        today = date.today()
        end_date = date(
            today.year + (today.month + months - 1) // 12,
            (today.month + months - 1) % 12 + 1,
            1,
        )

        query = (
            select(Award)
            .options(joinedload(Award.awarding_agency), joinedload(Award.prime_vendor))
            .where(
                Award.pop_current_end_date >= today,
                Award.pop_current_end_date <= end_date,
            )
        )

        if naics:
            query = query.where(Award.naics_code == naics)

        if min_score:
            query = query.where(Award.capture_priority_score >= Decimal(str(min_score)))

        query = query.order_by(Award.capture_priority_score.desc().nullslast()).limit(limit)

        awards = session.execute(query).unique().scalars().all()

        # Build table
        table = Table(title=f"Top {len(awards)} Expiring Contracts")
        table.add_column("Score", style="cyan", width=6)
        table.add_column("PIID", style="green", width=15)
        table.add_column("Agency", width=15)
        table.add_column("Vendor", width=20)
        table.add_column("Value", justify="right", width=12)
        table.add_column("Expiry", width=12)
        table.add_column("NAICS", width=8)

        for award in awards:
            score = f"{float(award.capture_priority_score or 0):.2f}"
            agency = (award.awarding_agency.name[:15] if award.awarding_agency else "Unknown")
            vendor = (award.prime_vendor.legal_name[:20] if award.prime_vendor else "Unknown")
            value = f"${float(award.total_ceiling or award.total_obligation or 0):,.0f}"
            expiry = award.pop_current_end_date.isoformat() if award.pop_current_end_date else "N/A"

            table.add_row(
                score,
                award.piid[:15],
                agency,
                vendor,
                value,
                expiry,
                award.naics_code or "-",
            )

        console.print(table)

    finally:
        session.close()


@app.command()
def scheduler(
    action: str = typer.Argument(..., help="Action: start, status"),
):
    """Manage the background scheduler."""
    from src.workers import WorkerScheduler

    if action == "start":
        console.print("[bold green]Starting scheduler...[/bold green]")
        scheduler = WorkerScheduler()
        scheduler.start()

        console.print("Scheduler running. Press Ctrl+C to stop.")
        console.print("\nScheduled jobs:")
        for job in scheduler.get_job_status():
            console.print(f"  - {job['name']}: next run {job['next_run_time']}")

        try:
            import time
            while True:
                time.sleep(60)
        except KeyboardInterrupt:
            scheduler.stop()
            console.print("\n[yellow]Scheduler stopped[/yellow]")

    elif action == "status":
        console.print("[bold]Scheduler configuration:[/bold]")
        settings = get_settings()
        console.print(f"  USASpending: Enabled (daily at 2 AM)")
        console.print(f"  SAM.gov: {'Enabled' if settings.sam_gov_api_key else 'Disabled - no API key'}")
        console.print(f"  GovTribe: {'Enabled' if settings.govtribe_api_key else 'Disabled - no API key'}")
        console.print(f"  Scoring: Enabled (every 6 hours)")
    else:
        console.print(f"[red]Unknown action: {action}[/red]")


if __name__ == "__main__":
    app()
