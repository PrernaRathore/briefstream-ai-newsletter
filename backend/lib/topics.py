"""The 40-topic catalogue, industries, roles, seniority levels and source-quality tiers."""

TOPICS: list[dict] = [
    # Technology & AI
    {"slug": "ai-ml", "label": "AI / Machine Learning", "group": "Technology & AI"},
    {"slug": "ai-infra-chips", "label": "AI Infrastructure & Chips", "group": "Technology & AI"},
    {"slug": "cybersecurity", "label": "Cybersecurity", "group": "Technology & AI"},
    {"slug": "enterprise-saas", "label": "Enterprise SaaS", "group": "Technology & AI"},
    {"slug": "developer-tools", "label": "Developer Tools", "group": "Technology & AI"},
    {"slug": "consumer-devices", "label": "Consumer Devices", "group": "Technology & AI"},
    {"slug": "robotics-automation", "label": "Robotics & Automation", "group": "Technology & AI"},
    {"slug": "quantum-computing", "label": "Quantum Computing", "group": "Technology & AI"},
    {"slug": "open-source", "label": "Open Source", "group": "Technology & AI"},
    {"slug": "big-tech-antitrust", "label": "Big Tech & Antitrust", "group": "Technology & AI"},
    # Macro & Finance
    {"slug": "markets-equities", "label": "Markets & Equities", "group": "Macro & Finance"},
    {"slug": "venture-capital", "label": "Venture Capital", "group": "Macro & Finance"},
    {"slug": "m-a", "label": "M&A", "group": "Macro & Finance"},
    {"slug": "fintech-regulation", "label": "Fintech Regulation", "group": "Macro & Finance"},
    {"slug": "crypto-digital-assets", "label": "Crypto & Digital Assets", "group": "Macro & Finance"},
    {"slug": "banking", "label": "Banking", "group": "Macro & Finance"},
    {"slug": "earnings-results", "label": "Earnings & Results", "group": "Macro & Finance"},
    {"slug": "personal-finance", "label": "Personal Finance", "group": "Macro & Finance"},
    # Health & Biotech
    {"slug": "biotech-pharma", "label": "Biotech & Pharma", "group": "Health & Biotech"},
    {"slug": "healthtech-digital", "label": "HealthTech & Digital Health", "group": "Health & Biotech"},
    {"slug": "clinical-trials", "label": "Clinical Trials", "group": "Health & Biotech"},
    {"slug": "mental-health", "label": "Mental Health", "group": "Health & Biotech"},
    {"slug": "hospital-systems", "label": "Hospital Systems", "group": "Health & Biotech"},
    {"slug": "food-nutrition", "label": "Food & Nutrition", "group": "Health & Biotech"},
    # Energy & Climate
    {"slug": "climate-tech", "label": "Climate Tech", "group": "Energy & Climate"},
    {"slug": "renewable-energy", "label": "Renewable Energy", "group": "Energy & Climate"},
    {"slug": "oil-gas", "label": "Oil & Gas", "group": "Energy & Climate"},
    {"slug": "evs-batteries", "label": "EVs & Batteries", "group": "Energy & Climate"},
    {"slug": "supply-chain-logistics", "label": "Supply Chain & Logistics", "group": "Energy & Climate"},
    {"slug": "sustainability-esg", "label": "Sustainability & ESG", "group": "Energy & Climate"},
    # Policy & Law
    {"slug": "tech-regulation", "label": "Tech Regulation", "group": "Policy & Law"},
    {"slug": "trade-tariffs", "label": "Trade & Tariffs", "group": "Policy & Law"},
    {"slug": "labor-workforce", "label": "Labor & Workforce", "group": "Policy & Law"},
    {"slug": "privacy-data-governance", "label": "Privacy & Data Governance", "group": "Policy & Law"},
    {"slug": "government-policy", "label": "Government Policy", "group": "Policy & Law"},
    # Consumer & Retail
    {"slug": "retail-ecommerce", "label": "Retail & E-commerce", "group": "Consumer & Retail"},
    {"slug": "brands-marketing", "label": "Brands & Marketing", "group": "Consumer & Retail"},
    {"slug": "media-entertainment", "label": "Media & Entertainment", "group": "Consumer & Retail"},
    {"slug": "gaming", "label": "Gaming", "group": "Consumer & Retail"},
    {"slug": "travel-hospitality", "label": "Travel & Hospitality", "group": "Consumer & Retail"},
]

TOPIC_SLUGS: dict[str, str] = {t["slug"]: t["label"] for t in TOPICS}
TOPIC_GROUPS: dict[str, str] = {t["slug"]: t["group"] for t in TOPICS}
TOPIC_GROUP_SLUGS: dict[str, list[str]] = {}
for _t in TOPICS:
    TOPIC_GROUP_SLUGS.setdefault(_t["group"], []).append(_t["slug"])

INDUSTRIES: list[dict] = [
    {"slug": "technology", "label": "Technology"},
    {"slug": "finance", "label": "Finance & Banking"},
    {"slug": "healthcare", "label": "Healthcare & Biotech"},
    {"slug": "manufacturing", "label": "Manufacturing & Industrial"},
    {"slug": "retail-ecommerce", "label": "Retail & E-commerce"},
    {"slug": "energy", "label": "Energy & Utilities"},
    {"slug": "media", "label": "Media & Entertainment"},
    {"slug": "logistics", "label": "Logistics & Transport"},
    {"slug": "education", "label": "Education"},
    {"slug": "real-estate", "label": "Real Estate & Construction"},
    {"slug": "government", "label": "Government & Public Sector"},
    {"slug": "hospitality", "label": "Travel & Hospitality"},
]

JOB_ROLES: list[dict] = [
    {"slug": "founder-exec", "label": "Founder / Executive"},
    {"slug": "cfo-finance", "label": "CFO / Finance"},
    {"slug": "product-manager", "label": "Product Manager"},
    {"slug": "engineering-lead", "label": "Engineering Lead"},
    {"slug": "data-ai", "label": "Data / AI"},
    {"slug": "marketing-brand", "label": "Marketing / Brand"},
    {"slug": "sales-revenue", "label": "Sales / Revenue"},
    {"slug": "operations", "label": "Operations / Supply Chain"},
    {"slug": "hr-people", "label": "HR / People"},
    {"slug": "legal-compliance", "label": "Legal / Compliance"},
    {"slug": "investor-analyst", "label": "Investor / Analyst"},
    {"slug": "consultant-strategy", "label": "Consultant / Strategy"},
]

SENIORITY: list[dict] = [
    {"slug": "ic", "label": "Individual Contributor"},
    {"slug": "lead", "label": "Team Lead"},
    {"slug": "director", "label": "Director"},
    {"slug": "vp", "label": "VP"},
    {"slug": "c-suite", "label": "C-Suite"},
]

# Which topics each role cares about most (weight 1.0). Everything else gets a small default.
ROLE_TOPICS: dict[str, list[str]] = {
    "founder-exec": ["venture-capital", "m-a", "markets-equities", "ai-ml", "enterprise-saas", "labor-workforce", "government-policy"],
    "cfo-finance": ["markets-equities", "earnings-results", "banking", "fintech-regulation", "m-a", "personal-finance", "government-policy"],
    "product-manager": ["ai-ml", "enterprise-saas", "consumer-devices", "developer-tools", "retail-ecommerce", "brands-marketing"],
    "engineering-lead": ["developer-tools", "ai-infra-chips", "cybersecurity", "open-source", "ai-ml", "robotics-automation"],
    "data-ai": ["ai-ml", "ai-infra-chips", "privacy-data-governance", "developer-tools", "quantum-computing", "open-source"],
    "marketing-brand": ["brands-marketing", "media-entertainment", "retail-ecommerce", "consumer-devices", "gaming", "travel-hospitality"],
    "sales-revenue": ["enterprise-saas", "earnings-results", "markets-equities", "retail-ecommerce", "brands-marketing"],
    "operations": ["supply-chain-logistics", "robotics-automation", "trade-tariffs", "oil-gas", "manufacturing-ops", "retail-ecommerce"],
    "hr-people": ["labor-workforce", "mental-health", "ai-ml", "government-policy"],
    "legal-compliance": ["fintech-regulation", "privacy-data-governance", "tech-regulation", "big-tech-antitrust", "sustainability-esg", "trade-tariffs"],
    "investor-analyst": ["venture-capital", "markets-equities", "m-a", "earnings-results", "crypto-digital-assets", "banking", "biotech-pharma"],
    "consultant-strategy": ["m-a", "markets-equities", "enterprise-saas", "labor-workforce", "supply-chain-logistics", "government-policy"],
}

# Industries each topic is most relevant to (used for the industry-fit signal).
TOPIC_INDUSTRIES: dict[str, list[str]] = {
    "ai-ml": ["technology", "finance", "healthcare", "media"],
    "ai-infra-chips": ["technology", "manufacturing"],
    "cybersecurity": ["technology", "finance", "healthcare", "government"],
    "enterprise-saas": ["technology"],
    "developer-tools": ["technology"],
    "consumer-devices": ["technology", "retail-ecommerce"],
    "robotics-automation": ["manufacturing", "logistics", "retail-ecommerce"],
    "quantum-computing": ["technology", "finance"],
    "open-source": ["technology"],
    "big-tech-antitrust": ["technology", "media", "government"],
    "markets-equities": ["finance", "technology", "energy"],
    "venture-capital": ["technology", "healthcare", "finance"],
    "m-a": ["technology", "finance", "healthcare", "media"],
    "fintech-regulation": ["finance", "technology", "government"],
    "crypto-digital-assets": ["finance", "technology"],
    "banking": ["finance", "real-estate"],
    "earnings-results": ["retail-ecommerce", "technology", "finance", "manufacturing"],
    "personal-finance": ["finance", "real-estate"],
    "biotech-pharma": ["healthcare"],
    "healthtech-digital": ["healthcare", "technology"],
    "clinical-trials": ["healthcare"],
    "mental-health": ["healthcare", "education", "government"],
    "hospital-systems": ["healthcare", "government"],
    "food-nutrition": ["retail-ecommerce", "hospitality"],
    "climate-tech": ["energy", "manufacturing", "government"],
    "renewable-energy": ["energy", "government"],
    "oil-gas": ["energy", "logistics", "manufacturing"],
    "evs-batteries": ["manufacturing", "energy", "technology"],
    "supply-chain-logistics": ["logistics", "manufacturing", "retail-ecommerce"],
    "sustainability-esg": ["energy", "finance", "manufacturing", "government"],
    "tech-regulation": ["technology", "media", "government"],
    "trade-tariffs": ["manufacturing", "retail-ecommerce", "logistics", "government"],
    "labor-workforce": ["education", "government", "hospitality", "healthcare"],
    "privacy-data-governance": ["technology", "media", "finance"],
    "government-policy": ["government", "finance", "energy"],
    "retail-ecommerce": ["retail-ecommerce", "logistics"],
    "brands-marketing": ["media", "retail-ecommerce"],
    "media-entertainment": ["media", "technology"],
    "gaming": ["media", "technology"],
    "travel-hospitality": ["hospitality", "logistics"],
}

# Source quality tiers: 1 = wire/service tier, 2 = strong trade press, 3 = aggregators & niche blogs.
SOURCE_TIERS: dict[str, dict] = {
    "Reuters": {"tier": 1, "quality": 0.95},
    "Bloomberg": {"tier": 1, "quality": 0.95, "paywalled": True},
    "The Wall Street Journal": {"tier": 1, "quality": 0.95, "paywalled": True},
    "Financial Times": {"tier": 1, "quality": 0.95, "paywalled": True},
    "CNBC": {"tier": 1, "quality": 0.9},
    "BBC Business": {"tier": 1, "quality": 0.9},
    "TechCrunch": {"tier": 2, "quality": 0.8},
    "The Verge": {"tier": 2, "quality": 0.8},
    "Ars Technica": {"tier": 2, "quality": 0.78},
    "The Information": {"tier": 2, "quality": 0.8, "paywalled": True},
    "Axios": {"tier": 2, "quality": 0.78},
    "Business Insider": {"tier": 2, "quality": 0.7},
    "Hacker News": {"tier": 3, "quality": 0.55},
    "Canary Media": {"tier": 3, "quality": 0.6},
}
DEFAULT_SOURCE_QUALITY = 0.5


def source_meta(name: str) -> dict:
    meta = SOURCE_TIERS.get(name)
    if meta is None:  # live-RSS sources not in the table get a mid quality
        return {"tier": 2, "quality": 0.65}
    return meta


def role_weight(role: str | None, topic: str) -> float:
    if role and topic in ROLE_TOPICS.get(role, []):
        return 1.0
    return 0.15
