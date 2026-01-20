"""Worker scheduler for automated data synchronization."""

import logging
from datetime import datetime
from typing import Any, Callable, Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from config import get_settings
from .usaspending_sync import USASpendingSyncWorker
from .sam_sync import SAMSyncWorker
from .govtribe_sync import GovTribeSyncWorker

logger = logging.getLogger(__name__)


class WorkerScheduler:
    """
    Scheduler for data synchronization workers.

    Manages scheduled execution of sync jobs using APScheduler.
    """

    def __init__(self):
        """Initialize the scheduler."""
        self.scheduler = BackgroundScheduler()
        self.settings = get_settings()
        self._run_history: list[dict[str, Any]] = []

    def start(self) -> None:
        """Start the scheduler with default jobs."""
        logger.info("Starting worker scheduler")

        # USASpending sync - daily at 2 AM
        self.scheduler.add_job(
            self._run_usaspending_sync,
            CronTrigger(hour=2, minute=0),
            id="usaspending_daily",
            name="USASpending Daily Sync",
            replace_existing=True,
        )

        # SAM.gov sync - daily at 3 AM
        if self.settings.sam_gov_api_key:
            self.scheduler.add_job(
                self._run_sam_sync,
                CronTrigger(hour=3, minute=0),
                id="sam_daily",
                name="SAM.gov Daily Sync",
                replace_existing=True,
            )

        # GovTribe sync - daily at 4 AM
        if self.settings.govtribe_api_key:
            self.scheduler.add_job(
                self._run_govtribe_sync,
                CronTrigger(hour=4, minute=0),
                id="govtribe_daily",
                name="GovTribe Daily Sync",
                replace_existing=True,
            )

        # Scoring update - every 6 hours
        self.scheduler.add_job(
            self._run_scoring_update,
            IntervalTrigger(hours=6),
            id="scoring_update",
            name="Capture Score Update",
            replace_existing=True,
        )

        self.scheduler.start()
        logger.info("Worker scheduler started")

    def stop(self) -> None:
        """Stop the scheduler."""
        logger.info("Stopping worker scheduler")
        self.scheduler.shutdown()

    def run_now(self, job_name: str) -> dict[str, Any]:
        """
        Run a specific job immediately.

        Args:
            job_name: Name of the job to run

        Returns:
            Job execution results
        """
        job_map = {
            "usaspending": self._run_usaspending_sync,
            "sam": self._run_sam_sync,
            "govtribe": self._run_govtribe_sync,
            "scoring": self._run_scoring_update,
        }

        if job_name not in job_map:
            raise ValueError(f"Unknown job: {job_name}")

        return job_map[job_name]()

    def get_job_status(self) -> list[dict[str, Any]]:
        """Get status of all scheduled jobs."""
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                "trigger": str(job.trigger),
            })
        return jobs

    def get_run_history(self, limit: int = 20) -> list[dict[str, Any]]:
        """Get recent job run history."""
        return self._run_history[-limit:]

    def _run_usaspending_sync(self) -> dict[str, Any]:
        """Run USASpending sync worker."""
        logger.info("Running USASpending sync")
        try:
            worker = USASpendingSyncWorker()
            result = worker.run()
            self._record_run("usaspending", result)
            return result
        except Exception as e:
            logger.error(f"USASpending sync failed: {e}")
            self._record_run("usaspending", {"error": str(e)})
            raise

    def _run_sam_sync(self) -> dict[str, Any]:
        """Run SAM.gov sync worker."""
        logger.info("Running SAM.gov sync")
        try:
            worker = SAMSyncWorker()
            result = worker.run()
            self._record_run("sam", result)
            return result
        except Exception as e:
            logger.error(f"SAM.gov sync failed: {e}")
            self._record_run("sam", {"error": str(e)})
            raise

    def _run_govtribe_sync(self) -> dict[str, Any]:
        """Run GovTribe sync worker."""
        logger.info("Running GovTribe sync")
        try:
            worker = GovTribeSyncWorker()
            result = worker.run()
            self._record_run("govtribe", result)
            return result
        except Exception as e:
            logger.error(f"GovTribe sync failed: {e}")
            self._record_run("govtribe", {"error": str(e)})
            raise

    def _run_scoring_update(self) -> dict[str, Any]:
        """Run capture priority scoring update."""
        logger.info("Running scoring update")
        # Import here to avoid circular imports
        from src.services.scoring import ScoringService

        try:
            service = ScoringService()
            result = service.score_all_awards()
            self._record_run("scoring", result)
            return result
        except Exception as e:
            logger.error(f"Scoring update failed: {e}")
            self._record_run("scoring", {"error": str(e)})
            raise

    def _record_run(self, job_name: str, result: dict[str, Any]) -> None:
        """Record a job run in history."""
        self._run_history.append({
            "job": job_name,
            "timestamp": datetime.now().isoformat(),
            "result": result,
        })
        # Keep only last 100 runs
        if len(self._run_history) > 100:
            self._run_history = self._run_history[-100:]
