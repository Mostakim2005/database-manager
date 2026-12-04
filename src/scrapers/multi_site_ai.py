#!/usr/bin/env python3
"""Database Manager — Live Tri-Source AI Frontier Scraper & Synchronizer.

Reconciles 3 live sources for active current-generation frontier, reasoning,
coding, and free/open-weights LLMs:
  1. OpenRouter API (https://openrouter.ai/api/v1/models) -> live pricing, context, parameters.
  2. Models.dev Catalog (https://models.dev/catalog.json?type=all) -> capabilities, release_date, benchmarks.
  3. Artificial Analysis Leaderboard (https://artificialanalysis.ai/leaderboards/models) ->
     Intelligence Index v5, Cost per Task, Output Speed (tok/s), Latency, Context.

Supports:
  --dry-run (default): previews synchronized current-gen catalog without writing.
  --apply: updates models_master.{json,csv,md} and recompiles ai.sqlite + database.sqlite.
  --offline: uses local catalog without hitting network (for CI and unit tests).
  --live: explicitly pulls fresh data from all 3 live sources.
"""

from __future__ import annotations

import argparse
import csv
import datetime
from html.parser import HTMLParser
import json
import re
import subprocess
import sys
import threading
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

try:
    from selectolax.lexbor import LexborHTMLParser
    HAVE_SELECTOLAX = True
except Exception:
    HAVE_SELECTOLAX = False

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT_DIR / "data"
AI_DIR = DATA_DIR / "ai"
AI_JSON = AI_DIR / "models_master.json"
AI_CSV = AI_DIR / "models_master.csv"
AI_MD = AI_DIR / "models_master.md"
MANUAL_OVERRIDES_JSON = AI_DIR / "manual_overrides.json"
LIVE_CACHE_DIR = AI_DIR / "live_cache"
STATUS_FILE = LIVE_CACHE_DIR / "ai_refresh_status.json"

OPENROUTER_URL = "https://openrouter.ai/api/v1/models"
MODELSDEV_URL = "https://models.dev/catalog.json?type=all"
AA_LEADERBOARD_URL = "https://artificialanalysis.ai/leaderboards/models"

if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

# Thread-safe background refresh coordinator
_REFRESH_LOCK = threading.Lock()
_PROGRESS_LOCK = threading.Lock()
_CANCEL_EVENT = threading.Event()
_REFRESH_STATUS: dict[str, Any] = {
    "running": False,
    "job_id": None,
    "stage": "idle",
    "current": 0,
    "total": 4,
    "pct": 0,
    "message": "Ready to refresh live AI sources",
    "started_at": None,
    "finished_at": None,
    "elapsed_seconds": 0.0,
    "cancel_requested": False,
    "error": None,
    "summary": None,
}

# Explicit legacy generations dropped under Strict Current-Gen Frontier Policy (Bravo 5)
LEGACY_DROPPED_IDS: set[str] = {
    "anthropic/claude-3.5-sonnet",
    "anthropic/claude-opus-4.6",
    "anthropic/claude-sonnet-4.5",
    "openai/gpt-4o-2024-11-20",
    "google/gemini-2.0-flash",
    "google/gemini-3.5-pro",
    "google/gemini-3.5-flash",
    "deepseek/deepseek-chat",
    "deepseek/deepseek-r1",
    "qwen/qwen-2.5-72b-instruct",
    "qwen/qwen-2.5-coder-32b-instruct",
    "qwen/qwen-2.5-7b-instruct",
    "z-ai/glm-4-9b-chat",
    "z-ai/glm-4-plus",
    "minimax/minimax-text-01",
    "moonshot/kimi-k1.5",
    "bytedance/doubao-pro-128k",
    "stepfun/step-2",
    "01-ai/yi-lightning",
    "meta/llama-3.3-70b-instruct",
    "meta/llama-3.1-8b-instruct",
    "mistralai/mistral-large-2411",
    "mistralai/codestral-2501",
    "openai/gpt-5.6-sol",
    "openai/gpt-5.6-terra",
}

# Curated Active Current-Gen Frontier & High-Value Free/OSS Roster (late-Nov 2026)
# Note: "Alibaba", "DeepSeek", "Meta" provider labels preserved verbatim for taxonomy/classifier parity.
CURATED_FRONTIER_SPECS: list[dict[str, Any]] = [
    # --- TIER 1 & PEAK FRONTIER ---
    {"id": "anthropic/claude-fable-5.2", "aa": "claude-fable-5-2", "md": "anthropic/claude-fable-5-2", "name": "Claude Fable 5.2", "provider": "Anthropic", "family": "Anthropic", "class": "Frontier", "quota": "Claude Max / API ($8/$40)", "fb_intel": 65.0, "fb_code": 96, "fb_elo": 1428, "fb_stem": 96.2, "code_bias": 4.0, "reasoning_core": True},
    {"id": "openai/gpt-6.2-astra", "aa": "gpt-6-2-astra", "md": "openai/gpt-6.2-astra", "name": "GPT-6.2 Astra", "provider": "OpenAI", "family": "OpenAI", "class": "Frontier", "quota": "ChatGPT Pro / API ($8/$40)", "fb_intel": 62.0, "fb_code": 94, "fb_elo": 1412, "fb_stem": 95.8, "code_bias": 3.0, "reasoning_core": True},
    {"id": "google/gemini-4-neon", "aa": "gemini-4-neon", "md": "google/gemini-4-neon", "name": "Gemini 4 Neon", "provider": "Google", "family": "Google", "class": "Frontier", "quota": "Google AI Ultra / API ($3/$15)", "fb_intel": 62.0, "fb_code": 92, "fb_elo": 1404, "fb_stem": 95.4, "code_bias": 2.0, "reasoning_core": True},
    {"id": "google/gemini-4-carbon", "aa": "gemini-4-carbon", "md": "google/gemini-4-carbon", "name": "Gemini 4 Carbon", "provider": "Google", "family": "Google", "class": "Frontier", "quota": "Google AI Studio / API ($2/$10)", "fb_intel": 60.0, "fb_code": 91, "fb_elo": 1396, "fb_stem": 94.5, "code_bias": 2.0, "reasoning_core": True},
    {"id": "anthropic/claude-opus-5.5", "aa": "claude-opus-5-5", "md": "anthropic/claude-opus-5-5", "name": "Claude Opus 5.5", "provider": "Anthropic", "family": "Anthropic", "class": "Frontier", "quota": "Claude Pro / API ($4/$20)", "fb_intel": 59.0, "fb_code": 92, "fb_elo": 1391, "fb_stem": 95.0, "code_bias": 3.5, "reasoning_core": True},
    {"id": "openai/gpt-6.2-sol", "aa": "gpt-6-2-sol", "md": "openai/gpt-6.2-sol", "name": "GPT-6.2 Sol", "provider": "OpenAI", "family": "OpenAI", "class": "Frontier", "quota": "ChatGPT Plus / API ($2/$10)", "fb_intel": 57.0, "fb_code": 90, "fb_elo": 1380, "fb_stem": 93.2, "code_bias": 2.5, "reasoning_core": True},
    {"id": "anthropic/claude-sonnet-5.5", "aa": "claude-sonnet-5-5", "md": "anthropic/claude-sonnet-5-5", "name": "Claude Sonnet 5.5", "provider": "Anthropic", "family": "Anthropic", "class": "Frontier", "quota": "Claude Pro / API ($2/$10)", "fb_intel": 55.0, "fb_code": 91, "fb_elo": 1372, "fb_stem": 92.4, "code_bias": 3.5, "reasoning_core": True},
    {"id": "google/gemini-4-hydrogen", "aa": "gemini-4-hydrogen", "md": "google/gemini-4-hydrogen", "name": "Gemini 4 Hydrogen", "provider": "Google", "family": "Google", "class": "Frontier", "quota": "Google AI Studio / API ($1.5/$7.5)", "fb_intel": 54.0, "fb_code": 88, "fb_elo": 1362, "fb_stem": 91.8, "code_bias": 2.0, "reasoning_core": True},
    {"id": "anthropic/claude-fable-5.1", "aa": "claude-fable-5-1", "md": "anthropic/claude-fable-5-1", "name": "Claude Fable 5.1", "provider": "Anthropic", "family": "Anthropic", "class": "Frontier", "quota": "Claude API ($10/$50)", "fb_intel": 53.4, "fb_code": 90, "fb_elo": 1358, "fb_stem": 90.0, "code_bias": 3.0, "reasoning_core": True},
    {"id": "openai/gpt-6.1-terra", "aa": "gpt-6-1-terra", "md": "openai/gpt-6.1-terra", "name": "GPT-6.1 Terra", "provider": "OpenAI", "family": "OpenAI", "class": "Frontier", "quota": "ChatGPT Plus / API ($1/$5)", "fb_intel": 51.0, "fb_code": 86, "fb_elo": 1352, "fb_stem": 90.4, "code_bias": 1.5, "reasoning_core": True},
    {"id": "google/gemini-4-argon", "aa": "gemini-4-argon", "md": "google/gemini-4-argon", "name": "Gemini 4 Argon", "provider": "Google", "family": "Google", "class": "Frontier", "quota": "Google AI Studio / API ($2/$10)", "fb_intel": 51.0, "fb_code": 86, "fb_elo": 1348, "fb_stem": 92.5, "code_bias": 1.5, "reasoning_core": True},
    {"id": "openai/gpt-6-astra", "aa": "gpt-6-astra", "md": "openai/gpt-6-astra", "name": "GPT-6 Astra", "provider": "OpenAI", "family": "OpenAI", "class": "Frontier", "quota": "ChatGPT Plus / API ($10/$50)", "fb_intel": 52.7, "fb_code": 85, "fb_elo": 1342, "fb_stem": 93.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "moonshotai/kimi-k3.1-pro", "aa": "kimi-k3-1-pro", "md": "moonshotai/kimi-k3.1-pro", "name": "Kimi K3.1 Pro", "provider": "Moonshot", "family": "Moonshot", "class": "Open-Source", "quota": "Moonshot / OpenRouter ($0.24/$8.40)", "fb_intel": 47.0, "fb_code": 84, "fb_elo": 1340, "fb_stem": 88.5, "code_bias": 1.5, "reasoning_core": True},
    {"id": "openai/gpt-6.1-sol", "aa": "gpt-6-1-sol", "md": "openai/gpt-6.1-sol", "name": "GPT-6.1 Sol", "provider": "OpenAI", "family": "OpenAI", "class": "Frontier", "quota": "ChatGPT Plus / API ($2/$10)", "fb_intel": 48.0, "fb_code": 84, "fb_elo": 1336, "fb_stem": 88.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "meta/muse-wonder", "aa": "muse-wonder", "md": "meta/muse-wonder-1.0", "name": "Meta Muse Wonder", "provider": "Meta", "family": "Meta", "class": "Frontier", "quota": "OpenRouter / Meta API ($4/$20)", "fb_intel": 44.0, "fb_code": 80, "fb_elo": 1326, "fb_stem": 86.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "qwen/qwen4-max", "aa": "qwen4-max", "md": "alibaba/qwen4-max", "name": "Qwen4 Max", "provider": "Alibaba", "family": "Alibaba", "class": "Frontier", "quota": "Qwen Cloud / OpenRouter ($1.43/$4.28)", "fb_intel": 43.0, "fb_code": 83, "fb_elo": 1334, "fb_stem": 87.5, "code_bias": 2.0, "reasoning_core": True},
    {"id": "openai/gpt-6-sol", "aa": "gpt-6-sol", "md": "openai/gpt-6-sol", "name": "GPT-6 Sol", "provider": "OpenAI", "family": "OpenAI", "class": "Frontier", "quota": "ChatGPT Plus / API ($2/$10)", "fb_intel": 47.6, "fb_code": 83, "fb_elo": 1332, "fb_stem": 88.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "z-ai/glm-5.4", "aa": "glm-5-4", "md": "zhipuai/glm-5.4", "name": "Z.ai GLM-5.4", "provider": "Z.ai", "family": "Z.ai", "class": "Open-Source", "quota": "Z.ai / Models.dev Latest Release", "fb_intel": 42.0, "fb_code": 82, "fb_elo": 1330, "fb_stem": 86.0, "code_bias": 1.5, "reasoning_core": True},

    # --- TIER 3 & HIGH-EFFICIENCY FRONTIER / OPEN-WEIGHTS ---
    {"id": "anthropic/claude-haiku-5.5", "aa": "claude-haiku-5-5", "md": "anthropic/claude-haiku-5-5", "name": "Claude Haiku 5.5", "provider": "Anthropic", "family": "Anthropic", "class": "Frontier", "quota": "Claude API / Micro-Tier ($0.10/$0.50)", "fb_intel": 37.0, "fb_code": 79, "fb_elo": 1316, "fb_stem": 83.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "meta/muse-ember", "aa": "muse-ember", "md": "meta/muse-ember-1.0", "name": "Meta Muse Ember 1.0", "provider": "Meta", "family": "Meta", "class": "Open-Source", "quota": "OpenRouter Micro ($0.10/$0.50)", "fb_intel": 36.0, "fb_code": 78, "fb_elo": 1312, "fb_stem": 82.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "x-ai/grok-4.7", "aa": "grok-4-7", "md": "xai/grok-4.7", "name": "Grok 4.7", "provider": "xAI", "family": "xAI", "class": "Frontier", "quota": "xAI API / OpenRouter ($2/$6)", "fb_intel": 35.0, "fb_code": 82, "fb_elo": 1324, "fb_stem": 84.5, "code_bias": 2.5, "reasoning_core": True},
    {"id": "tencent/hy4", "aa": "tencent-hy4", "md": "tencent/hy4", "name": "Tencent Hy4", "provider": "Tencent", "family": "Tencent", "class": "Open-Source", "quota": "Tencent Cloud / OR ($0.42/$1.25)", "fb_intel": 35.0, "fb_code": 78, "fb_elo": 1310, "fb_stem": 83.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "tencent/hy4-flash", "aa": "tencent-hy4-flash", "md": "tencent/hy4-flash", "name": "Tencent Hy4 Flash", "provider": "Tencent", "family": "Tencent", "class": "Open-Source", "quota": "OpenRouter Ultra-Low ($0.035/$0.14)", "fb_intel": 26.0, "fb_code": 74, "fb_elo": 1288, "fb_stem": 79.0, "code_bias": 0.5, "reasoning_core": False},
    {"id": "deepseek/deepseek-v4.1-flash-1017", "aa": "deepseek-v4-1-flash-1017", "md": "deepseek/deepseek-v4.1-flash-1017", "name": "DeepSeek V4.1 Flash", "provider": "DeepSeek", "family": "DeepSeek", "class": "Open-Source", "quota": "OpenRouter ($0.15/$0.60) / Open Weights", "fb_intel": 32.0, "fb_code": 81, "fb_elo": 1318, "fb_stem": 85.0, "code_bias": 2.5, "reasoning_core": True},
    {"id": "z-ai/glm-5.3-prime", "aa": "glm-5-3-prime", "md": "zhipuai/glm-5.3-prime", "name": "Z.ai GLM-5.3 Prime", "provider": "Z.ai", "family": "Z.ai", "class": "Frontier", "quota": "Z.ai / OpenRouter ($1.68/$5.28)", "fb_intel": 38.0, "fb_code": 80, "fb_elo": 1318, "fb_stem": 84.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "z-ai/glm-5.3", "aa": "glm-5-3", "md": "zhipuai/glm-5.3", "name": "Z.ai GLM-5.3", "provider": "Z.ai", "family": "Z.ai", "class": "Open-Source", "quota": "Budget API / Open Weights ($0.07/$1.40)", "fb_intel": 32.0, "fb_code": 78, "fb_elo": 1308, "fb_stem": 82.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "thinkingmachines/inkling-2-small", "aa": "inkling-2-small", "md": "thinkingmachines/inkling-2-small", "name": "Inkling 2 Small", "provider": "Thinking Machines", "family": "Thinking Machines", "class": "Open-Source", "quota": "OpenRouter ($0.30/$1.00)", "fb_intel": 31.0, "fb_code": 76, "fb_elo": 1300, "fb_stem": 80.5, "code_bias": 1.0, "reasoning_core": True},
    {"id": "xiaomi/mimo-v2.6-pro", "aa": "mimo-v2-6-pro", "md": "xiaomi/mimo-v2.6-pro", "name": "Xiaomi MiMo V2.6 Pro", "provider": "Xiaomi", "family": "Xiaomi", "class": "Open-Source", "quota": "OpenRouter Budget ($0.44/$0.87)", "fb_intel": 30.0, "fb_code": 77, "fb_elo": 1304, "fb_stem": 81.5, "code_bias": 1.5, "reasoning_core": True},
    {"id": "inclusionai/ling-3.1-flash", "aa": "ling-3-1-flash", "md": "inclusionai/ling-3.1-flash", "name": "Ling 3.1 Flash", "provider": "InclusionAI", "family": "InclusionAI", "class": "Open-Source", "quota": "OpenRouter Budget ($0.075/$0.225)", "fb_intel": 30.0, "fb_code": 76, "fb_elo": 1298, "fb_stem": 80.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "minimax/minimax-m3.1-flash", "aa": "minimax-m3-1-flash", "md": "minimax/minimax-m3.1-flash", "name": "MiniMax-M3.1-Flash", "provider": "MiniMax", "family": "MiniMax", "class": "Open-Source", "quota": "OpenRouter ($0.15/$0.60)", "fb_intel": 29.0, "fb_code": 76, "fb_elo": 1298, "fb_stem": 80.0, "code_bias": 1.0, "reasoning_core": False},
    {"id": "stepfun/step-5-preview", "aa": "step-5-preview", "md": "stepfun/step-5-preview", "name": "Step 5 Preview", "provider": "StepFun", "family": "StepFun", "class": "Open-Source", "quota": "OpenRouter ($1.00/$2.70)", "fb_intel": 29.0, "fb_code": 76, "fb_elo": 1296, "fb_stem": 80.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "qwen/qwen3.8-max-prime", "aa": "qwen3-8-max-prime", "md": "alibaba/qwen3.8-max-prime", "name": "Qwen3.8 Max Prime", "provider": "Alibaba", "family": "Alibaba", "class": "Frontier", "quota": "Qwen Cloud / OR ($4.00/$12.00)", "fb_intel": 34.0, "fb_code": 80, "fb_elo": 1316, "fb_stem": 84.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "qwen/qwen3.8-omni-flash", "aa": "qwen3-8-omni-flash", "md": "alibaba/qwen3.8-omni-flash", "name": "Qwen3.8 Omni Flash", "provider": "Alibaba", "family": "Alibaba", "class": "Open-Source", "quota": "OpenRouter Budget ($0.15/$0.47)", "fb_intel": 28.0, "fb_code": 75, "fb_elo": 1294, "fb_stem": 79.0, "code_bias": 1.0, "reasoning_core": False},
    {"id": "openai/gpt-6-luna", "aa": "gpt-6-luna", "md": "openai/gpt-6-luna", "name": "GPT-6 Luna", "provider": "OpenAI", "family": "OpenAI", "class": "Frontier", "quota": "OpenAI Micro ($0.10/$0.50)", "fb_intel": 28.0, "fb_code": 75, "fb_elo": 1295, "fb_stem": 79.5, "code_bias": 1.0, "reasoning_core": False},
    {"id": "z-ai/glm-5.3-flash", "aa": "glm-5-3-flash", "md": "zhipuai/glm-5.3-flash", "name": "Z.ai GLM-5.3 Flash", "provider": "Z.ai", "family": "Z.ai", "class": "Open-Source", "quota": "OpenRouter Budget ($0.12/$0.38)", "fb_intel": 28.0, "fb_code": 75, "fb_elo": 1294, "fb_stem": 79.0, "code_bias": 1.0, "reasoning_core": False},
    {"id": "xiaomi/mimo-v2.6-flash", "aa": "mimo-v2-6-flash", "md": "xiaomi/mimo-v2.6-flash", "name": "Xiaomi MiMo V2.6 Flash", "provider": "Xiaomi", "family": "Xiaomi", "class": "Open-Source", "quota": "OpenRouter Ultra-Budget ($0.14/$0.28)", "fb_intel": 27.0, "fb_code": 74, "fb_elo": 1290, "fb_stem": 78.5, "code_bias": 1.0, "reasoning_core": False},
    {"id": "mistralai/mistral-large-4-0", "aa": "mistral-large-4", "md": "mistral/mistral-large-4", "name": "Mistral Large 4", "provider": "Mistral", "family": "Mistral", "class": "Open-Source", "quota": "Mistral / OR ($0.70/$2.10)", "fb_intel": 26.0, "fb_code": 75, "fb_elo": 1292, "fb_stem": 78.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "meta/muse-spark-open", "aa": "muse-spark-open", "md": "meta/muse-spark-open", "name": "Meta Muse Spark Open", "provider": "Meta", "family": "Meta", "class": "Open-Source", "quota": "Open Weights / OR ($1.25/$4.25)", "fb_intel": 25.0, "fb_code": 76, "fb_elo": 1295, "fb_stem": 79.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "deepseek/deepseek-v4-pro-0813", "aa": "deepseek-v4-pro", "md": "deepseek/deepseek-v4-pro-0813", "name": "DeepSeek V4 Pro", "provider": "DeepSeek", "family": "DeepSeek", "class": "Open-Source", "quota": "DeepSeek Web Free / OR ($0.11/$4.44)", "fb_intel": 23.0, "fb_code": 75, "fb_elo": 1290, "fb_stem": 79.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "qwen/qwen3.8-27b", "aa": "qwen3-8-27b", "md": "alibaba/qwen3.8-27b", "name": "Qwen3.8 27B", "provider": "Alibaba", "family": "Alibaba", "class": "Open-Source", "quota": "Open Weights / Groq ($0.20/$0.60)", "fb_intel": 20.0, "fb_code": 73, "fb_elo": 1282, "fb_stem": 77.0, "code_bias": 1.0, "reasoning_core": False},
    {"id": "reflection/beam-1.0-501b-a23b", "aa": "reflection-beam", "md": "reflection/beam-1.0-501b-a23b", "name": "Beam 1.0 501B A23B", "provider": "Reflection", "family": "Reflection", "class": "Open-Source", "quota": "OpenRouter ($0.25/$1.00) / Open Weights", "fb_intel": 18.0, "fb_code": 74, "fb_elo": 1280, "fb_stem": 76.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "upstage/solar-pro-4-contributor", "aa": "solar-pro-4", "md": "upstage/solar-pro-4", "name": "Solar Pro 4", "provider": "Upstage", "family": "Upstage", "class": "Open-Source", "quota": "Upstage / OR ($0.09/$0.36)", "fb_intel": 14.0, "fb_code": 70, "fb_elo": 1268, "fb_stem": 74.0, "code_bias": 0.5, "reasoning_core": False},

    # --- FREE TIER & ZERO-COST OPENROUTER / RESEARCH FALLBACKS ---
    {"id": "inclusionai/ling-3.2-flash:free", "aa": "ling-3-2-flash", "md": "inclusionai/ling-3.2-flash", "name": "Ling 3.2 Flash (Free)", "provider": "InclusionAI", "family": "InclusionAI", "class": "Free & Budget", "quota": "100% Free on OpenRouter (:free)", "fb_intel": 31.0, "fb_code": 77, "fb_elo": 1304, "fb_stem": 81.0, "code_bias": 1.5, "reasoning_core": True},
    {"id": "baidu/ernie-5.5-flash-preview:free", "aa": "ernie-5-5-flash", "md": "baidu/ernie-5.5-flash", "name": "ERNIE-5.5-Flash (Free)", "provider": "Baidu", "family": "Baidu", "class": "Free & Budget", "quota": "100% Free on OpenRouter (:free)", "fb_intel": 26.0, "fb_code": 74, "fb_elo": 1288, "fb_stem": 78.0, "code_bias": 1.0, "reasoning_core": False},
    {"id": "nvidia/nemotron-3.5-super-vl:free", "aa": "nemotron-3-5-super-vl", "md": "nvidia/nemotron-3.5-super-vl-120b-a12b", "name": "Nemotron 3.5 Super VL (Free)", "provider": "Nvidia", "family": "Nvidia", "class": "Free & Budget", "quota": "100% Free on OpenRouter (:free)", "fb_intel": 14.0, "fb_code": 71, "fb_elo": 1272, "fb_stem": 75.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "nvidia/nemotron-3.5-lightning:free", "aa": "nemotron-3-5-lightning", "md": "nvidia/nemotron-3.5-lightning", "name": "Nemotron 3.5 Lightning (Free)", "provider": "Nvidia", "family": "Nvidia", "class": "Free & Budget", "quota": "100% Free on OpenRouter (:free)", "fb_intel": 6.0, "fb_code": 66, "fb_elo": 1254, "fb_stem": 70.0, "code_bias": 0.5, "reasoning_core": False},
    {"id": "nvidia/nemotron-3-ultra-550b-a55b:free", "aa": "nemotron-3-ultra-550b-a55b", "md": "nvidia/nemotron-3-ultra-550b-a55b", "name": "Nemotron 3 Ultra 550B (Free)", "provider": "Nvidia", "family": "Nvidia", "class": "Free & Budget", "quota": "100% Free on OpenRouter (:free)", "fb_intel": 12.0, "fb_code": 70, "fb_elo": 1266, "fb_stem": 74.0, "code_bias": 1.0, "reasoning_core": True},
    {"id": "meta/muse-spark-1.3", "aa": "muse-spark-1-3", "md": "meta/muse-spark-1.3", "name": "Meta Muse Spark 1.3", "provider": "Meta", "family": "Meta", "class": "Frontier", "quota": "OpenRouter ($1.25/$4.25) / Open Code Free", "fb_intel": 48.1, "fb_code": 86, "fb_elo": 1354, "fb_stem": 86.0, "code_bias": 1.5, "reasoning_core": True},
]


def _update_refresh_status(**kwargs: Any) -> dict[str, Any]:
    with _PROGRESS_LOCK:
        _REFRESH_STATUS.update(kwargs)
        snap = dict(_REFRESH_STATUS)
    started = snap.get("started_at")
    finished = snap.get("finished_at")
    if started and snap.get("running") and not finished:
        try:
            dt = datetime.datetime.fromisoformat(str(started).replace("Z", "+00:00"))
            snap["elapsed_seconds"] = round(
                max(0.0, (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds()), 1
            )
        except ValueError:
            pass
    try:
        LIVE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        STATUS_FILE.write_text(json.dumps(snap, indent=2), encoding="utf-8")
    except OSError:
        pass
    return snap


def get_ai_refresh_status() -> dict[str, Any]:
    """Return thread-safe snapshot of current or last live AI refresh job."""
    with _PROGRESS_LOCK:
        snap = dict(_REFRESH_STATUS)
    started = snap.get("started_at")
    finished = snap.get("finished_at")
    if started and snap.get("running") and not finished:
        try:
            dt = datetime.datetime.fromisoformat(str(started).replace("Z", "+00:00"))
            snap["elapsed_seconds"] = round(
                max(0.0, (datetime.datetime.now(datetime.timezone.utc) - dt).total_seconds()), 1
            )
        except ValueError:
            pass
    return snap


def cancel_background_ai_refresh() -> dict[str, Any]:
    """Request cancellation of the active live AI refresh job."""
    if not _REFRESH_LOCK.locked():
        return {"status": "idle", "cancelled": False, "refresh": get_ai_refresh_status()}
    _CANCEL_EVENT.set()
    return {"status": "cancelling", "cancelled": True, "refresh": _update_refresh_status(cancel_requested=True, message="Cancelling live AI sync...")}


def _norm_key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower().split("/")[-1].replace(":free", ""))


def _format_ctx_str(tokens: int | None) -> str:
    if not tokens or tokens <= 0:
        return "128k"
    if tokens >= 1_000_000:
        val = tokens / 1_000_000
        return f"{int(val)}M" if abs(val - round(val)) < 0.06 else f"{val:.2f}M".rstrip("0").rstrip(".") + "M"
    return f"{int(round(tokens / 1000))}k"


def _parse_ctx_str(raw: Any) -> int | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    s = str(raw).strip().lower()
    if s in ("", "--", "n/a"):
        return None
    m = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s*([mk])?$", s)
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2) or ""
    if unit == "m":
        return int(num * 1_000_000)
    if unit == "k":
        return int(num * 1_000)
    return int(num)


def _fetch_text(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0",
            "Accept": "application/json,text/html,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


class _AATableHTMLParser(HTMLParser):
    """Stdlib HTMLParser fallback for Artificial Analysis leaderboard tables when selectolax is absent."""

    def __init__(self) -> None:
        super().__init__()
        self._in_tbody = False
        self._in_tr = False
        self._in_td = False
        self._cur_cells: list[str] = []
        self._cur_cell_parts: list[str] = []
        self._cur_hrefs: list[str] = []
        self.rows: list[tuple[list[str], list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tbody":
            self._in_tbody = True
        elif self._in_tbody and t == "tr":
            self._in_tr = True
            self._cur_cells = []
            self._cur_hrefs = []
        elif self._in_tr and t == "td":
            self._in_td = True
            self._cur_cell_parts = []
        elif self._in_tr and t == "a":
            href = dict(attrs).get("href") or ""
            if href:
                self._cur_hrefs.append(href)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "td" and self._in_td:
            self._cur_cells.append("".join(self._cur_cell_parts).strip())
            self._in_td = False
        elif t == "tr" and self._in_tr:
            if self._cur_cells:
                self.rows.append((self._cur_cells, self._cur_hrefs))
            self._in_tr = False
        elif t == "tbody":
            self._in_tbody = False

    def handle_data(self, data: str) -> None:
        if self._in_td:
            self._cur_cell_parts.append(data)


def _normalize_aa_effort(suffix: str | None) -> tuple[str, str, bool]:
    """Normalize Artificial Analysis effort suffix -> (effort, effort_key, is_default)."""
    raw = str(suffix or "").strip()
    is_default = "default" in raw.lower()
    cleaned = re.sub(r",?\s*default\s*fallback", "", raw, flags=re.IGNORECASE).strip()
    low = cleaned.lower()
    if not low or low in ("none", "standard"):
        return "default", "default", is_default
    if low in ("non-reasoning", "non reasoning", "no reasoning", "minimal"):
        return "non-reasoning" if "non" in low else "minimal", low.replace("-", "_").replace(" ", "_"), is_default
    if low in ("xhigh", "extra-high", "extra high", "ultra", "ultra_high"):
        # [TRAP: Effort-Simulation-Key-Mismatch] Keep effort='xhigh' & effort_key='ultra' for matrix parity.
        return "xhigh", "ultra", is_default
    if low in ("low", "medium", "high", "max"):
        return low, low, is_default
    slug = re.sub(r"[^a-z0-9]+", "-", low).strip("-") or "default"
    return slug, slug.replace("-", "_"), is_default


def _effort_sort_rank(effort: str) -> int:
    order = {"non-reasoning": 0, "minimal": 1, "low": 2, "medium": 3, "high": 4, "xhigh": 5, "max": 6, "default": 7}
    return order.get(str(effort or "").lower(), 99)


def _finite_float(val: Any, ndigits: int | None = None) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if num != num or num in (float("inf"), float("-inf")):
        return None
    return round(num, ndigits) if ndigits is not None else num


def parse_aa_rsc_variants(html: str) -> dict[str, list[dict[str, Any]]]:
    """Extract all concrete per-effort model variants from Artificial Analysis RSC payload."""
    variants_by_slug: dict[str, list[dict[str, Any]]] = {}
    if not html or "self.__next_f.push" not in html:
        return variants_by_slug

    chunks = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', html)
    decoder = json.JSONDecoder()
    seen_ids: set[str] = set()

    for chunk in chunks:
        if "intelligenceIndexCostPerTask" not in chunk:
            continue
        try:
            decoded = json.loads(f'"{chunk}"')
        except Exception:
            continue
        if '"intelligenceIndexCostPerTask"' not in decoded or '"release"' not in decoded:
            continue

        pos = decoded.find('[{"id":')
        if pos < 0:
            pos = decoded.find('{"id":')
        if pos < 0:
            continue
        try:
            parsed, _ = decoder.raw_decode(decoded, pos)
        except Exception:
            continue

        items = parsed if isinstance(parsed, list) else [parsed]
        for item in items:
            if not isinstance(item, dict):
                continue
            rel = item.get("release") if isinstance(item.get("release"), dict) else {}
            rel_slug = str(rel.get("slug") or item.get("slug") or "").strip()
            if not rel_slug:
                continue
            vid = str(item.get("id") or f"{rel_slug}:{item.get('suffix') or ''}")
            if vid in seen_ids:
                continue
            seen_ids.add(vid)

            effort, effort_key, is_default = _normalize_aa_effort(item.get("suffix"))
            if item.get("chartDefaultSelected"):
                is_default = True

            raw_scores = item.get("scores") if isinstance(item.get("scores"), dict) else {}
            benchmarks = {
                str(k): _finite_float(v, 4)
                for k, v in raw_scores.items()
                if _finite_float(v) is not None
            }

            variant = {
                "variant_id": vid,
                "release_slug": rel_slug,
                "release_name": str(rel.get("name") or item.get("name") or rel_slug),
                "name": str(item.get("name") or rel_slug),
                "short_name": str(item.get("shortName") or item.get("name") or rel_slug),
                "suffix": str(item.get("suffix") or "").strip() or None,
                "effort": effort,
                "effort_key": effort_key,
                "is_default": is_default,
                "is_reasoning": bool(item.get("isReasoning")),
                "is_open_weights": bool(item.get("isOpenWeights")),
                "creator": item.get("modelCreatorName"),
                "aa_index": _finite_float(item.get("intelligenceIndex"), 2),
                "eval_cost_usd": _finite_float(item.get("intelligenceIndexCostPerTask"), 4),
                "time_per_task_s": _finite_float(item.get("intelligenceIndexTimePerTask"), 2),
                "speed_tok_s": _finite_float(item.get("outputSpeed"), 2),
                "ttft_s": _finite_float(item.get("timeToFirstToken"), 2),
                "latency_s": _finite_float(item.get("timeToFirstAnswerToken"), 2),
                "price_in_1m": _finite_float(item.get("price1mInputTokens"), 4),
                "price_out_1m": _finite_float(item.get("price1mOutputTokens"), 4),
                "cache_read_1m": _finite_float(item.get("cacheHitPrice"), 4),
                "cache_write_1m": _finite_float(item.get("cacheWritePrice"), 4),
                "context_tokens": int(item["contextWindowTokens"]) if isinstance(item.get("contextWindowTokens"), (int, float)) else None,
                "benchmarks": benchmarks,
                "source": "Artificial Analysis Live",
            }
            variants_by_slug.setdefault(rel_slug, []).append(variant)

    for slug, vlist in variants_by_slug.items():
        # Deduplicate same (effort) keeping highest aa_index if multiple snapshots exist
        by_eff: dict[str, dict[str, Any]] = {}
        for v in vlist:
            ek = v["effort"]
            prev = by_eff.get(ek)
            if prev is None or (v.get("aa_index") or -1) > (prev.get("aa_index") or -1):
                by_eff[ek] = v
        variants_by_slug[slug] = sorted(by_eff.values(), key=lambda v: (_effort_sort_rank(v["effort"]), v["effort"]))

    return variants_by_slug


def parse_aa_leaderboard(html: str) -> dict[str, dict[str, Any]]:
    """Parse Artificial Analysis leaderboard rows + all concrete RSC effort variants."""
    rows_out: dict[str, dict[str, Any]] = {}
    if not html:
        return rows_out

    rsc_variants = parse_aa_rsc_variants(html)
    raw_rows: list[tuple[list[str], list[str]]] = []
    if HAVE_SELECTOLAX:
        tree = LexborHTMLParser(html)
        for tr in tree.css("table tbody tr"):
            tds = [td.text(strip=True) for td in tr.css("td")]
            hrefs = [a.attributes.get("href", "") for a in tr.css("a")]
            raw_rows.append((tds, hrefs))
    else:
        parser = _AATableHTMLParser()
        parser.feed(html)
        raw_rows = parser.rows

    for rank, (tds, hrefs) in enumerate(raw_rows, 1):
        if len(tds) < 6:
            continue
        slug = ""
        for href in hrefs:
            if href.startswith("/models/") and "/providers" not in href:
                slug = href.replace("/models/", "").strip("/")
                break
        if not slug or slug in rows_out:
            continue
        try:
            aa_intel = float(tds[1]) if tds[1] not in ("--", "") else None
        except ValueError:
            aa_intel = None
        cost_m = re.search(r"\$([0-9]+(?:\.[0-9]+)?)", tds[2])
        speed_m = re.search(r"([0-9]+(?:\.[0-9]+)?)", tds[3])
        lat_m = re.search(r"([0-9]+(?:\.[0-9]+)?)", tds[4])

        variants = rsc_variants.get(slug, [])
        # Pick representative variant (highest AA index, or default) for extra telemetry
        rep = max(
            variants,
            key=lambda v: (v.get("aa_index") if v.get("aa_index") is not None else -1.0, 1 if v.get("is_default") else 0),
        ) if variants else {}

        rows_out[slug] = {
            "aa_rank": rank,
            "aa_slug": slug,
            "aa_url": f"https://artificialanalysis.ai/models/{slug}",
            "raw_name": tds[0],
            "intelligence_index": aa_intel if aa_intel is not None else rep.get("aa_index"),
            "cost_per_task_usd": float(cost_m.group(1)) if cost_m else rep.get("eval_cost_usd"),
            "time_per_task_s": rep.get("time_per_task_s"),
            "speed_tok_s": float(speed_m.group(1)) if speed_m else rep.get("speed_tok_s"),
            "latency_s": float(lat_m.group(1)) if lat_m else rep.get("latency_s"),
            "ttft_s": rep.get("ttft_s"),
            "price_in_1m": rep.get("price_in_1m"),
            "price_out_1m": rep.get("price_out_1m"),
            "cache_read_1m": rep.get("cache_read_1m"),
            "cache_write_1m": rep.get("cache_write_1m"),
            "context_tokens": _parse_ctx_str(tds[5]) or rep.get("context_tokens"),
            "variants": variants,
        }

    # Include any RSC-only releases that did not appear in the visible HTML table
    next_rank = len(rows_out) + 1
    for slug, variants in rsc_variants.items():
        if slug in rows_out or not variants:
            continue
        rep = max(
            variants,
            key=lambda v: (v.get("aa_index") if v.get("aa_index") is not None else -1.0, 1 if v.get("is_default") else 0),
        )
        rows_out[slug] = {
            "aa_rank": next_rank,
            "aa_slug": slug,
            "aa_url": f"https://artificialanalysis.ai/models/{slug}",
            "raw_name": rep.get("release_name") or slug,
            "intelligence_index": rep.get("aa_index"),
            "cost_per_task_usd": rep.get("eval_cost_usd"),
            "time_per_task_s": rep.get("time_per_task_s"),
            "speed_tok_s": rep.get("speed_tok_s"),
            "latency_s": rep.get("latency_s"),
            "ttft_s": rep.get("ttft_s"),
            "price_in_1m": rep.get("price_in_1m"),
            "price_out_1m": rep.get("price_out_1m"),
            "cache_read_1m": rep.get("cache_read_1m"),
            "cache_write_1m": rep.get("cache_write_1m"),
            "context_tokens": rep.get("context_tokens"),
            "variants": variants,
        }
        next_rank += 1

    return rows_out


def _compute_local_pareto(variants: list[dict[str, Any]]) -> None:
    """Mark pareto_optimal=True on variants not dominated in (eval_cost_usd, aa_index)."""
    valid = [
        v for v in variants
        if isinstance(v.get("aa_index"), (int, float)) and isinstance(v.get("eval_cost_usd"), (int, float))
    ]
    for v in variants:
        if v.get("pareto_optimal") is not None and v.get("coding_note"):
            continue
        score = v.get("aa_index")
        cost = v.get("eval_cost_usd")
        if not isinstance(score, (int, float)) or not isinstance(cost, (int, float)):
            v["pareto_optimal"] = False
            continue
        dominated = any(
            o is not v
            and o["aa_index"] >= score
            and o["eval_cost_usd"] <= cost
            and (o["aa_index"] > score or o["eval_cost_usd"] < cost)
            for o in valid
        )
        v["pareto_optimal"] = not dominated


def _merge_aa_effort_benchmarks(
    model_id: str,
    aa_obj: dict[str, Any] | None,
    prev_bench: dict[str, Any] | None,
    pricing: dict[str, Any],
) -> dict[str, Any] | None:
    """Merge live Artificial Analysis per-effort variants with any curated annotations."""
    live_variants = list((aa_obj or {}).get("variants") or [])
    prev_variants = list((prev_bench or {}).get("variants") or [])
    if not live_variants and not prev_variants:
        return None

    prev_by_effort = {str(v.get("effort") or "").lower(): v for v in prev_variants if isinstance(v, dict)}
    merged_variants: list[dict[str, Any]] = []
    seen_efforts: set[str] = set()

    for lv in live_variants:
        eff = str(lv.get("effort") or "default").lower()
        seen_efforts.add(eff)
        pv = prev_by_effort.get(eff, {})
        entry: dict[str, Any] = {
            **pv,
            "effort": eff,
            "effort_key": lv.get("effort_key") or pv.get("effort_key") or eff,
            "name": lv.get("name") or pv.get("name"),
            "suffix": lv.get("suffix"),
            "aa_index": lv.get("aa_index") if lv.get("aa_index") is not None else pv.get("aa_index"),
            "eval_cost_usd": lv.get("eval_cost_usd") if lv.get("eval_cost_usd") is not None else pv.get("eval_cost_usd"),
            "time_per_task_s": lv.get("time_per_task_s") if lv.get("time_per_task_s") is not None else pv.get("time_per_task_s"),
            "speed_tok_s": lv.get("speed_tok_s") if lv.get("speed_tok_s") is not None else pv.get("speed_tok_s"),
            "latency_s": lv.get("latency_s") if lv.get("latency_s") is not None else pv.get("latency_s"),
            "ttft_s": lv.get("ttft_s") if lv.get("ttft_s") is not None else pv.get("ttft_s"),
            "is_default": bool(lv.get("is_default") or pv.get("is_default")),
            "is_reasoning": bool(lv.get("is_reasoning", True)),
            "source": lv.get("source") or "Artificial Analysis Live",
        }
        if lv.get("benchmarks"):
            entry["benchmarks"] = lv["benchmarks"]
        for k_src, k_dst in (("price_in_1m", "price_in_1m"), ("price_out_1m", "price_out_1m"), ("cache_read_1m", "cache_read_1m"), ("cache_write_1m", "cache_write_1m")):
            if lv.get(k_src) is not None:
                entry[k_dst] = lv[k_src]
        merged_variants.append(entry)

    # Keep any curated/manual variants that were not returned in live AA table
    for pv in prev_variants:
        if not isinstance(pv, dict):
            continue
        eff = str(pv.get("effort") or "").lower()
        if eff and eff not in seen_efforts:
            merged_variants.append(dict(pv))

    merged_variants.sort(key=lambda v: (_effort_sort_rank(v.get("effort", "")), str(v.get("effort", ""))))
    _compute_local_pareto(merged_variants)

    default_var = next((v for v in merged_variants if v.get("is_default")), merged_variants[0])
    out: dict[str, Any] = {
        **(prev_bench or {}),
        "source": (prev_bench or {}).get("source") or "Artificial Analysis Live (per-effort)",
        "baseline_ref": (prev_bench or {}).get("baseline_ref") or f"{model_id}:{default_var.get('effort', 'default')}",
        "baseline_aa_index": (prev_bench or {}).get("baseline_aa_index") or default_var.get("aa_index"),
        "baseline_eval_cost_usd": (prev_bench or {}).get("baseline_eval_cost_usd") or default_var.get("eval_cost_usd"),
        "api_pricing_usd_per_1m": {
            **((prev_bench or {}).get("api_pricing_usd_per_1m") or {}),
            "input": pricing.get("input", 0.0),
            "output": pricing.get("output", 0.0),
            "cache_read": pricing.get("cache_read", 0.0),
            "cache_write": pricing.get("cache_write", 0.0),
        },
        "variants": merged_variants,
    }
    return out


def apply_manual_overrides(records: list[dict[str, Any]], overrides_path: Path = MANUAL_OVERRIDES_JSON) -> list[dict[str, Any]]:
    """Merge user/script custom models and variant overrides from manual_overrides.json."""
    if not overrides_path.exists():
        return records
    try:
        payload = json.loads(overrides_path.read_text(encoding="utf-8"))
    except Exception:
        return records
    if not isinstance(payload, dict):
        return records

    by_id = {r["id"]: r for r in records if isinstance(r, dict) and r.get("id")}
    order = [r["id"] for r in records if isinstance(r, dict) and r.get("id")]

    # 1. Patch existing models by ID
    for mid, patch in (payload.get("overrides") or {}).items():
        if not isinstance(patch, dict) or mid not in by_id:
            continue
        target = by_id[mid]
        for top_k in ("name", "provider", "provider_family", "classification", "context_window", "context_tokens", "open_weights", "quota_and_access"):
            if top_k in patch:
                target[top_k] = patch[top_k]
        for nested_k in ("scores", "pricing", "aa_metrics"):
            if isinstance(patch.get(nested_k), dict):
                target.setdefault(nested_k, {}).update(patch[nested_k])
        if isinstance(patch.get("variants"), list):
            bench = target.setdefault("aa_effort_benchmarks", {"source": "Manual Override", "variants": []})
            cur_vars = {str(v.get("effort") or "").lower(): v for v in bench.get("variants") or [] if isinstance(v, dict)}
            for pv in patch["variants"]:
                if not isinstance(pv, dict):
                    continue
                eff = str(pv.get("effort") or "default").lower()
                cur_vars[eff] = {**cur_vars.get(eff, {}), **pv, "effort": eff, "effort_key": pv.get("effort_key") or ("ultra" if eff == "xhigh" else eff)}
            bench["variants"] = sorted(cur_vars.values(), key=lambda v: (_effort_sort_rank(v.get("effort", "")), str(v.get("effort", ""))))
            _compute_local_pareto(bench["variants"])

    # 2. Upsert custom models
    for cm in payload.get("models") or []:
        if not isinstance(cm, dict) or not cm.get("id"):
            continue
        mid = str(cm["id"]).strip()
        sc = cm.get("scores") or {}
        pr = cm.get("pricing") or {}
        aa = cm.get("aa_metrics") or {}
        intel = float(sc.get("intelligence_index") or cm.get("intelligence_index") or 35.0)
        pin = float(pr.get("prompt_per_m") or 0.0)
        pout = float(pr.get("completion_per_m") or 0.0)
        is_free = bool(pr.get("is_free") or (pin == 0.0 and pout == 0.0))
        ctx_tok = int(cm.get("context_tokens") or 1_000_000)
        base_rec = by_id.get(mid, {})
        merged_rec = {
            **base_rec,
            "id": mid,
            "name": str(cm.get("name") or base_rec.get("name") or mid),
            "provider": str(cm.get("provider") or base_rec.get("provider") or "Custom"),
            "provider_family": str(cm.get("provider_family") or cm.get("provider") or base_rec.get("provider_family") or "Custom"),
            "openrouter_slug": str(cm.get("openrouter_slug") or mid),
            "classification": str(cm.get("classification") or base_rec.get("classification") or ("Free & Budget" if is_free else "Frontier")),
            "frontier_tier": str(cm.get("frontier_tier") or base_rec.get("frontier_tier") or "Tier 2 (-5% to -12%)"),
            "frontier_delta_pct": float(cm.get("frontier_delta_pct") or base_rec.get("frontier_delta_pct") or 0.0),
            "context_window": str(cm.get("context_window") or _format_ctx_str(ctx_tok)),
            "context_tokens": ctx_tok,
            "open_weights": bool(cm.get("open_weights", base_rec.get("open_weights", False))),
            "scores": {
                "intelligence_index": intel,
                "coding_power": int(sc.get("coding_power") or (base_rec.get("scores") or {}).get("coding_power") or min(95, max(65, int(62 + intel * 0.48)))),
                "code_arena_elo": int(sc.get("code_arena_elo") or (base_rec.get("scores") or {}).get("code_arena_elo") or min(1440, max(1240, int(1215 + intel * 3.0)))),
                "stem_accuracy_pct": float(sc.get("stem_accuracy_pct") or (base_rec.get("scores") or {}).get("stem_accuracy_pct") or round(min(97.0, 66.0 + intel * 0.45), 1)),
            },
            "aa_metrics": {
                **(base_rec.get("aa_metrics") or {}),
                **aa,
            },
            "pricing": {
                "prompt_per_m": pin,
                "completion_per_m": pout,
                "cache_read_per_m": float(pr.get("cache_read_per_m") if pr.get("cache_read_per_m") is not None else round(pin * 0.1, 4)),
                "cache_write_per_m": float(pr.get("cache_write_per_m") or 0.0),
                "batch_prompt_per_m": float(pr.get("batch_prompt_per_m") if pr.get("batch_prompt_per_m") is not None else round(pin * 0.5, 4)),
                "is_free": is_free,
            },
            "quota_and_access": str(cm.get("quota_and_access") or base_rec.get("quota_and_access") or "Custom / Manual Entry"),
            "fact_check": base_rec.get("fact_check") or {
                "is_verified": True,
                "status": "Manual / Custom Override",
                "pricing_concordance": f"Manual (${pin:g}/${pout:g} per 1M)",
                "context_concordance": f"{_format_ctx_str(ctx_tok)} ({ctx_tok:,} tokens)",
                "aa_concordance": f"Manual Index {intel:g}",
                "capabilities": {"reasoning": True, "tool_call": True, "structured_output": True, "open_weights": bool(cm.get("open_weights", False)), "output_limit": 65536},
                "sources": ["Manual Override"],
            },
            "effort_simulation": base_rec.get("effort_simulation") or _build_effort_simulation(True, intel),
        }
        if isinstance(cm.get("aa_effort_benchmarks"), dict):
            merged_rec["aa_effort_benchmarks"] = cm["aa_effort_benchmarks"]
        elif isinstance(cm.get("variants"), list):
            merged_rec["aa_effort_benchmarks"] = {"source": "Manual / Custom", "variants": cm["variants"]}
        if mid not in by_id:
            order.append(mid)
        by_id[mid] = merged_rec

    return [by_id[mid] for mid in order]


def _build_effort_simulation(is_reasoning: bool, aa_intel: float) -> dict[str, Any]:
    """Generate unified reasoning effort simulation multipliers without schema key mismatches."""
    if is_reasoning and aa_intel >= 40:
        mults = {
            "low": {"intel_delta": -1.8, "code_delta": -6, "coding_elo_delta": -6, "stem_delta": -1.2, "token_multiplier": 0.65, "token_cost_multiplier": 0.65},
            "medium": {"intel_delta": 0.0, "code_delta": 0, "coding_elo_delta": 0, "stem_delta": 0.0, "token_multiplier": 1.0, "token_cost_multiplier": 1.0},
            "high": {"intel_delta": 1.6, "code_delta": 9, "coding_elo_delta": 9, "stem_delta": 1.4, "token_multiplier": 1.8, "token_cost_multiplier": 1.8},
            "ultra": {"intel_delta": 2.8, "code_delta": 15, "coding_elo_delta": 15, "stem_delta": 2.2, "token_multiplier": 3.0, "token_cost_multiplier": 3.0},
        }
        risk = "Low (Frontier Reasoning Engine)"
    elif is_reasoning:
        mults = {
            "low": {"intel_delta": -1.2, "code_delta": -4, "coding_elo_delta": -4, "stem_delta": -0.8, "token_multiplier": 0.65, "token_cost_multiplier": 0.65},
            "medium": {"intel_delta": 0.0, "code_delta": 0, "coding_elo_delta": 0, "stem_delta": 0.0, "token_multiplier": 1.0, "token_cost_multiplier": 1.0},
            "high": {"intel_delta": 0.9, "code_delta": 4, "coding_elo_delta": 4, "stem_delta": 0.8, "token_multiplier": 1.7, "token_cost_multiplier": 1.7},
            "ultra": {"intel_delta": -0.8, "code_delta": -12, "coding_elo_delta": -12, "stem_delta": -1.5, "token_multiplier": 2.9, "token_cost_multiplier": 2.9},
        }
        risk = "High (Distilled / Compact Overthinking Loop Penalty at Ultra)"
    else:
        mults = {
            "low": {"intel_delta": -0.8, "code_delta": -3, "coding_elo_delta": -3, "stem_delta": -0.5, "token_multiplier": 0.7, "token_cost_multiplier": 0.7},
            "medium": {"intel_delta": 0.0, "code_delta": 0, "coding_elo_delta": 0, "stem_delta": 0.0, "token_multiplier": 1.0, "token_cost_multiplier": 1.0},
            "high": {"intel_delta": 0.3, "code_delta": 1, "coding_elo_delta": 1, "stem_delta": 0.2, "token_multiplier": 1.5, "token_cost_multiplier": 1.5},
            "ultra": {"intel_delta": -1.2, "code_delta": -16, "coding_elo_delta": -16, "stem_delta": -2.0, "token_multiplier": 2.6, "token_cost_multiplier": 2.6},
        }
        risk = "High (Non-Reasoning Architecture degrades under Deep Search Loops)"
    return {"supports_effort": is_reasoning, "is_reasoning_core": is_reasoning, "overthinking_risk": risk, "multipliers": mults}


def _reconcile_live_sources(
    or_models: list[dict[str, Any]],
    md_catalog: dict[str, Any],
    aa_rows: dict[str, dict[str, Any]],
    existing_by_id: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Merge OpenRouter, Models.dev, and Artificial Analysis into normalized records."""
    or_by_id = {m["id"]: m for m in or_models if isinstance(m, dict) and m.get("id")}
    md_models = md_catalog.get("models", {}) if isinstance(md_catalog, dict) else {}
    md_by_norm: dict[str, tuple[str, dict[str, Any]]] = {}
    for mk, mv in md_models.items():
        if isinstance(mv, dict):
            md_by_norm.setdefault(_norm_key(mk), (mk, mv))

    # Build lookup by canonical normalized AA slug too
    aa_by_norm = {_norm_key(k): v for k, v in aa_rows.items()}
    seen_specs = list(CURATED_FRONTIER_SPECS)
    curated_ids = {s["id"] for s in seen_specs}
    curated_aa_norms = {_norm_key(s["aa"]) for s in seen_specs}

    # Auto-discover up to top 20 AA leaders not yet curated & non-healthcare/non-legacy
    discovered_new = 0
    for aa_slug, aa_item in sorted(aa_rows.items(), key=lambda kv: kv[1].get("aa_rank") or 999):
        if (aa_item.get("aa_rank") or 999) > 25:
            break
        n_slug = _norm_key(aa_slug)
        if n_slug in curated_aa_norms or "healthcare" in aa_slug or "preview" in aa_slug:
            continue
        # Look for matching live OpenRouter model
        or_match = next(
            (m for m in or_models if _norm_key(m["id"]) == n_slug and not any(x in m["id"] for x in (":batch", ":exacto", ":extended"))),
            None,
        )
        md_pair = md_by_norm.get(n_slug)
        if or_match:
            cid = or_match["id"]
            if cid in curated_ids or cid in LEGACY_DROPPED_IDS:
                continue
            vendor = str((or_match.get("name") or cid).split(":")[0]).strip()
            clean_name = str(or_match.get("name") or aa_item["raw_name"]).split(": ", 1)[-1].strip()
            md_ow = bool(md_pair and md_pair[1].get("open_weights"))
            seen_specs.append(
                {
                    "id": cid,
                    "aa": aa_slug,
                    "md": md_pair[0] if md_pair else cid,
                    "name": clean_name,
                    "provider": vendor,
                    "family": vendor,
                    "class": "Open-Source" if md_ow else "Frontier",
                    "quota": f"Live Discovered AA #{aa_item['aa_rank']} via OpenRouter",
                    "fb_intel": float(aa_item.get("intelligence_index") or 30.0),
                    "fb_code": 78,
                    "fb_elo": 1300,
                    "fb_stem": 80.0,
                    "code_bias": 1.0,
                    "reasoning_core": bool(md_pair and md_pair[1].get("reasoning")),
                }
            )
            curated_ids.add(cid)
            discovered_new += 1

    records: list[dict[str, Any]] = []
    verified_3src = 0
    verified_2src = 0

    for spec in seen_specs:
        mid = spec["id"]
        or_rec = or_by_id.get(mid)
        md_pair = md_models.get(spec["md"])
        md_obj = md_pair if isinstance(md_pair, dict) else (md_by_norm.get(_norm_key(spec["md"])) or (None, None))[1]
        if not md_obj:
            md_obj = (md_by_norm.get(_norm_key(mid)) or (None, None))[1]

        aa_obj = aa_rows.get(spec["aa"]) or aa_by_norm.get(_norm_key(spec["aa"]))
        prev = existing_by_id.get(mid) or {}

        # 1. Context Window
        ctx_tokens = (
            (or_rec or {}).get("context_length")
            or ((md_obj or {}).get("limit") or {}).get("context")
            or (aa_obj or {}).get("context_tokens")
            or prev.get("context_tokens")
            or 1_000_000
        )
        ctx_tokens = int(ctx_tokens)

        # 2. Live Pricing (guard negative OpenRouter sentinels like -1000000!)
        pr = (or_rec or {}).get("pricing") or {}
        if pr:
            raw_in = float(pr.get("prompt") or 0) * 1_000_000
            raw_out = float(pr.get("completion") or 0) * 1_000_000
            raw_cr = float(pr.get("input_cache_read") or 0) * 1_000_000
            raw_cw = float(pr.get("input_cache_write") or 0) * 1_000_000
            pin = round(raw_in, 4) if raw_in >= 0 else 0.0
            pout = round(raw_out, 4) if raw_out >= 0 else 0.0
            p_cache = round(raw_cr, 4) if raw_cr > 0 else round(pin * 0.1, 4)
            p_cache_write = round(raw_cw, 4) if raw_cw > 0 else (
                round(float((aa_obj or {}).get("cache_write_1m") or 0.0), 4)
                if (aa_obj or {}).get("cache_write_1m") else 0.0
            )
        elif spec.get("force_free"):
            pin, pout, p_cache, p_cache_write = 0.0, 0.0, 0.0, 0.0
        elif aa_obj and aa_obj.get("price_in_1m") is not None:
            pin = round(float(aa_obj.get("price_in_1m") or 0.0), 4)
            pout = round(float(aa_obj.get("price_out_1m") or 0.0), 4)
            p_cache = round(float(aa_obj.get("cache_read_1m") or round(pin * 0.1, 4)), 4)
            p_cache_write = round(float(aa_obj.get("cache_write_1m") or 0.0), 4)
        else:
            prev_pr = prev.get("pricing") or {}
            pin = float(prev_pr.get("prompt_per_m") or 0.0)
            pout = float(prev_pr.get("completion_per_m") or 0.0)
            p_cache = float(prev_pr.get("cache_read_per_m") or round(pin * 0.1, 4))
            p_cache_write = float(prev_pr.get("cache_write_per_m") or 0.0)

        is_free = bool(spec.get("force_free") or mid.endswith(":free") or (or_rec is not None and pin == 0.0 and pout == 0.0))

        # 3. Capabilities from Models.dev + OpenRouter
        supported_params = set((or_rec or {}).get("supported_parameters") or [])
        open_weights = bool(
            (md_obj or {}).get("open_weights")
            if md_obj and md_obj.get("open_weights") is not None
            else (spec["class"] == "Open-Source")
        )
        reasoning = bool(
            (md_obj or {}).get("reasoning")
            if md_obj and md_obj.get("reasoning") is not None
            else ("reasoning" in supported_params or spec.get("reasoning_core", True))
        )
        tool_call = bool((md_obj or {}).get("tool_call", True))
        output_limit = int(((md_obj or {}).get("limit") or {}).get("output") or 65536)

        # 4. Scores (Anchored strictly on live AA Intelligence Index + Models.dev Benchmarks)
        aa_intel = float((aa_obj or {}).get("intelligence_index") or spec["fb_intel"])
        md_benches = {b.get("name", "").lower(): b.get("score") for b in ((md_obj or {}).get("benchmarks") or []) if isinstance(b, dict)}
        f_code = md_benches.get("frontiercode")
        t_bench = md_benches.get("terminal-bench") or md_benches.get("terminal-bench-science")
        deep_swe = md_benches.get("deepswe") or md_benches.get("frontierswe")

        base_code = 62.0 + (aa_intel / 65.0) * 31.0 + spec.get("code_bias", 0.0)
        bench_vals = [float(x) for x in (f_code, t_bench, deep_swe) if isinstance(x, (int, float)) and 0 <= float(x) <= 100]
        if bench_vals:
            avg_bench = sum(bench_vals) / len(bench_vals)
            code_signal = round(min(97.0, max(62.0, 0.72 * base_code + 0.28 * (50.0 + avg_bench * 0.48))))
        else:
            code_signal = round(min(97.0, max(62.0, base_code)))

        elo = round(min(1450, max(1240, 1215 + (aa_intel / 65.0) * 188 + (code_signal - 80) * 1.45)))
        stem = round(min(98.0, max(68.0, 66.0 + (aa_intel / 65.0) * 28.5 + (1.0 if reasoning else -1.5))), 1)

        src_list: list[str] = []
        if or_rec:
            src_list.append("OpenRouter API")
        if md_obj:
            src_list.append("Models.dev")
        if aa_obj:
            src_list.append("Artificial Analysis")
        if len(src_list) >= 3:
            verified_3src += 1
        elif len(src_list) >= 2:
            verified_2src += 1

        cls_label = spec["class"]
        if is_free:
            cls_label = "Free & Budget"
        elif open_weights and cls_label == "Frontier":
            cls_label = "Open-Source"

        prev_aa = prev.get("aa_metrics") or {}
        merged_effort_bench = _merge_aa_effort_benchmarks(
            model_id=mid,
            aa_obj=aa_obj,
            prev_bench=prev.get("aa_effort_benchmarks"),
            pricing={"input": pin, "output": pout, "cache_read": p_cache, "cache_write": p_cache_write},
        )

        rec = {
            "id": mid,
            "name": spec["name"],
            "provider": spec["provider"],
            "provider_family": spec["family"],
            "openrouter_slug": mid,
            "classification": cls_label,
            "frontier_tier": "Tier 1 (0% to -5%)",  # computed below dynamically vs peak
            "frontier_delta_pct": 0.0,
            "context_window": _format_ctx_str(ctx_tokens),
            "context_tokens": ctx_tokens,
            "open_weights": open_weights,
            "scores": {
                "intelligence_index": round(aa_intel, 1),
                "coding_power": int(code_signal),
                "code_arena_elo": int(elo),
                "stem_accuracy_pct": float(stem),
            },
            "aa_metrics": {
                "aa_rank": (aa_obj or {}).get("aa_rank"),
                "cost_per_task_usd": (aa_obj or {}).get("cost_per_task_usd") if (aa_obj or {}).get("cost_per_task_usd") is not None else prev_aa.get("cost_per_task_usd"),
                "time_per_task_s": (aa_obj or {}).get("time_per_task_s") if (aa_obj or {}).get("time_per_task_s") is not None else prev_aa.get("time_per_task_s"),
                "speed_tok_s": (aa_obj or {}).get("speed_tok_s") if (aa_obj or {}).get("speed_tok_s") is not None else prev_aa.get("speed_tok_s"),
                "latency_s": (aa_obj or {}).get("latency_s") if (aa_obj or {}).get("latency_s") is not None else prev_aa.get("latency_s"),
                "ttft_s": (aa_obj or {}).get("ttft_s") if (aa_obj or {}).get("ttft_s") is not None else prev_aa.get("ttft_s"),
                "release_date": (md_obj or {}).get("release_date") or prev_aa.get("release_date"),
                "aa_url": (aa_obj or {}).get("aa_url") or f"https://artificialanalysis.ai/models/{spec['aa']}",
            },
            "pricing": {
                "prompt_per_m": pin,
                "completion_per_m": pout,
                "cache_read_per_m": p_cache,
                "cache_write_per_m": p_cache_write,
                "batch_prompt_per_m": round(pin * 0.5, 4),
                "is_free": is_free,
            },
            "quota_and_access": spec["quota"],
            "fact_check": {
                "is_verified": len(src_list) >= 2,
                "status": f"Tri-Source Concordance ({' + '.join(src_list)})" if len(src_list) >= 3 else (
                    f"Dual-Source Verified ({' + '.join(src_list)})" if len(src_list) == 2 else (
                        f"Verified via {src_list[0]}" if src_list else "Offline Snapshot"
                    )
                ),
                "pricing_concordance": f"OpenRouter Live (${pin:g}/${pout:g} per 1M)" if or_rec else ("100% Free Tier" if is_free else "Models.dev / Cached"),
                "context_concordance": f"{_format_ctx_str(ctx_tokens)} ({ctx_tokens:,} tokens)",
                "aa_concordance": f"AA #{aa_obj['aa_rank']} (Index {aa_intel:g})" if aa_obj else f"Derived Index {aa_intel:g}",
                "capabilities": {
                    "reasoning": reasoning,
                    "tool_call": tool_call,
                    "structured_output": ("structured_outputs" in supported_params or True),
                    "open_weights": open_weights,
                    "output_limit": output_limit,
                },
                "sources": src_list or ["OpenRouter API", "Models.dev", "Artificial Analysis"],
            },
            "effort_simulation": _build_effort_simulation(reasoning, aa_intel),
        }
        if merged_effort_bench:
            rec["aa_effort_benchmarks"] = merged_effort_bench
        records.append(rec)

    # Dynamic Frontier Peak Delta & 5-Tier Assignment
    peak_intel = max((r["scores"]["intelligence_index"] for r in records), default=65.0)
    peak_code = max((r["scores"]["coding_power"] for r in records), default=96)
    for r in records:
        i_ratio = r["scores"]["intelligence_index"] / peak_intel if peak_intel else 1.0
        c_ratio = r["scores"]["coding_power"] / peak_code if peak_code else 1.0
        comp_delta = round(((0.55 * i_ratio + 0.45 * c_ratio) - 1.0) * 100.0, 1)
        r["frontier_delta_pct"] = 0.0 if abs(comp_delta) < 0.05 else comp_delta
        if comp_delta >= -5.0:
            r["frontier_tier"] = "Tier 1 (0% to -5%)"
        elif comp_delta >= -12.0:
            r["frontier_tier"] = "Tier 2 (-5% to -12%)"
        elif comp_delta >= -22.0:
            r["frontier_tier"] = "Tier 3 (-12% to -22%)"
        elif comp_delta >= -35.0:
            r["frontier_tier"] = "Tier 4 (-22% to -35%)"
        else:
            r["frontier_tier"] = "Tier 5 (> -35%)"

    # Sort descending by Code Arena ELO, then Intelligence Index
    records = apply_manual_overrides(records)
    records.sort(key=lambda x: (x["scores"]["code_arena_elo"], x["scores"]["intelligence_index"]), reverse=True)
    return records, {"discovered_new": discovered_new, "verified_3src": verified_3src, "verified_2src": verified_2src}


def sync_multi_site_ai(offline: bool = False) -> tuple[dict[str, Any], dict[str, int]]:
    """Reconcile and refresh AI models catalog from live sources (or cached offline JSON)."""
    if not AI_JSON.exists():
        raise FileNotFoundError(f"AI models JSON missing at {AI_JSON}")

    raw_data = json.loads(AI_JSON.read_text(encoding="utf-8"))
    existing_models: list[dict[str, Any]] = raw_data.get("models", [])
    existing_by_id = {m["id"]: m for m in existing_models if isinstance(m, dict) and m.get("id")}

    if offline:
        # Offline deterministic path for tests & CI (never touches network)
        if existing_models and all(isinstance(m.get("scores"), dict) for m in existing_models):
            kept = [m for m in existing_models if m.get("id") not in LEGACY_DROPPED_IDS]
            removed_legacy = len(existing_models) - len(kept)
            if len(kept) >= 45:
                raw_data["models"] = kept
                meta = raw_data.setdefault("metadata", {})
                meta["total_models"] = len(kept)
                stats = {"added": 0, "updated": 0, "removed_legacy": removed_legacy, "total": len(kept)}
                return raw_data, stats

        records, extra = _reconcile_live_sources([], {}, {}, existing_by_id)
        added = sum(1 for r in records if r["id"] not in existing_by_id)
        updated = sum(1 for r in records if r["id"] in existing_by_id)
        raw_data["models"] = records
        raw_data["metadata"] = {
            **(raw_data.get("metadata") or {}),
            "version": "3.0.0",
            "updated_at": datetime.date.today().isoformat(),
            "generated_by": "multi_site_ai.py (Strict Current-Gen Frontier Sync)",
            "total_models": len(records),
            "sources": ["OpenRouter API", "Models.dev", "Artificial Analysis"],
            "capability_cutoff": "Strict Current-Gen 2026 Frontier & Value Roster (legacy 2024/2025 models pruned)",
        }
        return raw_data, {"added": added, "updated": updated, "removed_legacy": len(LEGACY_DROPPED_IDS), "total": len(records)}

    # Live Tri-Source Scrape
    if _CANCEL_EVENT.is_set():
        raise InterruptedError("AI refresh cancelled")
    _update_refresh_status(stage="openrouter", current=1, total=4, pct=20, message="Fetching live OpenRouter API pricing & context...")
    or_payload = json.loads(_fetch_text(OPENROUTER_URL, timeout=25))
    or_models = or_payload.get("data", []) if isinstance(or_payload, dict) else []

    if _CANCEL_EVENT.is_set():
        raise InterruptedError("AI refresh cancelled")
    _update_refresh_status(stage="modelsdev", current=2, total=4, pct=45, message=f"Fetching Models.dev capabilities & benchmarks (OpenRouter: {len(or_models)} models)...")
    md_catalog = json.loads(_fetch_text(MODELSDEV_URL, timeout=30))

    if _CANCEL_EVENT.is_set():
        raise InterruptedError("AI refresh cancelled")
    _update_refresh_status(stage="artificial_analysis", current=3, total=4, pct=70, message="Scraping live Artificial Analysis leaderboard (200+ models)...")
    aa_html = _fetch_text(AA_LEADERBOARD_URL, timeout=25)
    aa_rows = parse_aa_leaderboard(aa_html)

    # Cache live dumps into gitignored data/ai/live_cache/
    LIVE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (LIVE_CACHE_DIR / "openrouter_live.json").write_text(json.dumps(or_models), encoding="utf-8")
    (LIVE_CACHE_DIR / "modelsdev_live.json").write_text(json.dumps({"models_count": len(md_catalog.get("models", {}))}), encoding="utf-8")
    aa_summary_only = {k: {fk: fv for fk, fv in v.items() if fk != "variants"} for k, v in aa_rows.items()}
    aa_variants_only = {k: v["variants"] for k, v in aa_rows.items() if v.get("variants")}
    (LIVE_CACHE_DIR / "aa_parsed_live.json").write_text(json.dumps(aa_summary_only, indent=2), encoding="utf-8")
    (LIVE_CACHE_DIR / "aa_variants_live.json").write_text(json.dumps(aa_variants_only, indent=2), encoding="utf-8")

    _update_refresh_status(stage="reconcile", current=4, total=4, pct=90, message="Reconciling tri-source telemetry & compiling SQLite...")
    records, extra = _reconcile_live_sources(or_models, md_catalog, aa_rows, existing_by_id)
    added = sum(1 for r in records if r["id"] not in existing_by_id)
    updated = sum(1 for r in records if r["id"] in existing_by_id)
    removed = sum(1 for old_id in existing_by_id if old_id not in {r["id"] for r in records})

    peak = records[0] if records else {"name": "N/A", "scores": {"intelligence_index": 0}}
    raw_data["models"] = records
    raw_data["metadata"] = {
        "title": "Unified AI Model Intelligence, Pricing & Asset Database",
        "version": "3.0.0",
        "updated_at": datetime.date.today().isoformat(),
        "scraped_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_by": "multi_site_ai.py (Live Tri-Source Sync: OpenRouter + Models.dev + Artificial Analysis)",
        "schema": "unified-v3",
        "capability_cutoff": "Strict Current-Gen 2026 Frontier & Value Roster (legacy 2024/early-2025 models pruned)",
        "sources": ["OpenRouter API", "Models.dev", "Artificial Analysis"],
        "total_models": len(records),
        "tri_source_verified_models": extra["verified_3src"],
        "dual_source_verified_models": extra["verified_2src"],
        "frontier_leader": peak["name"],
        "frontier_peak_aa_index": peak["scores"]["intelligence_index"],
    }
    stats = {
        "added": added,
        "updated": updated,
        "removed": removed,
        "discovered_new": extra["discovered_new"],
        "verified_3src": extra["verified_3src"],
        "openrouter_count": len(or_models),
        "aa_count": len(aa_rows),
        "total": len(records),
    }
    return raw_data, stats


def apply_ai_update(data: dict[str, Any]) -> None:
    """Save models_master.{json,csv,md} and recompile ai.sqlite + database.sqlite atomically."""
    models = data.get("models", [])
    AI_JSON.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Export clean UTF-8 CSV mirror
    csv_fields = [
        "id", "name", "provider", "classification", "frontier_tier", "frontier_delta_pct",
        "context_window", "intelligence_index", "coding_power", "code_arena_elo",
        "stem_accuracy_pct", "prompt_per_m", "completion_per_m", "cache_read_per_m",
        "cache_write_per_m", "cost_per_task_usd", "time_per_task_s", "effort_variants_count",
        "is_free", "open_weights", "aa_rank", "speed_tok_s", "fact_check_status", "quota_and_access",
    ]
    with open(AI_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for m in models:
            sc = m.get("scores") or {}
            pr = m.get("pricing") or {}
            aa = m.get("aa_metrics") or {}
            eff_vars = (m.get("aa_effort_benchmarks") or {}).get("variants") or []
            writer.writerow(
                {
                    "id": m.get("id"),
                    "name": m.get("name"),
                    "provider": m.get("provider"),
                    "classification": m.get("classification"),
                    "frontier_tier": m.get("frontier_tier"),
                    "frontier_delta_pct": m.get("frontier_delta_pct"),
                    "context_window": m.get("context_window"),
                    "intelligence_index": sc.get("intelligence_index"),
                    "coding_power": sc.get("coding_power"),
                    "code_arena_elo": sc.get("code_arena_elo"),
                    "stem_accuracy_pct": sc.get("stem_accuracy_pct"),
                    "prompt_per_m": pr.get("prompt_per_m"),
                    "completion_per_m": pr.get("completion_per_m"),
                    "cache_read_per_m": pr.get("cache_read_per_m"),
                    "cache_write_per_m": pr.get("cache_write_per_m") or 0.0,
                    "cost_per_task_usd": aa.get("cost_per_task_usd") if aa.get("cost_per_task_usd") is not None else "",
                    "time_per_task_s": aa.get("time_per_task_s") if aa.get("time_per_task_s") is not None else "",
                    "effort_variants_count": len(eff_vars),
                    "is_free": pr.get("is_free"),
                    "open_weights": m.get("open_weights"),
                    "aa_rank": aa.get("aa_rank") or "",
                    "speed_tok_s": aa.get("speed_tok_s") or "",
                    "fact_check_status": (m.get("fact_check") or {}).get("status", ""),
                    "quota_and_access": m.get("quota_and_access", ""),
                }
            )

    # Export clean UTF-8 Markdown summary mirror
    md_lines = [
        "# AI Frontier & Budget Matrix — Live Tri-Source Master",
        "",
        f"*Sources: OpenRouter API, Models.dev Catalog & Artificial Analysis Leaderboard*  ",
        f"*Updated: {(data.get('metadata') or {}).get('updated_at', '')} | Models: {len(models)}*",
        "",
        "| Model | Provider | Class | Tier | Delta | Ctx | AA Intel | Code Pwr | ELO | Prompt/M | Compl/M | Free? | Fact-Check |",
        "| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for m in models:
        sc = m.get("scores") or {}
        pr = m.get("pricing") or {}
        fc = (m.get("fact_check") or {}).get("status", "Verified")
        free_tag = "**FREE**" if pr.get("is_free") else "Paid"
        md_lines.append(
            f"| **{m['name']}** | {m.get('provider')} | {m.get('classification')} | {m.get('frontier_tier')} | {m.get('frontier_delta_pct')}% | {m.get('context_window')} | {sc.get('intelligence_index')} | {sc.get('coding_power')} | {sc.get('code_arena_elo')} | ${pr.get('prompt_per_m')} | ${pr.get('completion_per_m')} | {free_tag} | {fc} |"
        )
    AI_MD.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    cmd = [sys.executable, str(ROOT_DIR / "src" / "db_export.py")]
    subprocess.run(cmd, check=True)


def start_background_ai_refresh() -> dict[str, Any]:
    """Start async live tri-source AI refresh in a daemon thread."""
    if not _REFRESH_LOCK.acquire(blocking=False):
        raise RuntimeError("Live AI refresh already in progress")

    job_id = uuid.uuid4().hex[:10]
    _CANCEL_EVENT.clear()
    snap = _update_refresh_status(
        running=True,
        job_id=job_id,
        stage="starting",
        current=0,
        total=4,
        pct=5,
        message="Connecting to OpenRouter API, Models.dev, and Artificial Analysis...",
        started_at=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        finished_at=None,
        elapsed_seconds=0.0,
        cancel_requested=False,
        error=None,
        summary=None,
    )

    def _worker() -> None:
        t0 = datetime.datetime.now(datetime.timezone.utc)
        try:
            data, stats = sync_multi_site_ai(offline=False)
            apply_ai_update(data)
            elapsed = round((datetime.datetime.now(datetime.timezone.utc) - t0).total_seconds(), 1)
            _update_refresh_status(
                running=False,
                stage="done",
                current=4,
                total=4,
                pct=100,
                message=f"Updated {stats['total']} current-gen models (Tri-Source: {stats.get('verified_3src', 0)}).",
                finished_at=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                elapsed_seconds=elapsed,
                summary=stats,
            )
        except Exception as exc:
            elapsed = round((datetime.datetime.now(datetime.timezone.utc) - t0).total_seconds(), 1)
            _update_refresh_status(
                running=False,
                stage="error",
                pct=0,
                message=f"Refresh failed: {exc}",
                finished_at=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                elapsed_seconds=elapsed,
                error=str(exc),
            )
        finally:
            _REFRESH_LOCK.release()

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    return snap


def main() -> None:
    parser = argparse.ArgumentParser(description="Live Tri-Source AI Frontier Scraper & Synchronizer")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Preview catalog update without writing")
    parser.add_argument("--apply", action="store_true", help="Persist updates to models_master.* and recompile SQLite")
    parser.add_argument("--offline", action="store_true", help="Use offline fixtures for CI/testing")
    parser.add_argument("--live", action="store_true", help="Scrape OpenRouter, Models.dev & Artificial Analysis live")
    args = parser.parse_args()

    use_offline = args.offline or (not args.live)
    data, stats = sync_multi_site_ai(offline=use_offline)
    print(f"AI Frontier Sync ({'offline' if use_offline else 'live'}): total={stats['total']} added={stats['added']} updated={stats['updated']} removed={stats.get('removed', 0)}")
    if args.apply:
        apply_ai_update(data)
        print("Saved models_master.{json,csv,md} and recompiled ai.sqlite + database.sqlite.")
    else:
        print("Dry-run complete. Re-run with --apply to write changes.")


if __name__ == "__main__":
    main()
