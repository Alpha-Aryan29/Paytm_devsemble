"""MITRA AI Opportunity Discovery Engine.

Embeds enquiries, calculates similarity, deduplicates near-duplicates,
clusters by product demand, and produces candidate Opportunities with evidence IDs.

Hard Rule #2: LLM may only extract/generate text.
Hard Rule #3: Every AI output must be validated against a Pydantic schema;
evidence IDs must exist in the DB or the output is rejected.
"""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from app.ai.extract import extract_enquiry
from app.schemas.opportunity import RankedOpportunity, ScoreBreakdown


@dataclass
class ProcessedSignal:
    id: int
    raw_text: str
    intent: str
    item: Optional[str]
    quantity: Optional[int]
    is_buying_intent: bool
    confidence: float
    vector: Dict[str, float] = field(default_factory=dict)
    is_duplicate: bool = False
    duplicate_of_id: Optional[int] = None


# ---------------------------------------------------------------------------
# Pure Python TF-IDF Embedding & Cosine Similarity
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> List[str]:
    """Tokenize text into lowercase alphanumeric words and character trigrams."""
    words = re.findall(r"\b[a-zA-Z0-9_\-]{2,}\b", text.lower())
    # Add character trigrams for robust cross-lingual/hinglish matching
    trigrams = []
    clean = re.sub(r"\s+", " ", text.lower().strip())
    for i in range(len(clean) - 2):
        trigrams.append(clean[i : i + 3])
    return words + trigrams


def _compute_tfidf_vectors(texts: List[str]) -> List[Dict[str, float]]:
    """Compute normalized TF-IDF vector for each text."""
    n_docs = len(texts)
    if n_docs == 0:
        return []

    doc_tokens = [_tokenize(t) for t in texts]
    df = Counter()
    for tokens in doc_tokens:
        unique_tokens = set(tokens)
        for t in unique_tokens:
            df[t] += 1

    vectors: List[Dict[str, float]] = []
    for tokens in doc_tokens:
        tf = Counter(tokens)
        total_tokens = len(tokens) or 1
        vec: Dict[str, float] = {}
        for token, count in tf.items():
            idf = math.log((1 + n_docs) / (1 + df[token])) + 1.0
            vec[token] = (count / total_tokens) * idf

        # L2 normalize vector
        norm = math.sqrt(sum(v * v for v in vec.values()))
        if norm > 0:
            vec = {k: v / norm for k, v in vec.items()}
        vectors.append(vec)

    return vectors


def cosine_similarity(v1: Dict[str, float], v2: Dict[str, float]) -> float:
    """Compute cosine similarity between two normalized sparse vectors."""
    if not v1 or not v2:
        return 0.0
    # Since vectors are already L2 normalized, dot product = cosine similarity
    common_keys = set(v1.keys()).intersection(set(v2.keys()))
    return sum(v1[k] * v2[k] for k in common_keys)


# ---------------------------------------------------------------------------
# Clustering & Opportunity Generation
# ---------------------------------------------------------------------------

@dataclass
class RawOpportunity:
    product_category: str
    title: str
    description: str
    demand_summary: str
    estimated_units: int
    evidence_signal_ids: List[int]
    confidence_score: int
    signal_count: int


def discover_opportunities(
    signals: List[Any],
    similarity_threshold: float = 0.55,
    dedup_threshold: float = 0.88,
) -> Tuple[List[RawOpportunity], Dict[str, int]]:
    """Process demand signals:

    1. Extract intent & parameters via AI extractor (or deterministic fallback).
    2. Embed texts using TF-IDF and compute similarity matrix.
    3. Detect and tag near-duplicates (deduplication).
    4. Cluster signals by item category and semantic similarity.
    5. Discard noise and build candidate opportunities with evidence IDs.

    Returns:
        (opportunities, stats_dict)
    """
    if not signals:
        return [], {"total": 0, "clustered": 0, "noise": 0, "duplicates": 0}

    # Step 1: Extraction
    processed: List[ProcessedSignal] = []
    for s in signals:
        sig_id = getattr(s, "id", None) if not isinstance(s, dict) else s.get("id")
        raw_text = getattr(s, "raw_text", None) if not isinstance(s, dict) else s.get("raw_text")

        extraction = extract_enquiry(raw_text)
        processed.append(
            ProcessedSignal(
                id=sig_id,
                raw_text=raw_text,
                intent=extraction.intent,
                item=extraction.item,
                quantity=extraction.quantity,
                is_buying_intent=extraction.is_buying_intent,
                confidence=extraction.confidence,
            )
        )

    # Step 2: Embeddings & Deduplication
    vectors = _compute_tfidf_vectors([p.raw_text for p in processed])
    for p, vec in zip(processed, vectors):
        p.vector = vec

    duplicates_count = 0
    for i in range(len(processed)):
        if processed[i].is_duplicate:
            continue
        for j in range(i + 1, len(processed)):
            if processed[j].is_duplicate:
                continue
            sim = cosine_similarity(processed[i].vector, processed[j].vector)
            if sim >= dedup_threshold:
                processed[j].is_duplicate = True
                processed[j].duplicate_of_id = processed[i].id
                duplicates_count += 1

    # Step 3: Filter Noise and Group by Item Category
    clusters: Dict[str, List[ProcessedSignal]] = defaultdict(list)
    noise_count = 0

    for p in processed:
        # Ignore noise and unintentful signals
        if not p.is_buying_intent or not p.item or p.intent in ("noise", "extraction_failed"):
            noise_count += 1
            continue

        # If duplicate, we include its evidence ID for lineage but don't double count units
        clusters[p.item].append(p)

    # Step 4: Construct Opportunities for Valid Clusters
    opportunities: List[RawOpportunity] = []

    category_metadata = {
        "t_shirt": {
            "title": "College Fest & Society Custom T-Shirts",
            "desc": "High-volume demand from college fest committees, coding hackathons, department clubs, and farewell batches.",
            "default_unit_qty": 40,
        },
        "hoodie": {
            "title": "Winter Fest Custom Fleece Hoodies",
            "desc": "Winter batch apparel demand with college crest and club embroidery.",
            "default_unit_qty": 35,
        },
        "mug": {
            "title": "Personalized Ceramic Gift Mugs",
            "desc": "Custom souvenir mugs for teacher's day, convocations, and farewell gifts.",
            "default_unit_qty": 30,
        },
    }

    for item_cat, cluster_signals in clusters.items():
        if not cluster_signals:
            continue

        meta = category_metadata.get(
            item_cat,
            {
                "title": f"Custom {item_cat.replace('_', ' ').title()} Flash Campaign",
                "desc": f"Aggregated customer demand for {item_cat}.",
                "default_unit_qty": 25,
            },
        )

        evidence_ids = [p.id for p in cluster_signals if p.id is not None]
        # Calculate units without double counting duplicates
        non_dup_signals = [p for p in cluster_signals if not p.is_duplicate]
        total_units = 0
        for p in non_dup_signals:
            total_units += p.quantity if p.quantity else meta["default_unit_qty"]

        # Confidence calculation
        avg_conf = sum(p.confidence for p in cluster_signals) / len(cluster_signals)
        volume_factor = min(1.0, len(cluster_signals) / 10.0)
        confidence_pct = int(min(98, max(50, (avg_conf * 0.7 + volume_factor * 0.3) * 100)))

        demand_summary = (
            f"Synthesized from {len(cluster_signals)} enquiries ({len(non_dup_signals)} unique buyers). "
            f"Total estimated demand: {total_units} units."
        )

        opportunities.append(
            RawOpportunity(
                product_category=item_cat,
                title=meta["title"],
                description=meta["desc"],
                demand_summary=demand_summary,
                estimated_units=total_units,
                evidence_signal_ids=evidence_ids,
                confidence_score=confidence_pct,
                signal_count=len(cluster_signals),
            )
        )

    stats = {
        "total": len(signals),
        "clustered": sum(len(c) for c in clusters.values()),
        "noise": noise_count,
        "duplicates": duplicates_count,
    }

    return opportunities, stats
