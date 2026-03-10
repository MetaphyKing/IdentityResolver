"""
IdentityResolver v1.0.0
Cross-Platform Identity Linker for Financial Surveillance

Given a username, email, display name, or profile image, find all matching
accounts across platforms and build SAME_PERSON edges for InvestigationWeb3D.

Built by: ATLAS (Team Brain Implementation Lead)
For: Logan Smith / Metaphy LLC — FINAI Suite (PRIVATE)
Date: 2026-03-10
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import sys
import unicodedata
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# ─────────────────────────────────────────────────────────────────────────────
# VERSION & CONFIG
# ─────────────────────────────────────────────────────────────────────────────

VERSION = "1.0.0"
DEFAULT_DB = Path.home() / ".identityresolver" / "identity.db"

# Default match thresholds
THRESHOLD_EXACT = 95.0
THRESHOLD_STRONG = 80.0
THRESHOLD_PROBABLE = 60.0
THRESHOLD_WEAK = 40.0

# Default scoring weights
DEFAULT_WEIGHTS = {
    "username": 0.40,
    "display_name": 0.30,
    "email": 0.20,
    "image": 0.10,
}

PLATFORMS = [
    "twitter", "reddit", "stocktwits", "discord", "telegram",
    "facebook", "instagram", "linkedin", "youtube", "github",
    "4chan", "wallstreetbets", "seekingalpha", "investorshub",
    "tradingview", "finviz", "custom"
]

# ─────────────────────────────────────────────────────────────────────────────
# DATA CLASSES
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class IdentityRecord:
    """A single account identity record from any platform."""
    record_id: str
    platform: str
    handle: str
    display_name: str = ""
    email: str = ""
    image_hash: str = ""
    account_created: str = ""
    extra_data: dict = field(default_factory=dict)
    added_at: str = field(default_factory=lambda: _now())

    def has_email(self) -> bool:
        return bool(self.email and self.email.strip())

    def has_image(self) -> bool:
        return bool(self.image_hash and self.image_hash.strip())

    def has_display_name(self) -> bool:
        return bool(self.display_name and self.display_name.strip())


@dataclass
class MatchResult:
    """Scored match between two identity records."""
    match_id: str
    record_a_id: str
    record_b_id: str
    username_score: float = -1.0   # -1 = not computed (no data)
    email_score: float = -1.0
    display_name_score: float = -1.0
    image_score: float = -1.0
    combined_score: float = 0.0
    match_level: str = "NO_MATCH"
    reasoning: list = field(default_factory=list)
    computed_at: str = field(default_factory=lambda: _now())

    def is_actionable(self) -> bool:
        return self.match_level in ("EXACT", "STRONG", "PROBABLE")


@dataclass
class IdentityCluster:
    """A resolved identity cluster — multiple accounts belonging to one person."""
    cluster_id: str
    record_ids: list = field(default_factory=list)
    canonical_handle: str = ""
    confidence: float = 0.0
    created_at: str = field(default_factory=lambda: _now())
    updated_at: str = field(default_factory=lambda: _now())

    def to_same_person_edges(self, records: dict) -> list:
        """Generate InvestigationWeb3D SAME_PERSON edges for this cluster."""
        edges = []
        ids = self.record_ids
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                rec_a = records.get(ids[i])
                rec_b = records.get(ids[j])
                if rec_a and rec_b:
                    edges.append({
                        "edge_type": "SAME_PERSON",
                        "source_id": ids[i],
                        "target_id": ids[j],
                        "source_handle": f"{rec_a.platform}:{rec_a.handle}",
                        "target_handle": f"{rec_b.platform}:{rec_b.handle}",
                        "cluster_id": self.cluster_id,
                        "confidence": round(self.confidence, 2),
                        "canonical": self.canonical_handle,
                    })
        return edges


# ─────────────────────────────────────────────────────────────────────────────
# UTILITY FUNCTIONS
# ─────────────────────────────────────────────────────────────────────────────

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_handle(handle: str) -> str:
    """Strip @, lowercase, remove trailing/leading whitespace."""
    return handle.lstrip("@").strip().lower()


def _normalize_text(text: str) -> str:
    """Lowercase, strip accents, remove punctuation, collapse whitespace."""
    text = text.lower().strip()
    # Normalize unicode to ASCII
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    # Remove punctuation
    text = re.sub(r"[^\w\s]", " ", text)
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _strip_handle_suffix(handle: str) -> str:
    """Remove common suffixes: _official, _real, trailing digits, _v2, etc."""
    # Remove trailing digits/version markers
    stem = re.sub(r"[_\-]?(official|real|v\d+|\d+)$", "", handle, flags=re.IGNORECASE)
    # Remove platform prefixes sometimes included
    stem = re.sub(r"^(the|real|official)[_\-]?", "", stem, flags=re.IGNORECASE)
    return stem or handle


# ─────────────────────────────────────────────────────────────────────────────
# LEVENSHTEIN DISTANCE (stdlib-only implementation)
# ─────────────────────────────────────────────────────────────────────────────

def levenshtein(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)

    # Use two-row DP for memory efficiency
    prev = list(range(len(b) + 1))
    curr = [0] * (len(b) + 1)

    for i, ca in enumerate(a, 1):
        curr[0] = i
        for j, cb in enumerate(b, 1):
            if ca == cb:
                curr[j] = prev[j - 1]
            else:
                curr[j] = 1 + min(prev[j], curr[j - 1], prev[j - 1])
        prev, curr = curr, prev

    return prev[len(b)]


def normalized_levenshtein_score(a: str, b: str) -> float:
    """Return similarity score 0-100 (100 = identical)."""
    if not a and not b:
        return 100.0
    if not a or not b:
        return 0.0
    max_len = max(len(a), len(b))
    dist = levenshtein(a, b)
    return max(0.0, 100.0 * (1.0 - dist / max_len))


# ─────────────────────────────────────────────────────────────────────────────
# SOUNDEX (American Metaphone variant, stdlib-only)
# ─────────────────────────────────────────────────────────────────────────────

def soundex(name: str) -> str:
    """Compute Soundex code for phonetic matching."""
    if not name:
        return "0000"
    name = re.sub(r"[^a-zA-Z]", "", name).upper()
    if not name:
        return "0000"

    mapping = {
        "BFPV": "1", "CGJKQSXYZ": "2", "DT": "3",
        "L": "4", "MN": "5", "R": "6"
    }

    def code(c):
        for letters, digit in mapping.items():
            if c in letters:
                return digit
        return "0"

    result = [name[0]]
    prev = code(name[0])

    for c in name[1:]:
        c_code = code(c)
        if c_code != "0" and c_code != prev:
            result.append(c_code)
        prev = c_code
        if len(result) == 4:
            break

    return "".join(result).ljust(4, "0")


# ─────────────────────────────────────────────────────────────────────────────
# TRIGRAM SIMILARITY
# ─────────────────────────────────────────────────────────────────────────────

def get_trigrams(text: str) -> set:
    """Extract character trigrams from text."""
    if len(text) < 3:
        return {text} if text else set()
    return {text[i:i+3] for i in range(len(text) - 2)}


def trigram_similarity(a: str, b: str) -> float:
    """Compute trigram overlap coefficient (0-100)."""
    if not a and not b:
        return 100.0
    if not a or not b:
        return 0.0
    ta = get_trigrams(a)
    tb = get_trigrams(b)
    if not ta or not tb:
        return normalized_levenshtein_score(a, b)
    intersection = len(ta & tb)
    union = len(ta | tb)
    return 100.0 * intersection / union if union > 0 else 0.0


def token_sort_similarity(a: str, b: str) -> float:
    """Sort tokens alphabetically, then compare via Levenshtein."""
    sorted_a = " ".join(sorted(a.split()))
    sorted_b = " ".join(sorted(b.split()))
    return normalized_levenshtein_score(sorted_a, sorted_b)


# ─────────────────────────────────────────────────────────────────────────────
# ANALYZERS
# ─────────────────────────────────────────────────────────────────────────────

class UsernameAnalyzer:
    """Scores similarity between two usernames/handles."""

    def score(self, handle_a: str, handle_b: str) -> tuple[float, list]:
        """Returns (score 0-100, reasoning list)."""
        if not handle_a or not handle_b:
            return -1.0, ["One or both handles missing"]

        a = _normalize_handle(handle_a)
        b = _normalize_handle(handle_b)
        reasoning = []

        if a == b:
            reasoning.append(f"Exact handle match: '{a}'")
            return 100.0, reasoning

        # Levenshtein on raw handles
        lev_score = normalized_levenshtein_score(a, b)

        # Levenshtein on stemmed handles (stripped suffixes)
        stem_a = _strip_handle_suffix(a)
        stem_b = _strip_handle_suffix(b)
        stem_score = normalized_levenshtein_score(stem_a, stem_b)

        # Soundex phonetic match
        sdx_a = soundex(re.sub(r"[^a-z]", "", a))
        sdx_b = soundex(re.sub(r"[^a-z]", "", b))
        soundex_bonus = 15.0 if sdx_a == sdx_b and sdx_a != "0000" else 0.0

        # Substring check (one contained in other)
        substr_bonus = 0.0
        if len(a) >= 3 and len(b) >= 3:
            if a in b or b in a:
                substr_bonus = 20.0
                reasoning.append(f"Handle substring match: '{a}' / '{b}'")

        # Use best of raw vs stem Levenshtein
        best_lev = max(lev_score, stem_score)
        if stem_score > lev_score:
            reasoning.append(f"Stemmed match: '{stem_a}' vs '{stem_b}' (score {stem_score:.1f})")
        else:
            reasoning.append(f"Levenshtein similarity: {lev_score:.1f}")

        if soundex_bonus > 0:
            reasoning.append(f"Soundex phonetic match: {sdx_a}")

        final = min(100.0, best_lev + soundex_bonus + substr_bonus)
        return round(final, 2), reasoning


class EmailAnalyzer:
    """Scores similarity between two email addresses."""

    PROVIDER_GROUPS = {
        "google": {"gmail.com", "googlemail.com"},
        "microsoft": {"hotmail.com", "outlook.com", "live.com", "msn.com"},
        "yahoo": {"yahoo.com", "yahoo.co.uk", "ymail.com"},
        "proton": {"protonmail.com", "pm.me", "proton.me"},
        "icloud": {"icloud.com", "me.com", "mac.com"},
    }

    def _provider_group(self, domain: str) -> Optional[str]:
        for group, domains in self.PROVIDER_GROUPS.items():
            if domain in domains:
                return group
        return None

    def score(self, email_a: str, email_b: str) -> tuple[float, list]:
        """Returns (score 0-100, reasoning list). -1 if no emails."""
        if not email_a or not email_b:
            return -1.0, ["One or both emails missing"]

        a = email_a.strip().lower()
        b = email_b.strip().lower()
        reasoning = []

        if a == b:
            reasoning.append(f"Exact email match: {a}")
            return 100.0, reasoning

        # Parse local part and domain
        if "@" not in a or "@" not in b:
            return normalized_levenshtein_score(a, b), ["Malformed email(s), using string similarity"]

        local_a, domain_a = a.rsplit("@", 1)
        local_b, domain_b = b.rsplit("@", 1)

        # Local part similarity
        local_score = normalized_levenshtein_score(local_a, local_b)
        reasoning.append(f"Email local-part similarity: {local_score:.1f}")

        # Domain comparison
        domain_bonus = 0.0
        if domain_a == domain_b:
            domain_bonus = 20.0
            reasoning.append(f"Same email domain: {domain_a}")
        else:
            grp_a = self._provider_group(domain_a)
            grp_b = self._provider_group(domain_b)
            if grp_a and grp_a == grp_b:
                domain_bonus = 5.0
                reasoning.append(f"Same email provider group: {grp_a}")
            # Custom domain match (non-free provider, same domain)
            common_providers = {"gmail", "yahoo", "hotmail", "outlook", "live", "icloud", "proton"}
            if domain_a == domain_b and not any(p in domain_a for p in common_providers):
                domain_bonus = 30.0
                reasoning.append(f"Same custom domain: {domain_a} (strong signal)")

        final = min(100.0, local_score * 0.8 + domain_bonus)
        return round(final, 2), reasoning


class DisplayNameAnalyzer:
    """Scores similarity between two display names."""

    ABBREVIATIONS = {
        "mr": "mister", "mrs": "missus", "dr": "doctor", "jr": "junior",
        "sr": "senior", "iv": "four", "iii": "three", "ii": "two",
    }

    def _expand_abbreviations(self, text: str) -> str:
        tokens = text.split()
        expanded = [self.ABBREVIATIONS.get(t, t) for t in tokens]
        return " ".join(expanded)

    def score(self, name_a: str, name_b: str) -> tuple[float, list]:
        """Returns (score 0-100, reasoning list)."""
        if not name_a or not name_b:
            return -1.0, ["One or both display names missing"]

        a = _normalize_text(name_a)
        b = _normalize_text(name_b)
        a = self._expand_abbreviations(a)
        b = self._expand_abbreviations(b)
        reasoning = []

        if a == b:
            reasoning.append(f"Exact display name match: '{a}'")
            return 100.0, reasoning

        trig = trigram_similarity(a, b)
        tok_sort = token_sort_similarity(a, b)
        final = max(trig, tok_sort)

        reasoning.append(f"Trigram similarity: {trig:.1f}")
        reasoning.append(f"Token-sort similarity: {tok_sort:.1f}")

        return round(final, 2), reasoning


class ImageHashAnalyzer:
    """Scores similarity between two profile image perceptual hashes."""

    def __init__(self):
        self._pillow_available = False
        try:
            from PIL import Image
            self._pillow_available = True
        except ImportError:
            pass

    def compute_hash(self, image_path: str) -> Optional[str]:
        """Compute pHash for an image file. Returns hex string or None."""
        if not self._pillow_available:
            return None
        try:
            from PIL import Image
            img = Image.open(image_path).convert("L").resize((32, 32))
            pixels = list(img.getdata())
            avg = sum(pixels) / len(pixels)
            bits = "".join("1" if p >= avg else "0" for p in pixels)
            # Encode as hex
            return hex(int(bits, 2))[2:].zfill(256 // 4)
        except Exception:
            return None

    def hamming_distance(self, hash_a: str, hash_b: str) -> int:
        """Count differing bits between two hex hashes."""
        try:
            int_a = int(hash_a, 16)
            int_b = int(hash_b, 16)
            xor = int_a ^ int_b
            return bin(xor).count("1")
        except (ValueError, TypeError):
            return 256  # Max distance if invalid

    def score(self, hash_a: str, hash_b: str) -> tuple[float, list]:
        """Returns (score 0-100, reasoning list). -1 if no hashes."""
        if not hash_a or not hash_b:
            return -1.0, ["One or both image hashes missing"]

        dist = self.hamming_distance(hash_a, hash_b)
        max_bits = max(len(hash_a), len(hash_b)) * 4  # hex chars × 4 bits
        if max_bits == 0:
            return -1.0, ["Invalid hash format"]

        similarity = max(0.0, 100.0 * (1.0 - dist / max_bits))
        reasoning = [f"Image pHash Hamming distance: {dist}/{max_bits} bits ({similarity:.1f}% similar)"]
        return round(similarity, 2), reasoning


# ─────────────────────────────────────────────────────────────────────────────
# MATCH ENGINE
# ─────────────────────────────────────────────────────────────────────────────

class MatchEngine:
    """Orchestrates all analyzers to produce a combined MatchResult."""

    def __init__(self, weights: dict = None):
        self.weights = weights or DEFAULT_WEIGHTS.copy()
        self.username_analyzer = UsernameAnalyzer()
        self.email_analyzer = EmailAnalyzer()
        self.display_name_analyzer = DisplayNameAnalyzer()
        self.image_analyzer = ImageHashAnalyzer()

    def _score_to_level(self, score: float) -> str:
        if score >= THRESHOLD_EXACT:
            return "EXACT"
        elif score >= THRESHOLD_STRONG:
            return "STRONG"
        elif score >= THRESHOLD_PROBABLE:
            return "PROBABLE"
        elif score >= THRESHOLD_WEAK:
            return "WEAK"
        return "NO_MATCH"

    def compare(self, rec_a: IdentityRecord, rec_b: IdentityRecord) -> MatchResult:
        """Compare two identity records and return a scored MatchResult."""
        all_reasoning = []

        # Username score
        u_score, u_reason = self.username_analyzer.score(rec_a.handle, rec_b.handle)
        all_reasoning.extend(u_reason)

        # Email score
        e_score, e_reason = self.email_analyzer.score(rec_a.email, rec_b.email)
        all_reasoning.extend(e_reason)

        # Display name score
        n_score, n_reason = self.display_name_analyzer.score(rec_a.display_name, rec_b.display_name)
        all_reasoning.extend(n_reason)

        # Image score
        i_score, i_reason = self.image_analyzer.score(rec_a.image_hash, rec_b.image_hash)
        all_reasoning.extend(i_reason)

        # Weighted combination (only use available signals)
        total_weight = 0.0
        weighted_sum = 0.0

        for score, key in [(u_score, "username"), (e_score, "email"),
                           (n_score, "display_name"), (i_score, "image")]:
            if score >= 0:
                w = self.weights.get(key, 0.0)
                weighted_sum += score * w
                total_weight += w

        if total_weight > 0:
            combined = weighted_sum / total_weight
        else:
            combined = 0.0

        combined = round(min(100.0, max(0.0, combined)), 2)
        match_level = self._score_to_level(combined)

        return MatchResult(
            match_id=str(uuid.uuid4()),
            record_a_id=rec_a.record_id,
            record_b_id=rec_b.record_id,
            username_score=u_score,
            email_score=e_score,
            display_name_score=n_score,
            image_score=i_score,
            combined_score=combined,
            match_level=match_level,
            reasoning=all_reasoning,
        )


# ─────────────────────────────────────────────────────────────────────────────
# IDENTITY DATABASE
# ─────────────────────────────────────────────────────────────────────────────

class IdentityDB:
    """SQLite persistence layer for identity records, matches, and clusters."""

    SCHEMA = """
    PRAGMA journal_mode=WAL;
    PRAGMA foreign_keys=ON;

    CREATE TABLE IF NOT EXISTS identity_records (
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
    CREATE INDEX IF NOT EXISTS idx_handle ON identity_records(handle);
    CREATE INDEX IF NOT EXISTS idx_platform ON identity_records(platform);
    CREATE INDEX IF NOT EXISTS idx_email ON identity_records(email);

    CREATE TABLE IF NOT EXISTS match_results (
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
        computed_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_match_score ON match_results(combined_score DESC);

    CREATE TABLE IF NOT EXISTS identity_clusters (
        cluster_id TEXT PRIMARY KEY,
        canonical_handle TEXT NOT NULL,
        confidence REAL NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS cluster_members (
        cluster_id TEXT NOT NULL,
        record_id TEXT NOT NULL,
        PRIMARY KEY (cluster_id, record_id)
    );
    """

    def __init__(self, db_path: Path = None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        for stmt in self.SCHEMA.split(";"):
            stmt = stmt.strip()
            if stmt:
                self._conn.execute(stmt)
        self._conn.commit()

    def close(self):
        if self._conn:
            self._conn.close()

    # ── Records ──────────────────────────────────────────────────────────────

    def add_record(self, record: IdentityRecord) -> bool:
        """Insert record. Returns True if inserted, False if duplicate handle+platform."""
        existing = self._conn.execute(
            "SELECT record_id FROM identity_records WHERE platform=? AND handle=?",
            (record.platform, _normalize_handle(record.handle))
        ).fetchone()
        if existing:
            return False

        self._conn.execute(
            """INSERT INTO identity_records
            (record_id, platform, handle, display_name, email, image_hash,
             account_created, extra_data, added_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (record.record_id, record.platform, _normalize_handle(record.handle),
             record.display_name, record.email, record.image_hash,
             record.account_created, json.dumps(record.extra_data), record.added_at)
        )
        self._conn.commit()
        return True

    def get_record(self, record_id: str) -> Optional[IdentityRecord]:
        row = self._conn.execute(
            "SELECT * FROM identity_records WHERE record_id=?", (record_id,)
        ).fetchone()
        return self._row_to_record(row) if row else None

    def get_record_by_handle(self, platform: str, handle: str) -> Optional[IdentityRecord]:
        row = self._conn.execute(
            "SELECT * FROM identity_records WHERE platform=? AND handle=?",
            (platform, _normalize_handle(handle))
        ).fetchone()
        return self._row_to_record(row) if row else None

    def get_all_records(self) -> list:
        rows = self._conn.execute("SELECT * FROM identity_records ORDER BY added_at").fetchall()
        return [self._row_to_record(r) for r in rows]

    def _row_to_record(self, row) -> IdentityRecord:
        return IdentityRecord(
            record_id=row["record_id"],
            platform=row["platform"],
            handle=row["handle"],
            display_name=row["display_name"],
            email=row["email"],
            image_hash=row["image_hash"],
            account_created=row["account_created"],
            extra_data=json.loads(row["extra_data"]),
            added_at=row["added_at"],
        )

    def delete_record(self, record_id: str) -> bool:
        cur = self._conn.execute(
            "DELETE FROM identity_records WHERE record_id=?", (record_id,)
        )
        self._conn.commit()
        return cur.rowcount > 0

    # ── Match Results ─────────────────────────────────────────────────────────

    def save_match(self, match: MatchResult):
        # Use canonical ordering (smaller ID first) for dedup
        a, b = sorted([match.record_a_id, match.record_b_id])
        existing = self._conn.execute(
            "SELECT match_id FROM match_results WHERE record_a_id=? AND record_b_id=?",
            (a, b)
        ).fetchone()
        if existing:
            # Update existing match
            self._conn.execute(
                """UPDATE match_results SET combined_score=?, match_level=?,
                   username_score=?, email_score=?, display_name_score=?, image_score=?,
                   reasoning=?, computed_at=? WHERE record_a_id=? AND record_b_id=?""",
                (match.combined_score, match.match_level, match.username_score,
                 match.email_score, match.display_name_score, match.image_score,
                 json.dumps(match.reasoning), _now(), a, b)
            )
        else:
            self._conn.execute(
                """INSERT INTO match_results
                (match_id, record_a_id, record_b_id, username_score, email_score,
                 display_name_score, image_score, combined_score, match_level,
                 reasoning, computed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (str(uuid.uuid4()), a, b, match.username_score, match.email_score,
                 match.display_name_score, match.image_score, match.combined_score,
                 match.match_level, json.dumps(match.reasoning), _now())
            )
        self._conn.commit()

    def get_matches_for_record(self, record_id: str, min_score: float = 0.0) -> list:
        rows = self._conn.execute(
            """SELECT * FROM match_results
               WHERE (record_a_id=? OR record_b_id=?) AND combined_score >= ?
               ORDER BY combined_score DESC""",
            (record_id, record_id, min_score)
        ).fetchall()
        return [self._row_to_match(r) for r in rows]

    def get_all_matches(self, min_score: float = 0.0) -> list:
        rows = self._conn.execute(
            "SELECT * FROM match_results WHERE combined_score >= ? ORDER BY combined_score DESC",
            (min_score,)
        ).fetchall()
        return [self._row_to_match(r) for r in rows]

    def _row_to_match(self, row) -> MatchResult:
        return MatchResult(
            match_id=row["match_id"],
            record_a_id=row["record_a_id"],
            record_b_id=row["record_b_id"],
            username_score=row["username_score"],
            email_score=row["email_score"],
            display_name_score=row["display_name_score"],
            image_score=row["image_score"],
            combined_score=row["combined_score"],
            match_level=row["match_level"],
            reasoning=json.loads(row["reasoning"]),
            computed_at=row["computed_at"],
        )

    # ── Clusters ──────────────────────────────────────────────────────────────

    def save_cluster(self, cluster: IdentityCluster):
        self._conn.execute(
            """INSERT OR REPLACE INTO identity_clusters
               (cluster_id, canonical_handle, confidence, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?)""",
            (cluster.cluster_id, cluster.canonical_handle, cluster.confidence,
             cluster.created_at, _now())
        )
        # Clear old membership
        self._conn.execute(
            "DELETE FROM cluster_members WHERE cluster_id=?", (cluster.cluster_id,)
        )
        for rid in cluster.record_ids:
            self._conn.execute(
                "INSERT OR IGNORE INTO cluster_members (cluster_id, record_id) VALUES (?, ?)",
                (cluster.cluster_id, rid)
            )
        self._conn.commit()

    def get_all_clusters(self) -> list:
        rows = self._conn.execute(
            "SELECT * FROM identity_clusters ORDER BY confidence DESC"
        ).fetchall()
        clusters = []
        for row in rows:
            members = self._conn.execute(
                "SELECT record_id FROM cluster_members WHERE cluster_id=?",
                (row["cluster_id"],)
            ).fetchall()
            c = IdentityCluster(
                cluster_id=row["cluster_id"],
                record_ids=[m["record_id"] for m in members],
                canonical_handle=row["canonical_handle"],
                confidence=row["confidence"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            clusters.append(c)
        return clusters

    def clear_clusters(self):
        self._conn.execute("DELETE FROM cluster_members")
        self._conn.execute("DELETE FROM identity_clusters")
        self._conn.commit()

    def stats(self) -> dict:
        records = self._conn.execute("SELECT COUNT(*) FROM identity_records").fetchone()[0]
        matches = self._conn.execute("SELECT COUNT(*) FROM match_results").fetchone()[0]
        clusters = self._conn.execute("SELECT COUNT(*) FROM identity_clusters").fetchone()[0]
        actionable = self._conn.execute(
            "SELECT COUNT(*) FROM match_results WHERE match_level IN ('EXACT','STRONG','PROBABLE')"
        ).fetchone()[0]
        platforms = self._conn.execute(
            "SELECT DISTINCT platform FROM identity_records"
        ).fetchall()
        return {
            "records": records,
            "matches": matches,
            "actionable_matches": actionable,
            "clusters": clusters,
            "platforms": [p["platform"] for p in platforms],
            "db_path": str(self.db_path),
        }

    def reset(self):
        self._conn.execute("DELETE FROM cluster_members")
        self._conn.execute("DELETE FROM identity_clusters")
        self._conn.execute("DELETE FROM match_results")
        self._conn.execute("DELETE FROM identity_records")
        self._conn.commit()


# ─────────────────────────────────────────────────────────────────────────────
# CLUSTER BUILDER
# ─────────────────────────────────────────────────────────────────────────────

class ClusterBuilder:
    """Merges MatchResults into IdentityClusters using Union-Find."""

    def __init__(self, min_score: float = THRESHOLD_PROBABLE):
        self.min_score = min_score

    def build(self, records: list, matches: list) -> list:
        """Build clusters from records and their match results."""
        # Union-Find structure
        parent = {r.record_id: r.record_id for r in records}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]  # path compression
                x = parent[x]
            return x

        def union(x, y):
            px, py = find(x), find(y)
            if px != py:
                parent[py] = px

        # Merge pairs above threshold
        for match in matches:
            if match.combined_score >= self.min_score:
                a_id = match.record_a_id
                b_id = match.record_b_id
                if a_id in parent and b_id in parent:
                    union(a_id, b_id)

        # Group by root
        groups = {}
        for r in records:
            root = find(r.record_id)
            groups.setdefault(root, []).append(r.record_id)

        # Build cluster objects (only clusters with 2+ members)
        clusters = []
        for root, member_ids in groups.items():
            if len(member_ids) < 2:
                continue

            # Confidence = average of match scores for all pairs in cluster
            scores = []
            for match in matches:
                if (match.record_a_id in member_ids and
                        match.record_b_id in member_ids and
                        match.combined_score >= self.min_score):
                    scores.append(match.combined_score)

            confidence = sum(scores) / len(scores) if scores else self.min_score

            # Pick canonical handle: shortest normalized handle as best guess
            record_map = {r.record_id: r for r in records}
            canonical = min(
                member_ids,
                key=lambda rid: len(record_map[rid].handle) if rid in record_map else 999
            )
            canonical_handle = record_map[canonical].handle if canonical in record_map else "unknown"

            clusters.append(IdentityCluster(
                cluster_id=str(uuid.uuid4()),
                record_ids=member_ids,
                canonical_handle=canonical_handle,
                confidence=round(confidence, 2),
            ))

        return clusters


# ─────────────────────────────────────────────────────────────────────────────
# InvestigationWeb3D EXPORTER
# ─────────────────────────────────────────────────────────────────────────────

class Iw3DExporter:
    """Exports identity clusters as SAME_PERSON edges for InvestigationWeb3D."""

    def export(self, clusters: list, records: list, output_path: str = None) -> dict:
        record_map = {r.record_id: r for r in records}
        all_edges = []
        all_nodes = []
        seen_nodes = set()

        for cluster in clusters:
            edges = cluster.to_same_person_edges(record_map)
            all_edges.extend(edges)

            # Generate node definitions for each member
            for rid in cluster.record_ids:
                if rid not in seen_nodes:
                    seen_nodes.add(rid)
                    rec = record_map.get(rid)
                    if rec:
                        all_nodes.append({
                            "node_id": rid,
                            "node_type": "PERSON",
                            "label": rec.handle,
                            "properties": {
                                "platform": rec.platform,
                                "display_name": rec.display_name,
                                "cluster_id": cluster.cluster_id,
                                "canonical": cluster.canonical_handle,
                                "cluster_confidence": cluster.confidence,
                            }
                        })

        export_data = {
            "export_format": "InvestigationWeb3D_v1",
            "exported_at": _now(),
            "exported_by": "IdentityResolver v1.0.0",
            "stats": {
                "clusters": len(clusters),
                "nodes": len(all_nodes),
                "same_person_edges": len(all_edges),
            },
            "nodes": all_nodes,
            "edges": all_edges,
        }

        if output_path:
            Path(output_path).write_text(json.dumps(export_data, indent=2))
            print(f"[OK] Exported {export_data['stats']['same_person_edges']} SAME_PERSON edge(s) to {output_path}")

        return export_data


# ─────────────────────────────────────────────────────────────────────────────
# DEMO DATA
# ─────────────────────────────────────────────────────────────────────────────

DEMO_RECORDS = [
    # Actor 1: "TechGuru88" — operates across multiple platforms
    {"platform": "twitter", "handle": "TechGuru88", "display_name": "Tech Guru",
     "email": "techguru88@gmail.com"},
    {"platform": "reddit", "handle": "tech_guru_88", "display_name": "TechGuru",
     "email": "techguru88@gmail.com"},
    {"platform": "stocktwits", "handle": "TechGuru_Official", "display_name": "Tech Guru Official",
     "email": "tg88@yahoo.com"},
    {"platform": "discord", "handle": "TG88", "display_name": "TechG",
     "email": ""},

    # Actor 2: "moonshot_king" — pump-and-dump promoter
    {"platform": "twitter", "handle": "moonshot_king", "display_name": "Moonshot King",
     "email": "king.moonshot@protonmail.com"},
    {"platform": "reddit", "handle": "MoonshotKing", "display_name": "The Moonshot King",
     "email": ""},
    {"platform": "wallstreetbets", "handle": "moonshotkng", "display_name": "Moon Shot King",
     "email": ""},

    # Actor 3: "sarah_m" — unrelated account (should NOT cluster with above)
    {"platform": "twitter", "handle": "sarah_m", "display_name": "Sarah Mitchell",
     "email": "sarah.mitchell@outlook.com"},
    {"platform": "linkedin", "handle": "sarahmitchell", "display_name": "Sarah Mitchell",
     "email": "sarah.mitchell@outlook.com"},
]


# ─────────────────────────────────────────────────────────────────────────────
# OUTPUT HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _print_match(match: MatchResult, rec_a: IdentityRecord, rec_b: IdentityRecord,
                 verbose: bool = False):
    level_colors = {
        "EXACT": "[GREEN]", "STRONG": "[YELLOW]", "PROBABLE": "[ORANGE]",
        "WEAK": "[RED]", "NO_MATCH": "[GRAY]"
    }
    icon = level_colors.get(match.match_level, "[?]")
    print(f"  {icon} {match.match_level:8s} ({match.combined_score:5.1f}) "
          f"  {rec_a.platform}:{rec_a.handle}  ↔  {rec_b.platform}:{rec_b.handle}")
    if verbose:
        scores = []
        if match.username_score >= 0:
            scores.append(f"username={match.username_score:.1f}")
        if match.email_score >= 0:
            scores.append(f"email={match.email_score:.1f}")
        if match.display_name_score >= 0:
            scores.append(f"name={match.display_name_score:.1f}")
        if match.image_score >= 0:
            scores.append(f"image={match.image_score:.1f}")
        if scores:
            print(f"           Signals: {', '.join(scores)}")
        for r in match.reasoning[:3]:
            print(f"           • {r}")


def _print_cluster(cluster: IdentityCluster, records: dict):
    print(f"\n  [CLUSTER] {cluster.cluster_id[:8]}  "
          f"canonical='{cluster.canonical_handle}'  "
          f"confidence={cluster.confidence:.1f}")
    for rid in cluster.record_ids:
        rec = records.get(rid)
        if rec:
            print(f"     • [{rec.platform:15s}] {rec.handle}"
                  + (f" ({rec.display_name})" if rec.display_name else ""))


# ─────────────────────────────────────────────────────────────────────────────
# CLI COMMANDS
# ─────────────────────────────────────────────────────────────────────────────

def cmd_add(args, db: IdentityDB):
    """Add a single identity record to the database."""
    if not args.handle:
        print("Error: --handle is required")
        return 1
    if not args.platform:
        print("Error: --platform is required")
        return 1

    # Compute image hash if path provided
    image_hash = ""
    if args.image:
        analyzer = ImageHashAnalyzer()
        image_hash = analyzer.compute_hash(args.image) or ""
        if not image_hash:
            print("Warning: Could not compute image hash (check Pillow installation or file path)")

    record = IdentityRecord(
        record_id=str(uuid.uuid4()),
        platform=args.platform.lower(),
        handle=args.handle,
        display_name=args.name or "",
        email=args.email or "",
        image_hash=image_hash,
    )

    inserted = db.add_record(record)
    if inserted:
        print(f"[OK] Added: [{record.platform}] {record.handle} (id={record.record_id[:8]})")
        return 0
    else:
        print(f"[WARN] Duplicate: [{args.platform}] {args.handle} already exists")
        return 0


def cmd_resolve(args, db: IdentityDB, engine: MatchEngine):
    """Resolve matches for a specific identity record."""
    all_records = db.get_all_records()
    if len(all_records) < 2:
        print("No records to match against. Add more records first.")
        return 0

    # Find target record
    target = None
    if args.id:
        target = db.get_record(args.id)
    elif args.handle and args.platform:
        target = db.get_record_by_handle(args.platform, args.handle)
    elif args.handle:
        # Search across all platforms
        for rec in all_records:
            if _normalize_handle(rec.handle) == _normalize_handle(args.handle):
                target = rec
                break

    if not target:
        print("Error: Record not found. Check --handle/--platform/--id")
        return 1

    print(f"\n🔍 Resolving: [{target.platform}] {target.handle}"
          + (f" ({target.display_name})" if target.display_name else ""))
    print(f"   ID: {target.record_id}")
    print(f"   {'─' * 60}")

    min_score = getattr(args, "min_score", THRESHOLD_WEAK)
    matches_found = 0

    for rec in all_records:
        if rec.record_id == target.record_id:
            continue
        match = engine.compare(target, rec)
        db.save_match(match)
        if match.combined_score >= min_score:
            _print_match(match, target, rec, verbose=getattr(args, "verbose", False))
            matches_found += 1

    if matches_found == 0:
        print(f"  No matches above score {min_score}")
    else:
        print(f"\n  Found {matches_found} match(es)")

    if args.format == "json":
        matches = db.get_matches_for_record(target.record_id, min_score)
        output = [asdict(m) for m in matches]
        print(json.dumps(output, indent=2))

    return 0


def cmd_cluster(args, db: IdentityDB, engine: MatchEngine):
    """Build identity clusters from all match results."""
    all_records = db.get_all_records()
    if len(all_records) < 2:
        print("Need at least 2 records to cluster.")
        return 0

    print(f"⚙️  Computing all pairwise matches ({len(all_records)} records)...")
    total = len(all_records)
    count = 0
    for i in range(total):
        for j in range(i + 1, total):
            match = engine.compare(all_records[i], all_records[j])
            db.save_match(match)
            count += 1

    print(f"   Computed {count} matches.")

    min_score = getattr(args, "min_score", THRESHOLD_PROBABLE)
    all_matches = db.get_all_matches(min_score=THRESHOLD_WEAK)

    if getattr(args, "rebuild", False):
        db.clear_clusters()

    builder = ClusterBuilder(min_score=min_score)
    clusters = builder.build(all_records, all_matches)

    record_map = {r.record_id: r for r in all_records}

    if not clusters:
        print(f"\n📊 No clusters found above score {min_score}")
        return 0

    print(f"\n📊 Found {len(clusters)} identity cluster(s) (min score: {min_score}):\n")
    for cluster in clusters:
        db.save_cluster(cluster)
        _print_cluster(cluster, record_map)

    return 0


def cmd_export(args, db: IdentityDB):
    """Export SAME_PERSON edges for InvestigationWeb3D."""
    clusters = db.get_all_clusters()
    if not clusters:
        print("No clusters found. Run 'cluster' first.")
        return 1

    all_records = db.get_all_records()
    exporter = Iw3DExporter()
    output_path = getattr(args, "output", None)
    export_data = exporter.export(clusters, all_records, output_path)

    if args.format == "json" or not output_path:
        print(json.dumps(export_data, indent=2))
    else:
        print(f"✅ Exported {export_data['stats']['same_person_edges']} SAME_PERSON edge(s) to {output_path}")

    return 0


def cmd_status(args, db: IdentityDB):
    """Show database statistics."""
    stats = db.stats()

    if args.format == "json":
        print(json.dumps(stats, indent=2))
        return 0

    print("\n📊 IdentityResolver Database Status")
    print(f"   {'─' * 40}")
    print(f"   Records:           {stats['records']}")
    print(f"   Matches computed:  {stats['matches']}")
    print(f"   Actionable matches:{stats['actionable_matches']}")
    print(f"   Clusters:          {stats['clusters']}")
    print(f"   Platforms:         {', '.join(stats['platforms']) or 'none'}")
    print(f"   Database:          {stats['db_path']}")
    return 0


def cmd_import(args, db: IdentityDB):
    """Bulk import identity records from a CSV file."""
    if not args.file:
        print("Error: --file is required")
        return 1

    csv_path = Path(args.file)
    if not csv_path.exists():
        print(f"Error: File not found: {args.file}")
        return 1

    handle_col = getattr(args, "handle_col", "handle") or "handle"
    name_col = getattr(args, "name_col", "display_name") or "display_name"
    email_col = getattr(args, "email_col", "email") or "email"
    platform = getattr(args, "platform", "custom") or "custom"

    added = 0
    skipped = 0
    errors = 0

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []

        if handle_col not in headers:
            print(f"Error: Column '{handle_col}' not found. Available: {headers}")
            print("Use --handle-col to specify the correct column name")
            return 1

        for row in reader:
            handle = row.get(handle_col, "").strip()
            if not handle:
                errors += 1
                continue

            record = IdentityRecord(
                record_id=str(uuid.uuid4()),
                platform=platform.lower(),
                handle=handle,
                display_name=row.get(name_col, "").strip() if name_col in headers else "",
                email=row.get(email_col, "").strip() if email_col in headers else "",
            )

            if db.add_record(record):
                added += 1
            else:
                skipped += 1

        print(f"[OK] Import complete: {added} added, {skipped} duplicates skipped, {errors} errors")
    return 0


def cmd_demo(args, db: IdentityDB, engine: MatchEngine):
    """Run built-in demo with sample financial actors."""
    print("\n[ATLAS] IdentityResolver Demo -- Financial Actor Identity Resolution")
    print("=" * 60)
    print("Adding 9 demo accounts across 3 actors...")
    print()

    added = 0
    for rec_data in DEMO_RECORDS:
        record = IdentityRecord(
            record_id=str(uuid.uuid4()),
            **rec_data
        )
        if db.add_record(record):
            added += 1
            print(f"  + [{rec_data['platform']:15s}] {rec_data['handle']}")

    print(f"\n  Added {added} records.\n")
    print("-" * 60)
    print("Computing pairwise matches...")

    all_records = db.get_all_records()
    for i in range(len(all_records)):
        for j in range(i + 1, len(all_records)):
            match = engine.compare(all_records[i], all_records[j])
            db.save_match(match)

    print("\nMatch Results (score >= 40):")
    print("-" * 60)
    all_matches = sorted(db.get_all_matches(min_score=40.0),
                         key=lambda m: m.combined_score, reverse=True)
    record_map = {r.record_id: r for r in all_records}
    for match in all_matches:
        ra = record_map.get(match.record_a_id)
        rb = record_map.get(match.record_b_id)
        if ra and rb:
            _print_match(match, ra, rb, verbose=True)

    print("\n" + "-" * 60)
    print("Building clusters (min score: 60)...")
    builder = ClusterBuilder(min_score=60.0)
    clusters = builder.build(all_records, db.get_all_matches())

    print(f"\nFound {len(clusters)} identity cluster(s):\n")
    for cluster in clusters:
        db.save_cluster(cluster)
        _print_cluster(cluster, record_map)

    print("\n" + "-" * 60)
    print("Exporting SAME_PERSON edges for InvestigationWeb3D...")
    exporter = Iw3DExporter()
    export_data = exporter.export(clusters, all_records)
    print(f"\n  Nodes:             {export_data['stats']['nodes']}")
    print(f"  SAME_PERSON edges: {export_data['stats']['same_person_edges']}")
    print("\n  Sample edge:")
    if export_data["edges"]:
        edge = export_data["edges"][0]
        print(f"  {edge['source_handle']}  --[SAME_PERSON, confidence={edge['confidence']}]-->  {edge['target_handle']}")

    print("\n[OK] Demo complete. Database populated with sample data.")
    return 0


def cmd_clean(args, db: IdentityDB):
    """Remove records or reset the database."""
    if not getattr(args, "confirm", False):
        print("Error: --confirm required to execute clean operations")
        return 1

    if getattr(args, "all", False):
        db.reset()
        print(f"[OK] Database reset (all records, matches, clusters cleared)")
    elif getattr(args, "records", False):
        db.reset()
        print("[OK] All records cleared")
    elif getattr(args, "matches", False):
        db._conn.execute("DELETE FROM match_results")
        db._conn.commit()
        print("[OK] Match cache cleared")
    elif getattr(args, "clusters", False):
        db.clear_clusters()
        print("[OK] Clusters cleared")
    else:
        print("Specify --all, --records, --matches, or --clusters")
        return 1

    return 0


# ─────────────────────────────────────────────────────────────────────────────
# CLI PARSER
# ─────────────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="identityresolver",
        description=f"IdentityResolver v{VERSION} — Cross-Platform Identity Linker",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  identityresolver demo
  identityresolver add --platform twitter --handle TechGuru88 --name "Tech Guru"
  identityresolver resolve --handle TechGuru88 --platform twitter
  identityresolver cluster --min-score 60
  identityresolver export --output same_person_edges.json
  identityresolver status
  identityresolver import --file accounts.csv --platform stocktwits
        """
    )

    # Global options
    parser.add_argument("--db", default=None, metavar="PATH",
                        help=f"SQLite database path (default: {DEFAULT_DB})")
    parser.add_argument("--format", choices=["text", "json", "csv"], default="text",
                        help="Output format (default: text)")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Show detailed scoring breakdown")
    parser.add_argument("--version", action="version", version=f"IdentityResolver v{VERSION}")

    # Weight overrides
    parser.add_argument("--username-weight", type=float, default=None, metavar="W",
                        help="Weight for username signal (default: 0.40)")
    parser.add_argument("--name-weight", type=float, default=None, metavar="W",
                        help="Weight for display name signal (default: 0.30)")
    parser.add_argument("--email-weight", type=float, default=None, metavar="W",
                        help="Weight for email signal (default: 0.20)")
    parser.add_argument("--image-weight", type=float, default=None, metavar="W",
                        help="Weight for image hash signal (default: 0.10)")

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    subparsers.required = True

    # add
    p_add = subparsers.add_parser("add", help="Add identity record to database")
    p_add.add_argument("--platform", required=True, help="Platform name")
    p_add.add_argument("--handle", required=True, help="Username or handle")
    p_add.add_argument("--name", help="Display name")
    p_add.add_argument("--email", help="Email address")
    p_add.add_argument("--image", metavar="PATH", help="Profile image file path")

    # resolve
    p_resolve = subparsers.add_parser("resolve", help="Resolve matches for an identity")
    p_resolve.add_argument("--handle", help="Handle to resolve")
    p_resolve.add_argument("--platform", help="Platform (used with --handle)")
    p_resolve.add_argument("--id", help="Record ID to resolve")
    p_resolve.add_argument("--min-score", type=float, default=THRESHOLD_WEAK, metavar="N",
                           help=f"Minimum score to include (default: {THRESHOLD_WEAK})")

    # cluster
    p_cluster = subparsers.add_parser("cluster", help="Build identity clusters")
    p_cluster.add_argument("--rebuild", action="store_true",
                           help="Clear existing clusters before rebuilding")
    p_cluster.add_argument("--min-score", type=float, default=THRESHOLD_PROBABLE, metavar="N",
                           help=f"Minimum merge score (default: {THRESHOLD_PROBABLE})")

    # export
    p_export = subparsers.add_parser("export", help="Export SAME_PERSON edges for InvestigationWeb3D")
    p_export.add_argument("--cluster-id", metavar="ID", help="Specific cluster ID to export")
    p_export.add_argument("--output", metavar="PATH", help="Output JSON file path")

    # status
    subparsers.add_parser("status", help="Show database statistics")

    # import
    p_import = subparsers.add_parser("import", help="Bulk import from CSV")
    p_import.add_argument("--file", required=True, metavar="PATH", help="CSV file path")
    p_import.add_argument("--platform", default="custom", help="Platform for all records")
    p_import.add_argument("--handle-col", default="handle", metavar="COL",
                          help="Column name for handles")
    p_import.add_argument("--name-col", default="display_name", metavar="COL",
                          help="Column name for display names")
    p_import.add_argument("--email-col", default="email", metavar="COL",
                          help="Column name for emails")

    # demo
    subparsers.add_parser("demo", help="Run demo with sample financial actors")

    # clean
    p_clean = subparsers.add_parser("clean", help="Remove records or reset database")
    p_clean.add_argument("--records", action="store_true", help="Delete all records")
    p_clean.add_argument("--matches", action="store_true", help="Clear match cache")
    p_clean.add_argument("--clusters", action="store_true", help="Clear clusters")
    p_clean.add_argument("--all", action="store_true", dest="all", help="Full reset")
    p_clean.add_argument("--confirm", action="store_true", required=True,
                         help="Required confirmation flag")

    return parser


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = build_parser()
    args = parser.parse_args()

    # Build engine with weight overrides
    weights = DEFAULT_WEIGHTS.copy()
    if args.username_weight is not None:
        weights["username"] = args.username_weight
    if args.name_weight is not None:
        weights["display_name"] = args.name_weight
    if args.email_weight is not None:
        weights["email"] = args.email_weight
    if args.image_weight is not None:
        weights["image"] = args.image_weight

    # Open DB
    try:
        db = IdentityDB(db_path=args.db)
    except Exception as e:
        print(f"Error opening database: {e}")
        sys.exit(1)

    engine = MatchEngine(weights=weights)

    try:
        if args.command == "add":
            code = cmd_add(args, db)
        elif args.command == "resolve":
            code = cmd_resolve(args, db, engine)
        elif args.command == "cluster":
            code = cmd_cluster(args, db, engine)
        elif args.command == "export":
            code = cmd_export(args, db)
        elif args.command == "status":
            code = cmd_status(args, db)
        elif args.command == "import":
            code = cmd_import(args, db)
        elif args.command == "demo":
            code = cmd_demo(args, db, engine)
        elif args.command == "clean":
            code = cmd_clean(args, db)
        else:
            parser.print_help()
            code = 1
    except KeyboardInterrupt:
        print("\nInterrupted.")
        code = 130
    except Exception as e:
        print(f"Error: {e}")
        if getattr(args, "verbose", False):
            import traceback
            traceback.print_exc()
        code = 1
    finally:
        db.close()

    sys.exit(code or 0)


if __name__ == "__main__":
    main()
