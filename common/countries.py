"""Shared ISO-3166-1 alpha-3 country list used by ingestion, api, and ui."""
from typing import Optional

ISO3_TO_NAME: dict[str, str] = {
    "AFG": "Afghanistan", "ALB": "Albania", "DZA": "Algeria", "AGO": "Angola",
    "ARG": "Argentina", "ARM": "Armenia", "AUS": "Australia", "AUT": "Austria",
    "AZE": "Azerbaijan", "BGD": "Bangladesh", "BLR": "Belarus", "BEL": "Belgium",
    "BEN": "Benin", "BOL": "Bolivia", "BIH": "Bosnia and Herzegovina",
    "BWA": "Botswana", "BRA": "Brazil", "BGR": "Bulgaria", "BFA": "Burkina Faso",
    "KHM": "Cambodia", "CMR": "Cameroon", "CAN": "Canada", "CAF": "Central African Republic",
    "CHL": "Chile", "CHN": "China", "COL": "Colombia", "COD": "DR Congo",
    "COG": "Congo", "CRI": "Costa Rica", "CIV": "Cote d'Ivoire", "HRV": "Croatia",
    "CUB": "Cuba", "CZE": "Czech Republic", "DNK": "Denmark", "DOM": "Dominican Republic",
    "ECU": "Ecuador", "EGY": "Egypt", "SLV": "El Salvador", "ETH": "Ethiopia",
    "FIN": "Finland", "FRA": "France", "GAB": "Gabon", "DEU": "Germany",
    "GHA": "Ghana", "GRC": "Greece", "GTM": "Guatemala", "GIN": "Guinea",
    "HTI": "Haiti", "HND": "Honduras", "HUN": "Hungary", "IND": "India",
    "IDN": "Indonesia", "IRN": "Iran", "IRQ": "Iraq", "IRL": "Ireland",
    "ISR": "Israel", "ITA": "Italy", "JAM": "Jamaica", "JPN": "Japan",
    "JOR": "Jordan", "KAZ": "Kazakhstan", "KEN": "Kenya", "PRK": "North Korea",
    "KOR": "South Korea", "KWT": "Kuwait", "KGZ": "Kyrgyzstan", "LAO": "Laos",
    "LVA": "Latvia", "LBN": "Lebanon", "LBY": "Libya", "LTU": "Lithuania",
    "MKD": "North Macedonia", "MDG": "Madagascar", "MWI": "Malawi",
    "MYS": "Malaysia", "MLI": "Mali", "MEX": "Mexico", "MDA": "Moldova",
    "MNG": "Mongolia", "MAR": "Morocco", "MOZ": "Mozambique", "MMR": "Myanmar",
    "NAM": "Namibia", "NPL": "Nepal", "NLD": "Netherlands", "NZL": "New Zealand",
    "NIC": "Nicaragua", "NER": "Niger", "NGA": "Nigeria", "NOR": "Norway",
    "PAK": "Pakistan", "PAN": "Panama", "PRY": "Paraguay", "PER": "Peru",
    "PHL": "Philippines", "POL": "Poland", "PRT": "Portugal", "QAT": "Qatar",
    "ROU": "Romania", "RUS": "Russia", "RWA": "Rwanda", "SAU": "Saudi Arabia",
    "SEN": "Senegal", "SRB": "Serbia", "SLE": "Sierra Leone", "SGP": "Singapore",
    "SVK": "Slovakia", "SVN": "Slovenia", "SOM": "Somalia", "ZAF": "South Africa",
    "SSD": "South Sudan", "ESP": "Spain", "LKA": "Sri Lanka", "SDN": "Sudan",
    "SWE": "Sweden", "CHE": "Switzerland", "SYR": "Syria", "TWN": "Taiwan",
    "TJK": "Tajikistan", "TZA": "Tanzania", "THA": "Thailand", "TGO": "Togo",
    "TUN": "Tunisia", "TUR": "Turkey", "TKM": "Turkmenistan", "UGA": "Uganda",
    "UKR": "Ukraine", "ARE": "United Arab Emirates", "GBR": "United Kingdom",
    "USA": "United States", "URY": "Uruguay", "UZB": "Uzbekistan",
    "VEN": "Venezuela", "VNM": "Vietnam", "YEM": "Yemen", "ZMB": "Zambia",
    "ZWE": "Zimbabwe",
}

NAME_TO_ISO3: dict[str, str] = {v: k for k, v in ISO3_TO_NAME.items()}

COMPARISON_DEFAULTS: list[str] = ["IND", "CHN", "USA", "BRA", "GBR"]


def iso3_to_name(iso3: str) -> str:
    return ISO3_TO_NAME.get(iso3.upper(), iso3)


def name_to_iso3(name: str) -> Optional[str]:
    return NAME_TO_ISO3.get(name)


def all_iso3() -> list[str]:
    return list(ISO3_TO_NAME.keys())


def all_country_names() -> list[str]:
    return sorted(ISO3_TO_NAME.values())
