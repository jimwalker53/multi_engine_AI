# Federal Contracts Catalog - Power Automate Setup Guide

This guide walks through deploying the Federal Contracts Catalog on Microsoft Power Platform.

## Prerequisites

### Licenses Required
- Microsoft 365 Business Premium or Enterprise (E3/E5)
- Power Automate Premium (required for HTTP connector)
- Power Apps per-user or per-app plan
- Dataverse capacity (or use SharePoint Lists alternative)

### API Keys Needed
- **SAM.gov API Key**: Get from https://open.gsa.gov/api/
- **Anthropic API Key** (optional): For AI-powered features

### Permissions Required
- Power Platform Environment Admin (to create Dataverse tables)
- Power Automate maker rights
- Power Apps maker rights

---

## Step 1: Create Power Platform Environment

1. Go to https://admin.powerplatform.microsoft.com
2. Click **Environments** → **+ New**
3. Configure:
   - Name: `Federal Contracts Catalog`
   - Type: `Production` or `Sandbox`
   - Region: Your region
   - Create database: **Yes**
   - Enable Dynamics 365 apps: **No**
4. Click **Save**

Wait 5-10 minutes for environment provisioning.

---

## Step 2: Create Dataverse Tables

### Option A: Import Solution (Recommended)

1. Download `FederalContractsCatalog_solution.zip` from `/dataverse/`
2. Go to https://make.powerapps.com
3. Select your environment
4. Click **Solutions** → **Import solution**
5. Upload the zip file and follow prompts
6. All tables and relationships will be created automatically

### Option B: Create Tables Manually

Create each table using the schemas in `/dataverse/schemas/`:

#### fcc_award Table
1. Go to **Tables** → **+ New table**
2. Name: `fcc_award`, Display name: `Federal Contract Award`
3. Add columns from `fcc_awards.json`:
   - fcc_piid (Text, 50 chars, Required)
   - fcc_title (Text, 500 chars)
   - fcc_naics (Text, 10 chars)
   - fcc_priority_score (Decimal, 4 precision)
   - fcc_pop_current_end (Date)
   - ... (see full schema)

4. Create lookups:
   - fcc_agency → fcc_agency table
   - fcc_vendor → fcc_vendor table

#### fcc_vendor Table
Create with columns from `fcc_vendors.json`

#### fcc_agency Table
Create with columns from `fcc_agencies.json`

---

## Step 3: Import Power Automate Flows

### Import Each Flow

1. Go to https://make.powerautomate.com
2. Select your environment
3. Click **My flows** → **Import** → **Import Package (Legacy)**

Import in this order:

1. **USASpending_Daily_Sync.json**
   - Creates daily sync from USASpending.gov
   - No API key required

2. **SAM_Daily_Sync.json** (optional)
   - Requires SAM.gov API key
   - Enriches vendor data

3. **Calculate_Priority_Scores.json**
   - Runs after syncs complete
   - Calculates weighted scores

4. **Weekly_Email_Summary.json**
   - Sends Monday morning reports
   - Requires Outlook connection

### Configure Connections

After import, each flow will prompt for connections:

1. **Dataverse**: Use your work account
2. **Office 365 Outlook**: Use your work account
3. **HTTP**: Premium connector, no auth needed for public APIs

### Set Environment Variables

In each flow, update parameters:

```
TARGET_NAICS: 541512,541513,541519,541611,541690,518210
TARGET_AGENCIES: DHS,VA,DOD,HHS,Treasury
OEM_KEYWORDS: CyberArk,SailPoint,Okta,AWS,Azure,ServiceNow
MIN_CONTRACT_VALUE: 100000
NOTIFICATION_EMAIL: bd-team@yourcompany.com
```

---

## Step 4: Create Power App Dashboard

### Import Canvas App

1. Go to https://make.powerapps.com
2. Click **Apps** → **Import canvas app**
3. Upload `FCC_Dashboard.msapp` from `/power_apps/`
4. Configure data connections to your Dataverse tables

### Or Build from YAML Spec

Use `FCC_Dashboard_Screens.yaml` as a reference to build:

1. **Main Dashboard Screen**
   - Stats cards (total, high priority, expiring soon)
   - Filter dropdowns (Agency, NAICS, Expiry window)
   - Score slider filter
   - Awards gallery sorted by priority

2. **Award Detail Screen**
   - Large score display with color coding
   - Award details (agency, vendor, value, dates)
   - OEM tags display
   - Editable analyst notes

### Publish and Share

1. Click **Publish** in Power Apps Studio
2. Click **Share** and add your BD team
3. Optionally add to Teams as a tab

---

## Step 5: Initial Data Load

### Run USASpending Sync Manually

1. Go to your USASpending flow
2. Click **Run** → **Run flow**
3. Wait for completion (may take 10-30 minutes for initial load)

### Run Scoring

1. After sync completes, run **Calculate_Priority_Scores** flow
2. Verify scores appear in Dataverse

### Verify Data

1. Open Power App dashboard
2. Confirm awards are visible
3. Check filters work correctly

---

## Step 6: Configure Schedules

Default schedules (adjust as needed):

| Flow | Schedule | Time (ET) |
|------|----------|-----------|
| USASpending Sync | Daily | 2:00 AM |
| SAM Sync | Daily | 3:00 AM |
| Calculate Scores | Daily | 5:00 AM |
| Email Summary | Weekly | Mon 8:00 AM |

To modify:
1. Open flow in edit mode
2. Click on **Recurrence** trigger
3. Adjust frequency, time, timezone

---

## Step 7: Add AI Features (Optional)

### Enable AI Capture Briefs

Create a new flow triggered by button press:

1. **Trigger**: When a record is selected (Power Apps)
2. **HTTP Action**: Call Anthropic API
   ```json
   {
     "model": "claude-sonnet-4-20250514",
     "max_tokens": 1500,
     "messages": [{
       "role": "user",
       "content": "Generate a capture brief for this contract: [award details]"
     }]
   }
   ```
3. **Update Record**: Save response to analyst_notes

### Configure API Key

Store Anthropic API key in:
- Azure Key Vault (recommended)
- Power Automate environment variable
- Connection reference

---

## Troubleshooting

### Flow Failures

**HTTP 429 (Rate Limited)**
- USASpending allows ~1000 requests/hour
- Increase delay between requests in flow

**Dataverse Throttling**
- Reduce concurrency in For Each loops
- Add delays between batch operations

**Connection Expired**
- Re-authenticate connections in flow
- Check service principal permissions

### Data Issues

**Missing Awards**
- Check NAICS filter matches your targets
- Verify date range calculations
- Check API response in flow run history

**Wrong Scores**
- Verify parameter values
- Check agency lookup is working
- Review score_factors JSON in records

### Performance

**Slow Dashboard**
- Add delegation-compatible filters
- Limit gallery items to 500
- Index frequently filtered columns

---

## Maintenance

### Weekly Tasks
- Review flow run history for errors
- Check email summary delivery
- Verify new awards are being captured

### Monthly Tasks
- Review and adjust scoring weights
- Update OEM keyword list
- Archive old/expired awards
- Check API rate limit usage

### Quarterly Tasks
- Review target NAICS/agency lists
- Update SAM.gov API key if expiring
- Performance tune Dataverse queries

---

## Cost Estimation

| Component | Monthly Cost |
|-----------|-------------|
| Power Automate Premium | ~$15/user |
| Power Apps per-user | ~$20/user |
| Dataverse (1GB) | ~$40 |
| **Total (5 users)** | **~$215/month** |

Alternative: Use Power Automate included with M365 E3/E5 + SharePoint Lists (no Dataverse cost) for reduced functionality.

---

## Support

- Power Automate docs: https://docs.microsoft.com/power-automate
- Power Apps docs: https://docs.microsoft.com/powerapps
- Dataverse docs: https://docs.microsoft.com/powerapps/maker/data-platform
- USASpending API: https://api.usaspending.gov
