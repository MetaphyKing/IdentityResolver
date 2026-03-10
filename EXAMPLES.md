# IdentityResolver Examples
## 12 Complete Working Examples

---

## Example 1: Built-in Demo (Fastest Start)

```bash
python identityresolver.py demo
```

**What happens:**
- Adds 9 accounts across 3 actors (TechGuru88, moonshot_king, sarah_m)
- Computes 36 pairwise matches
- Builds 3 identity clusters
- Exports SAME_PERSON edges

**Expected output:**
```
[ATLAS] IdentityResolver Demo -- Financial Actor Identity Resolution
============================================================
Adding 9 demo accounts across 3 actors...
...
Found 3 identity cluster(s):

  [CLUSTER] bfe83ff1  canonical='techguru88'  confidence=74.8
     * [twitter        ] techguru88 (Tech Guru)
     * [reddit         ] tech_guru_88 (TechGuru)
     * [stocktwits     ] techguru_official (Tech Guru Official)
...
```

---

## Example 2: Add and Resolve a Single Identity

```bash
# Add the account
python identityresolver.py add \
  --platform twitter \
  --handle moonshot_king \
  --name "Moonshot King" \
  --email "king@protonmail.com"

# Add a suspected match on another platform
python identityresolver.py add \
  --platform reddit \
  --handle MoonshotKing \
  --name "The Moonshot King"

# Resolve matches
python identityresolver.py resolve \
  --handle moonshot_king \
  --platform twitter
```

**Expected output:**
```
Resolving: [twitter] moonshot_king (Moonshot King)
  [STRONG] (89.9)  twitter:moonshot_king  <->  reddit:moonshotking
  Found 1 match(es)
```

---

## Example 3: Bulk CSV Import

**Create accounts.csv:**
```csv
handle,display_name,email
alpha_trader,Alpha Trader,alpha@gmail.com
alpha_trade,Alpha Trader,alpha@gmail.com
beta_user,Beta User,beta@yahoo.com
```

```bash
python identityresolver.py import --file accounts.csv --platform stocktwits
```

**Expected output:**
```
[OK] Import complete: 3 added, 0 duplicates skipped, 0 errors
```

---

## Example 4: Custom CSV Column Names

When the CSV doesn't use default column names:

**Create accounts2.csv:**
```csv
username,full_name,contact_email
moonshot_pro,Moonshot Pro,ms@proton.me
moon_shot_pro,Moon Shot Pro,
```

```bash
python identityresolver.py import \
  --file accounts2.csv \
  --platform reddit \
  --handle-col username \
  --name-col full_name \
  --email-col contact_email
```

---

## Example 5: Build Clusters at Different Thresholds

```bash
# Conservative clustering (STRONG matches only)
python identityresolver.py cluster --min-score 80

# Standard clustering (default, PROBABLE+)
python identityresolver.py cluster --min-score 60

# Aggressive clustering (WEAK matches included - use with care)
python identityresolver.py cluster --min-score 40
```

---

## Example 6: Export SAME_PERSON Edges for InvestigationWeb3D

```bash
# Export all clusters to file
python identityresolver.py export --output same_person_edges.json

# Export and print to stdout (for piping)
python identityresolver.py export --format json
```

**Load into InvestigationWeb3D:**
```bash
# Using curl to post to InvestigationWeb3D API
curl -X POST http://localhost:8000/api/graph/import \
  -H "Content-Type: application/json" \
  -d @same_person_edges.json
```

---

## Example 7: JSON Output for Programmatic Use

```bash
# Get matches as JSON
python identityresolver.py resolve \
  --handle moonshot_king \
  --platform twitter \
  --format json

# Get database stats as JSON
python identityresolver.py status --format json
```

**JSON stats output:**
```json
{
  "records": 9,
  "matches": 36,
  "actionable_matches": 8,
  "clusters": 3,
  "platforms": ["twitter", "reddit", "stocktwits", "discord", "wallstreetbets"],
  "db_path": "C:\\Users\\...\\identity.db"
}
```

---

## Example 8: Email-Heavy Investigation

When you have email data as primary signal:

```bash
python identityresolver.py add \
  --platform twitter \
  --handle user_abc \
  --email "suspect@proton.me"

python identityresolver.py add \
  --platform reddit \
  --handle completely_different_name \
  --email "suspect@proton.me"

# Weight heavily toward email
python identityresolver.py resolve \
  --handle user_abc \
  --platform twitter \
  --email-weight 0.70 \
  --username-weight 0.20 \
  --name-weight 0.10 \
  --verbose
```

**Expected:** Even with different handles, exact email match drives high score.

---

## Example 9: Verbose Mode for Score Debugging

```bash
python identityresolver.py resolve \
  --handle techguru88 \
  --platform twitter \
  --verbose
```

**Expected output includes signal breakdown:**
```
  [STRONG] (81.5)   twitter:techguru88  <->  reddit:tech_guru_88
           Signals: username=100.0, email=100.0, name=44.4
           * Stemmed match: 'techguru' vs 'tech_guru' (score 88.9)
           * Soundex phonetic match: T226
           * Exact email match: techguru88@gmail.com
```

---

## Example 10: Use a Custom Project Database

```bash
# Create investigation-specific database
python identityresolver.py --db D:\FINAI\cases\case_002.db demo

# Add to specific case
python identityresolver.py \
  --db D:\FINAI\cases\case_002.db \
  add --platform twitter --handle suspect_account

# Build clusters for this case
python identityresolver.py \
  --db D:\FINAI\cases\case_002.db \
  cluster --min-score 65

# Export for InvestigationWeb3D
python identityresolver.py \
  --db D:\FINAI\cases\case_002.db \
  export --output D:\FINAI\cases\case_002_edges.json
```

---

## Example 11: Reset and Rebuild

```bash
# Clear just the match cache (records preserved)
python identityresolver.py clean --matches --confirm

# Rebuild clusters from scratch
python identityresolver.py cluster --rebuild --min-score 65

# Full reset (nuclear option)
python identityresolver.py clean --all --confirm
```

---

## Example 12: Full FINAI Investigation Pipeline

Complete end-to-end workflow for a pump-and-dump investigation:

```bash
# Step 1: Import known accounts from SEC filing mentions
python identityresolver.py import \
  --file D:\FINAI\investigations\ticker_XYZ\accounts.csv \
  --platform stocktwits \
  --db D:\FINAI\cases\ticker_xyz.db

# Step 2: Add discovered accounts manually
python identityresolver.py --db D:\FINAI\cases\ticker_xyz.db \
  add --platform twitter --handle pump_king_88 --name "Pump King"

python identityresolver.py --db D:\FINAI\cases\ticker_xyz.db \
  add --platform reddit --handle pumpking88 --name "The Pump King"

# Step 3: Resolve matches for a suspect
python identityresolver.py --db D:\FINAI\cases\ticker_xyz.db \
  resolve --handle pump_king_88 --platform twitter --verbose

# Step 4: Build clusters (use STRONG threshold for legal confidence)
python identityresolver.py --db D:\FINAI\cases\ticker_xyz.db \
  cluster --min-score 80 --rebuild

# Step 5: Check stats
python identityresolver.py --db D:\FINAI\cases\ticker_xyz.db status

# Step 6: Export for InvestigationWeb3D
python identityresolver.py --db D:\FINAI\cases\ticker_xyz.db \
  export --output D:\FINAI\cases\ticker_xyz_identity_edges.json

# Step 7: Load into InvestigationWeb3D
# Open http://localhost:8000 and use Import Graph
# Or POST to /api/graph/import
```

---

*IdentityResolver v1.0.0 | Built by ATLAS | Team Brain / Metaphy LLC | 2026*
