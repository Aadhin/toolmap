"""AI enrichment module - provider registry pattern with disk cache."""

import json
import os
import subprocess
import urllib.request
import urllib.error
from datetime import datetime

import sys


def _log(msg):
    """Print debug message to stderr."""
    print(f"[ai_enricher] {msg}", file=sys.stderr, flush=True)


CACHE_DIR = os.path.expanduser("~/.cache/toolmap")
CACHE_FILE = os.path.join(CACHE_DIR, "cache.json")
SETTINGS_FILE = os.path.join(CACHE_DIR, "settings.json")

CATEGORIES = [
    "Security & Endpoint Protection", "VPN & Networking",
    "Containerization & Orchestration", "Databases",
    "Development Runtimes", "IDEs & Editors",
    "AI & LLM Tools", "API & Web Tools",
    "Build & Package Tools", "Remote Access",
    "System Administration", "Desktop & Productivity",
    "Media & Utilities", "System Libraries",
]

# Cancel flag for enrich_all
_cancel_enrichment = False


# ===== Provider query/check functions =====

def _get_ollama_models():
    """Fetch list of installed Ollama model names."""
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags")
        resp = urllib.request.urlopen(req, timeout=3)
        data = json.loads(resp.read().decode())
        return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []


def _ollama_available(config):
    """Check if Ollama is running locally."""
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags")
        resp = urllib.request.urlopen(req, timeout=3)
        return resp.status == 200
    except Exception:
        return False


def _ollama_query(prompt, config, max_tokens=2000):
    """Query Ollama locally using the configured model."""
    model = config.get("settings", {}).get("model") or None
    if not model:
        # Auto-detect first available model
        models = _get_ollama_models()
        model = models[0] if models else None
    if not model:
        return "Error: No Ollama model available"
    try:
        data = json.dumps({
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.3, "num_predict": max_tokens}
        }).encode()
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/generate",
            data=data,
            headers={"Content-Type": "application/json"}
        )
        resp = urllib.request.urlopen(req, timeout=120)
        result = json.loads(resp.read().decode())
        return result.get("response", "")
    except Exception as e:
        return f"Error: {e}"


def _gemini_available(config):
    """Check if Gemini is configured (has API key)."""
    return bool(config.get("key"))


def _gemini_query(prompt, config, max_tokens=4000):
    """Query Google Gemini API with retry on 429 rate limit."""
    import time
    api_key = config.get("key")
    if not api_key:
        return "Error: No Gemini API key"
    max_retries = 3
    for attempt in range(max_retries):
        if _cancel_enrichment:
            return "Error: Cancelled"
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
            data = json.dumps({
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.3, "maxOutputTokens": max_tokens}
            }).encode()
            req = urllib.request.Request(
                url, data=data,
                headers={"Content-Type": "application/json"}
            )
            resp = urllib.request.urlopen(req, timeout=60)
            result = json.loads(resp.read().decode())
            text = result["candidates"][0]["content"]["parts"][0]["text"]
            return text
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < max_retries - 1:
                wait = (attempt + 1) * 15  # 15s, 30s backoff
                _log(f"Gemini 429 rate limit, waiting {wait}s (attempt {attempt+1}/{max_retries})")
                for _ in range(wait):
                    if _cancel_enrichment:
                        return "Error: Cancelled"
                    time.sleep(1)
                continue
            return f"Error: HTTP {e.code} - {e.reason}"
        except Exception as e:
            return f"Error: {e}"
    return "Error: Max retries exceeded"


# ===== Provider Registry =====

PROVIDERS = {
    "gemini": {
        "label": "Gemini (Google)",
        "type": "cloud",
        "default_batch_size": 12,
        "needs_key": True,
        "key_placeholder": "AIza...",
        "inter_batch_delay": 5,
        "settings": [],
        "check_available": _gemini_available,
        "query": _gemini_query,
    },
    "ollama": {
        "label": "Ollama (Local)",
        "type": "local",
        "default_batch_size": 1,
        "needs_key": False,
        "inter_batch_delay": 0,
        "settings": [
            {"id": "model", "label": "Model", "type": "select",
             "options_fn": "_get_ollama_models"}
        ],
        "check_available": _ollama_available,
        "query": _ollama_query,
    },
}

# Map options_fn strings to actual functions
_OPTIONS_FN_MAP = {
    "_get_ollama_models": _get_ollama_models,
}


# ===== Settings (generic, v2 format) =====

def load_settings():
    """Load user settings from disk, auto-migrating v1 format."""
    try:
        with open(SETTINGS_FILE, "r") as f:
            settings = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"version": 2, "keys": {}, "provider_settings": {}}

    # Auto-migrate v1 format (flat {"gemini_key": "..."})
    if settings.get("version") != 2:
        old_key = settings.get("gemini_key")
        new_settings = {"version": 2, "keys": {}, "provider_settings": {}}
        if old_key:
            new_settings["keys"]["gemini"] = old_key
        save_settings(new_settings)
        return new_settings

    # Ensure required keys exist
    settings.setdefault("keys", {})
    settings.setdefault("provider_settings", {})
    return settings


def save_settings(settings):
    """Save user settings to disk with restricted permissions (owner-only read/write)."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    settings["version"] = 2
    tmp = SETTINGS_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(settings, f, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, SETTINGS_FILE)


def get_provider_key(pid):
    """Get API key for a provider."""
    return load_settings().get("keys", {}).get(pid)


def set_provider_key(pid, key):
    """Set or delete API key for a provider."""
    settings = load_settings()
    if key:
        settings["keys"][pid] = key
    else:
        settings["keys"].pop(pid, None)
    save_settings(settings)


def get_provider_setting(pid, sid):
    """Get a specific setting for a provider."""
    return load_settings().get("provider_settings", {}).get(pid, {}).get(sid)


def set_provider_setting(pid, sid, val):
    """Set a specific setting for a provider."""
    settings = load_settings()
    settings["provider_settings"].setdefault(pid, {})[sid] = val
    save_settings(settings)


def _build_provider_config(pid):
    """Build config dict for a provider from current settings."""
    settings = load_settings()
    return {
        "key": settings.get("keys", {}).get(pid),
        "settings": settings.get("provider_settings", {}).get(pid, {}),
    }


# ===== Cache =====

def load_cache():
    """Load enrichment cache from disk."""
    try:
        with open(CACHE_FILE, "r") as f:
            data = json.load(f)
            if data.get("version") == 1:
                return data.get("tools", {})
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        pass
    return {}


def save_cache(cache):
    """Save enrichment cache to disk."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    data = {"version": 1, "tools": cache}
    with open(CACHE_FILE, "w") as f:
        json.dump(data, f, indent=2)


# ===== Cancellation =====

def cancel_enrichment():
    """Signal the running enrich_all to stop after the current batch."""
    global _cancel_enrichment
    _cancel_enrichment = True


# ===== Provider resolution =====

def _resolve_provider_order(backend, settings):
    """Resolve ordered list of (pid, config) to try based on backend choice.

    Args:
        backend: "auto", or a specific provider id like "gemini", "ollama"
        settings: full settings dict

    Returns:
        list of (pid, config) tuples
    """
    order = []

    if backend != "auto" and backend in PROVIDERS:
        # Specific provider requested
        config = {
            "key": settings.get("keys", {}).get(backend),
            "settings": settings.get("provider_settings", {}).get(backend, {}),
        }
        order.append((backend, config))
    else:
        # Auto: try cloud providers with keys first, then local providers
        for pid, prov in PROVIDERS.items():
            config = {
                "key": settings.get("keys", {}).get(pid),
                "settings": settings.get("provider_settings", {}).get(pid, {}),
            }
            if prov["check_available"](config):
                order.append((pid, config))
        # Sort: cloud (with key) first, local second
        order.sort(key=lambda x: 0 if PROVIDERS[x[0]]["type"] == "cloud" else 1)

    return order


# ===== Prompt builders =====

def _build_single_prompt(tool, all_tool_names):
    """Build a lightweight prompt for enriching a single tool (ideal for local LLMs)."""
    categories_str = ", ".join(CATEGORIES)
    return f"""You are a Linux system expert. Describe this installed tool:

Tool: {tool['name']} (v{tool['version']}, {tool['source']})

Pick one category from: {categories_str}
Pick risk_level from: critical, high, medium, low

Respond with ONLY a JSON object, no extra text:
{{"{tool['name']}": {{"description": "one line", "category": "exact category from list", "risk_level": "low", "dependencies": [], "use_case": "one line", "related_tools": []}}}}"""


def _build_batch_prompt(tool_list, all_tool_names):
    """Build a batch prompt for multiple tools (ideal for cloud APIs)."""
    tools_str = ", ".join(
        f"{t['name']} ({t['version']}, {t['source']})" for t in tool_list
    )
    categories_str = ", ".join(CATEGORIES)

    return f"""You are a Linux system expert. I have these tools installed on a Linux system.
For each tool, provide: description, category, risk_level, dependencies, use_case.

Tools: {tools_str}

Categories to use: {categories_str}

Risk levels: critical, high, medium, low

Respond with ONLY a JSON object:
{{"tool_name": {{"description": "...", "category": "one of the categories listed", "risk_level": "low/medium/high/critical", "dependencies": ["dep1"], "use_case": "...", "related_tools": ["tool1"]}}, ...}}

IMPORTANT: dependencies must only reference tools from this list: {', '.join(all_tool_names[:200])}"""


# ===== JSON parsing =====

def _parse_json_response(text):
    """Parse JSON from an AI response, stripping markdown fences and fixing truncation."""
    clean = text.strip()
    if clean.startswith("```"):
        clean = clean.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    # Try direct parse first
    try:
        return json.loads(clean)
    except json.JSONDecodeError:
        pass

    # Fix common truncation: missing closing braces
    opens = clean.count("{") - clean.count("}")
    if opens > 0:
        clean = clean.rstrip().rstrip(",") + ("}" * opens)
        try:
            return json.loads(clean)
        except json.JSONDecodeError:
            pass

    # Try to find the last complete JSON object
    start = clean.find("{")
    if start >= 0:
        depth = 0
        last_valid_end = -1
        for i in range(start, len(clean)):
            if clean[i] == "{":
                depth += 1
            elif clean[i] == "}":
                depth -= 1
                if depth == 0:
                    last_valid_end = i + 1
                    break
        if last_valid_end > start:
            try:
                return json.loads(clean[start:last_valid_end])
            except json.JSONDecodeError:
                pass

    raise json.JSONDecodeError("Could not parse JSON from AI response", clean, 0)


# ===== Core query routing =====

def _query_and_parse(prompt, provider_order, max_tokens=4000):
    """Query AI providers in order and parse response. Returns dict or None."""
    if _cancel_enrichment:
        return None

    for pid, config in provider_order:
        if _cancel_enrichment:
            return None

        prov = PROVIDERS[pid]
        result = prov["query"](prompt, config, max_tokens)

        if _cancel_enrichment:
            return None

        if not result.startswith("Error:"):
            try:
                parsed = _parse_json_response(result)
                if isinstance(parsed, dict):
                    for k in parsed:
                        if isinstance(parsed[k], dict):
                            parsed[k]["ai_source"] = pid
                    return parsed
            except (json.JSONDecodeError, KeyError, ValueError) as e:
                _log(f"{pid} JSON parse error: {e}")
                _log(f"Raw response (first 200 chars): {result[:200]}")
        else:
            _log(f"{pid} query error: {result}")

    return None


# ===== Enrichment =====

def enrich_all(tool_list, backend="auto", progress_callback=None,
               batch_size_override=None):
    """Enrich all tools using the provider registry with caching.

    Args:
        tool_list: list of dicts with {name, version, source}
        backend: "auto" or a specific provider id
        progress_callback: optional fn(batch_num, total_batches, results_so_far)
        batch_size_override: override batch size for any backend

    Returns:
        dict mapping tool names to enrichment data
    """
    cache = load_cache()
    all_tool_names = [t["name"] for t in tool_list]

    # Split into cached and uncached
    uncached = [t for t in tool_list if t["name"] not in cache]
    results = {name: cache[name] for name in all_tool_names if name in cache}

    if not uncached:
        if progress_callback:
            progress_callback(0, 0, results)
        return results

    settings = load_settings()
    provider_order = _resolve_provider_order(backend, settings)

    if not provider_order:
        if progress_callback:
            progress_callback(0, 0, results)
        return results

    # Use first provider's defaults for batch size and delay
    primary_pid = provider_order[0][0]
    primary_prov = PROVIDERS[primary_pid]

    if batch_size_override:
        batch_size = batch_size_override
    else:
        batch_size = primary_prov["default_batch_size"]

    inter_batch_delay = primary_prov["inter_batch_delay"]

    batches = [uncached[i:i + batch_size] for i in range(0, len(uncached), batch_size)]
    total_batches = len(batches)

    if progress_callback:
        progress_callback(0, total_batches, results)

    global _cancel_enrichment
    _cancel_enrichment = False

    import time
    for batch_idx, batch in enumerate(batches):
        if _cancel_enrichment:
            break

        # Inter-batch delay (rate limiting)
        if inter_batch_delay > 0 and batch_idx > 0:
            _log(f"{primary_pid} rate limit delay: {inter_batch_delay}s before batch {batch_idx+1}/{total_batches}")
            for _ in range(inter_batch_delay):
                if _cancel_enrichment:
                    break
                time.sleep(1)

        # Use single-tool prompt for batch_size=1, batch prompt otherwise
        if len(batch) == 1:
            prompt = _build_single_prompt(batch[0], all_tool_names)
        else:
            prompt = _build_batch_prompt(batch, all_tool_names)

        batch_result = _query_and_parse(prompt, provider_order,
                                        max_tokens=800 if len(batch) == 1 else 4000)

        # Retry once on failure (but check cancel first)
        if not batch_result and not _cancel_enrichment:
            _log(f"Batch {batch_idx+1} failed, retrying after 10s...")
            for _ in range(10):
                if _cancel_enrichment:
                    break
                time.sleep(1)
            batch_result = _query_and_parse(prompt, provider_order,
                                            max_tokens=800 if len(batch) == 1 else 4000)

        if batch_result:
            now = datetime.now().isoformat()
            for tool_name, data in batch_result.items():
                if not isinstance(data, dict):
                    continue
                data["enriched_at"] = now
                results[tool_name] = data
                cache[tool_name] = data

            save_cache(cache)

        if progress_callback:
            progress_callback(batch_idx + 1, total_batches, results)

    return results


def enrich_tool(tool_name, tool_version="", tool_source="", tool_category="",
                backend="auto"):
    """Get AI-enriched description for a single tool."""
    cache = load_cache()
    if tool_name in cache:
        return cache[tool_name]

    prompt = f"""You are a Linux system expert. Give a brief, factual description of this installed tool/package:

Tool: {tool_name}
Version: {tool_version}
Source: {tool_source}
Category: {tool_category}

Respond with ONLY a JSON object (no markdown, no backticks):
{{"description": "one-line description of what this tool does",
"use_case": "primary use case in 1 sentence",
"related_tools": ["list", "of", "related", "tools"],
"risk_notes": "security/risk notes if any, or empty string",
"latest_version": "latest known version or empty string"}}"""

    settings = load_settings()
    provider_order = _resolve_provider_order(backend, settings)

    for pid, config in provider_order:
        prov = PROVIDERS[pid]
        result = prov["query"](prompt, config)
        try:
            parsed = _parse_json_response(result)
            parsed["ai_source"] = pid
            parsed["enriched_at"] = datetime.now().isoformat()
            cache[tool_name] = parsed
            save_cache(cache)
            return parsed
        except (json.JSONDecodeError, KeyError):
            pass

    return None


def check_ai_status():
    """Check which AI backends are available. Returns generic provider status."""
    settings = load_settings()
    providers = {}

    for pid, prov in PROVIDERS.items():
        config = _build_provider_config(pid)
        p_status = {
            "label": prov["label"],
            "type": prov["type"],
            "available": prov["check_available"](config),
            "needs_key": prov["needs_key"],
            "key_configured": bool(config.get("key")),
            "default_batch_size": prov["default_batch_size"],
            "settings": [],
        }
        if prov.get("key_placeholder"):
            p_status["key_placeholder"] = prov["key_placeholder"]

        # Resolve dynamic settings (e.g., model dropdown options)
        for s in prov.get("settings", []):
            s_copy = dict(s)
            if "options_fn" in s_copy:
                fn = _OPTIONS_FN_MAP.get(s_copy.pop("options_fn"))
                s_copy["options"] = fn() if fn else []
            # Include current value
            s_copy["value"] = config.get("settings", {}).get(s["id"], "")
            p_status["settings"].append(s_copy)

        providers[pid] = p_status

    return {"providers": providers}
