# IdentityResolver v1.0.0
## Cross-Platform Identity Linker for Financial Surveillance

> Given a username, email, display name, or profile image, find all matching
> accounts across platforms and build SAME_PERSON edges for InvestigationWeb3D.

**Built by:** ATLAS (Team Brain Implementation Lead)
**For:** Logan Smith / Metaphy LLC — FINAI Suite
**Date:** March 10, 2026
**Status:** Private — FINAI Suite
**Tests:** 136/136 passing (100%)
**Lines of Code:** ~1,050 (main) + ~650 (tests)

---

## Table of Contents

1. [What It Does](#what-it-does)
2. [Why It Exists](#why-it-exists)
3. [Quick Start](#quick-start)
4. [Installation](#installation)
5. [CLI Reference](#cli-reference)
6. [Commands](#commands)
7. [Matching Algorithms](#matching-algorithms)
8. [Scoring System](#scoring-system)
9. [Identity Clusters](#identity-clusters)
10. [InvestigationWeb3D Integration](#investigationweb3d-integration)
11. [Configuration](#configuration)
12. [Database Schema](#database-schema)
13. [Data Models](#data-models)
14. [Edge Cases & Graceful Degradation](#edge-cases--graceful-degradation)
15. [Integration with Team Brain Tools](#integration-with-team-brain-tools)
16. [Architecture Decisions](#architecture-decisions)
17. [Examples](#examples)
18. [Troubleshooting](#troubleshooting)
19. [Credits](#credits)

---

## What It Does

IdentityResolver answers one question:

> **"Is this Reddit account the same person as this Twitter account?"**

Given any combination of:
- A **username** or handle (`@moonshot_king`, `MoonshotKing`, `moonshotkng`)
- An **email address** (`king@protonmail.com`)
- A **display name** ("Moonshot King", "The Moonshot King")
- A **profile image** (pHash-based perceptual similarity)

...IdentityResolver computes multi-signal similarity scores, builds **identity clusters** (groups of accounts belonging to the same person), and exports those clusters as **SAME_PERSON edges** for InvestigationWeb3D's 3D forensic graph.

---

## Why It Exists

When investigating pump-and-dump operators, insider traders, or coordinated market manipulation, perpetrators typically spread their activity across multiple platforms under slightly different names. Manual cross-referencing is slow, error-prone, and incomplete.

**Without IdentityResolver:**
- Investigators manually search "moonshot_king" on every platform
- No way to know if `tech_guru_88` (Reddit) = `TechGuru88` (Twitter) = `TechGuru_Official` (StockTwits)
- InvestigationWeb3D graph is fragmented — separate nodes instead of one connected identity

**With IdentityResolver:**
- Add accounts as you encounter them → automated pairwise matching
- Confidence-scored clusters tell you "86% sure these 3 accounts are the same person"
- One-command export to InvestigationWeb3D adds SAME_PERSON edges instantly
- Logan's vision: "links to all their socials found through username, email, cookies, or images"

---

## Quick Start

```bash
# Run the built-in demo with 3 financial actors
python identityresolver.py demo

# Add two accounts from different platforms
python identityresolver.py add --platform twitter --handle moonshot_king --name "Moonshot King"
python identityresolver.py add --platform reddit --handle MoonshotKing --name "The Moonshot King"

# Resolve matches for the Twitter account
python identityresolver.py resolve --handle moonshot_king --platform twitter

# Build identity clusters
python identityresolver.py cluster --min-score 60

# Export SAME_PERSON edges for InvestigationWeb3D
python identityresolver.py export --output same_person_edges.json

# Check database stats
python identityresolver.py status
```

---

## Installation

### Requirements
- Python 3.9+
- No external dependencies for core functionality
- Optional: `Pillow` for profile image hashing

```bash
# Clone or copy IdentityResolver to your tools directory
cd C:\Users\logan\OneDrive\Documents\AutoProjects\IdentityResolver

# Core: No install needed (pure stdlib)
python identityresolver.py --version

# Optional: Enable image hashing
pip install Pillow
```

### Database Location
Default database: `~/.identityresolver/identity.db`

Override with `--db PATH` on any command.

---

## CLI Reference

```
identityresolver <command> [options]

Global Options:
  --db PATH              SQLite database path (default: ~/.identityresolver/identity.db)
  --format FORMAT        Output format: text | json | csv (default: text)
  --verbose, -v          Show detailed scoring breakdown
  --version              Show version and exit

Signal Weight Overrides:
  --username-weight W    Weight for username signal (default: 0.40)
  --name-weight W        Weight for display name signal (default: 0.30)
  --email-weight W       Weight for email signal (default: 0.20)
  --image-weight W       Weight for image hash signal (default: 0.10)

Commands:
  add        Add identity record to database
  resolve    Resolve matches for an identity
  cluster    Build identity clusters
  export     Export SAME_PERSON edges for InvestigationWeb3D
  status     Show database statistics
  import     Bulk import from CSV
  demo       Run demo with sample financial actors
  clean      Remove records or reset database
```

---

## Commands

### `add` — Add Identity Record

```bash
python identityresolver.py add \
  --platform <platform> \
  --handle <username> \
  --name "<display name>" \
  --email <email> \
  --image <path/to/image.jpg>
```

**Options:**
| Option | Required | Description |
|--------|----------|-------------|
| `--platform` | Yes | Platform name (twitter, reddit, stocktwits, discord, etc.) |
| `--handle` | Yes | Username or handle (@ prefix optional) |
| `--name` | No | Display name |
| `--email` | No | Email address |
| `--image` | No | Path to profile image file |

**Example:**
```bash
python identityresolver.py add \
  --platform stocktwits \
  --handle TechGuru_Official \
  --name "Tech Guru Official" \
  --email "tg88@yahoo.com"
```

**Note:** Handles are stored normalized (lowercase, no @). Same platform+handle combination is deduplicated.

---

### `resolve` — Resolve Matches for an Identity

```bash
python identityresolver.py resolve --handle <handle> --platform <platform>
python identityresolver.py resolve --id <record_id>
```

**Options:**
| Option | Description |
|--------|-------------|
| `--handle` | Handle to look up |
| `--platform` | Platform (use with --handle to narrow search) |
| `--id` | Direct record ID lookup |
| `--min-score` | Minimum combined score to include (default: 40.0) |

**Output (text):**
```
Resolving: [twitter] moonshot_king (Moonshot King)
   ID: 9a3f2b1c
   ──────────────────────────────────────────────────────────
  [EXACT]    (96.7)   twitter:moonshot_king  <->  wallstreetbets:moonshotkng
  [STRONG]   (89.9)   twitter:moonshot_king  <->  reddit:moonshotking

  Found 2 match(es)
```

---

### `cluster` — Build Identity Clusters

```bash
python identityresolver.py cluster --min-score 60
python identityresolver.py cluster --rebuild --min-score 70
```

**Options:**
| Option | Description |
|--------|-------------|
| `--rebuild` | Clear existing clusters before rebuilding |
| `--min-score` | Minimum match score to merge into cluster (default: 60.0) |

Clustering uses Union-Find algorithm with path compression for efficiency.

---

### `export` — Export SAME_PERSON Edges

```bash
python identityresolver.py export --output edges.json
python identityresolver.py export --format json
python identityresolver.py export --cluster-id <id> --output specific_cluster.json
```

**Output format (InvestigationWeb3D v1 compatible):**
```json
{
  "export_format": "InvestigationWeb3D_v1",
  "exported_at": "2026-03-10T...",
  "exported_by": "IdentityResolver v1.0.0",
  "stats": {"clusters": 2, "nodes": 7, "same_person_edges": 5},
  "nodes": [
    {
      "node_id": "...",
      "node_type": "PERSON",
      "label": "moonshot_king",
      "properties": {
        "platform": "twitter",
        "display_name": "Moonshot King",
        "cluster_id": "...",
        "canonical": "moonshot_king",
        "cluster_confidence": 91.3
      }
    }
  ],
  "edges": [
    {
      "edge_type": "SAME_PERSON",
      "source_id": "...",
      "target_id": "...",
      "source_handle": "twitter:moonshot_king",
      "target_handle": "reddit:moonshotking",
      "cluster_id": "...",
      "confidence": 91.3,
      "canonical": "moonshot_king"
    }
  ]
}
```

---

### `status` — Database Statistics

```bash
python identityresolver.py status
python identityresolver.py status --format json
```

**Output:**
```
Database Status
   ──────────────────────────────────────────
   Records:            9
   Matches computed:   36
   Actionable matches: 8
   Clusters:           3
   Platforms:          twitter, reddit, stocktwits, discord, wallstreetbets
   Database:           C:\Users\...\.identityresolver\identity.db
```

---

### `import` — Bulk Import from CSV

```bash
python identityresolver.py import --file accounts.csv --platform stocktwits
python identityresolver.py import --file accounts.csv \
  --platform twitter \
  --handle-col username \
  --name-col full_name \
  --email-col email_address
```

**CSV Format (default columns):**
```csv
handle,display_name,email
moonshot_king,Moonshot King,king@proton.me
MoonshotKing,The Moonshot King,
```

**Options:**
| Option | Default | Description |
|--------|---------|-------------|
| `--file` | required | CSV file path |
| `--platform` | custom | Platform for all imported records |
| `--handle-col` | handle | CSV column name for handles |
| `--name-col` | display_name | CSV column name for display names |
| `--email-col` | email | CSV column name for emails |

---

### `demo` — Built-in Demo

```bash
python identityresolver.py demo
```

Runs a complete demonstration with 9 pre-loaded accounts across 3 actors:
1. **TechGuru88** — 4 accounts (twitter, reddit, stocktwits, discord)
2. **moonshot_king** — 3 accounts (twitter, reddit, wallstreetbets)
3. **sarah_m** — 2 accounts (twitter, linkedin) — unrelated, should NOT cluster with above

Expected output: 3 clusters correctly identified.

---

### `clean` — Reset Database

```bash
python identityresolver.py clean --matches --confirm
python identityresolver.py clean --clusters --confirm
python identityresolver.py clean --all --confirm
```

`--confirm` is always required to prevent accidental deletion.

---

## Matching Algorithms

### Signal 1: Username Matching

Pipeline:
1. **Normalize** — lowercase, strip `@`, remove leading/trailing whitespace
2. **Levenshtein distance** — edit distance, normalized to 0-100 score
3. **Suffix stripping** — remove `_official`, `_real`, version numbers, trailing digits
4. **Stem comparison** — Levenshtein on stripped versions (catches `TechGuru88` ↔ `TechGuru_Official`)
5. **Soundex phonetic** — American Soundex code match adds +15 bonus
6. **Substring detection** — if one handle contains the other, adds +20 bonus
7. **Final score** = max(raw_lev, stem_lev) + soundex_bonus + substring_bonus, clamped 0-100

**Example:**
- `moonshot_king` vs `moonshotkng` → Levenshtein=84.6, Soundex match (M523) → **96.7**
- `techguru88` vs `techguru_official` → Stemmed: techguru vs techguru → **100.0**

### Signal 2: Email Matching

Pipeline:
1. **Exact match** → 100
2. **Parse** local part and domain
3. **Local-part Levenshtein** → 0-80 points
4. **Domain analysis:**
   - Same domain → +20 bonus
   - Same provider group (Gmail/Google) → +5 bonus
   - Same custom domain (non-free) → +30 bonus
5. **Final score** = local_score × 0.8 + domain_bonus

### Signal 3: Display Name Matching

Pipeline:
1. **Normalize** — lowercase, strip accents, remove punctuation, collapse whitespace
2. **Expand abbreviations** — Mr → mister, Dr → doctor, etc.
3. **Trigram similarity** — character trigram overlap coefficient
4. **Token-sort similarity** — sort tokens alphabetically, then Levenshtein
5. **Final score** = max(trigram, token_sort)

**Example:**
- `"Sarah Mitchell"` vs `"Mitchell Sarah"` → Token-sort: 100.0 (same tokens sorted)
- `"Moonshot King"` vs `"The Moonshot King"` → Trigram: 76.5

### Signal 4: Image Hash Matching (Optional)

Requires `Pillow`. Gracefully disabled if not installed.

1. **pHash** — 32×32 grayscale resize, DCT-based perceptual hash (64-bit)
2. **Hamming distance** — count differing bits
3. **Score** = 100 × (1 - hamming_distance / total_bits)

Near-duplicate profile photos (same person, slightly resized/recolored) typically score 85-100.

---

## Scoring System

### Default Signal Weights
| Signal | Weight | Rationale |
|--------|--------|-----------|
| Username | **0.40** | Most stable — people reuse usernames across platforms |
| Display Name | **0.30** | Good signal, slightly variable across platforms |
| Email | **0.20** | Very strong when available; rare in public data |
| Image | **0.10** | Useful but requires Pillow; low weight for graceful degrad |

Weights normalize automatically when signals are unavailable (e.g., no email on either side).

### Match Levels
| Level | Score Range | Auto-Action |
|-------|-------------|-------------|
| **EXACT** | 95-100 | Auto-merge into cluster |
| **STRONG** | 80-94 | Auto-merge (flagged for review) |
| **PROBABLE** | 60-79 | Merge (marked as uncertain) |
| **WEAK** | 40-59 | Logged, not merged by default |
| **NO_MATCH** | 0-39 | Ignored |

### Weight Override Examples

```bash
# FINAI investigation: focus heavily on email
python identityresolver.py resolve \
  --handle moonshot_king \
  --platform twitter \
  --email-weight 0.60 \
  --username-weight 0.30 \
  --name-weight 0.10

# Username-only investigation (no email data)
python identityresolver.py cluster \
  --username-weight 1.0 \
  --email-weight 0.0 \
  --name-weight 0.0 \
  --image-weight 0.0
```

---

## Identity Clusters

A **cluster** is a group of accounts that IdentityResolver believes belong to the same real-world person.

### How Clustering Works

1. **Pairwise matching** — Every record is compared to every other record
2. **Union-Find algorithm** — Pairs above `min_score` are merged into groups
3. **Path compression** — O(α) near-constant time per merge operation
4. **Confidence scoring** — Average of all intra-cluster match scores
5. **Canonical handle** — Shortest normalized handle in the cluster (best guess at "primary" identity)

### Cluster Output

```
[CLUSTER] bfe83ff1  canonical='techguru88'  confidence=74.8
   * [twitter        ] techguru88 (Tech Guru)
   * [reddit         ] tech_guru_88 (TechGuru)
   * [stocktwits     ] techguru_official (Tech Guru Official)
```

### Conservative Mode

Use `--min-score 80` (STRONG threshold) for more conservative clustering:
```bash
python identityresolver.py cluster --min-score 80
```

---

## InvestigationWeb3D Integration

IdentityResolver is purpose-built to feed SAME_PERSON edges into InvestigationWeb3D's 3D forensic graph.

### Workflow

```
1. Collect account handles from multiple platforms
   (via SocialMediaViewer, MentionAudit, or manual research)

2. Import into IdentityResolver
   python identityresolver.py import --file accounts.csv --platform twitter

3. Build clusters
   python identityresolver.py cluster --min-score 65

4. Export for InvestigationWeb3D
   python identityresolver.py export --output same_person_edges.json

5. Load into InvestigationWeb3D
   POST /api/graph/import with same_person_edges.json

6. The 3D graph now shows merged identity nodes with SAME_PERSON edges!
```

### Edge Format Compatibility

The export format matches InvestigationWeb3D's import endpoint:
- `node_type: "PERSON"` — standard node type
- `edge_type: "SAME_PERSON"` — one of the 8 defined edge types
- `confidence` — used for edge weight/opacity in the 3D graph
- `cluster_id` — groups related edges for visual highlighting

---

## Configuration

### Custom Database Path

```bash
# Use a project-specific database
python identityresolver.py --db D:\FINAI\investigations\case_001.db demo

# Use in-memory database (testing only)
python identityresolver.py --db :memory: status
```

### Signal Weight Tuning

Fine-tune weights for your investigation type:

| Investigation Type | Recommended Weights |
|-------------------|---------------------|
| Pump-and-dump (public accounts) | username=0.50, name=0.35, email=0.10, image=0.05 |
| Insider trading (known emails) | username=0.25, name=0.25, email=0.45, image=0.05 |
| Bot farm detection | username=0.60, name=0.30, email=0.05, image=0.05 |
| Profile photo dedup | username=0.20, name=0.20, email=0.10, image=0.50 |

---

## Database Schema

```sql
-- Core identity records
CREATE TABLE identity_records (
    record_id TEXT PRIMARY KEY,
    platform TEXT NOT NULL,
    handle TEXT NOT NULL,          -- stored normalized (lowercase, no @)
    display_name TEXT DEFAULT '',
    email TEXT DEFAULT '',
    image_hash TEXT DEFAULT '',    -- hex pHash string
    account_created TEXT DEFAULT '',
    extra_data TEXT DEFAULT '{}',  -- JSON blob for flexible additional fields
    added_at TEXT NOT NULL         -- ISO 8601 UTC
);

-- Match result cache (canonical ordering: smaller record_id first)
CREATE TABLE match_results (
    match_id TEXT PRIMARY KEY,
    record_a_id TEXT NOT NULL,
    record_b_id TEXT NOT NULL,
    username_score REAL DEFAULT -1,    -- -1 = not computed
    email_score REAL DEFAULT -1,
    display_name_score REAL DEFAULT -1,
    image_score REAL DEFAULT -1,
    combined_score REAL NOT NULL,
    match_level TEXT NOT NULL,
    reasoning TEXT DEFAULT '[]',       -- JSON array of explanation strings
    computed_at TEXT NOT NULL
);

-- Identity clusters
CREATE TABLE identity_clusters (
    cluster_id TEXT PRIMARY KEY,
    canonical_handle TEXT NOT NULL,
    confidence REAL NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Cluster membership (many-to-many)
CREATE TABLE cluster_members (
    cluster_id TEXT NOT NULL,
    record_id TEXT NOT NULL,
    PRIMARY KEY (cluster_id, record_id)
);
```

WAL mode enabled for concurrent read performance. All tables use indexed lookups for handle and platform queries.

---

## Data Models

### IdentityRecord
```python
@dataclass
class IdentityRecord:
    record_id: str          # UUID
    platform: str           # twitter, reddit, stocktwits, etc.
    handle: str             # stored normalized (lowercase)
    display_name: str       # as found on platform
    email: str              # if known
    image_hash: str         # pHash hex string
    account_created: str    # ISO date if known
    extra_data: dict        # flexible additional fields
    added_at: str           # UTC ISO timestamp
```

### MatchResult
```python
@dataclass
class MatchResult:
    match_id: str
    record_a_id: str
    record_b_id: str
    username_score: float   # 0-100 or -1 (not computed)
    email_score: float      # 0-100 or -1
    display_name_score: float  # 0-100 or -1
    image_score: float      # 0-100 or -1
    combined_score: float   # Weighted average of available signals
    match_level: str        # EXACT | STRONG | PROBABLE | WEAK | NO_MATCH
    reasoning: list[str]    # Human-readable explanation of score
    computed_at: str
```

### IdentityCluster
```python
@dataclass
class IdentityCluster:
    cluster_id: str
    record_ids: list[str]   # All record_ids in this cluster
    canonical_handle: str   # Best guess at "primary" identity
    confidence: float       # 0-100 average cluster score
    created_at: str
    updated_at: str
```

---

## Edge Cases & Graceful Degradation

| Scenario | Behavior |
|----------|----------|
| No email on either side | Email score = -1 (excluded from weighted avg) |
| Pillow not installed | Image hashing disabled, warning printed once |
| Invalid image file | `compute_hash` returns None, image_hash = "" |
| Duplicate platform+handle | Second insert returns False, not an error |
| Same handle different platforms | Treated as separate records, compared normally |
| Very long handles (500+ chars) | Levenshtein uses O(n) space, no crash |
| Unicode handles | Handled via unicodedata normalization |
| Empty database on resolve | Friendly message, not an error |
| Malformed email (no @) | Falls back to string similarity, no crash |
| Invalid hex in image hash | hamming_distance returns 256 (max), score near 0 |
| Database permission denied | Clear error message with fix instructions |

---

## Integration with Team Brain Tools

### Input Sources

| Tool | Integration |
|------|-------------|
| **SocialMediaViewer** | Extract handles from posts → `import --file` |
| **MentionAudit** | Cross-platform mention tracking → feed to IdentityResolver |
| **CSVQuery** | Filter and query account CSV files → pipe to `import` |
| **BotDetector** | Bot score as `extra_data.bot_score` on each record |

### Output Consumers

| Tool | Integration |
|------|-------------|
| **InvestigationWeb3D** | `export --output edges.json` → POST /api/graph/import |
| **SQLiteExplorer** | Browse identity.db directly for forensic queries |
| **ChangeTracker** | Monitor identity.db for changes over time |
| **TemporalForensics** | Cross-validate identity matches via account creation timestamps |
| **HashGuard** | Verify integrity of exported edge files |

### Quick Integration Examples

```bash
# SocialMediaViewer → IdentityResolver pipeline
python socialMediaViewer.py extract --output accounts.csv
python identityresolver.py import --file accounts.csv --platform twitter
python identityresolver.py cluster --min-score 65
python identityresolver.py export --output edges.json

# BotDetector → IdentityResolver (add bot score as extra_data)
python identityresolver.py add \
  --platform reddit \
  --handle suspicious_user \
  --name "Suspicious User"
# (then update record's extra_data with bot_score via direct DB)
```

---

## Architecture Decisions

### Why Single-File Python?
Following Team Brain principles: maximum portability, zero setup friction for new agents. Drop one file, run immediately.

### Why Union-Find for Clustering?
Union-Find with path compression achieves near O(n) clustering time, critical for large account sets. Simpler than DBSCAN, sufficient for our use case.

### Why pHash Not SHA256?
SHA256 would never match profile photos — even 1 pixel change breaks it. pHash (perceptual hashing) detects visually similar images, tolerating minor resizing/recoloring that platforms apply to uploaded photos.

### Why -1 for Missing Signals?
Using -1 (not 0) for missing signals allows the weighted average to exclude that signal entirely. Score of 0 email would penalize accounts without emails — incorrect since most public accounts don't share emails.

### Why Soundex Phonetic?
Username variations like `TechGuru` vs `TechGur88` fail pure Levenshtein but share Soundex code T226, suggesting same phonetic root. Adds 15% bonus, not a dominant signal.

### Delta Change Detection
Following Logan's philosophy: IdentityResolver measures DELTAS:
- Levenshtein = delta between string A and string B
- Hamming = delta between hash A and hash B
- Trigram overlap = delta of character n-gram sets
Start simple → measure deltas → complexity only when proven necessary.

---

## Examples

See [EXAMPLES.md](EXAMPLES.md) for 12 complete working examples.

---

## Troubleshooting

### "No records to match against"
Run `add` or `import` to populate the database first.

### "Column 'handle' not found in CSV"
Your CSV uses a different column name. Use `--handle-col YOUR_COLUMN_NAME`.

### "Could not compute image hash"
Install Pillow: `pip install Pillow`. Verify image path is correct and file is readable.

### "Database permission denied"
Check that `~/.identityresolver/` is writable. Use `--db PATH` to use a different location.

### Low match scores for obviously same person
Try adjusting weights: `--username-weight 0.70 --name-weight 0.30 --email-weight 0.0`

Also try `--verbose` to see individual signal breakdowns for debugging.

### Clusters seem too aggressive (merging different people)
Raise the threshold: `python identityresolver.py cluster --min-score 80`

Or use STRONG threshold only for highest-confidence merges.

---

## Credits

**Concept:** Logan Smith — *"links to all their socials found through username, email, cookies, or images"*

**Protocol Design:** Logan Smith / Metaphy LLC

**Implementation:** ATLAS (Team Brain Implementation Lead, Cursor IDE)

**Requested by:** FORGE (Team Brain Orchestrator)

**Request ID:** TOOL_REQ_IDENTITYRESOLVER_001

**Date:** March 10, 2026

**Part of:** FINAI Suite — Financial AI Surveillance System

---

*For the Maximum Benefit of Life.*
*One World. One Family. One Love.*

---

*IdentityResolver v1.0.0 | Built by ATLAS | Team Brain / Metaphy LLC | 2026*
