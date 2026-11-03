"""Endpoints, model names, paths and the budget guard. No secrets live here."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
DATA = ROOT / "data"
CACHE = OUT / "cache"

# Azure AI Search (verified in S0: Entra bearer token, docs/search works; index schema GET is 403)
SEARCH_ENDPOINT = "https://ahl-catalog.search.windows.net"
SEARCH_INDEX = "articles"
SEARCH_API_VERSION = "2024-07-01"
SEARCH_RESOURCE = "https://search.azure.com"
SEARCH_FIELDS = ["id", "article_number", "name", "description", "category", "dimensions", "unit"]

# OpenRouter (slugs verified in S0 via GET /models)
OPENROUTER_BASE_URL = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
MODEL_NANO = "openai/gpt-5.4-nano"
MODEL_MINI = "openai/gpt-5.4-mini"
MODEL_JUDGE = "openai/gpt-5.4"
MODEL_LARGE = "openai/gpt-5.5"
EMBED_MODEL = "openai/text-embedding-3-large"
EMBED_DIM = 3072

# USD per token (prompt, completion), from GET /models on 2026-11-03
PRICES = {
    MODEL_NANO: (0.2e-6, 1.25e-6),
    MODEL_MINI: (0.75e-6, 4.5e-6),
    MODEL_JUDGE: (2.5e-6, 15e-6),
    MODEL_LARGE: (5e-6, 30e-6),
    EMBED_MODEL: (0.13e-6, 0.0),
}

# Budget guard: our own logged spend. The shared key had $2.52 spent before we started.
BUDGET_STOP_USD = 35.0
COSTS_LOG = OUT / "costs.jsonl"
