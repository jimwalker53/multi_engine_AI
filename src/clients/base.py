"""Base HTTP client with retry logic and common patterns."""

import logging
from typing import Any, Optional

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

logger = logging.getLogger(__name__)


class BaseAPIClient:
    """
    Base API client with retry logic, pagination support, and common utilities.

    Provides a foundation for all federal data source clients.
    """

    def __init__(
        self,
        base_url: str,
        api_key: Optional[str] = None,
        timeout: float = 30.0,
        max_retries: int = 3,
    ):
        """
        Initialize the base client.

        Args:
            base_url: Base URL for the API
            api_key: Optional API key for authentication
            timeout: Request timeout in seconds
            max_retries: Maximum retry attempts for failed requests
        """
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries

        # Configure HTTP client
        self._client: Optional[httpx.Client] = None

    @property
    def client(self) -> httpx.Client:
        """Get or create HTTP client."""
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout),
                headers=self._default_headers(),
            )
        return self._client

    def _default_headers(self) -> dict[str, str]:
        """Get default headers for requests."""
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "FederalContractsCatalog/0.1.0",
        }
        if self.api_key:
            headers["X-Api-Key"] = self.api_key
        return headers

    @retry(
        retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.RequestError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def _get(self, endpoint: str, params: Optional[dict] = None) -> dict[str, Any]:
        """
        Make GET request with retry logic.

        Args:
            endpoint: API endpoint (relative to base_url)
            params: Query parameters

        Returns:
            JSON response as dictionary
        """
        response = self.client.get(endpoint, params=params)
        response.raise_for_status()
        return response.json()

    @retry(
        retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.RequestError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        before_sleep=before_sleep_log(logger, logging.WARNING),
    )
    def _post(
        self, endpoint: str, data: Optional[dict] = None, params: Optional[dict] = None
    ) -> dict[str, Any]:
        """
        Make POST request with retry logic.

        Args:
            endpoint: API endpoint (relative to base_url)
            data: Request body (JSON)
            params: Query parameters

        Returns:
            JSON response as dictionary
        """
        response = self.client.post(endpoint, json=data, params=params)
        response.raise_for_status()
        return response.json()

    def close(self) -> None:
        """Close the HTTP client."""
        if self._client:
            self._client.close()
            self._client = None

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
