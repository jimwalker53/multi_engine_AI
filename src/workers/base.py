"""Base worker class for data ingestion."""

import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from src.models import get_session_factory

logger = logging.getLogger(__name__)


class BaseSyncWorker(ABC):
    """
    Base class for data synchronization workers.

    Provides common functionality for syncing data from
    external APIs into the local database.
    """

    def __init__(self, name: str):
        """
        Initialize the worker.

        Args:
            name: Worker name for logging
        """
        self.name = name
        self.logger = logging.getLogger(f"worker.{name}")
        self._session_factory = get_session_factory()
        self._stats: dict[str, Any] = {}

    def get_session(self) -> Session:
        """Get a new database session."""
        return self._session_factory()

    def run(self) -> dict[str, Any]:
        """
        Execute the sync job.

        Returns:
            Statistics about the sync run
        """
        self.logger.info(f"Starting {self.name} sync")
        start_time = datetime.now()

        self._stats = {
            "worker": self.name,
            "started_at": start_time.isoformat(),
            "records_processed": 0,
            "records_created": 0,
            "records_updated": 0,
            "errors": [],
        }

        try:
            with self.get_session() as session:
                self._execute(session)
                session.commit()
                self.logger.info(f"{self.name} sync completed successfully")
        except Exception as e:
            self.logger.error(f"{self.name} sync failed: {e}")
            self._stats["errors"].append(str(e))
            raise
        finally:
            end_time = datetime.now()
            self._stats["completed_at"] = end_time.isoformat()
            self._stats["duration_seconds"] = (end_time - start_time).total_seconds()

        return self._stats

    @abstractmethod
    def _execute(self, session: Session) -> None:
        """
        Execute the sync logic.

        Args:
            session: Database session
        """
        pass

    def _increment_stat(self, key: str, amount: int = 1) -> None:
        """Increment a statistic counter."""
        self._stats[key] = self._stats.get(key, 0) + amount

    def _add_error(self, error: str) -> None:
        """Add an error to the stats."""
        self._stats["errors"].append(error)
