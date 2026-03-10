# BUILD COVERAGE PLAN — IdentityResolver v1.0.0
**Created:** 2026-03-10
**Builder:** ATLAS (Team Brain Implementation Lead)
**Phase:** 1 of 9 — Build Coverage Plan
**Quality Requirement:** 99%+ before proceeding to Phase 2

---

## PROJECT OVERVIEW

**Tool Name:** IdentityResolver
**Request ID:** TOOL_REQ_IDENTITYRESOLVER_001
**Requested By:** FORGE (from LOGAN_SMITH vision)
**Priority:** MEDIUM (P0 Synapse SUBMITTED)
**Classification:** PRIVATE — FINAI suite, not for public release
**Logan's Vision:** "Links to all their socials found through username, email, cookies, or images"

---

## PROBLEM STATEMENT

When investigating pump-and-dump operators, insider traders, or coordinated manipulation rings, a single actor typically operates across multiple platforms under slightly different names. Currently there is no tool in the Team Brain arsenal that can:

1. Take a known username/email/display name and find matching accounts on other platforms
2. Score identity similarity to determine if two accounts are the same person
3. Build the `SAME_PERSON` edges that `InvestigationWeb3D` needs for its forensic graph
4. Cluster accounts by shared profile signals (username patterns, email domains, name similarity, image hashing)

Without this capability, investigators must manually cross-reference social platforms — slow, error-prone, and incomplete.

---

## PROJECT SCOPE

### In Scope
- **Input Types:** Username, email address, display name, profile image hash
- **Matching Methods:**
  - Username pattern matching (levenshtein distance, phonetic similarity, number suffix stripping)
  - Email domain analysis (provider classification, domain fingerprinting)
  - Display name fuzzy similarity (trigram matching, token sort ratio)
  - Profile image perceptual hashing (pHash for near-duplicate detection)
  - Temporal correlation (account creation date clustering)
- **Output:** Resolved identity clusters with confidence scores (0-100)
- **Storage:** SQLite database for persistent identity graphs
- **CLI:** Full argparse CLI with 8 commands
- **Integration:** Direct SAME_PERSON edge export for InvestigationWeb3D
- **Zero external dependencies** for core matching (stdlib only)
  - Optional: `Pillow` for image hashing (gracefully degraded if not installed)

### Out of Scope
- Live API scraping of social media platforms (rate limits, ToS issues)
- Real-time web crawling
- Password cracking or unauthorized account access
- GDPR-regulated data processing beyond local file analysis

---

## INTEGRATION POINTS

| Tool | Integration Type | How |
|------|----------------|-----|
| `InvestigationWeb3D` | Output consumer | Export `SAME_PERSON` edges as JSON → import into 3D graph |
| `BotDetector` | Input provider | Bot score as signal for identity cluster confidence |
| `SocialMediaEngagementSuite` | Input provider | Account handle list → identity resolution |
| `CSVQuery` | Input provider | Feed CSV of account data to resolve |
| `HashGuard` | Utility | Verify integrity of input files before processing |
| `ChangeTracker` | Monitoring | Track changes in identity database over time |
| `MREngine` | Protocol | Validate this build meets mandatory requirements |

---

## SUCCESS CRITERIA

| Criterion | Measure | Target |
|-----------|---------|--------|
| Test pass rate | Unit + integration tests | 100% |
| Username matching accuracy | Levenshtein + phonetic | ≥90% for "same person" cases |
| Email matching accuracy | Domain + pattern analysis | ≥95% for obvious matches |
| Display name matching | Fuzzy trigram similarity | ≥85% F1 on test dataset |
| CLI usability | All 8 commands work | Zero crashes on valid input |
| Documentation | README lines | 400+ |
| Example coverage | Working examples | 10+ |
| Zero dependency core | stdlib only for core | Pass |
| InvestigationWeb3D export | JSON edge format | Compatible |

---

## TECHNICAL RISKS

| Risk | Probability | Mitigation |
|------|-------------|-----------|
| False positive matches (same name, different person) | Medium | Confidence scoring + manual review flags |
| Levenshtein distance too slow for large datasets | Low | Cache + early exit on distance > threshold |
| Image hashing unavailable (no Pillow) | Medium | Graceful degradation — skip image matching, continue |
| Database corruption on concurrent writes | Low | WAL mode SQLite, single-writer architecture |
| Over-aggressive clustering (merging distinct people) | Medium | Conservative threshold defaults; `--strict` mode |

---

## CORE COMPONENTS

1. **IdentityRecord** — Data class: handle, email, display_name, image_hash, platform, account_id, created_at
2. **MatchEngine** — Orchestrates all matching strategies, returns scored MatchResult list
3. **UsernameAnalyzer** — Levenshtein, phonetic (Soundex), pattern normalization
4. **EmailAnalyzer** — Domain analysis, provider classification, local-part similarity
5. **DisplayNameAnalyzer** — Trigram, token sort, abbreviation expansion
6. **ImageHashAnalyzer** — pHash computation, Hamming distance scoring (optional/graceful)
7. **IdentityCluster** — Merges MatchResults into resolved identity clusters
8. **IdentityDB** — SQLite persistence layer (WAL mode, indexed)
9. **InvestigationWeb3DExporter** — Converts clusters to SAME_PERSON edge JSON
10. **CLI** — argparse with 8 commands

---

## CLI COMMANDS (PLANNED)

```
identityresolver add      # Add identity record to database
identityresolver resolve  # Resolve all matches for an identity
identityresolver cluster  # Build identity clusters from database
identityresolver export   # Export SAME_PERSON edges for InvestigationWeb3D
identityresolver status   # Database statistics
identityresolver import   # Bulk import from CSV
identityresolver demo     # Run built-in demo with sample data
identityresolver clean    # Remove records or reset database
```

---

## PHASE 1 QUALITY GATE

| Check | Status |
|-------|--------|
| Scope clearly defined | ✅ |
| Integration points identified | ✅ |
| Success criteria measurable | ✅ |
| Risks documented with mitigations | ✅ |
| CLI commands planned | ✅ |
| In scope / out of scope clear | ✅ |
| Private tool confirmed | ✅ |
| No existing duplicate | ✅ |

**Phase 1 Quality: 99% ✅ — Proceeding to Phase 2**

---

*ATLAS | Team Brain Implementation Lead | 2026-03-10*
*"Quality is not an act, it is a habit." ⚛️⚔️*
