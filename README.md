# Federal Contracts Catalog

A comprehensive system for tracking and analyzing federal contract opportunities, designed for government contractors and business development teams.

## Overview

The Federal Contracts Catalog maintains a rolling catalog of federal contracts expiring in the next 12-24 months, enriched with vendor data, agency POCs, technology tags, and AI-powered analysis. It helps BD teams identify and prioritize capture targets efficiently.

### Key Features

- **Contract Tracking**: Monitor expiring federal contracts from USASpending, SAM.gov, and GovTribe
- **Intelligent Scoring**: Configurable rules-based scoring to prioritize capture targets
- **OEM/Technology Tagging**: Automatically identify technology stacks (CyberArk, AWS, ServiceNow, etc.)
- **POC Enrichment**: Track contracting officers, CORs, and program managers
- **AI-Powered Analysis**: Generate capture briefs and answer ad-hoc questions using Claude
- **Web Dashboard**: Filter, sort, and explore opportunities in a modern UI
- **Email Summaries**: Automated daily/weekly priority target reports

## Architecture

```
+------------------------------------------------------------------+
|                        Web Dashboard                              |
|                   (Filter, Search, Analyze)                       |
+--------------------------------+---------------------------------+
                                 |
+--------------------------------v---------------------------------+
|                      REST API (FastAPI)                          |
|  /awards/expiring | /prioritized-targets | /ask | /capture-brief |
+--------------------------------+---------------------------------+
                                 |
+--------------------------------v---------------------------------+
|                     Service Layer                                 |
|    ScoringService | OEMTagger | EmailService | LLMService        |
+--------------------------------+---------------------------------+
                                 |
+--------------------------------v---------------------------------+
|                    PostgreSQL Database                            |
|   Awards | Vendors | Agencies | Persons | OEM_Tags | Scores      |
+--------------------------------+---------------------------------+
                                 |
+--------------------------------v---------------------------------+
|                    Ingestion Workers                              |
|   USASpendingSync | SAMSync | GovTribeSync | Scheduler           |
+--------------------------------+---------------------------------+
                                 |
            +--------------------+--------------------+
            v                    v                    v
     +------------+       +------------+       +------------+
     |USASpending |       |  SAM.gov   |       |  GovTribe  |
     |    API     |       |    API     |       |    API     |
     +------------+       +------------+       +------------+
```

## Quick Start

### Prerequisites

- Python 3.11+
- PostgreSQL 15+
- Docker & Docker Compose (optional)

### Installation

1. **Clone and setup:**
```bash
git clone https://github.com/your-org/federal-contracts-catalog.git
cd federal-contracts-catalog
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

2. **Configure environment:**
```bash
cp .env.example .env
# Edit .env with your API keys and database settings
```

3. **Start database (Docker):**
```bash
docker-compose up -d db
```

4. **Initialize database:**
```bash
python -m src.cli init-db
```

5. **Run initial data sync:**
```bash
python -m src.cli sync usaspending --max-records 1000
```

6. **Start the API:**
```bash
python -m src.cli serve
```

7. **Access the dashboard:**
Open http://localhost:8000 in your browser.

### Using Docker Compose

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f api

# Run with scheduler
docker-compose --profile scheduler up -d
```

## Configuration

### Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `DATABASE_URL` | PostgreSQL connection string | Yes |
| `SAM_GOV_API_KEY` | SAM.gov API key | For SAM sync |
| `GOVTRIBE_API_KEY` | GovTribe API key | For enrichment |
| `ANTHROPIC_API_KEY` | Claude API key | For AI features |
| `TARGET_NAICS` | Comma-separated NAICS codes | No |
| `TARGET_PSCS` | Comma-separated PSC codes | No |
| `TARGET_AGENCIES` | Comma-separated agency codes | No |
| `OEM_KEYWORDS` | Comma-separated tech keywords | No |

### Target Filters

Configure your target markets in `.env`:

```bash
# IT professional services
TARGET_NAICS=541512,541513,541519,541611,541690,518210

# IT and support services
TARGET_PSCS=D302,D306,D307,D308,D310,D399,R408

# Priority agencies
TARGET_AGENCIES=DHS,VA,DOD,HHS,Treasury

# Technologies you partner with
OEM_KEYWORDS=CyberArk,SailPoint,Okta,AWS,Azure,ServiceNow
```

## CLI Commands

```bash
# Initialize database
python -m src.cli init-db

# Start API server
python -m src.cli serve --port 8000 --reload

# Run data sync
python -m src.cli sync usaspending
python -m src.cli sync sam
python -m src.cli sync govtribe
python -m src.cli sync all

# Score all awards
python -m src.cli score

# Tag awards with OEM technologies
python -m src.cli tag-oems

# Send weekly summary email
python -m src.cli send-summary --to bd-team@company.com

# List top targets
python -m src.cli list-awards --months 12 --limit 20

# Ask AI questions
python -m src.cli ask "Show me NOAA cyber contracts expiring in FY27"

# Generate capture brief
python -m src.cli brief 123

# Start scheduler
python -m src.cli scheduler start
```

## API Endpoints

### Awards

- `GET /api/v1/awards/expiring` - List expiring contracts with filters
- `GET /api/v1/awards/prioritized-targets` - Top scored capture targets
- `GET /api/v1/awards/{id}` - Detailed award information
- `GET /api/v1/awards/{id}/capture-brief` - AI-generated capture brief

### Vendors

- `GET /api/v1/vendors/{uei}/portfolio` - Vendor profile and contracts

### AI/LLM

- `POST /api/v1/ask` - Natural language questions about the data

### Admin

- `POST /api/v1/admin/rescore` - Trigger full rescoring
- `GET /api/v1/stats` - System statistics

## Scoring Algorithm

Awards are scored 0-1 based on weighted factors:

| Factor | Weight | Description |
|--------|--------|-------------|
| Time to Expiry | 25% | Closer expiry = higher score |
| Contract Value | 20% | Log-scaled, larger = higher |
| NAICS Match | 15% | Match against target NAICS list |
| OEM Match | 15% | Technology stack alignment |
| Agency Fit | 15% | Target agency / past performance |
| Competition | 10% | Fewer bidders = easier win |

Scores can be customized by adjusting weights in the scoring service.

## Data Sources

### USASpending.gov (No API key required)
- Primary source for award data
- NAICS, PSC, agency, vendor, financial data
- Updated daily

### SAM.gov (API key required)
- Contract opportunities (recompete indicators)
- Entity/vendor registration data
- Socioeconomic certifications

### GovTribe (API key + subscription required)
- Enhanced POC data
- Competitive history
- Agency buying patterns
- Vendor analysis

## Project Structure

```
federal-contracts-catalog/
├── config/               # Configuration management
├── src/
│   ├── api/             # FastAPI routes and app
│   ├── clients/         # External API clients
│   ├── models/          # SQLAlchemy models
│   ├── services/        # Business logic services
│   ├── workers/         # Data sync workers
│   └── utils/           # Utility functions
├── templates/           # HTML templates
├── static/              # Static assets
├── tests/               # Test suite
├── migrations/          # Alembic migrations
├── docker-compose.yml   # Docker services
└── requirements.txt     # Python dependencies
```

## Development

### Running Tests

```bash
pytest tests/ -v
pytest tests/ --cov=src --cov-report=html
```

### Code Quality

```bash
# Format code
black src/ tests/

# Lint
ruff check src/ tests/

# Type checking
mypy src/
```

### Database Migrations

```bash
# Create migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

## Roadmap

### v1.0 (Current)
- [x] USASpending integration
- [x] SAM.gov integration
- [x] GovTribe integration
- [x] Scoring engine
- [x] Web dashboard
- [x] AI capture briefs
- [x] Email summaries

### v1.1 (Planned)
- [ ] CPARS integration/flagging
- [ ] Opportunity tracking (not just awards)
- [ ] User authentication
- [ ] Saved searches and alerts
- [ ] Export to Excel/PDF

### v2.0 (Future)
- [ ] State/local contract sources (BidPrime, BidNet)
- [ ] Pipeline management
- [ ] Team collaboration
- [ ] Custom scoring models
- [ ] Integration with CRM systems

## Support

For issues and feature requests, please open a GitHub issue.

## License

MIT License - see LICENSE file for details.
