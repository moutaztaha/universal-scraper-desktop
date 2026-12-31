"""Italian furniture & woodworking job titles, geography, and search query strategy."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, quote_plus

# ==============================================================================
# 1. TARGET JOB TITLES (Categories A, B, C, D)
# ==============================================================================

ITALY_JOB_CATEGORIES: Dict[str, Dict[str, Any]] = {
    "CAT_A": {
        "name": "Production Management",
        "italian_name": "Gestione e Direzione di Produzione",
        "badge_color": "#e65100",  # Deep orange
        "titles": [
            "Responsabile Produzione Arredamento",
            "Responsabile Produzione Falegnameria",
            "Responsabile Produzione Industria del Legno",
            "Responsabile di Produzione Mobili",
            "Responsabile Reparto Produzione Legno",
            "Capo Reparto Produzione Arredamento",
            "Responsabile Stabilimento Produzione Mobili",
            "Direttore di Produzione Arredamento",
        ],
    },
    "CAT_B": {
        "name": "CNC Programming and Operations",
        "italian_name": "Programmazione e Conduzione CNC Legno",
        "badge_color": "#00838f",  # Deep cyan
        "titles": [
            "Programmatore CNC Legno",
            "Operatore CNC Settore Legno",
            "Programmatore Macchine CNC Legno",
            "Operatore Macchine CNC Arredamento",
            "Fresatore CNC Legno",
            "Tecnico CNC Lavorazione Legno",
            "Operatore Pantografo CNC",
            "Programmatore CNC Mobili",
        ],
    },
    "CAT_C": {
        "name": "CAD/CAM and Technical Design",
        "italian_name": "CAD/CAM e Progettazione Tecnica Mobili",
        "badge_color": "#2e7d32",  # Deep green
        "titles": [
            "Tecnico CAD/CAM Arredamento",
            "Progettista CAD CAM Legno",
            "Disegnatore Tecnico Arredamento",
            "Progettista Mobili",
            "Tecnico Ufficio Tecnico Arredamento",
            "Programmatore CAD/CAM Legno",
            "Disegnatore Esecutivo Arredamento",
            "Tecnico Industrializzazione Prodotto Legno",
        ],
    },
    "CAT_D": {
        "name": "Related Opportunities",
        "italian_name": "Opportunità Tecniche e Manifatturiere Correlate",
        "badge_color": "#5e35b1",  # Deep purple
        "titles": [
            "Responsabile Officina Falegnameria",
            "Tecnico Produzione Mobili",
            "Responsabile Lavorazioni CNC",
            "Tecnico Macchine per la Lavorazione del Legno",
            "Production Manager Furniture Italy",
            "Woodworking CNC Programmer Italy",
            "Furniture Manufacturing Manager Italy",
            "CAD CAM Technician Furniture Italy",
        ],
    },
}

ALL_ITALY_TITLES: List[str] = [
    title
    for cat in ITALY_JOB_CATEGORIES.values()
    for title in cat["titles"]
]

# ==============================================================================
# 2. GEOGRAPHIC PRIORITIZATION (Italian Furniture & Woodworking Districts)
# ==============================================================================

ITALY_REGIONS: Dict[str, Dict[str, Any]] = {
    "Veneto": {
        "priority": 1,
        "district_description": "Distretto del Mobile del Veneto (Quartier del Piave, Bovolone, Cerea, Bassano)",
        "provinces": ["Treviso", "Vicenza", "Verona", "Padova", "Belluno", "Venezia"],
    },
    "Lombardia": {
        "priority": 2,
        "district_description": "Distretto del Mobile della Brianza (Cantù, Meda, Lissone, Monza)",
        "provinces": ["Monza e Brianza", "Como", "Milano", "Bergamo", "Brescia", "Lecco"],
    },
    "Friuli-Venezia Giulia": {
        "priority": 3,
        "district_description": "Distretto della Sedia (Manzano, San Giovanni al Natisone) e Mobile di Pordenone (Brugnera)",
        "provinces": ["Pordenone", "Udine", "Gorizia", "Trieste"],
    },
    "Marche": {
        "priority": 4,
        "district_description": "Polo del Mobile e Cucine di Pesaro (Scavolini, Lube, Febal, Biesse)",
        "provinces": ["Pesaro e Urbino", "Ancona", "Macerata", "Fermo", "Ascoli Piceno"],
    },
    "Emilia-Romagna": {
        "priority": 5,
        "district_description": "Distretto Forlì-Cesena & Macchine per Legno (SCM Group Rimini)",
        "provinces": ["Forlì-Cesena", "Rimini", "Bologna", "Ravenna", "Reggio Emilia", "Modena", "Parma"],
    },
    "Piemonte": {
        "priority": 6,
        "district_description": "Arredo & Falegnameria Industriale Torinese e Cuneese",
        "provinces": ["Torino", "Cuneo", "Asti", "Alessandria", "Novara"],
    },
    "Toscana": {
        "priority": 7,
        "district_description": "Distretto del Mobile di Ponsacco, Pistoia e Valdelsa",
        "provinces": ["Pisa", "Pistoia", "Firenze", "Siena", "Lucca"],
    },
    "Trentino-Alto Adige": {
        "priority": 8,
        "district_description": "Falegnameria alpina e bioedilizia in legno",
        "provinces": ["Trento", "Bolzano"],
    },
}

ALL_REGIONS_LIST: List[str] = [
    "All Italy (Nationwide)",
    "Veneto",
    "Lombardia",
    "Friuli-Venezia Giulia",
    "Marche",
    "Emilia-Romagna",
    "Piemonte",
    "Toscana",
    "Trentino-Alto Adige",
]

# ==============================================================================
# 3. VISA AND SPONSORSHIP KEYWORDS
# ==============================================================================

ITALY_SPONSORSHIP_TERMS: List[str] = [
    "Decreto Flussi",
    "assunzione lavoratori extracomunitari",
    "lavoratori non UE",
    "candidati extra UE",
    "sponsorizzazione visto lavoro",
    "visto lavoro Italia",
    "permesso di lavoro",
    "supporto permesso di lavoro",
    "azienda disponibile ad assumere dall'estero",
    "candidati residenti all'estero",
    "nulla osta lavoro",
    "assunzione dall'estero",
    "international candidates",
    "visa sponsorship Italy",
    "work permit sponsorship Italy",
    "relocation assistance Italy",
    "visa support for foreign workers",
]

# Work Authorization Exclusion / Disqualification signals
AUTH_REQUIRED_SIGNALS: List[str] = [
    "permesso di soggiorno valido",
    "richiesta cittadinanza italiana o ue",
    "residenza in italia richiesta",
    "non si assumono candidati dall'estero",
    "no sponsorship",
    "already legally authorized to work in italy",
    "diritto di lavorare in italia già acquisito",
    "candidati già domiciliati",
]

# ==============================================================================
# 4. CAD/CAM SOFTWARE & MACHINERY TAGS
# ==============================================================================

SOFTWARE_PATTERNS = {
    "PolyBoard 3D ⭐": [r"\bpolyboard\b", r"\bpolyboard 3d\b"],
    "Vectric Aspire ⭐": [r"\bvectric\b", r"\baspire\b"],
    "AutoCAD": [r"\bautocad\b", r"\bacad\b"],
    "Cabinet Vision": [r"\bcabinet vision\b"],
    "AlphaCAM": [r"\balphacam\b"],
    "TopSolid Wood": [r"\btopsolid\b", r"\btopsolid wood\b"],
    "WoodWOP": [r"\bwoodwop\b"],
    "bSolid": [r"\bbsolid\b", r"\bbsuccess\b"],
    "Maestro": [r"\bmaestro\b", r"\bscm maestro\b"],
    "BiesseWorks": [r"\bbiesseworks\b", r"\bbiesse works\b"],
    "SolidWorks": [r"\bsolidworks\b"],
    "Rhino / Grasshopper": [r"\brhinoceros\b", r"\brhino\b"],
}

MACHINERY_PATTERNS = {
    "Biesse (Rover)": [r"\bbiesse\b", r"\brover\b"],
    "SCM (Morbidelli/Accord)": [r"\bscm\b", r"\bmorbidelli\b", r"\baccord\b"],
    "Homag (Centateq)": [r"\bhomag\b", r"\bcentateq\b"],
    "Pantografo CNC": [r"\bpantografo\b", r"\bpantografo cnc\b"],
    "5-Axis CNC Router": [r"\b5 assi\b", r"\b5-axis\b", r"\bcinque assi\b"],
    "Sezionatrice": [r"\bsezionatrice\b", r"\bpanel saw\b"],
    "Bordatrice": [r"\bbordatrice\b", r"\bedgebander\b"],
}


def extract_software_tags(text: str) -> List[str]:
    """Identify specialized CAD/CAM software mentioned in job postings."""
    if not text:
        return []
    tags: List[str] = []
    text_lower = text.lower()
    for name, patterns in SOFTWARE_PATTERNS.items():
        if any(re.search(pat, text_lower) for pat in patterns):
            tags.append(name)
    return tags


def extract_machinery_tags(text: str) -> List[str]:
    """Identify industrial CNC routers and woodworking machine brands."""
    if not text:
        return []
    tags: List[str] = []
    text_lower = text.lower()
    for name, patterns in MACHINERY_PATTERNS.items():
        if any(re.search(pat, text_lower) for pat in patterns):
            tags.append(name)
    return tags


def classify_italian_role(title: str) -> Tuple[str, str]:
    """Classify an Italian job title into category code (CAT_A..D) and normalized role."""
    if not title:
        return "CAT_D", "Tecnico Produzione Mobili"

    t = title.lower()

    # Category A: Production Management
    if any(k in t for k in ["direttore di produzione", "responsabile produzione", "responsabile di produzione", "capo reparto", "responsabile stabilimento"]):
        return "CAT_A", "Responsabile Produzione Arredamento"

    # Category B: CNC Programming & Operations
    if ("cnc" in t and any(k in t for k in ["programmatore", "operatore", "fresatore", "pantografo", "centri di lavoro", "macchine"])) or any(k in t for k in ["programmatore cnc", "operatore cnc", "fresatore cnc", "pantografo cnc", "macchine cnc", "pantografista"]):
        return "CAT_B", "Programmatore CNC Legno"

    # Category C: CAD/CAM & Technical Design
    if any(k in t for k in ["cad/cam", "cad cam", "disegnatore tecnico", "progettista mobili", "ufficio tecnico", "disegnatore esecutivo", "industrializzazione"]):
        return "CAT_C", "Tecnico CAD/CAM Arredamento"

    # Category D: Related
    if any(k in t for k in ["falegnameria", "falegname", "officina", "tecnico macchine", "woodworking", "production manager"]):
        return "CAT_D", "Responsabile Officina Falegnameria"

    return "CAT_D", "Tecnico Produzione Mobili"


# ==============================================================================
# 5. QUERY GENERATOR
# ==============================================================================

class SearchQueryPlan:
    """Represents a generated search task with title, location, and keywords."""

    def __init__(
        self,
        title: str,
        category_code: str,
        region: str,
        sponsorship_term: Optional[str] = None,
        is_direct: bool = True,
    ):
        self.title = title
        self.category_code = category_code
        self.region = region
        self.sponsorship_term = sponsorship_term
        self.is_direct = is_direct

    @property
    def display_query(self) -> str:
        loc = f"in {self.region}" if self.region and self.region != "All Italy (Nationwide)" else "Italia"
        if self.sponsorship_term:
            return f'"{self.title}" + "{self.sponsorship_term}" ({loc})'
        return f'"{self.title}" ({loc})'

    @property
    def query_string(self) -> str:
        if self.sponsorship_term:
            return f'{self.title} {self.sponsorship_term}'
        return self.title


def generate_search_query_matrix(
    category_codes: Optional[List[str]] = None,
    regions: Optional[List[str]] = None,
    include_sponsorship_variants: bool = True,
    selected_sponsorship_terms: Optional[List[str]] = None,
    max_queries: int = 40,
) -> List[SearchQueryPlan]:
    """Generate prioritized combinations of Italian job titles, regions, and sponsorship phrases."""
    plans: List[SearchQueryPlan] = []

    target_cats = category_codes or list(ITALY_JOB_CATEGORIES.keys())
    target_regions = regions or ["Veneto", "Lombardia", "Friuli-Venezia Giulia", "Marche"]
    spons_terms = selected_sponsorship_terms or [
        "Decreto Flussi",
        "extra UE",
        "visto lavoro",
        "assunzione dall'estero",
        "visa sponsorship",
    ]

    # 1. High-priority direct role searches in primary manufacturing regions
    for cat_code in target_cats:
        cat_info = ITALY_JOB_CATEGORIES.get(cat_code, {})
        titles = cat_info.get("titles", [])
        # Take primary titles first
        for title in titles[:3]:
            for reg in target_regions[:3]:
                plans.append(SearchQueryPlan(title, cat_code, reg, sponsorship_term=None, is_direct=True))
                if len(plans) >= max_queries:
                    return plans

    # 2. Add Sponsorship-combined variants (Crucial feature)
    if include_sponsorship_variants:
        for cat_code in target_cats:
            cat_info = ITALY_JOB_CATEGORIES.get(cat_code, {})
            titles = cat_info.get("titles", [])
            for title in titles[:2]:
                for term in spons_terms[:3]:
                    plans.append(SearchQueryPlan(title, cat_code, "All Italy (Nationwide)", sponsorship_term=term, is_direct=False))
                    if len(plans) >= max_queries:
                        return plans

    return plans


def build_indeed_italy_url(
    query: str,
    location: Optional[str] = "Italia",
    start: int = 0,
    fromage: Optional[str] = None,
) -> str:
    """Build standardized Indeed Italy search URL."""
    base = "https://it.indeed.com/jobs"
    params = [f"q={quote_plus(query)}"]
    if location and location not in ("All Italy (Nationwide)", "Italia"):
        params.append(f"l={quote_plus(location)}")
    else:
        params.append("l=Italia")

    if start > 0:
        params.append(f"start={start}")
    if fromage:
        params.append(f"fromage={fromage}")

    return f"{base}?{'&'.join(params)}"


def build_jobleads_italy_url(
    query: str,
    location: Optional[str] = None,
) -> str:
    """Build JobLeads Italy path-based search URL."""
    q_enc = quote(query, safe="")
    loc = location if (location and location != "All Italy (Nationwide)") else "italia"
    l_enc = quote(loc, safe="")
    return f"https://www.jobleads.com/it/jobs/q/{q_enc}/l/{l_enc}"
