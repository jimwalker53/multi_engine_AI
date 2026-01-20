"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default="postgresql://fcc_user:fcc_password@localhost:5432/federal_contracts",
        description="PostgreSQL connection URL",
    )
    database_echo: bool = Field(default=False, description="Echo SQL statements")

    # API Keys
    usaspending_api_key: Optional[str] = Field(default=None, description="USASpending API key")
    sam_gov_api_key: Optional[str] = Field(default=None, description="SAM.gov API key")
    govtribe_api_key: Optional[str] = Field(default=None, description="GovTribe API key")
    anthropic_api_key: Optional[str] = Field(default=None, description="Anthropic API key")

    # Email
    smtp_host: str = Field(default="smtp.gmail.com")
    smtp_port: int = Field(default=587)
    smtp_user: Optional[str] = Field(default=None)
    smtp_password: Optional[str] = Field(default=None)
    email_from: str = Field(default="alerts@yourcompany.com")
    email_to: str = Field(default="bd-team@yourcompany.com")

    # Application
    app_env: str = Field(default="development")
    app_secret_key: str = Field(default="change-this-to-a-secure-random-string")
    log_level: str = Field(default="INFO")

    # Scoring Configuration
    default_expiry_window_months: int = Field(default=24)
    min_contract_value: int = Field(default=100000)

    # Target Filters
    target_naics: str = Field(
        default="541512,541513,541519,541611,541690,518210,541330",
        description="Comma-separated NAICS codes",
    )
    target_pscs: str = Field(
        default="D302,D306,D307,D308,D310,D399,R408,R425,R499",
        description="Comma-separated PSC codes",
    )
    target_agencies: str = Field(
        default="DOC,DHS,DOD,DOJ,Treasury,VA,HHS",
        description="Comma-separated agency codes",
    )
    oem_keywords: str = Field(
        default="CyberArk,SailPoint,Okta,AWS,Azure,ServiceNow,Splunk,Palo Alto",
        description="Comma-separated OEM/tech keywords",
    )

    @property
    def naics_list(self) -> list[str]:
        """Return NAICS codes as a list."""
        return [code.strip() for code in self.target_naics.split(",") if code.strip()]

    @property
    def psc_list(self) -> list[str]:
        """Return PSC codes as a list."""
        return [code.strip() for code in self.target_pscs.split(",") if code.strip()]

    @property
    def agency_list(self) -> list[str]:
        """Return agency codes as a list."""
        return [code.strip() for code in self.target_agencies.split(",") if code.strip()]

    @property
    def oem_keyword_list(self) -> list[str]:
        """Return OEM keywords as a list."""
        return [kw.strip() for kw in self.oem_keywords.split(",") if kw.strip()]


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
