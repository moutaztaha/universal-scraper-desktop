"""Country and continental registry for localized Indeed portals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class CountryInfo:
    name: str
    code: str
    flag: str
    continent: str
    indeed_domain: str
    base_url: str
    currency_symbol: str = "$"

    @property
    def display_name(self) -> str:
        return f"{self.flag}  {self.name}"


COUNTRIES: List[CountryInfo] = [
    # ---------------- Middle East & Gulf ----------------
    CountryInfo(
        name="United Arab Emirates",
        code="AE",
        flag="🇦🇪",
        continent="Middle East & Gulf",
        indeed_domain="ae.indeed.com",
        base_url="https://ae.indeed.com",
        currency_symbol="AED",
    ),
    CountryInfo(
        name="Saudi Arabia",
        code="SA",
        flag="🇸🇦",
        continent="Middle East & Gulf",
        indeed_domain="sa.indeed.com",
        base_url="https://sa.indeed.com",
        currency_symbol="SAR",
    ),
    CountryInfo(
        name="Qatar",
        code="QA",
        flag="🇶🇦",
        continent="Middle East & Gulf",
        indeed_domain="qa.indeed.com",
        base_url="https://qa.indeed.com",
        currency_symbol="QAR",
    ),
    CountryInfo(
        name="Kuwait",
        code="KW",
        flag="🇰🇼",
        continent="Middle East & Gulf",
        indeed_domain="kw.indeed.com",
        base_url="https://kw.indeed.com",
        currency_symbol="KWD",
    ),
    CountryInfo(
        name="Bahrain",
        code="BH",
        flag="🇧🇭",
        continent="Middle East & Gulf",
        indeed_domain="bh.indeed.com",
        base_url="https://bh.indeed.com",
        currency_symbol="BHD",
    ),
    CountryInfo(
        name="Oman",
        code="OM",
        flag="🇴🇲",
        continent="Middle East & Gulf",
        indeed_domain="om.indeed.com",
        base_url="https://om.indeed.com",
        currency_symbol="OMR",
    ),
    CountryInfo(
        name="Egypt",
        code="EG",
        flag="🇪🇬",
        continent="Middle East & Gulf",
        indeed_domain="eg.indeed.com",
        base_url="https://eg.indeed.com",
        currency_symbol="EGP",
    ),

    # ---------------- Europe ----------------
    CountryInfo(
        name="United Kingdom",
        code="GB",
        flag="🇬🇧",
        continent="Europe",
        indeed_domain="uk.indeed.com",
        base_url="https://uk.indeed.com",
        currency_symbol="£",
    ),
    CountryInfo(
        name="Germany",
        code="DE",
        flag="🇩🇪",
        continent="Europe",
        indeed_domain="de.indeed.com",
        base_url="https://de.indeed.com",
        currency_symbol="€",
    ),
    CountryInfo(
        name="France",
        code="FR",
        flag="🇫🇷",
        continent="Europe",
        indeed_domain="fr.indeed.com",
        base_url="https://fr.indeed.com",
        currency_symbol="€",
    ),
    CountryInfo(
        name="Italy",
        code="IT",
        flag="🇮🇹",
        continent="Europe",
        indeed_domain="it.indeed.com",
        base_url="https://it.indeed.com",
        currency_symbol="€",
    ),
    CountryInfo(
        name="Spain",
        code="ES",
        flag="🇪🇸",
        continent="Europe",
        indeed_domain="es.indeed.com",
        base_url="https://es.indeed.com",
        currency_symbol="€",
    ),
    CountryInfo(
        name="Netherlands",
        code="NL",
        flag="🇳🇱",
        continent="Europe",
        indeed_domain="nl.indeed.com",
        base_url="https://nl.indeed.com",
        currency_symbol="€",
    ),
    CountryInfo(
        name="Poland",
        code="PL",
        flag="🇵🇱",
        continent="Europe",
        indeed_domain="pl.indeed.com",
        base_url="https://pl.indeed.com",
        currency_symbol="zł",
    ),
    CountryInfo(
        name="Switzerland",
        code="CH",
        flag="🇨🇭",
        continent="Europe",
        indeed_domain="ch.indeed.com",
        base_url="https://ch.indeed.com",
        currency_symbol="CHF",
    ),
    CountryInfo(
        name="Ireland",
        code="IE",
        flag="🇮🇪",
        continent="Europe",
        indeed_domain="ie.indeed.com",
        base_url="https://ie.indeed.com",
        currency_symbol="€",
    ),
    CountryInfo(
        name="Sweden",
        code="SE",
        flag="🇸🇪",
        continent="Europe",
        indeed_domain="se.indeed.com",
        base_url="https://se.indeed.com",
        currency_symbol="kr",
    ),

    # ---------------- North America ----------------
    CountryInfo(
        name="United States",
        code="US",
        flag="🇺🇸",
        continent="North America",
        indeed_domain="www.indeed.com",
        base_url="https://www.indeed.com",
        currency_symbol="$",
    ),
    CountryInfo(
        name="Canada",
        code="CA",
        flag="🇨🇦",
        continent="North America",
        indeed_domain="ca.indeed.com",
        base_url="https://ca.indeed.com",
        currency_symbol="CA$",
    ),
    CountryInfo(
        name="Mexico",
        code="MX",
        flag="🇲🇽",
        continent="North America",
        indeed_domain="mx.indeed.com",
        base_url="https://mx.indeed.com",
        currency_symbol="MX$",
    ),

    # ---------------- Asia-Pacific ----------------
    CountryInfo(
        name="Australia",
        code="AU",
        flag="🇦🇺",
        continent="Asia-Pacific",
        indeed_domain="au.indeed.com",
        base_url="https://au.indeed.com",
        currency_symbol="AU$",
    ),
    CountryInfo(
        name="Singapore",
        code="SG",
        flag="🇸🇬",
        continent="Asia-Pacific",
        indeed_domain="sg.indeed.com",
        base_url="https://sg.indeed.com",
        currency_symbol="SG$",
    ),
    CountryInfo(
        name="Malaysia",
        code="MY",
        flag="🇲🇾",
        continent="Asia-Pacific",
        indeed_domain="malaysia.indeed.com",
        base_url="https://malaysia.indeed.com",
        currency_symbol="RM",
    ),
    CountryInfo(
        name="India",
        code="IN",
        flag="🇮🇳",
        continent="Asia-Pacific",
        indeed_domain="in.indeed.com",
        base_url="https://in.indeed.com",
        currency_symbol="₹",
    ),
    CountryInfo(
        name="New Zealand",
        code="NZ",
        flag="🇳🇿",
        continent="Asia-Pacific",
        indeed_domain="nz.indeed.com",
        base_url="https://nz.indeed.com",
        currency_symbol="NZ$",
    ),
]

_COUNTRY_BY_NAME: Dict[str, CountryInfo] = {c.name.lower(): c for c in COUNTRIES}
_COUNTRY_BY_CODE: Dict[str, CountryInfo] = {c.code.upper(): c for c in COUNTRIES}

CONTINENTS: List[str] = [
    "Worldwide",
    "Middle East & Gulf",
    "Europe",
    "North America",
    "Asia-Pacific",
]


def get_continents() -> List[str]:
    return list(CONTINENTS)


def get_all_countries() -> List[CountryInfo]:
    return list(COUNTRIES)


def get_countries_for_continent(continent: str) -> List[CountryInfo]:
    if not continent or continent == "Worldwide" or continent == "All Continents":
        return list(COUNTRIES)
    return [c for c in COUNTRIES if c.continent == continent]


def get_country_by_name(name: str) -> Optional[CountryInfo]:
    if not name:
        return None
    return _COUNTRY_BY_NAME.get(name.strip().lower())


def get_country_by_code(code: str) -> Optional[CountryInfo]:
    if not code:
        return None
    return _COUNTRY_BY_CODE.get(code.strip().upper())
