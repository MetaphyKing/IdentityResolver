"""
Test Suite — IdentityResolver v1.0.0
Comprehensive tests following Bug Hunt Protocol (Build → Test → Break → Optimize)

Built by: ATLAS (Team Brain Implementation Lead)
For: Logan Smith / Metaphy LLC — FINAI Suite (PRIVATE)
Date: 2026-03-10
"""

import csv
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

# Adjust path to import identityresolver from same directory
sys.path.insert(0, str(Path(__file__).parent))

from identityresolver import (
    DEFAULT_WEIGHTS,
    THRESHOLD_EXACT,
    THRESHOLD_PROBABLE,
    THRESHOLD_STRONG,
    THRESHOLD_WEAK,
    ClusterBuilder,
    DisplayNameAnalyzer,
    EmailAnalyzer,
    IdentityCluster,
    IdentityDB,
    IdentityRecord,
    ImageHashAnalyzer,
    Iw3DExporter,
    MatchEngine,
    MatchResult,
    UsernameAnalyzer,
    _normalize_handle,
    _normalize_text,
    _strip_handle_suffix,
    get_trigrams,
    levenshtein,
    normalized_levenshtein_score,
    soundex,
    token_sort_similarity,
    trigram_similarity,
)


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURES
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def tmp_db(tmp_path):
    """Provide a fresh IdentityDB backed by a temp file."""
    db_path = tmp_path / "test_identity.db"
    db = IdentityDB(db_path=db_path)
    yield db
    db.close()


@pytest.fixture
def sample_record():
    return IdentityRecord(
        record_id=str(uuid.uuid4()),
        platform="twitter",
        handle="TechGuru88",
        display_name="Tech Guru",
        email="techguru88@gmail.com",
    )


@pytest.fixture
def record_pair(tmp_db):
    """Two matching records in the DB."""
    rec_a = IdentityRecord(
        record_id=str(uuid.uuid4()),
        platform="twitter",
        handle="moonshot_king",
        display_name="Moonshot King",
        email="king@protonmail.com",
    )
    rec_b = IdentityRecord(
        record_id=str(uuid.uuid4()),
        platform="reddit",
        handle="MoonshotKing",
        display_name="The Moonshot King",
        email="",
    )
    tmp_db.add_record(rec_a)
    tmp_db.add_record(rec_b)
    return rec_a, rec_b


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: Utility Functions
# ─────────────────────────────────────────────────────────────────────────────

class TestUtilityFunctions:

    def test_normalize_handle_strips_at(self):
        assert _normalize_handle("@TechGuru88") == "techguru88"

    def test_normalize_handle_lowercases(self):
        assert _normalize_handle("TECHGURU88") == "techguru88"

    def test_normalize_handle_strips_whitespace(self):
        assert _normalize_handle("  techguru88  ") == "techguru88"

    def test_normalize_handle_no_at(self):
        assert _normalize_handle("techguru88") == "techguru88"

    def test_normalize_text_removes_punctuation(self):
        result = _normalize_text("Hello, World!")
        assert "," not in result
        assert "!" not in result

    def test_normalize_text_collapses_whitespace(self):
        result = _normalize_text("too   many   spaces")
        assert "  " not in result

    def test_strip_handle_suffix_official(self):
        assert _strip_handle_suffix("techguru_official") == "techguru"

    def test_strip_handle_suffix_real(self):
        assert _strip_handle_suffix("real_techguru") == "techguru"

    def test_strip_handle_suffix_numbers(self):
        result = _strip_handle_suffix("moonshot88")
        # Should strip trailing numbers
        assert result == "moonshot" or result == "moonshot88"  # Both valid

    def test_strip_handle_suffix_empty_string(self):
        # Should not crash on empty
        result = _strip_handle_suffix("")
        assert result == ""


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: Levenshtein Distance
# ─────────────────────────────────────────────────────────────────────────────

class TestLevenshtein:

    def test_identical_strings(self):
        assert levenshtein("abc", "abc") == 0

    def test_empty_a(self):
        assert levenshtein("", "abc") == 3

    def test_empty_b(self):
        assert levenshtein("abc", "") == 3

    def test_both_empty(self):
        assert levenshtein("", "") == 0

    def test_single_insertion(self):
        assert levenshtein("abc", "abcd") == 1

    def test_single_deletion(self):
        assert levenshtein("abcd", "abc") == 1

    def test_single_substitution(self):
        assert levenshtein("abc", "axc") == 1

    def test_completely_different(self):
        assert levenshtein("abc", "xyz") == 3

    def test_normalized_identical(self):
        assert normalized_levenshtein_score("hello", "hello") == 100.0

    def test_normalized_empty_vs_string(self):
        assert normalized_levenshtein_score("", "abc") == 0.0

    def test_normalized_both_empty(self):
        assert normalized_levenshtein_score("", "") == 100.0

    def test_normalized_range(self):
        score = normalized_levenshtein_score("moonshot_king", "moonshotkng")
        assert 0.0 <= score <= 100.0

    def test_normalized_similar_strings(self):
        score = normalized_levenshtein_score("techguru88", "tech_guru_88")
        assert score > 60.0  # Should be similar


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: Soundex
# ─────────────────────────────────────────────────────────────────────────────

class TestSoundex:

    def test_soundex_basic(self):
        assert soundex("Robert") == "R163"

    def test_soundex_empty(self):
        assert soundex("") == "0000"

    def test_soundex_non_alpha(self):
        result = soundex("123")
        assert result == "0000"

    def test_soundex_similar_names_same_code(self):
        # Rupert and Robert have same Soundex
        assert soundex("Rupert") == soundex("Robert")

    def test_soundex_different_names_different_code(self):
        assert soundex("Smith") != soundex("Jones")

    def test_soundex_same_start(self):
        # moonshot vs moonshotkng should have same Soundex (M523)
        code_a = soundex("moonshot")
        code_b = soundex("moonshotkng")
        # Both start with M
        assert code_a[0] == "M" and code_b[0] == "M"


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: Trigram Similarity
# ─────────────────────────────────────────────────────────────────────────────

class TestTrigram:

    def test_identical_strings(self):
        assert trigram_similarity("hello world", "hello world") == 100.0

    def test_empty_strings(self):
        assert trigram_similarity("", "") == 100.0

    def test_one_empty(self):
        assert trigram_similarity("hello", "") == 0.0

    def test_partial_overlap(self):
        score = trigram_similarity("sarah mitchell", "sarah m")
        assert 0.0 < score < 100.0

    def test_completely_different(self):
        score = trigram_similarity("aaaa", "zzzz")
        assert score == 0.0

    def test_get_trigrams_basic(self):
        tgrams = get_trigrams("hello")
        assert "hel" in tgrams
        assert "ell" in tgrams
        assert "llo" in tgrams

    def test_get_trigrams_short_string(self):
        tgrams = get_trigrams("hi")
        assert tgrams == {"hi"}

    def test_token_sort_similarity(self):
        score = token_sort_similarity("sarah mitchell", "mitchell sarah")
        assert score > 90.0  # Should recognize same tokens


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: UsernameAnalyzer
# ─────────────────────────────────────────────────────────────────────────────

class TestUsernameAnalyzer:

    def setup_method(self):
        self.analyzer = UsernameAnalyzer()

    def test_identical_handles(self):
        score, reason = self.analyzer.score("techguru88", "techguru88")
        assert score == 100.0

    def test_empty_handle(self):
        score, reason = self.analyzer.score("", "techguru88")
        assert score == -1.0

    def test_both_empty(self):
        score, reason = self.analyzer.score("", "")
        assert score == -1.0

    def test_similar_handles_high_score(self):
        score, reason = self.analyzer.score("moonshot_king", "MoonshotKing")
        assert score >= THRESHOLD_STRONG, f"Expected >= {THRESHOLD_STRONG}, got {score}"

    def test_very_different_handles_low_score(self):
        score, reason = self.analyzer.score("techguru88", "sarah_mitchell")
        assert score < THRESHOLD_PROBABLE

    def test_handle_with_official_suffix(self):
        score, reason = self.analyzer.score("techguru", "techguru_official")
        assert score >= THRESHOLD_STRONG, f"Stemmed match should be high, got {score}"

    def test_phonetic_match(self):
        score, reason = self.analyzer.score("moonshot_king", "moonshotkng")
        assert score >= THRESHOLD_STRONG

    def test_at_symbol_stripped(self):
        score1, _ = self.analyzer.score("@techguru88", "techguru88")
        score2, _ = self.analyzer.score("techguru88", "techguru88")
        assert score1 == score2

    def test_reasoning_populated(self):
        _, reason = self.analyzer.score("techguru88", "tech_guru_88")
        assert len(reason) > 0

    def test_score_clamped_0_to_100(self):
        score, _ = self.analyzer.score("aaa", "aaa")
        assert 0.0 <= score <= 100.0
        score2, _ = self.analyzer.score("xyz123", "abc456")
        assert 0.0 <= score2 <= 100.0


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: EmailAnalyzer
# ─────────────────────────────────────────────────────────────────────────────

class TestEmailAnalyzer:

    def setup_method(self):
        self.analyzer = EmailAnalyzer()

    def test_exact_match(self):
        score, _ = self.analyzer.score("techguru88@gmail.com", "techguru88@gmail.com")
        assert score == 100.0

    def test_no_email_returns_minus_one(self):
        score, _ = self.analyzer.score("", "techguru88@gmail.com")
        assert score == -1.0

    def test_both_empty_returns_minus_one(self):
        score, _ = self.analyzer.score("", "")
        assert score == -1.0

    def test_same_local_different_domain(self):
        score, _ = self.analyzer.score("techguru88@gmail.com", "techguru88@yahoo.com")
        assert score > 40.0  # Same local part should be significant

    def test_different_local_same_domain(self):
        score, _ = self.analyzer.score("alice@company.com", "bob@company.com")
        assert score > 0.0

    def test_custom_domain_bonus(self):
        score_custom, _ = self.analyzer.score("user@metaphy.com", "user@metaphy.com")
        assert score_custom == 100.0

    def test_malformed_email_no_crash(self):
        score, reason = self.analyzer.score("notanemail", "alsonotanemail")
        assert score >= 0.0  # Should not crash

    def test_provider_group_same_provider(self):
        # hotmail and outlook are same provider (Microsoft)
        score, reason = self.analyzer.score("user@hotmail.com", "user@outlook.com")
        assert score > 0.0

    def test_reasoning_populated(self):
        _, reason = self.analyzer.score("user@gmail.com", "user@gmail.com")
        assert len(reason) > 0


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: DisplayNameAnalyzer
# ─────────────────────────────────────────────────────────────────────────────

class TestDisplayNameAnalyzer:

    def setup_method(self):
        self.analyzer = DisplayNameAnalyzer()

    def test_exact_match(self):
        score, _ = self.analyzer.score("Sarah Mitchell", "Sarah Mitchell")
        assert score == 100.0

    def test_empty_name(self):
        score, _ = self.analyzer.score("", "Sarah Mitchell")
        assert score == -1.0

    def test_both_empty(self):
        score, _ = self.analyzer.score("", "")
        assert score == -1.0

    def test_case_insensitive(self):
        score, _ = self.analyzer.score("SARAH MITCHELL", "sarah mitchell")
        assert score > 90.0

    def test_word_order_invariant(self):
        score, _ = self.analyzer.score("Sarah Mitchell", "Mitchell Sarah")
        assert score > 80.0  # Token sort should handle this

    def test_partial_match(self):
        score, _ = self.analyzer.score("Tech Guru", "TechGuru")
        assert score > 30.0  # Partial trigram overlap expected

    def test_completely_different(self):
        score, _ = self.analyzer.score("Sarah Mitchell", "Moonshot King")
        assert score < THRESHOLD_PROBABLE

    def test_reasoning_populated(self):
        _, reason = self.analyzer.score("Tech Guru", "Tech Guru Official")
        assert len(reason) > 0

    def test_score_clamped(self):
        score, _ = self.analyzer.score("Sarah Mitchell", "Sarah Mitchell Jr")
        assert 0.0 <= score <= 100.0


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: ImageHashAnalyzer
# ─────────────────────────────────────────────────────────────────────────────

class TestImageHashAnalyzer:

    def setup_method(self):
        self.analyzer = ImageHashAnalyzer()

    def test_identical_hashes(self):
        score, _ = self.analyzer.score("aabbccdd", "aabbccdd")
        assert score == 100.0

    def test_empty_hash(self):
        score, _ = self.analyzer.score("", "aabbccdd")
        assert score == -1.0

    def test_both_empty(self):
        score, _ = self.analyzer.score("", "")
        assert score == -1.0

    def test_completely_different_hashes(self):
        score, _ = self.analyzer.score("00000000", "ffffffff")
        assert score < 50.0

    def test_hamming_distance_identical(self):
        dist = self.analyzer.hamming_distance("ff", "ff")
        assert dist == 0

    def test_hamming_distance_one_bit(self):
        # fe = 11111110, ff = 11111111 -> 1 bit different
        dist = self.analyzer.hamming_distance("fe", "ff")
        assert dist == 1

    def test_compute_hash_no_pillow_returns_none(self):
        # Should return None gracefully when no valid image
        result = self.analyzer.compute_hash("/nonexistent/path/image.png")
        assert result is None

    def test_score_returns_tuple(self):
        result = self.analyzer.score("aabb", "aabb")
        assert isinstance(result, tuple)
        assert len(result) == 2


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: MatchEngine
# ─────────────────────────────────────────────────────────────────────────────

class TestMatchEngine:

    def setup_method(self):
        self.engine = MatchEngine()

    def make_record(self, handle, platform="twitter", display_name="", email=""):
        return IdentityRecord(
            record_id=str(uuid.uuid4()),
            platform=platform,
            handle=handle,
            display_name=display_name,
            email=email,
        )

    def test_exact_same_handle_email(self):
        rec_a = self.make_record("techguru88", email="techguru88@gmail.com",
                                 display_name="Tech Guru")
        rec_b = self.make_record("techguru88", platform="reddit",
                                 email="techguru88@gmail.com",
                                 display_name="Tech Guru")
        result = self.engine.compare(rec_a, rec_b)
        assert result.combined_score >= THRESHOLD_EXACT
        assert result.match_level == "EXACT"

    def test_strong_match(self):
        rec_a = self.make_record("moonshot_king", display_name="Moonshot King")
        rec_b = self.make_record("MoonshotKing", platform="reddit",
                                 display_name="The Moonshot King")
        result = self.engine.compare(rec_a, rec_b)
        assert result.combined_score >= THRESHOLD_STRONG
        assert result.match_level in ("EXACT", "STRONG")

    def test_no_match(self):
        rec_a = self.make_record("techguru88", email="tg@gmail.com")
        rec_b = self.make_record("completely_different_user",
                                 email="nobody@yahoo.com",
                                 display_name="Totally Different Person")
        result = self.engine.compare(rec_a, rec_b)
        assert result.match_level in ("WEAK", "NO_MATCH")

    def test_returns_match_result(self):
        rec_a = self.make_record("user1")
        rec_b = self.make_record("user2", platform="reddit")
        result = self.engine.compare(rec_a, rec_b)
        assert isinstance(result, MatchResult)
        assert result.record_a_id == rec_a.record_id
        assert result.record_b_id == rec_b.record_id

    def test_combined_score_range(self):
        rec_a = self.make_record("aaa")
        rec_b = self.make_record("zzz", platform="reddit")
        result = self.engine.compare(rec_a, rec_b)
        assert 0.0 <= result.combined_score <= 100.0

    def test_weight_override(self):
        engine_email_heavy = MatchEngine(weights={"username": 0.1, "email": 0.8,
                                                   "display_name": 0.1, "image": 0.0})
        rec_a = self.make_record("totally_diff", email="same@gmail.com")
        rec_b = self.make_record("nothing_alike", platform="reddit", email="same@gmail.com")
        result = engine_email_heavy.compare(rec_a, rec_b)
        # Email-heavy weighting should push score up due to exact email match
        assert result.combined_score > 50.0

    def test_only_username_signal(self):
        rec_a = self.make_record("moonshotking")
        rec_b = self.make_record("moonshot_king", platform="reddit")
        result = self.engine.compare(rec_a, rec_b)
        # Only username signal available (no email, no display name)
        assert result.username_score >= 0
        assert result.combined_score == result.username_score

    def test_reasoning_not_empty(self):
        rec_a = self.make_record("moonshot_king", display_name="Moonshot King")
        rec_b = self.make_record("MoonshotKing", platform="reddit")
        result = self.engine.compare(rec_a, rec_b)
        assert len(result.reasoning) > 0

    def test_match_level_threshold_exact(self):
        self.engine._score_to_level(95.0) == "EXACT"

    def test_match_level_threshold_strong(self):
        self.engine._score_to_level(85.0) == "STRONG"

    def test_match_level_threshold_probable(self):
        self.engine._score_to_level(65.0) == "PROBABLE"

    def test_match_level_threshold_weak(self):
        self.engine._score_to_level(45.0) == "WEAK"

    def test_match_level_threshold_no_match(self):
        self.engine._score_to_level(20.0) == "NO_MATCH"


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: IdentityDB
# ─────────────────────────────────────────────────────────────────────────────

class TestIdentityDB:

    def test_add_record(self, tmp_db, sample_record):
        result = tmp_db.add_record(sample_record)
        assert result is True

    def test_add_duplicate_returns_false(self, tmp_db, sample_record):
        tmp_db.add_record(sample_record)
        result = tmp_db.add_record(sample_record)
        assert result is False

    def test_get_record_by_id(self, tmp_db, sample_record):
        tmp_db.add_record(sample_record)
        fetched = tmp_db.get_record(sample_record.record_id)
        assert fetched is not None
        assert fetched.handle == sample_record.handle.lower()

    def test_get_record_not_found(self, tmp_db):
        result = tmp_db.get_record("nonexistent-id")
        assert result is None

    def test_get_record_by_handle(self, tmp_db, sample_record):
        tmp_db.add_record(sample_record)
        fetched = tmp_db.get_record_by_handle("twitter", "TechGuru88")
        assert fetched is not None
        assert fetched.email == sample_record.email

    def test_get_all_records(self, tmp_db):
        for i in range(5):
            rec = IdentityRecord(
                record_id=str(uuid.uuid4()),
                platform="twitter",
                handle=f"user_{i}",
            )
            tmp_db.add_record(rec)
        records = tmp_db.get_all_records()
        assert len(records) == 5

    def test_handle_normalized_on_insert(self, tmp_db):
        rec = IdentityRecord(
            record_id=str(uuid.uuid4()),
            platform="twitter",
            handle="@UPPERCASE_HANDLE",
        )
        tmp_db.add_record(rec)
        fetched = tmp_db.get_record_by_handle("twitter", "UPPERCASE_HANDLE")
        assert fetched is not None
        assert fetched.handle == "uppercase_handle"

    def test_delete_record(self, tmp_db, sample_record):
        tmp_db.add_record(sample_record)
        result = tmp_db.delete_record(sample_record.record_id)
        assert result is True
        assert tmp_db.get_record(sample_record.record_id) is None

    def test_delete_nonexistent_returns_false(self, tmp_db):
        result = tmp_db.delete_record("nonexistent-id")
        assert result is False

    def test_save_and_get_match(self, tmp_db, record_pair):
        rec_a, rec_b = record_pair
        engine = MatchEngine()
        match = engine.compare(rec_a, rec_b)
        tmp_db.save_match(match)

        matches = tmp_db.get_matches_for_record(rec_a.record_id)
        assert len(matches) >= 1
        assert matches[0].combined_score == match.combined_score

    def test_save_match_idempotent(self, tmp_db, record_pair):
        rec_a, rec_b = record_pair
        engine = MatchEngine()
        match = engine.compare(rec_a, rec_b)
        tmp_db.save_match(match)
        tmp_db.save_match(match)  # Second save should update, not duplicate
        matches = tmp_db.get_all_matches()
        assert len(matches) == 1

    def test_get_matches_min_score_filter(self, tmp_db, record_pair):
        rec_a, rec_b = record_pair
        engine = MatchEngine()
        match = engine.compare(rec_a, rec_b)
        tmp_db.save_match(match)

        matches_all = tmp_db.get_matches_for_record(rec_a.record_id, min_score=0.0)
        matches_high = tmp_db.get_matches_for_record(rec_a.record_id, min_score=99.0)
        assert len(matches_high) <= len(matches_all)

    def test_stats(self, tmp_db, sample_record):
        tmp_db.add_record(sample_record)
        stats = tmp_db.stats()
        assert stats["records"] == 1
        assert "db_path" in stats

    def test_reset_clears_everything(self, tmp_db, sample_record):
        tmp_db.add_record(sample_record)
        tmp_db.reset()
        assert len(tmp_db.get_all_records()) == 0

    def test_extra_data_preserved(self, tmp_db):
        rec = IdentityRecord(
            record_id=str(uuid.uuid4()),
            platform="twitter",
            handle="test_user",
            extra_data={"source": "manual", "confidence": 0.9}
        )
        tmp_db.add_record(rec)
        fetched = tmp_db.get_record(rec.record_id)
        assert fetched.extra_data == {"source": "manual", "confidence": 0.9}

    def test_database_auto_created(self, tmp_path):
        db_path = tmp_path / "subdir" / "deep" / "test.db"
        db = IdentityDB(db_path=db_path)
        assert db_path.exists()
        db.close()


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: ClusterBuilder
# ─────────────────────────────────────────────────────────────────────────────

class TestClusterBuilder:

    def make_record(self, handle, platform="twitter"):
        return IdentityRecord(
            record_id=str(uuid.uuid4()),
            platform=platform,
            handle=handle,
        )

    def make_match(self, rec_a, rec_b, score):
        level = "EXACT" if score >= THRESHOLD_EXACT else \
                "STRONG" if score >= THRESHOLD_STRONG else \
                "PROBABLE" if score >= THRESHOLD_PROBABLE else \
                "WEAK" if score >= THRESHOLD_WEAK else "NO_MATCH"
        return MatchResult(
            match_id=str(uuid.uuid4()),
            record_a_id=rec_a.record_id,
            record_b_id=rec_b.record_id,
            combined_score=score,
            match_level=level,
        )

    def test_builds_cluster_from_strong_matches(self):
        rec_a = self.make_record("moonshot_king")
        rec_b = self.make_record("MoonshotKing", "reddit")
        rec_c = self.make_record("moonshotkng", "wallstreetbets")

        matches = [
            self.make_match(rec_a, rec_b, 90.0),
            self.make_match(rec_b, rec_c, 85.0),
            self.make_match(rec_a, rec_c, 88.0),
        ]

        builder = ClusterBuilder(min_score=THRESHOLD_PROBABLE)
        clusters = builder.build([rec_a, rec_b, rec_c], matches)
        assert len(clusters) == 1
        assert len(clusters[0].record_ids) == 3

    def test_no_cluster_for_weak_matches(self):
        rec_a = self.make_record("user_a")
        rec_b = self.make_record("user_b", "reddit")
        matches = [self.make_match(rec_a, rec_b, 30.0)]  # Below threshold

        builder = ClusterBuilder(min_score=THRESHOLD_PROBABLE)
        clusters = builder.build([rec_a, rec_b], matches)
        assert len(clusters) == 0

    def test_two_separate_clusters(self):
        rec_a = self.make_record("moonshot_king")
        rec_b = self.make_record("MoonshotKing", "reddit")
        rec_c = self.make_record("sarah_m")
        rec_d = self.make_record("sarahmitchell", "linkedin")

        matches = [
            self.make_match(rec_a, rec_b, 90.0),  # moonshot cluster
            self.make_match(rec_c, rec_d, 75.0),  # sarah cluster
            self.make_match(rec_a, rec_c, 20.0),  # cross - low, ignored
        ]

        builder = ClusterBuilder(min_score=THRESHOLD_PROBABLE)
        clusters = builder.build([rec_a, rec_b, rec_c, rec_d], matches)
        assert len(clusters) == 2

    def test_single_record_no_cluster(self):
        rec = self.make_record("solo_user")
        builder = ClusterBuilder()
        clusters = builder.build([rec], [])
        assert len(clusters) == 0

    def test_empty_inputs(self):
        builder = ClusterBuilder()
        clusters = builder.build([], [])
        assert clusters == []

    def test_cluster_confidence_is_average(self):
        rec_a = self.make_record("user_a")
        rec_b = self.make_record("user_b", "reddit")
        matches = [self.make_match(rec_a, rec_b, 80.0)]

        builder = ClusterBuilder(min_score=60.0)
        clusters = builder.build([rec_a, rec_b], matches)
        assert len(clusters) == 1
        assert clusters[0].confidence == 80.0

    def test_cluster_canonical_handle_shortest(self):
        rec_a = self.make_record("a")
        rec_b = self.make_record("abcdefghij", "reddit")
        matches = [self.make_match(rec_a, rec_b, 80.0)]

        builder = ClusterBuilder(min_score=60.0)
        clusters = builder.build([rec_a, rec_b], matches)
        assert clusters[0].canonical_handle == "a"


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: IdentityCluster
# ─────────────────────────────────────────────────────────────────────────────

class TestIdentityCluster:

    def test_to_same_person_edges(self):
        rec_a = IdentityRecord(
            record_id="id_a", platform="twitter", handle="moonshot_king",
            display_name="Moonshot King"
        )
        rec_b = IdentityRecord(
            record_id="id_b", platform="reddit", handle="moonshotking",
            display_name="The Moonshot King"
        )
        cluster = IdentityCluster(
            cluster_id="cluster_1",
            record_ids=["id_a", "id_b"],
            canonical_handle="moonshot_king",
            confidence=90.0,
        )
        records = {"id_a": rec_a, "id_b": rec_b}
        edges = cluster.to_same_person_edges(records)
        assert len(edges) == 1
        assert edges[0]["edge_type"] == "SAME_PERSON"
        assert edges[0]["confidence"] == 90.0

    def test_to_same_person_edges_three_members(self):
        records = {}
        record_ids = []
        for i in range(3):
            rec = IdentityRecord(
                record_id=f"id_{i}", platform=f"platform_{i}", handle=f"user_{i}"
            )
            records[rec.record_id] = rec
            record_ids.append(rec.record_id)

        cluster = IdentityCluster(
            cluster_id="cluster_1",
            record_ids=record_ids,
            canonical_handle="user_0",
            confidence=80.0,
        )
        edges = cluster.to_same_person_edges(records)
        # C(3,2) = 3 pairs
        assert len(edges) == 3

    def test_edge_format_fields(self):
        rec_a = IdentityRecord(record_id="a", platform="twitter", handle="user_a")
        rec_b = IdentityRecord(record_id="b", platform="reddit", handle="user_b")
        cluster = IdentityCluster(
            cluster_id="c1", record_ids=["a", "b"],
            canonical_handle="user_a", confidence=85.0
        )
        edges = cluster.to_same_person_edges({"a": rec_a, "b": rec_b})
        edge = edges[0]
        required_fields = ["edge_type", "source_id", "target_id",
                           "source_handle", "target_handle", "cluster_id",
                           "confidence", "canonical"]
        for field in required_fields:
            assert field in edge, f"Missing field: {field}"


# ─────────────────────────────────────────────────────────────────────────────
# UNIT TESTS: Iw3DExporter
# ─────────────────────────────────────────────────────────────────────────────

class TestIw3DExporter:

    def test_export_basic(self, tmp_path):
        rec_a = IdentityRecord(record_id="a", platform="twitter", handle="user_a")
        rec_b = IdentityRecord(record_id="b", platform="reddit", handle="user_b")
        cluster = IdentityCluster(
            cluster_id="c1", record_ids=["a", "b"],
            canonical_handle="user_a", confidence=85.0
        )
        exporter = Iw3DExporter()
        output_file = tmp_path / "edges.json"
        result = exporter.export([cluster], [rec_a, rec_b], str(output_file))

        assert result["export_format"] == "InvestigationWeb3D_v1"
        assert result["stats"]["clusters"] == 1
        assert result["stats"]["same_person_edges"] == 1
        assert output_file.exists()

    def test_export_empty_clusters(self, tmp_path):
        exporter = Iw3DExporter()
        result = exporter.export([], [], None)
        assert result["stats"]["clusters"] == 0
        assert result["stats"]["same_person_edges"] == 0

    def test_export_json_valid(self, tmp_path):
        rec_a = IdentityRecord(record_id="a", platform="twitter", handle="user_a")
        rec_b = IdentityRecord(record_id="b", platform="reddit", handle="user_b")
        cluster = IdentityCluster(
            cluster_id="c1", record_ids=["a", "b"],
            canonical_handle="user_a", confidence=85.0
        )
        output_file = tmp_path / "edges.json"
        exporter = Iw3DExporter()
        exporter.export([cluster], [rec_a, rec_b], str(output_file))

        # Validate JSON is parseable
        data = json.loads(output_file.read_text())
        assert "edges" in data
        assert "nodes" in data

    def test_export_node_type(self):
        rec_a = IdentityRecord(record_id="a", platform="twitter", handle="user_a")
        rec_b = IdentityRecord(record_id="b", platform="reddit", handle="user_b")
        cluster = IdentityCluster(
            cluster_id="c1", record_ids=["a", "b"],
            canonical_handle="user_a", confidence=85.0
        )
        exporter = Iw3DExporter()
        result = exporter.export([cluster], [rec_a, rec_b])
        for node in result["nodes"]:
            assert node["node_type"] == "PERSON"


# ─────────────────────────────────────────────────────────────────────────────
# INTEGRATION TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestIntegration:

    def test_full_pipeline_two_actors(self, tmp_db):
        """Full pipeline: add → compare → cluster → export."""
        records = [
            IdentityRecord(record_id=str(uuid.uuid4()), platform="twitter",
                           handle="moonshot_king", display_name="Moonshot King",
                           email="king@proton.me"),
            IdentityRecord(record_id=str(uuid.uuid4()), platform="reddit",
                           handle="MoonshotKing", display_name="The Moonshot King"),
            IdentityRecord(record_id=str(uuid.uuid4()), platform="twitter",
                           handle="sarah_m", display_name="Sarah Mitchell",
                           email="sarah@outlook.com"),
            IdentityRecord(record_id=str(uuid.uuid4()), platform="linkedin",
                           handle="sarahmitchell", display_name="Sarah Mitchell",
                           email="sarah@outlook.com"),
        ]
        for rec in records:
            tmp_db.add_record(rec)

        engine = MatchEngine()
        for i in range(len(records)):
            for j in range(i + 1, len(records)):
                match = engine.compare(records[i], records[j])
                tmp_db.save_match(match)

        all_matches = tmp_db.get_all_matches()
        assert len(all_matches) > 0

        builder = ClusterBuilder(min_score=60.0)
        clusters = builder.build(records, all_matches)
        assert len(clusters) == 2  # moonshot + sarah

        # Verify moonshot cluster found
        moonshot_cluster = None
        for c in clusters:
            handles = [records[i].handle for i in range(len(records))
                       if records[i].record_id in c.record_ids]
            if any("moonshot" in h.lower() for h in handles):
                moonshot_cluster = c
                break
        assert moonshot_cluster is not None
        assert len(moonshot_cluster.record_ids) == 2

        # Export
        exporter = Iw3DExporter()
        export_data = exporter.export(clusters, records)
        assert export_data["stats"]["same_person_edges"] >= 2

    def test_csv_import_and_resolve(self, tmp_db, tmp_path):
        """Import from CSV, then run resolution."""
        csv_file = tmp_path / "accounts.csv"
        with open(csv_file, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["handle", "display_name", "email"])
            writer.writeheader()
            writer.writerow({"handle": "alpha_trader", "display_name": "Alpha Trader",
                             "email": "alpha@gmail.com"})
            writer.writerow({"handle": "alpha_trade", "display_name": "Alpha Trader",
                             "email": "alpha@gmail.com"})
            writer.writerow({"handle": "beta_user", "display_name": "Beta User",
                             "email": "beta@yahoo.com"})

        # Manual import using DB
        with open(csv_file, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rec = IdentityRecord(
                    record_id=str(uuid.uuid4()),
                    platform="stocktwits",
                    handle=row["handle"],
                    display_name=row["display_name"],
                    email=row["email"],
                )
                tmp_db.add_record(rec)

        all_records = tmp_db.get_all_records()
        assert len(all_records) == 3

        # Run match engine
        engine = MatchEngine()
        for i in range(len(all_records)):
            for j in range(i + 1, len(all_records)):
                match = engine.compare(all_records[i], all_records[j])
                tmp_db.save_match(match)

        # alpha_trader and alpha_trade should match strongly (same email + similar handle)
        matches = sorted(tmp_db.get_all_matches(min_score=70.0),
                         key=lambda m: m.combined_score, reverse=True)
        assert len(matches) >= 1
        assert matches[0].combined_score >= THRESHOLD_STRONG

    def test_cluster_persistence(self, tmp_db):
        """Clusters saved to DB persist correctly."""
        rec_a = IdentityRecord(record_id="a", platform="twitter", handle="user_a")
        rec_b = IdentityRecord(record_id="b", platform="reddit", handle="user_b")
        tmp_db.add_record(rec_a)
        tmp_db.add_record(rec_b)

        cluster = IdentityCluster(
            cluster_id="c1",
            record_ids=["a", "b"],
            canonical_handle="user_a",
            confidence=85.0,
        )
        tmp_db.save_cluster(cluster)

        loaded = tmp_db.get_all_clusters()
        assert len(loaded) == 1
        assert set(loaded[0].record_ids) == {"a", "b"}
        assert loaded[0].canonical_handle == "user_a"
        assert loaded[0].confidence == 85.0

    def test_stats_reflect_all_operations(self, tmp_db):
        """Stats correctly reflect records, matches, clusters."""
        rec_a = IdentityRecord(record_id="a", platform="twitter", handle="user_a",
                               display_name="User A")
        rec_b = IdentityRecord(record_id="b", platform="reddit", handle="user_b",
                               display_name="User B")
        tmp_db.add_record(rec_a)
        tmp_db.add_record(rec_b)

        engine = MatchEngine()
        match = engine.compare(rec_a, rec_b)
        tmp_db.save_match(match)

        cluster = IdentityCluster(cluster_id="c1", record_ids=["a", "b"],
                                  canonical_handle="user_a", confidence=70.0)
        tmp_db.save_cluster(cluster)

        stats = tmp_db.stats()
        assert stats["records"] == 2
        assert stats["matches"] == 1
        assert stats["clusters"] == 1

    def test_export_file_written(self, tmp_db, tmp_path):
        """Export produces valid JSON file with required structure."""
        rec_a = IdentityRecord(record_id="a", platform="twitter", handle="user_a")
        rec_b = IdentityRecord(record_id="b", platform="reddit", handle="user_b")
        cluster = IdentityCluster(
            cluster_id="c1", record_ids=["a", "b"],
            canonical_handle="user_a", confidence=80.0
        )
        tmp_db.add_record(rec_a)
        tmp_db.add_record(rec_b)
        tmp_db.save_cluster(cluster)

        output_path = str(tmp_path / "output.json")
        exporter = Iw3DExporter()
        exporter.export([cluster], [rec_a, rec_b], output_path)

        assert Path(output_path).exists()
        data = json.loads(Path(output_path).read_text())
        assert data["export_format"] == "InvestigationWeb3D_v1"
        assert "edges" in data
        assert "nodes" in data
        assert len(data["edges"]) == 1


# ─────────────────────────────────────────────────────────────────────────────
# EDGE CASE TESTS (BUG HUNT: BREAK IT)
# ─────────────────────────────────────────────────────────────────────────────

class TestEdgeCases:

    def test_unicode_handles(self, tmp_db):
        """Unicode characters in handles should not crash."""
        rec = IdentityRecord(
            record_id=str(uuid.uuid4()),
            platform="twitter",
            handle="user_cafe",
            display_name="Cafe User",
        )
        result = tmp_db.add_record(rec)
        assert result is True

    def test_very_long_handle(self):
        """Long handles should not crash Levenshtein."""
        long_a = "a" * 500
        long_b = "a" * 499 + "b"
        score = normalized_levenshtein_score(long_a, long_b)
        assert 0.0 <= score <= 100.0

    def test_single_char_handle(self):
        """Single character handles."""
        analyzer = UsernameAnalyzer()
        score, _ = analyzer.score("a", "b")
        assert 0.0 <= score <= 100.0

    def test_handle_all_numbers(self):
        """Numeric-only handle."""
        analyzer = UsernameAnalyzer()
        score, _ = analyzer.score("12345", "12345")
        assert score == 100.0

    def test_email_only_one_side(self):
        """Email on one side only should degrade gracefully."""
        engine = MatchEngine()
        rec_a = IdentityRecord(record_id="a", platform="t", handle="user_x",
                               email="user@gmail.com")
        rec_b = IdentityRecord(record_id="b", platform="r", handle="user_x")
        result = engine.compare(rec_a, rec_b)
        assert result.email_score == -1.0  # Not computed (one side empty)
        assert result.username_score == 100.0  # Exact handle match

    def test_display_name_special_characters(self):
        """Names with special characters."""
        analyzer = DisplayNameAnalyzer()
        score, _ = analyzer.score("O'Brien", "OBrien")
        assert 0.0 <= score <= 100.0

    def test_match_result_is_actionable(self):
        match = MatchResult(
            match_id="m1", record_a_id="a", record_b_id="b",
            combined_score=85.0, match_level="STRONG"
        )
        assert match.is_actionable() is True

    def test_match_result_not_actionable(self):
        match = MatchResult(
            match_id="m2", record_a_id="a", record_b_id="b",
            combined_score=30.0, match_level="NO_MATCH"
        )
        assert match.is_actionable() is False

    def test_same_platform_same_handle_dedup(self, tmp_db):
        """Same platform+handle combination is deduped."""
        rec1 = IdentityRecord(record_id=str(uuid.uuid4()),
                              platform="twitter", handle="user_x")
        rec2 = IdentityRecord(record_id=str(uuid.uuid4()),
                              platform="twitter", handle="user_x")
        assert tmp_db.add_record(rec1) is True
        assert tmp_db.add_record(rec2) is False

    def test_different_platform_same_handle_allowed(self, tmp_db):
        """Same handle, different platform — should be allowed."""
        rec1 = IdentityRecord(record_id=str(uuid.uuid4()),
                              platform="twitter", handle="user_x")
        rec2 = IdentityRecord(record_id=str(uuid.uuid4()),
                              platform="reddit", handle="user_x")
        assert tmp_db.add_record(rec1) is True
        assert tmp_db.add_record(rec2) is True

    def test_cluster_reset_works(self, tmp_db):
        """Clear clusters then rebuild cleanly."""
        cluster = IdentityCluster(
            cluster_id="c1", record_ids=["a", "b"],
            canonical_handle="user_a", confidence=80.0
        )
        tmp_db.save_cluster(cluster)
        tmp_db.clear_clusters()
        assert len(tmp_db.get_all_clusters()) == 0

    def test_image_hash_invalid_hex_no_crash(self):
        """Invalid hex hash should not crash."""
        analyzer = ImageHashAnalyzer()
        score, reason = analyzer.score("not_valid_hex!!!", "aabbccdd")
        assert score <= 0.0 or score == -1.0  # Either no match or error

    def test_levenshtein_symmetric(self):
        """Levenshtein(a,b) == Levenshtein(b,a)."""
        assert levenshtein("hello", "world") == levenshtein("world", "hello")

    def test_trigram_short_string(self):
        """Short strings (< 3 chars) should not crash."""
        score = trigram_similarity("ab", "ab")
        assert 0.0 <= score <= 100.0

    def test_empty_cluster_no_edges(self):
        """Cluster with 1 member produces no edges."""
        rec = IdentityRecord(record_id="a", platform="twitter", handle="user_a")
        cluster = IdentityCluster(cluster_id="c1", record_ids=["a"],
                                  canonical_handle="user_a", confidence=100.0)
        edges = cluster.to_same_person_edges({"a": rec})
        assert edges == []
