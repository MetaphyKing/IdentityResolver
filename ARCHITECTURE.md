# ARCHITECTURE — IdentityResolver v1.0.0
**Created:** 2026-03-10
**Builder:** ATLAS (Team Brain Implementation Lead)
**Phase:** 3 of 9 — Architecture Design
**Quality Requirement:** 99%+ before proceeding to Phase 4

---

## DELTA CHANGE DETECTION PHILOSOPHY

Following Logan's insight: "Don't forget about using just delta change to see movement"

IdentityResolver applies delta thinking at every layer:
- **Username matching:** Measure the DELTA between two strings (edit distance), not full comparison
- **Image hashing:** Measure the DELTA between two perceptual hashes (Hamming distance), not pixel-by-pixel
- **Confidence scoring:** Use DELTA from baseline (random pair similarity) to determine significance
- **Clustering:** Merge identities only when DELTA from known cluster centroid is below threshold

Start simple → measure deltas → add complexity only when proven necessary.

---

## ARCHITECTURAL OVERVIEW

```
┌─────────────────────────────────────────────────────────────┐
│                    CLI (argparse)                           │
│  add | resolve | cluster | export | status | import | demo  │
│                        clean                                │
└───────────────────────┬─────────────────────────────────────┘
                        │
┌───────────────────────▼─────────────────────────────────────┐
│                 IdentityResolver (main)                     │
│    Orchestrates: parse args → select command → execute      │
└───┬───────────┬───────────┬───────────┬───────────┬─────────┘
    │           │           │           │           │
┌───▼───┐ ┌────▼───┐ ┌─────▼───┐ ┌────▼───┐ ┌─────▼──────┐
│Match  │ │Identity│ │Identity │ │Iw3D    │ │Identity    │
│Engine │ │Cluster │ │DB       │ │Exporter│ │Record      │
│       │ │        │ │(SQLite) │ │        │ │(dataclass) │
└───┬───┘ └────────┘ └─────────┘ └────────┘ └────────────┘
    │
┌───┴─────────────────────────────────────────────────────┐
│                  Analyzers (strategy pattern)           │
├────────────────┬───────────────┬──────────────┬─────────┤
│Username        │Email          │DisplayName   │Image    │
│Analyzer        │Analyzer       │Analyzer      │Analyzer │
│(Levenshtein    │(domain +      │(trigram +    │(pHash   │
│ Soundex        │ local-part    │ token sort   │ Hamming)│
│ pattern norm)  │ similarity)   │ abbrev expand│optional │
└────────────────┴───────────────┴──────────────┴─────────┘
```

---

## DATA MODELS

### IdentityRecord
```python
@dataclass
class IdentityRecord:
    record_id: str          # UUID
    platform: str           # twitter, reddit, stocktwits, discord, etc.
    handle: str             # @username or username
    display_name: str       # Full display name
    email: str              # Optional email
    image_hash: str         # pHash of profile image (optional)
    account_created: str    # ISO date if known
    extra_data: dict        # Flexible additional fields
    added_at: str           # When we added this record
```

### MatchResult
```python
@dataclass
class MatchResult:
    record_a_id: str
    record_b_id: str
    username_score: float   # 0-100
    email_score: float      # 0-100 (or -1 if no email)
    display_name_score: float  # 0-100
    image_score: float      # 0-100 (or -1 if no image)
    combined_score: float   # Weighted average
    match_level: str        # EXACT | STRONG | PROBABLE | WEAK | NO_MATCH
    reasoning: list[str]    # Human-readable explanation
```

### IdentityCluster
```python
@dataclass
class IdentityCluster:
    cluster_id: str
    records: list[str]      # List of record_ids
    canonical_handle: str   # Most likely "real" handle
    confidence: float       # 0-100 overall cluster confidence
    same_person_edges: list[dict]  # InvestigationWeb3D format
```

---

## MATCHING STRATEGY

### Match Score Weights (default)
| Signal | Weight | Rationale |
|--------|--------|-----------|
| Username | 0.40 | Most stable signal; people reuse usernames |
| Display Name | 0.30 | Good signal; slightly more variable |
| Email | 0.20 | Very strong when available; rare in public data |
| Image | 0.10 | Useful, but requires Pillow; low weight |

*Weights configurable via `--username-weight`, `--name-weight`, `--email-weight`, `--image-weight`*

### Match Levels
| Level | Combined Score | Action |
|-------|--------------|--------|
| EXACT | 95-100 | Auto-merge into cluster |
| STRONG | 80-94 | Auto-merge with flag |
| PROBABLE | 60-79 | Add to cluster, mark for review |
| WEAK | 40-59 | Log, do not merge |
| NO_MATCH | 0-39 | Ignore |

### Username Analyzer — Algorithm
1. **Normalize:** lowercase, strip `@` prefix, strip common suffixes (`_official`, `_real`, numbers)
2. **Levenshtein distance:** Compute edit distance, normalize by max length → score 0-100
3. **Soundex phonetic:** Convert both to Soundex codes; match = +20 bonus
4. **Pattern match:** Check if one is substring of other, or if they share same "stem"
5. **Final score:** `100 * (1 - normalized_levenshtein) + soundex_bonus + pattern_bonus`, clamp 0-100

### Email Analyzer — Algorithm
1. **Exact match:** 100 points
2. **Local-part similarity:** Apply Levenshtein on local parts → 0-80 points
3. **Domain analysis:** Same provider (gmail/yahoo/etc.) = domain match; same custom domain = +20 bonus
4. **Final score:** `local_part_score * (0.7 if same_domain_provider else 0.5) + domain_bonus`

### DisplayName Analyzer — Algorithm
1. **Normalize:** lowercase, strip punctuation, expand common abbreviations
2. **Trigram similarity:** Compute trigram overlap coefficient → 0-100
3. **Token sort ratio:** Sort tokens, compare → 0-100  
4. **Final score:** `max(trigram_score, token_sort_score)` (best of both)

### ImageHashAnalyzer — Algorithm (optional, requires Pillow)
1. **Compute pHash:** 64-bit perceptual hash of profile image
2. **Hamming distance:** Count differing bits between two hashes
3. **Score:** `100 * (1 - hamming_distance / 64)` → score 0-100
4. **Graceful degradation:** If Pillow not installed, return -1 (excluded from weighted avg)

---

## DATABASE SCHEMA

```sql
-- Identity records
CREATE TABLE identity_records (
    record_id TEXT PRIMARY KEY,
    platform TEXT NOT NULL,
    handle TEXT NOT NULL,
    display_name TEXT DEFAULT '',
    email TEXT DEFAULT '',
    image_hash TEXT DEFAULT '',
    account_created TEXT DEFAULT '',
    extra_data TEXT DEFAULT '{}',
    added_at TEXT NOT NULL
);
CREATE INDEX idx_handle ON identity_records(handle);
CREATE INDEX idx_platform ON identity_records(platform);
CREATE INDEX idx_email ON identity_records(email) WHERE email != '';

-- Match results cache
CREATE TABLE match_results (
    match_id TEXT PRIMARY KEY,
    record_a_id TEXT NOT NULL,
    record_b_id TEXT NOT NULL,
    username_score REAL DEFAULT -1,
    email_score REAL DEFAULT -1,
    display_name_score REAL DEFAULT -1,
    image_score REAL DEFAULT -1,
    combined_score REAL NOT NULL,
    match_level TEXT NOT NULL,
    reasoning TEXT DEFAULT '[]',
    computed_at TEXT NOT NULL,
    FOREIGN KEY (record_a_id) REFERENCES identity_records(record_id),
    FOREIGN KEY (record_b_id) REFERENCES identity_records(record_id)
);
CREATE INDEX idx_match_score ON match_results(combined_score DESC);

-- Identity clusters
CREATE TABLE identity_clusters (
    cluster_id TEXT PRIMARY KEY,
    canonical_handle TEXT NOT NULL,
    confidence REAL NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Cluster membership
CREATE TABLE cluster_members (
    cluster_id TEXT NOT NULL,
    record_id TEXT NOT NULL,
    PRIMARY KEY (cluster_id, record_id),
    FOREIGN KEY (cluster_id) REFERENCES identity_clusters(cluster_id),
    FOREIGN KEY (record_id) REFERENCES identity_records(record_id)
);
```

---

## CLI DESIGN

```
identityresolver <command> [options]

Commands:
  add        Add identity record(s) to database
  resolve    Resolve matches for a specific record or handle
  cluster    Build/update identity clusters from all matches
  export     Export SAME_PERSON edges for InvestigationWeb3D
  status     Show database statistics and health
  import     Bulk import from CSV file
  demo       Run built-in demo with sample financial actors
  clean      Remove records, clear matches, or reset database

Global Options:
  --db PATH          SQLite database path (default: ~/.identityresolver/identity.db)
  --format FORMAT    Output format: text|json|csv (default: text)
  --strict           Use conservative thresholds (STRONG+ required to merge)
  --verbose          Show detailed scoring breakdown

add options:
  --platform TEXT    Platform name (twitter|reddit|stocktwits|discord|custom)
  --handle TEXT      Username or handle (with or without @)
  --name TEXT        Display name
  --email TEXT       Email address
  --image PATH       Path to profile image for hashing

resolve options:
  --handle TEXT      Handle to resolve
  --id TEXT          Record ID to resolve
  --min-score FLOAT  Minimum combined score to include (default: 40.0)

cluster options:
  --rebuild          Rebuild all clusters from scratch
  --min-score FLOAT  Minimum score to merge (default: 60.0)

export options:
  --cluster-id TEXT  Specific cluster to export (default: all clusters)
  --output PATH      Output JSON file path

import options:
  --file PATH        CSV file path
  --platform TEXT    Platform for all records in CSV
  --handle-col TEXT  Column name for handles (default: handle)
  --name-col TEXT    Column name for display names (default: display_name)
  --email-col TEXT   Column name for emails (default: email)

clean options:
  --records          Delete all records
  --matches          Clear match cache
  --clusters         Clear clusters
  --all              Full reset (keeps schema)
  --confirm          Required to execute delete
```

---

## ERROR HANDLING

| Error | Behavior |
|-------|----------|
| DB not found | Auto-create with schema |
| Invalid handle input | Print error, skip record (no crash) |
| Pillow not installed | Warn once, disable image hashing, continue |
| Duplicate record | Log warning, skip (idempotent) |
| Empty database on resolve | Friendly message: "No records to match against" |
| CSV column not found | Print clear error, suggest `--handle-col` |
| Permission denied on DB | Print error with fix instructions |

---

## FILE STRUCTURE

```
IdentityResolver/
├── identityresolver.py     # Single-file implementation (all classes)
├── test_identityresolver.py  # Comprehensive test suite
├── README.md               # 400+ lines
├── EXAMPLES.md             # 10+ working examples
├── CHEAT_SHEET.txt         # Quick reference
├── INTEGRATION_PLAN.md     # InvestigationWeb3D integration details
├── LICENSE                 # MIT
├── requirements.txt        # Pillow (optional)
├── setup.py                # Package setup
├── .gitignore
├── BUILD_COVERAGE_PLAN.md
├── BUILD_AUDIT.md
├── ARCHITECTURE.md
├── BUILD_REPORT.md         # Phase 8
└── branding/
    └── BRANDING_PROMPTS.md
```

---

## IMPLEMENTATION ORDER (Phase 4 Execution Plan)

1. Data classes: `IdentityRecord`, `MatchResult`, `IdentityCluster`
2. `IdentityDB` — SQLite persistence layer
3. `UsernameAnalyzer` — Levenshtein + Soundex + pattern
4. `EmailAnalyzer` — local-part + domain scoring
5. `DisplayNameAnalyzer` — trigram + token sort
6. `ImageHashAnalyzer` — pHash + Hamming (optional)
7. `MatchEngine` — orchestrates all analyzers, computes combined score
8. `IdentityCluster` builder — merge logic
9. `InvestigationWeb3DExporter` — SAME_PERSON edge format
10. `CLI` — 8 commands with argparse
11. Demo data — 3 sample financial actors with aliased accounts

---

## PHASE 3 QUALITY GATE

| Check | Status |
|-------|--------|
| All components defined | ✅ |
| Data models specified | ✅ |
| Database schema designed | ✅ |
| Matching algorithms specified | ✅ |
| CLI interface designed | ✅ |
| Error handling documented | ✅ |
| Delta philosophy applied | ✅ |
| Implementation order planned | ✅ |
| File structure defined | ✅ |

**Phase 3 Quality: 99% ✅ — Proceeding to Phase 4**

---

*ATLAS | Team Brain Implementation Lead | 2026-03-10*
