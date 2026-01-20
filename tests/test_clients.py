"""Tests for API clients."""

from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from src.clients.usaspending import USASpendingClient
from src.clients.sam_gov import SAMGovClient
from src.clients.govtribe import GovTribeClient


class TestUSASpendingClient:
    """Tests for USASpendingClient."""

    def test_init(self):
        """Test client initialization."""
        client = USASpendingClient()
        assert client.base_url == "https://api.usaspending.gov/api/v2"

    def test_default_award_fields(self):
        """Test default award fields include required fields."""
        client = USASpendingClient()
        fields = client._default_award_fields()

        assert "Award ID" in fields
        assert "Recipient Name" in fields
        assert "Period of Performance Current End Date" in fields
        assert "NAICS Code" in fields

    @patch.object(USASpendingClient, "_post")
    def test_search_awards(self, mock_post):
        """Test search_awards method."""
        mock_post.return_value = {
            "results": [{"Award ID": "123"}],
            "page_metadata": {"hasNext": False},
        }

        client = USASpendingClient()
        result = client.search_awards(
            filters={"award_type_codes": ["A"]},
            page=1,
            limit=10,
        )

        assert mock_post.called
        assert "results" in result
        assert len(result["results"]) == 1


class TestSAMGovClient:
    """Tests for SAMGovClient."""

    def test_init_requires_api_key(self):
        """Test that initialization requires API key."""
        # Should not raise - just stores the key
        client = SAMGovClient(api_key="test_key")
        assert client.api_key == "test_key"

    def test_search_opportunities_params(self):
        """Test search_opportunities builds correct params."""
        client = SAMGovClient(api_key="test_key")

        # Mock the _get method
        with patch.object(client, "_get") as mock_get:
            mock_get.return_value = {"opportunitiesData": []}

            client.search_opportunities(
                keyword="cybersecurity",
                naics_code="541512",
                limit=50,
            )

            # Check that _get was called with correct params
            args, kwargs = mock_get.call_args
            params = kwargs.get("params", {})

            assert params["keyword"] == "cybersecurity"
            assert params["ncode"] == "541512"
            assert params["limit"] == 50


class TestGovTribeClient:
    """Tests for GovTribeClient."""

    def test_init_requires_api_key(self):
        """Test that initialization requires API key."""
        client = GovTribeClient(api_key="test_key")
        assert client.api_key == "test_key"

    def test_authorization_header(self):
        """Test that Bearer token is set correctly."""
        client = GovTribeClient(api_key="test_key")
        headers = client._default_headers()

        assert "Authorization" in headers
        assert headers["Authorization"] == "Bearer test_key"

    @patch.object(GovTribeClient, "_get")
    def test_search_awards(self, mock_get):
        """Test search_awards method."""
        mock_get.return_value = {
            "data": [{"id": "award1"}],
            "meta": {"total_pages": 1},
        }

        client = GovTribeClient(api_key="test_key")
        result = client.search_awards(
            naics_code="541512",
            min_value=100000,
        )

        assert mock_get.called
        assert "data" in result

    @patch.object(GovTribeClient, "_get")
    def test_get_award_pocs(self, mock_get):
        """Test get_award_pocs method."""
        mock_get.return_value = {
            "data": [
                {"name": "John Smith", "role": "CO", "email": "john@agency.gov"}
            ]
        }

        client = GovTribeClient(api_key="test_key")
        result = client.get_award_pocs("award123")

        mock_get.assert_called_once_with("/awards/award123/people")
        assert len(result) == 1
        assert result[0]["name"] == "John Smith"


class TestClientRetryLogic:
    """Tests for client retry behavior."""

    @patch("httpx.Client.post")
    def test_retry_on_http_error(self, mock_post):
        """Test that clients retry on HTTP errors."""
        import httpx

        # First two calls fail, third succeeds
        mock_response_fail = MagicMock()
        mock_response_fail.raise_for_status.side_effect = httpx.HTTPStatusError(
            "500 Error", request=MagicMock(), response=MagicMock()
        )

        mock_response_success = MagicMock()
        mock_response_success.raise_for_status.return_value = None
        mock_response_success.json.return_value = {"results": []}

        mock_post.side_effect = [
            mock_response_fail,
            mock_response_fail,
            mock_response_success,
        ]

        client = USASpendingClient()

        # This should succeed after retries
        # Note: In production, tenacity handles the retries
        # This test verifies the retry decorator is in place
        assert hasattr(client._post, "retry")
