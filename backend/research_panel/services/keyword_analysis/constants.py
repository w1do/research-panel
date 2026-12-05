from __future__ import annotations

from typing import Literal

Intent = Literal["commercial", "transactional", "informational", "navigational"]
Priority = Literal["high", "medium", "low"]
GapType = Literal["missing", "weak", "strong"]
PageType = Literal["landing", "service", "category", "article", "faq"]
UrlPageType = Literal["main", "service", "article", "category"]
ExcludedReason = Literal[
    "off_topic",
    "navigational_brand",
    "single_competitor_noise",
    "ambiguous_stem",
]
TopicFit = Literal["core", "adjacent", "off"]
IntentGroup = Literal["commercial", "informational", "navigational"]

ANALYSIS_KEYWORD_LIMIT = 1500
DEMAND_ROWS_LIMIT = 1200
DEMAND_SOURCES = frozenset(
    {
        "semrush_fullsearch",
        "semrush_related",
        "semrush_questions",
        "keysso_similar",
        "serp_suggest",
        "serp_related",
        "serp_paa",
    }
)
CLUSTER_KEYWORD_LIMIT = 300
MAX_CLUSTERS = 100
MAX_CLUSTER_KEYWORDS = 25
COVERAGE_MATRIX_LIMIT = 20
MATRIX_DOMAIN_LIMIT = 10
SERP_TOP_LIMIT = 10
MAX_TITLE_TERMS = 10
MAX_QUESTION_ITEMS = 10
MAX_RELATED_ITEMS = 10
MAX_INSIGHTS = 7
MIN_INSIGHTS = 3

LONG_TAIL_WORDS = 4
LONG_TAIL_VOLUME = 100

VOLUME_SCORE_SCALE = 3_000
COVERAGE_GOOD_COUNT = 3
COMPETITION_COVERAGE_WEIGHT = 0.6
COMPETITION_CONTEST_WEIGHT = 0.4
OPPORTUNITY_VOLUME_WEIGHT = 0.45
OPPORTUNITY_COMPETITION_WEIGHT = 0.35
OPPORTUNITY_TOPIC_WEIGHT = 0.20
GAP_FACTOR_BASE = 0.7
GAP_FACTOR_WEIGHT = 0.3
DIFFICULTY_HARD_THRESHOLD = 70
DIFFICULTY_EASY_THRESHOLD = 30
DIFFICULTY_HARD_PENALTY = 0.25
DIFFICULTY_EASY_BONUS = 0.15
COMPETITOR_SOURCE_LABELS = {"keysso": "keysso_competitor", "semrush": "semrush_competitor"}
DEMAND_SOURCE_LABELS = {
    "keysso": "keysso_similar",
    "serpapi": "serp_suggest",
    "semrush": "semrush_related",
}
OWN_GAP_SPAN = 30
CONTEST_TOP10 = 10
CONTEST_TOP20 = 20
CONTEST_TOP50 = 50
CONTEST_SCORE_TOP10 = 1.0
CONTEST_SCORE_TOP20 = 0.6
CONTEST_SCORE_TOP50 = 0.3
GAP_SCORE_NO_COMPETITOR = 0.6
PRIORITY_HIGH = 30.0
PRIORITY_MEDIUM = 18.0

RELEVANCE_THRESHOLD = 0.40
ADJACENT_RELEVANCE_FLOOR = 0.30
BRAND_RELEVANCE_KEEP = 0.50
SEED_WEIGHT_COVER = 0.6
SEED_WEIGHT_PURITY = 0.4
STRONG_ANCHOR_CONCEPTS = 2
CONTEXT_BASE = 0.55
CONTEXT_SUPPORT_WEIGHT = 0.30
CONTEXT_CONSENSUS_WEIGHT = 0.15
CONSENSUS_MIN_COMPETITORS = 2
SERP_COMMERCIAL_SHARE = 0.5
EXCLUDED_LIMIT = 100
EXCLUDED_PER_REASON_MIN = 10
OPPORTUNITIES_LIMIT = 50
UNTAPPED_MIN_VOLUME = 50
AMBIGUOUS_STEM_SHARE = 0.4

GAP_DEPTH = 20
GAP_TOP = 10

CLUSTER_GENERIC_SHARE = 0.35
CLUSTER_MIN_OVERLAP = 1
MIN_TOKEN_LENGTH = 3
MIN_RELEVANCE_TOKEN_LENGTH = 2
MIN_STEM_LENGTH = 3
DOMAIN_OVERLAP_THRESHOLD = 0.6
FAQ_QUESTION_SHARE = 0.5
COMMERCIAL_DOMINANCE_SHARE = 0.3
CATEGORY_MIN_KEYWORDS = 5

DEFAULT_INTENT: Intent = "informational"
COMMERCIAL_SHARE_INTENTS: frozenset[Intent] = frozenset({"commercial", "transactional"})

SERVICE_SPLIT_MIN_CLUSTER = 8
SERVICE_SPLIT_MIN_GROUP = 3
_CONCEPT_CANON: dict[str, str] = {
    "ии": "ai",
    "ai": "ai",
    "искусственн": "ai",
    "нейросет": "ai",
    "нейросети": "ai",
}

_QUESTION_PREFIXES: frozenset[str] = frozenset(
    {
        "что",
        "как",
        "какой",
        "какая",
        "какие",
        "почему",
        "зачем",
        "когда",
        "где",
        "куда",
        "откуда",
        "кто",
        "сколько",
        "чем",
        "what",
        "how",
        "why",
    }
)
