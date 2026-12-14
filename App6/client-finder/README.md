# Client Finder - Autonomous Find → Build → Test → Sell Pipeline

## Overview
This is the complete autonomous pipeline that:
1. **Finds** client opportunities online
2. **Builds** solutions for those opportunities  
3. **Tests** the built solutions for quality
4. **Sells** via personalized outreach campaigns

## Quick Start

### Run Full Pipeline Cycle
```bash
python scripts/pipeline/orchestrator.py --full-cycle
```

### Run Individual Phases
```bash
# Just discover new opportunities
python scripts/pipeline/orchestrator.py --discover

# Build solutions for found opportunities  
python scripts/pipeline/orchestrator.py --build

# Test built solutions
python scripts/pipeline/orchestrator.py --test

# Create outreach campaigns
python scripts/pipeline/orchestrator.py --sell

# Check pipeline status
python scripts/pipeline/orchestrator.py --status
```

## Pipeline Structure

### 📋 Discovery Phase (`discovery.py`)
- Searches freelance job boards (Upwork, Fiverr)
- Monitors GitHub trending repositories
- Tracks Stack Overflow questions
- Categorizes opportunities by tech stack and budget

### 🔨 Build Phase (`build.py`)  
- Generates complete project structures
- Creates README.md, requirements files, main code
- Adapts to different tech stacks (Python, Node.js, etc.)
- Saves projects to `data/pipeline/projects/`

### 🧪 Test Phase (`test.py`)
- Syntax validation for Python/JavaScript
- Import verification
- Basic functionality testing
- Performance checks

### 💰 Sell Phase (`sell.py`)
- Personalized email pitches
- LinkedIn connection messages  
- Upwork/freelance platform proposals
- Multi-channel outreach campaigns

## Data Flow

```
opportunities.json → builds.json → tests.json → outreach.json
     (discovery)       (build)        (test)        (sell)
```

All data is stored in `data/pipeline/` as JSON files for easy inspection and debugging.

## Integration with Foundry Apps

This pipeline integrates with your existing Foundry ecosystem:
- **App2 (Codex Clone)**: For complex builds that need AI assistance
- **App4 (Conductor)**: Can run pipeline phases as missions
- **App5 (Harness)**: Shared workspace and memory ledger
- **App6 (Client Finder)**: This system

## Configuration

Edit `config/pipeline/` files to customize:
- Search sources and frequencies
- Build templates and preferences  
- Test criteria and thresholds
- Outreach channels and messaging

## Next Steps for Full Automation

1. **Real Web Scraping**: Replace mock data with actual scraping from job boards
2. **Codex Integration**: Use App2 for complex builds that need AI coding help
3. **Conductor Missions**: Run pipeline phases as automated missions
4. **Memory Ledger**: Save pipeline results to shared memory for cross-app access
5. **Dashboard**: Build a web dashboard to monitor pipeline status

## Example Workflow

```bash
# 1. Find opportunities
python scripts/pipeline/orchestrator.py --discover

# 2. Review found opportunities in data/pipeline/opportunities.json

# 3. Build solutions  
python scripts/pipeline/orchestrator.py --build

# 4. Test the builds
python scripts/pipeline/orchestrator.py --test

# 5. Create outreach campaigns
python scripts/pipeline/orchestrator.py --sell

# 6. Check status
python scripts/pipeline/orchestrator.py --status
```

---
*Built as part of the Foundry Autonomous Agent Ecosystem*
