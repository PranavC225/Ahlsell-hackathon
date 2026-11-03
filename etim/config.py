"""ETIM module configuration (weights and endpoints). No secrets."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BSDD = "https://api.bsdd.buildingsmart.org/api"
ETIM_URI = "https://identifier.buildingsmart.org/uri/etim/etim/10.0"
# Team decision 2026-11-03: also index the ETIM Modelling Classes (bSDD preview).
MC_URI = "https://identifier.buildingsmart.org/uri/etim/etim-mc/2025"
DICTIONARIES = [ETIM_URI, MC_URI]
USER_AGENT = "glassmap-etim/0.1 (Ahlsell AI Blueprint Hackathon, team glass)"
TIMEOUT_S = 15
MAX_RETRIES = 3
CONCURRENCY = 4
CACHE_DB = ROOT / "data" / "etim" / "bsdd_cache.sqlite"
INDEX_DIR = ROOT / "data" / "etim"

# Team decision 2026-11-03: reuse the project's embedding model (text-embedding-3-large via
# OpenRouter). Trade-off: query text leaves the machine and an uncached query needs a network call.
EMBED_MODEL = "openai/text-embedding-3-large"

# Scoring (R3)
W_TEXT = 0.6
W_ATTR = 0.4
BSDD_SEARCH_BOOST = 0.05
IFC_BONUS = 0.05
MISMATCH_PENALTY = 0.05      # per hard mismatch on a fixed-value feature
NUMERIC_TOL = 0.05           # +-5 %
ALIGN_THRESHOLD = 0.55       # cosine for embedding-based key alignment
CONFIDENCE_FLOOR = 0.2       # UI shows candidates below this greyed out (team decision)
