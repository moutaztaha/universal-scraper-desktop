"""Query builder, cultural title normalization, and CAD/CAM software detection for Furniture & Interiors."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlencode
from app.jobs.country_registry import CountryInfo, get_country_by_name


TARGET_ROLES: List[str] = [
    "Factory Manager",
    "Production Manager",
    "Technical Manager",
    "Plant Manager",
    "Operations Manager",
    "Quality Manager",
    "CNC Supervisor",
    "CNC Programmer",
    "CNC Operator",
]

TARGET_INDUSTRIES: List[str] = [
    "Furniture",
    "Cabinet",
    "Kitchens",
    "Hotel Furniture",
    "Millwork & Joinery",
]

TARGET_SOFTWARES: List[str] = [
    "Polyboard 3D",
    "Vectric Aspire",
    "AlphaCAM",
    "WoodWOP",
    "bSolid",
    "Cabinet Vision",
]

# Regional / cultural title aliases per country code or region
CULTURAL_ROLE_ALIASES: Dict[str, Dict[str, List[str]]] = {
    # United Kingdom & Commonwealth (UK, AU, NZ)
    "GB": {
        "Factory Manager": ["Works Manager", "General Works Manager", "Operations Director - Manufacturing", "Factory Manager"],
        "Production Manager": ["Workshop Manager", "Joinery Production Manager", "Manufacturing Manager", "Production Manager"],
        "Technical Manager": ["Setting Out Manager", "Head of Setting Out", "Joinery CAD/CAM Manager", "Technical Manager"],
        "CNC Supervisor": ["CNC Supervisor", "CNC Team Leader", "Machine Shop Supervisor"],
        "CNC Programmer": ["CNC Programmer", "Joinery CAD/CAM Programmer", "AlphaCAM Programmer"],
        "CNC Operator": ["CNC Operator", "CNC Router Operator", "CNC Setter"],
    },
    # North America (US, CA)
    "US": {
        "Factory Manager": ["Plant Manager", "Director of Manufacturing", "VP of Manufacturing", "Factory Manager"],
        "Production Manager": ["Production Superintendent", "Cabinet Shop Operations Manager", "Millwork Production Manager", "Production Manager"],
        "Technical Manager": ["Drafting & Engineering Manager", "Technical Services Manager", "Product Engineering Manager", "Technical Manager"],
        "CNC Supervisor": ["CNC Department Supervisor", "CNC Lead", "Machining Supervisor"],
        "CNC Programmer": ["CNC Router Programmer", "Cabinet CNC Programmer", "CNC Programmer"],
        "CNC Operator": ["CNC Operator", "CNC Woodworking Machine Operator"],
    },
    # Middle East & Gulf (AE, SA, QA, KW, BH, OM, EG)
    "ME": {
        "Factory Manager": ["Joinery Factory Manager", "Factory Head", "Plant Head", "Factory Manager", "مدير مصنع"],
        "Production Manager": ["Joinery Production Manager", "Production In-Charge", "Production Head", "Production Manager", "مدير إنتاج"],
        "Technical Manager": ["Technical Office Manager", "Head of Technical & Estimation", "Technical Manager", "مدير فني"],
        "CNC Supervisor": ["CNC Supervisor - Joinery", "CNC Section In-Charge", "CNC Supervisor"],
        "CNC Programmer": ["CNC Programmer - Joinery", "Wood CNC Programmer", "CNC Programmer"],
        "CNC Operator": ["CNC Operator - Joinery", "CNC Router Operator"],
    },
    # Germany, Austria, Switzerland
    "DE": {
        "Factory Manager": ["Werkleiter", "Betriebsleiter", "Standortleiter", "Fabrikleiter", "Factory Manager"],
        "Production Manager": ["Fertigungsleiter", "Produktionsleiter", "Leiter Fertigung"],
        "Technical Manager": ["Technischer Leiter", "Leiter Arbeitsvorbereitung", "Leiter AV", "Leiter Konstruktion"],
        "CNC Supervisor": ["CNC-Meister", "Leiter CNC", "Vorarbeiter CNC"],
        "CNC Programmer": ["CNC-Programmierer", "CNC-Fachkraft Holz"],
        "CNC Operator": ["CNC-Bediener", "CNC-Maschinenbediener"],
    },
    # France & Belgium
    "FR": {
        "Factory Manager": ["Directeur de site", "Directeur d'usine", "Factory Manager"],
        "Production Manager": ["Responsable de production", "Responsable d'atelier agencement", "Directeur de production"],
        "Technical Manager": ["Directeur technique", "Responsable Bureau d'Etudes", "Responsable BE"],
        "CNC Supervisor": ["Chef d'équipe CNC", "Responsable pôle usinage"],
        "CNC Programmer": ["Programmeur CNC bois", "Programmeur FAO menuiserie"],
        "CNC Operator": ["Opérateur CNC bois", "Opérateur d'usinage bois"],
    },
    # Italy
    "IT": {
        "Factory Manager": ["Direttore di stabilimento", "Responsabile stabilimento"],
        "Production Manager": ["Responsabile produzione mobile", "Direttore di produzione"],
        "Technical Manager": ["Responsabile ufficio tecnico", "Direttore tecnico"],
        "CNC Supervisor": ["Capo reparto CNC legno", "Responsabile centro di lavoro"],
        "CNC Programmer": ["Programmatore CNC legno", "Programmatore CAD/CAM"],
        "CNC Operator": ["Operatore CNC legno", "Addetto macchine CNC"],
    },
}

# Inbound classification regex patterns
ROLE_PATTERNS: List[Tuple[str, str]] = [
    # CNC Supervisor
    (r"\b(cnc supervisor|cnc team leader|cnc lead|cnc-meister|chef d'?[eé]quipe cnc|capo reparto cnc)\b", "CNC Supervisor"),
    # CNC Programmer
    (r"\b(cnc programmer|cnc-programmierer|programmeur cnc|programmatore cnc|cad/cam programmer|cam programmer)\b", "CNC Programmer"),
    # CNC Operator
    (r"\b(cnc operator|cnc router operator|cnc setter|cnc bediener|opérateur cnc|operatore cnc|cnc machinist)\b", "CNC Operator"),
    # Technical Manager / Setting Out / Bureau d'études / AV
    (r"\b(technical manager|technical director|setting out manager|head of setting out|bureau d'?[eé]tudes|arbeitsvorbereitung|leiter av|ufficio tecnico|drafting manager|cad/cam manager)\b", "Technical Manager"),
    # Factory Manager / Works Manager / Werkleiter / Directeur de site
    (r"\b(factory manager|factory director|works manager|general works manager|werkleiter|betriebsleiter|directeur de site|directeur d'usine|direttore di stabilimento|joinery factory manager|factory head|plant head|مدير مصنع)\b", "Factory Manager"),
    # Production Manager / Workshop Manager / Fertigungsleiter
    (r"\b(production manager|production director|workshop manager|fertigungsleiter|responsable d'atelier|responsable de production|joinery production manager|production in-?charge|مدير إنتاج)\b", "Production Manager"),
    # Plant Manager
    (r"\b(plant manager|plant director|works manager)\b", "Plant Manager"),
    # Operations Manager
    (r"\b(operations manager|operations director|head of operations)\b", "Operations Manager"),
    # Quality Manager
    (r"\b(quality manager|qc manager|qa manager|quality assurance manager)\b", "Quality Manager"),
]

INDUSTRY_PATTERNS: List[Tuple[str, str]] = [
    (r"\b(hotel furniture|hospitality furniture|ff&e|contract furniture)\b", "Hotel Furniture"),
    (r"\b(cabinet|cabinets|cabinetry|casegoods)\b", "Cabinet"),
    (r"\b(kitchen|kitchens|wardrobe|wardrobes)\b", "Kitchens"),
    (r"\b(millwork|joinery|woodworking|wood factory|carpentry|architectural woodwork)\b", "Millwork & Joinery"),
    (r"\b(furniture|sofa|upholstery|furnishing|furnishings)\b", "Furniture"),
]

# CAD/CAM software patterns
SOFTWARE_PATTERNS: List[Tuple[str, str]] = [
    (r"\b(polyboard|polyboard\s*3d)\b", "Polyboard 3D"),
    (r"\b(vectric\s*aspire|aspire\s*(?:3d|cam|cnc)?|vectric)\b", "Vectric Aspire"),
    (r"\b(alphacam)\b", "AlphaCAM"),
    (r"\b(woodwop)\b", "WoodWOP"),
    (r"\b(bsolid|biesseworks)\b", "bSolid"),
    (r"\b(cabinet\s*vision)\b", "Cabinet Vision"),
    (r"\b(autocad|cad/cam)\b", "AutoCAD / CAD-CAM"),
]

# Visa sponsorship detection patterns
VISA_NEGATIVE_PATTERNS = [
    r"\b(?:no|not|cannot|unable to|does not|without)\s+(?:offer|provide|give|support|assist with|have|grant)?\s*(?:visa|sponsorship|relocation|work permit)",
    r"\b(?:no|not|non)\s+visa\b",
    r"\bno\s+sponsorship\b",
    r"\bmust\s+have\s+(?:the\s+)?right\s+to\s+work\b",
    r"\bapplicants\s+must\s+be\s+(?:currently\s+)?authorized\b",
    r"\bno\s+relocation\b",
    r"\bnot\s+eligible\s+for\s+(?:visa|sponsorship)\b",
]

VISA_POSITIVE_PATTERNS: List[Tuple[str, str]] = [
    (r"\b(?:visa\s+sponsorship|sponsorship\s+available|sponsorship\s+provided|visa\s+support|visa\s+provided|visa\s+offered|willing\s+to\s+sponsor|can\s+sponsor)\b", "Visa Sponsorship"),
    (r"\b(?:relocation\s+assistance|relocation\s+package|relocation\s+support|relocation\s+provided|relocation\s+allowance)\b", "Relocation Support"),
    (r"\b(?:lmia|lmia\s+approved|lmia\s+support)\b", "LMIA (Canada)"),
    (r"\b(?:subclass\s*482|482\s*visa|tss\s*visa|subclass\s*186|dama)\b", "TSS / 482 Visa (AU)"),
    (r"\b(?:skilled\s+worker\s+visa|tier\s*2\s*(?:visa|sponsor)|certificate\s+of\s+sponsorship)\b", "Skilled Worker Visa (UK)"),
    (r"\b(?:work\s+permit\s+(?:provided|sponsored|support)|employment\s+visa\s+(?:provided|available))\b", "Work Permit"),
    (r"\b(?:تأشيرة|اقامة|إقامة|تأشيرة\s*عمل)\b", "Visa Provided (Gulf)"),
    (r"\b(?:international\s+applicants\s+welcome|overseas\s+candidates|willing\s+to\s+relocate)\b", "Overseas Welcome"),
]


def extract_visa_tags(title: str, description: Optional[str] = None) -> Tuple[bool, Optional[str]]:
    """Determine if a job listing offers visa sponsorship or relocation assistance.

    Returns:
        (is_sponsored: bool, tags_string: Optional[str])
    """
    combined = f"{title} {description or ''}".lower()
    
    # Check for negative patterns first (e.g. "No visa sponsorship available")
    for neg in VISA_NEGATIVE_PATTERNS:
        if re.search(neg, combined, re.IGNORECASE):
            # If negative statement found, ensure we don't treat it as positive
            return False, None

    tags = []
    for pattern, tag_name in VISA_POSITIVE_PATTERNS:
        if re.search(pattern, combined, re.IGNORECASE):
            if tag_name not in tags:
                tags.append(tag_name)

    if tags:
        return True, ", ".join(tags)
    return False, None


def classify_role(title: str, description: Optional[str] = None) -> str:
    """Classify the role category based on job title (and description)."""
    text = title.lower()
    for pattern, role in ROLE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return role
    if description:
        desc_text = description[:500].lower()
        for pattern, role in ROLE_PATTERNS:
            if re.search(pattern, desc_text, re.IGNORECASE):
                return role
    return "Management"


def extract_industry_tags(title: str, description: Optional[str] = None) -> List[str]:
    """Detect matching industry sectors from title and description."""
    combined = f"{title} {description or ''}".lower()
    tags = set()
    for pattern, industry in INDUSTRY_PATTERNS:
        if re.search(pattern, combined, re.IGNORECASE):
            tags.add(industry)

    if not tags:
        tags.add("Furniture")
    return sorted(list(tags))


def extract_software_tags(title: str, description: Optional[str] = None) -> List[str]:
    """Detect specialized CAD/CAM software (Polyboard, Vectric Aspire, etc.) from title/description."""
    combined = f"{title} {description or ''}".lower()
    sw = set()
    for pattern, software in SOFTWARE_PATTERNS:
        if re.search(pattern, combined, re.IGNORECASE):
            sw.add(software)
    return sorted(list(sw))


def get_cultural_role_query(role: str, country: CountryInfo) -> str:
    """Get culturally localized search terms for a given role in a specific country."""
    region_key = country.code.upper()
    if country.continent == "Middle East & Gulf":
        region_key = "ME"
    elif region_key in ("CA", "MX"):
        region_key = "US"
    elif region_key in ("AU", "NZ", "IE"):
        region_key = "GB"
    elif region_key in ("AT", "CH"):
        region_key = "DE"
    elif region_key == "BE":
        region_key = "FR"

    aliases_dict = CULTURAL_ROLE_ALIASES.get(region_key) or CULTURAL_ROLE_ALIASES.get("GB", {})
    aliases = aliases_dict.get(role)

    if aliases:
        return f'"{aliases[0]}"'
    else:
        return f'"{role}"'


def parse_relative_posted_date(
    text: Optional[str],
    reference_time: Optional[datetime] = None,
) -> Optional[datetime]:
    """Parse relative post date string from Indeed card to a datetime timestamp.

    Examples:
      - 'Just posted', 'Today', 'Active today', 'Employer active today' -> reference_time
      - 'Posted 1 day ago', '1 day ago' -> reference_time - 1 day
      - 'Posted 7 days ago', '7 days ago' -> reference_time - 7 days
      - 'Posted 14 days ago' -> reference_time - 14 days
      - 'Posted 30+ days ago', '30+ days ago' -> reference_time - 30 days
      - 'Posted 3 hours ago' -> reference_time - 3 hours
      - 'Aujourd'hui', 'Il y a 3 jours', 'Il y a plus de 30 jours'
      - 'Heute', 'Vor 1 Tag', 'Vor 3 Tagen', 'Vor mehr als 30 Tagen'
      - 'Hoy', 'Hace 3 días', 'Hace más de 30 días'
      - 'اليوم', 'منذ 3 أيام', 'منذ أكثر من 30 يوماً'
    """
    if not text or not text.strip():
        return None

    now = reference_time or datetime.utcnow()
    raw = text.lower().strip()

    # 1. Immediate / Today checks
    today_keywords = (
        "today", "just posted", "just now", "active today", "employer active today",
        "aujourd'hui", "aujourd´hui", "aujourd’hui", "heute", "hoy",
        "اليوم", "الآن", "حديثاً", "now"
    )
    if any(k in raw for k in today_keywords):
        return now

    # 2. 30+ days / month+
    if (
        "30+" in raw
        or "plus de 30" in raw
        or "mehr als 30" in raw
        or "más de 30" in raw
        or "mas de 30" in raw
        or "أكثر من 30" in raw
        or "1 month ago" in raw
        or "1 mois" in raw
        or "1 monat" in raw
        or "1 mes" in raw
        or "شهر" in raw
    ):
        return now - timedelta(days=30)

    # 3. Hours ago
    hour_match = re.search(r"(\d+)\s*(?:hours?|heures?|stunden?|horas?|ساعة|ساعات|h)\b", raw)
    if hour_match:
        hours = int(hour_match.group(1))
        return now - timedelta(hours=hours)

    # 4. Days ago
    day_match = re.search(
        r"(?:posted|publi[eé]e?|vor|hace|منذ)?\s*(\d+)\s*(?:days?|jours?|tagen?|tage|tag|d[ií]as?|d|يوم|أيام|ايام)\b",
        raw,
    )
    if not day_match:
        day_match = re.search(r"(\d+)\s*(?:d\b|ago)", raw)

    if day_match:
        days = int(day_match.group(1))
        return now - timedelta(days=days)

    # 5. Weeks ago
    week_match = re.search(r"(\d+)\s*(?:weeks?|semaines?|wochen?|semanas?|أسبوع|اسابيع|w)\b", raw)
    if week_match:
        weeks = int(week_match.group(1))
        return now - timedelta(days=weeks * 7)

    # 6. Fallback if any number is present
    num_match = re.search(r"(\d+)", raw)
    if num_match:
        val = int(num_match.group(1))
        if val <= 60:
            return now - timedelta(days=val)

    return now


def build_indeed_url(
    country: CountryInfo,
    role: Optional[str] = None,
    industry: Optional[str] = None,
    software: Optional[str] = None,
    custom_query: Optional[str] = None,
    location: Optional[str] = None,
    start: int = 0,
    fromage: Optional[int | str] = None,
    visa_only: bool = False,
) -> str:
    """Construct localized Indeed search URL with cultural title normalization and software filters."""
    query_parts = []

    if custom_query and custom_query.strip():
        query_parts.append(custom_query.strip())
    else:
        has_specific_role = bool(role and role not in ("All Management Roles", "All Roles", "Any Role"))
        has_specific_industry = bool(industry and industry not in ("All Furniture & Interiors", "All Industries", "Any Industry"))

        if has_specific_role:
            role_clause = get_cultural_role_query(role, country)
            query_parts.append(role_clause)

        if has_specific_industry:
            query_parts.append(f'"{industry}"')

        # High-recall localized queries based on selection
        if not has_specific_role and not has_specific_industry:
            if country.code in ("DE", "AT", "CH"):
                query_parts.append('Möbel Küchen Schreinerei Tischlerei Holz')
            elif country.code in ("FR", "BE"):
                query_parts.append('meubles cuisines menuiserie agencement ébénisterie')
            elif country.code in ("ES", "MX"):
                query_parts.append('muebles cocinas carpintería ebanistería madera')
            elif country.code == "IT":
                query_parts.append('mobili cucine falegnameria arredo legno')
            elif country.continent == "Middle East & Gulf":
                query_parts.append('furniture joinery cabinet kitchens')
            else:
                query_parts.append('furniture cabinet kitchen joinery millwork')
        elif has_specific_role and not has_specific_industry:
            # Pair specific role with gentle industry context
            if country.code in ("DE", "AT", "CH"):
                query_parts.append('Möbel')
            elif country.code in ("FR", "BE"):
                query_parts.append('meubles')
            elif country.continent == "Middle East & Gulf":
                query_parts.append('furniture')
            else:
                query_parts.append('furniture')

        # 3. CAD/CAM Software Filter (Polyboard, Vectric Aspire, etc.)
        if software and software != "All Software" and software != "Any Software":
            if "Polyboard" in software and "Aspire" in software:
                query_parts.append('Polyboard Aspire')
            elif "Polyboard" in software:
                query_parts.append('Polyboard')
            elif "Aspire" in software:
                query_parts.append('Vectric Aspire')
            else:
                query_parts.append(software)

        # 4. Visa Sponsorship / Relocation keywords
        if visa_only:
            if country.code == "CA":
                query_parts.append('("visa sponsorship" OR "relocation" OR "LMIA")')
            elif country.code == "AU":
                query_parts.append('("visa sponsorship" OR "relocation" OR "482 visa" OR "TSS")')
            elif country.code == "GB":
                query_parts.append('("visa sponsorship" OR "relocation" OR "skilled worker visa")')
            elif country.continent == "Middle East & Gulf":
                query_parts.append('("visa" OR "relocation" OR "employment visa")')
            else:
                query_parts.append('("visa sponsorship" OR "relocation" OR "work permit")')

    query_string = " ".join(query_parts)

    params = {
        "q": query_string,
        "sort": "date",
    }
    if location and location.strip():
        params["l"] = location.strip()
    if start > 0:
        params["start"] = str(start)

    # Date range filter for Indeed (fromage in days: 1 = 24h, 7 = 7 days, 14 = 14 days, 30 = 30 days)
    if fromage:
        f_str = str(fromage).strip().lower()
        if f_str in ("today", "1", "1d", "24h", "today (24h)"):
            params["fromage"] = "1"
        elif f_str in ("7", "7d", "week", "within 7 days"):
            params["fromage"] = "7"
        elif f_str in ("14", "14d", "2w", "within 14 days"):
            params["fromage"] = "14"
        elif f_str in ("30", "30d", "1m", "month", "within 1 month (30 days)", "within 1 month"):
            params["fromage"] = "30"
        elif f_str.isdigit():
            params["fromage"] = f_str

    return f"{country.base_url}/jobs?{urlencode(params)}"
