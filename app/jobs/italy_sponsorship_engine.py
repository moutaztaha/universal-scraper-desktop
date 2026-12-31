"""Sponsorship Evidence Engine and Candidate Match Scoring for Italy."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple
from app.jobs.italy_query_builder import (
    AUTH_REQUIRED_SIGNALS,
    extract_software_tags,
    extract_machinery_tags,
    classify_italian_role,
)


class SponsorshipAssessment:
    """Detailed result of sponsorship evidence analysis."""

    def __init__(
        self,
        status: str,
        status_label: str,
        badge_color: str,
        confidence: float,
        reason: str,
        evidence_excerpt: Optional[str] = None,
    ):
        self.status = status
        self.status_label = status_label
        self.badge_color = badge_color
        self.confidence = confidence
        self.reason = reason
        self.evidence_excerpt = evidence_excerpt

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "status_label": self.status_label,
            "badge_color": self.badge_color,
            "confidence": self.confidence,
            "reason": self.reason,
            "evidence_excerpt": self.evidence_excerpt,
        }


# ==============================================================================
# SPONSORSHIP EVIDENCE EVALUATOR
# ==============================================================================

EXPLICIT_SPONSORSHIP_PATTERNS = [
    r"support(o|iamo|a)?\s+.*(rilascio|pratica|richiesta)?.*nulla\s+osta",
    r"sponsorizz(azione|iamo)\s+.*visto",
    r"visa\s+sponsorship\s+(available|provided|offered)",
    r"we\s+(can\s+)?sponsor\s+(work\s+)?visas?",
    r"supporto\s+pratiche\s+immigrazione",
    r"disponibilit[aà]\s+(a\s+)?supportare\s+la\s+richiesta\s+del\s+permesso",
    r"relocation\s+assistance\s+and\s+visa",
    r"possibilit[aà]\s+di\s+assunzione\s+con\s+decreto\s+flussi",
    r"azienda\s+disponibile\s+(all'|ad\s+)assunzione\s+dall'estero",
]

WILLINGNESS_PATTERNS = [
    r"valutiamo\s+(candidat[ie]|candidature)\s+(anche\s+)?(non[- ]ue|extra[- ]ue|stranier[ie])",
    r"aperti\s+a\s+candidature\s+internazionali",
    r"disponibilit[aà]\s+(a\s+valutare\s+candidati\s+dall'estero|ad\s+assumere\s+dall'estero)",
    r"international\s+candidates\s+welcome",
    r"open\s+to\s+candidates\s+requiring\s+work\s+(visa|permit)",
    r"possibilit[aà]\s+di\s+sponsorizzazione",
    r"disposti\s+a\s+valutare\s+.*nulla\s+osta",
]

EXCLUSION_NO_SPONSOR_PATTERNS = [
    r"non\s+(si\s+)?offre\s+sponsorizzazione",
    r"no\s+visa\s+sponsorship",
    r"cannot\s+sponsor\s+(visas?|work\s+permits?)",
    r"non\s+possiamo\s+avviare\s+pratiche\s+decreto\s+flussi",
]

EXCLUSION_AUTH_REQUIRED_PATTERNS = [
    r"permesso\s+di\s+soggiorno\s+.*(valid[oa]|in\s+corso|gi[aà]\s+in\s+possesso)",
    r"richiest[oa]\s+permesso\s+di\s+soggiorno",
    r"solo\s+candidati\s+con\s+diritto\s+di\s+lavoro",
    r"must\s+(already\s+)?have\s+(a\s+)?valid\s+work\s+permit",
    r"only\s+candidates\s+(already\s+)?eligible\s+to\s+work\s+in\s+(italy|eu)",
    r"residenza\s+(o\s+domicilio\s+)?in\s+italia\s+richiest[oa]",
    r"candidati\s+gi[aà]\s+residenti\s+sul\s+territorio",
]


def assess_sponsorship_evidence(
    text: str,
    job_title: str = "",
    industry: str = "",
) -> SponsorshipAssessment:
    """Analyze job posting text and return rigorous evidence-based sponsorship classification.

    Never assumes sponsorship solely because the job is in Italy.
    """
    if not text:
        text = ""

    combined_text = f"{job_title} {industry} {text}".lower()

    # 1. Status F: Explicit No Sponsorship
    for pat in EXCLUSION_NO_SPONSOR_PATTERNS:
        m = re.search(pat, combined_text)
        if m:
            excerpt = _extract_excerpt(combined_text, m.start(), m.end())
            return SponsorshipAssessment(
                status="STATUS_F",
                status_label="No Sponsorship",
                badge_color="#d32f2f",  # Red
                confidence=0.95,
                reason="Employer explicitly states it does not provide visa sponsorship.",
                evidence_excerpt=excerpt,
            )

    # 2. Status E: Existing Work Authorization Required
    for pat in EXCLUSION_AUTH_REQUIRED_PATTERNS:
        m = re.search(pat, combined_text)
        if m:
            excerpt = _extract_excerpt(combined_text, m.start(), m.end())
            return SponsorshipAssessment(
                status="STATUS_E",
                status_label="Existing Auth Required",
                badge_color="#f57c00",  # Orange-red
                confidence=0.90,
                reason="Employer strictly requires candidates to already hold valid Italian/EU work authorization or residence.",
                evidence_excerpt=excerpt,
            )

    # 3. Status A: Explicit Sponsorship
    for pat in EXPLICIT_SPONSORSHIP_PATTERNS:
        m = re.search(pat, combined_text)
        if m:
            excerpt = _extract_excerpt(combined_text, m.start(), m.end())
            return SponsorshipAssessment(
                status="STATUS_A",
                status_label="Explicit Sponsorship",
                badge_color="#2e7d32",  # Vivid Green
                confidence=0.95,
                reason="Employer explicitly offers work visa sponsorship or Nulla Osta application support.",
                evidence_excerpt=excerpt,
            )

    # 4. Status B: Willingness Confirmed
    for pat in WILLINGNESS_PATTERNS:
        m = re.search(pat, combined_text)
        if m:
            excerpt = _extract_excerpt(combined_text, m.start(), m.end())
            return SponsorshipAssessment(
                status="STATUS_B",
                status_label="Willingness Confirmed",
                badge_color="#388e3c",  # Green
                confidence=0.85,
                reason="Employer explicitly states willingness to evaluate international or non-EU candidates.",
                evidence_excerpt=excerpt,
            )

    # 5. Status C: Potential Decreto Flussi Route
    # Check if the posting is in an authorized manufacturing sector and mentions immigration/international terms without refusal
    has_flussi_keyword = any(k in combined_text for k in ["decreto flussi", "nulla osta", "extra ue", "estero", "stranier"])
    has_manufacturing_sector = any(
        k in combined_text
        for k in ["falegnameria", "arredamento", "legno", "produzione", "manifatturier", "carpenteria", "cnc"]
    )
    if has_flussi_keyword and has_manufacturing_sector:
        return SponsorshipAssessment(
            status="STATUS_C",
            status_label="Potential Decreto Flussi",
            badge_color="#0288d1",  # Blue
            confidence=0.65,
            reason=(
                "Opportunity is in an occupational sector included in bilateral cooperation accords (Decreto Flussi), "
                "and mentions international or cross-border criteria. Direct employer inquiry required to confirm filing eligibility."
            ),
            evidence_excerpt="Occurs in relevant Italian industrial woodworking sector mentioning cross-border criteria.",
        )

    # 6. Status D: Unknown (Default)
    return SponsorshipAssessment(
        status="STATUS_D",
        status_label="Unknown (Inquire)",
        badge_color="#78909c",  # Muted grey-blue
        confidence=0.50,
        reason=(
            "No explicit visa sponsorship or exclusion terms found in job listing. "
            "Sponsorship policy must be inquired via direct outreach to the employer."
        ),
        evidence_excerpt="No immigration or work-authorization statements found in vacancy text.",
    )


def _extract_excerpt(text: str, start: int, end: int, window: int = 60) -> str:
    s = max(0, start - window)
    e = min(len(text), end + window)
    excerpt = text[s:e].replace("\n", " ").strip()
    return f"...{excerpt}..."


# ==============================================================================
# CANDIDATE MATCH SCORING ENGINE (0 to 100)
# ==============================================================================

def compute_candidate_match_score(
    job_title: str,
    job_description: str,
    company: str = "",
    region: str = "",
    profile: Optional[Any] = None,
) -> Tuple[float, str, str]:
    """Calculate professional compatibility score (0 - 100) against candidate profile.

    Returns:
        (total_score, breakdown_json_or_text, priority_level)
    """
    title_lower = (job_title or "").lower()
    desc_lower = (job_description or "").lower()
    full_text = f"{title_lower} {desc_lower} {(company or '').lower()}"

    # Default weights if no profile provided
    w_title = getattr(profile, "weight_title", 25) if profile else 25
    w_industry = getattr(profile, "weight_industry", 20) if profile else 20
    w_skills = getattr(profile, "weight_skills", 15) if profile else 15
    w_mgmt = getattr(profile, "weight_management", 15) if profile else 15
    w_exp = getattr(profile, "weight_experience", 10) if profile else 10
    w_loc = getattr(profile, "weight_location", 5) if profile else 5
    w_lang = getattr(profile, "weight_language", 5) if profile else 5
    w_visa = getattr(profile, "weight_visa", 5) if profile else 5

    # 1. Job Title Match (max w_title points)
    score_title = 0.0
    if any(k in title_lower for k in ["responsabile produzione", "direttore produzione", "plant manager"]):
        score_title = w_title * 1.0
    elif any(k in title_lower for k in ["programmatore cnc", "tecnico cad/cam", "capo reparto"]):
        score_title = w_title * 0.90
    elif any(k in title_lower for k in ["operatore cnc", "progettista", "disegnatore", "responsabile officina"]):
        score_title = w_title * 0.75
    elif any(k in title_lower for k in ["falegname", "tecnico legno", "officina"]):
        score_title = w_title * 0.50

    # 2. Industry Match: Furniture / Joinery / Woodworking (max w_industry points)
    score_industry = 0.0
    ind_matches = sum(
        1
        for k in ["arredamento", "falegnameria", "legno", "mobili", "cucine", "serramenti", "fit-out", "contract"]
        if k in full_text
    )
    if ind_matches >= 3:
        score_industry = w_industry * 1.0
    elif ind_matches >= 1:
        score_industry = w_industry * 0.75

    # 3. CNC & CAD/CAM Skills (max w_skills points)
    score_skills = 0.0
    sw_tags = extract_software_tags(full_text)
    mach_tags = extract_machinery_tags(full_text)
    if "PolyBoard 3D ⭐" in sw_tags or "Vectric Aspire ⭐" in sw_tags:
        score_skills += w_skills * 0.60
    if "AutoCAD" in sw_tags or "Cabinet Vision" in sw_tags or "TopSolid Wood" in sw_tags:
        score_skills += w_skills * 0.25
    if mach_tags or "cnc" in full_text:
        score_skills += w_skills * 0.35
    score_skills = min(float(w_skills), score_skills)

    # 4. Production Management & Factory Operations (max w_mgmt points)
    score_mgmt = 0.0
    mgmt_keywords = [
        "pianificazione",
        "programmazione della produzione",
        "ottimizzazione",
        "gestione personale",
        "distinte base",
        "qualità",
        "avanzamento produzione",
        "controllo produzione",
    ]
    mgmt_count = sum(1 for k in mgmt_keywords if k in full_text)
    if mgmt_count >= 3:
        score_mgmt = w_mgmt * 1.0
    elif mgmt_count >= 1:
        score_mgmt = w_mgmt * 0.65

    # 5. Experience-level compatibility (max w_exp points)
    # Candidate has 12+ years
    score_exp = w_exp * 0.90  # High baseline for senior professional

    # 6. Location & Relocation compatibility (max w_loc points)
    # Candidate willing to relocate across all Italian manufacturing regions
    score_loc = w_loc * 1.0

    # 7. Language compatibility (max w_lang points)
    # Professional English + Italian basics
    score_lang = 0.0
    if "inglese" in full_text or "english" in full_text:
        score_lang = w_lang * 1.0
    else:
        score_lang = w_lang * 0.70  # Standard Italian baseline

    # 8. Work Authorization compatibility (max w_visa points)
    spons = assess_sponsorship_evidence(full_text, job_title, company)
    score_visa = 0.0
    if spons.status in ("STATUS_A", "STATUS_B"):
        score_visa = w_visa * 1.0
    elif spons.status == "STATUS_C":
        score_visa = w_visa * 0.70
    elif spons.status == "STATUS_D":
        score_visa = w_visa * 0.50
    else:
        score_visa = 0.0

    total_score = round(
        score_title + score_industry + score_skills + score_mgmt + score_exp + score_loc + score_lang + score_visa,
        1,
    )
    total_score = min(100.0, max(0.0, total_score))

    breakdown = (
        f"Title: {score_title:.1f}/{w_title} | Industry: {score_industry:.1f}/{w_industry} | "
        f"CAD/CAM: {score_skills:.1f}/{w_skills} | Management: {score_mgmt:.1f}/{w_mgmt} | "
        f"Experience: {score_exp:.1f}/{w_exp} | Region: {score_loc:.1f}/{w_loc} | "
        f"Language: {score_lang:.1f}/{w_lang} | Visa Feasibility: {score_visa:.1f}/{w_visa}"
    )

    # Determine Priority Classification
    priority = classify_priority_level(total_score, spons.status)

    return total_score, breakdown, priority


def classify_priority_level(match_score: float, sponsorship_status: str) -> str:
    """Classify opportunity into Priority 1..4 based on match and sponsorship."""
    if sponsorship_status in ("STATUS_E", "STATUS_F"):
        return "PRIORITY_4"  # Disqualified or existing auth required

    if match_score >= 70.0 and sponsorship_status in ("STATUS_A", "STATUS_B"):
        return "PRIORITY_1"  # Apply First: strong match + verified sponsorship willingness

    if match_score >= 60.0 and sponsorship_status in ("STATUS_C", "STATUS_D"):
        return "PRIORITY_2"  # Contact Employer: strong match, sponsorship unknown/inquire

    if match_score >= 40.0:
        return "PRIORITY_3"  # Monitor: good match, keep on radar

    return "PRIORITY_4"  # Low Priority
