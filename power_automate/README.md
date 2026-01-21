# Federal Contracts Catalog - Power Automate Version

A Power Platform implementation for tracking and prioritizing federal contract opportunities.

## Architecture Overview

This version replaces the Python/FastAPI stack with Microsoft Power Platform components:

| Python Version | Power Platform Version |
|---------------|------------------------|
| PostgreSQL | Dataverse / SharePoint Lists |
| FastAPI | Power Automate HTTP triggers |
| Scheduled workers | Power Automate scheduled flows |
| Web dashboard | Power Apps canvas app |
| Email service | Power Automate + Outlook |
| Claude AI | Power Automate + AI Builder / HTTP to Anthropic API |

## Components

```
┌─────────────────────────────────────────────────────────────────┐
│                    Power Apps Dashboard                          │
│              (Filter, Search, View Priorities)                   │
└───────────────────────────┬─────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────────┐
│                    Dataverse Tables                              │
│   fcc_awards | fcc_vendors | fcc_agencies | fcc_oem_tags        │
└───────────────────────────┬─────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────────┐
│                  Power Automate Flows                            │
│  USASpending Sync | SAM Sync | Scoring | Email Summary          │
└───────────────────────────┬─────────────────────────────────────┘
                            │
            ┌───────────────┼───────────────┐
            ▼               ▼               ▼
     ┌──────────┐    ┌──────────┐    ┌──────────┐
     │USASpending│   │ SAM.gov  │    │ Anthropic│
     │   API    │   │   API    │    │   API    │
     └──────────┘    └──────────┘    └──────────┘
```

## Prerequisites

- Microsoft 365 Business Premium or Enterprise license
- Power Automate Premium (for HTTP connectors)
- Power Apps license
- Dataverse environment (or SharePoint for simpler setup)
- API Keys:
  - SAM.gov API key
  - Anthropic API key (for AI features)

## Quick Start

### 1. Set Up Dataverse Tables

Import the solution from `/dataverse/FederalContractsCatalog_solution.zip` or create tables manually using schemas in `/dataverse/schemas/`.

### 2. Import Power Automate Flows

1. Go to https://make.powerautomate.com
2. Click **My Flows** → **Import** → **Import Package**
3. Import each flow from `/flows/`:
   - `USASpending_Daily_Sync.zip`
   - `SAM_Daily_Sync.zip`
   - `Calculate_Priority_Scores.zip`
   - `Weekly_Email_Summary.zip`

### 3. Configure Connections

After import, configure connections for:
- Dataverse (or SharePoint)
- Office 365 Outlook
- HTTP (Premium)

### 4. Set Environment Variables

In Power Automate, update these variables:
- `SAM_API_KEY` - Your SAM.gov API key
- `ANTHROPIC_API_KEY` - Your Anthropic API key
- `TARGET_NAICS` - Comma-separated NAICS codes
- `NOTIFICATION_EMAIL` - BD team email address

### 5. Import Power App

1. Go to https://make.powerapps.com
2. Click **Apps** → **Import canvas app**
3. Import `/power_apps/FCC_Dashboard.zip`

## Flow Descriptions

### USASpending Daily Sync
- **Trigger**: Daily at 2:00 AM
- **Actions**:
  1. Query USASpending API for expiring contracts
  2. Parse JSON response
  3. Upsert records to Dataverse fcc_awards table
  4. Log sync statistics

### SAM.gov Daily Sync
- **Trigger**: Daily at 3:00 AM
- **Actions**:
  1. Query SAM.gov for opportunities matching NAICS
  2. Enrich existing awards with recompete indicators
  3. Update vendor socioeconomic data

### Calculate Priority Scores
- **Trigger**: Daily at 5:00 AM (after syncs complete)
- **Actions**:
  1. Query all awards expiring in 24 months
  2. Calculate weighted score for each
  3. Update priority_score column
  4. Flag high-priority opportunities

### Weekly Email Summary
- **Trigger**: Every Monday at 8:00 AM
- **Actions**:
  1. Query top 50 prioritized awards
  2. Generate HTML email body
  3. Send via Outlook to BD team

## Dataverse Tables

### fcc_awards
| Column | Type | Description |
|--------|------|-------------|
| fcc_awardid | GUID | Primary key |
| fcc_piid | Text | Procurement ID |
| fcc_title | Text | Award title |
| fcc_agency | Lookup | Agency reference |
| fcc_vendor | Lookup | Vendor reference |
| fcc_naics | Text | NAICS code |
| fcc_psc | Text | PSC code |
| fcc_pop_end | Date | Period of performance end |
| fcc_ceiling | Currency | Total ceiling value |
| fcc_priority_score | Decimal | Calculated priority (0-1) |
| fcc_oem_tags | Text | Comma-separated OEM tags |

### fcc_vendors
| Column | Type | Description |
|--------|------|-------------|
| fcc_vendorid | GUID | Primary key |
| fcc_uei | Text | Unique Entity ID |
| fcc_name | Text | Legal name |
| fcc_small_business | Boolean | SB flag |
| fcc_socioeconomic | Text | SB categories |

### fcc_agencies
| Column | Type | Description |
|--------|------|-------------|
| fcc_agencyid | GUID | Primary key |
| fcc_code | Text | Agency code |
| fcc_name | Text | Agency name |
| fcc_abbreviation | Text | Short name |
| fcc_is_target | Boolean | Target agency flag |

## Scoring Logic

The scoring flow uses this weighted formula:

```
Score = (0.25 × TimeToExpiry) + (0.20 × Value) + (0.15 × NAICSMatch)
      + (0.15 × OEMMatch) + (0.15 × AgencyFit) + (0.10 × Competition)
```

Each factor is normalized to 0-1:
- **TimeToExpiry**: Linear decay from 24 months to 0
- **Value**: Log scale from $100K to $100M
- **NAICSMatch**: 1 if in target list, 0 otherwise
- **OEMMatch**: Based on keyword matches in description
- **AgencyFit**: 1 if target agency, 0.3 otherwise
- **Competition**: Based on number of offers received

## Limitations vs Python Version

| Feature | Python | Power Automate |
|---------|--------|----------------|
| API rate handling | Full retry logic | Limited (5 retries) |
| Complex scoring | Python expressions | Power Fx / Flow expressions |
| AI capture briefs | Direct Claude API | HTTP action to Claude |
| Ad-hoc questions | REST endpoint | Power Apps button trigger |
| Data volume | Millions of records | ~500K per table |
| Cost | Infrastructure | Per-flow-run licensing |

## Cost Considerations

Power Automate Premium is required for HTTP connectors. Estimated monthly costs:
- Power Automate Premium: ~$15/user/month
- Dataverse storage: ~$40/GB/month
- API calls stay within free tiers for moderate usage

## Support

For issues, check:
1. Flow run history in Power Automate
2. Dataverse audit logs
3. Connection authentication status
