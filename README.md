# ToolMap

**Interactive 1D/2D/3D visualization of every installed tool on your Linux system and how they connect.**

ToolMap scans your machine across six package managers, maps out every dependency relationship, and renders it as an interactive graph you can explore in your browser. Plug in any AI provider — local Ollama or cloud-based Gemini — through a pluggable provider registry to get AI-powered descriptions for every tool.

![Python](https://img.shields.io/badge/python-3.9+-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Platform](https://img.shields.io/badge/platform-Linux-lightgrey)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)

---

## Table of Contents

- [Quick Start](#quick-start)
- [Installation](#installation)
- [Features](#features)
- [Views](#views)
- [Search & Multi-Select](#search--multi-select)
- [AI Enrichment — Provider Registry](#ai-enrichment--provider-registry)
- [Adding a New AI Provider](#adding-a-new-ai-provider)
- [Live Rescan](#live-rescan)
- [CLI Options](#cli-options)
- [Supported Package Managers](#supported-package-managers)
- [Project Structure](#project-structure)
- [Security & Privacy](#security--privacy)
- [License](#license)

---

## Quick Start

```bash
git clone https://github.com/Aadhin/toolmap.git
cd toolmap
python3 -m toolmap.cli
```

That's it. Your browser opens with an interactive map of everything installed on your system.

---

## Installation

### Option 1: Run from source (recommended)

```bash
git clone https://github.com/Aadhin/toolmap.git
cd toolmap
python3 -m toolmap.cli
```

No dependencies to install. Python 3.9+ is the only requirement, and every Linux distro ships with it.

### Option 2: Install via pip

```bash
pip install toolmap
toolmap
```

### Option 3: Install in isolated environment

```bash
pipx install toolmap
toolmap
```

### Option 4: One-liner (no install)

```bash
python3 -c "import urllib.request,zipfile,io,os;r=urllib.request.urlopen('https://github.com/Aadhin/toolmap/archive/main.zip');z=zipfile.ZipFile(io.BytesIO(r.read()));z.extractall('/tmp');os.system('python3 /tmp/toolmap-main/run.py')"
```

---

## Features

### Core

| Feature | Description |
|---------|-------------|
| **Dependency mapping** | Scans apt, snap, pip, npm, flatpak, pipx and maps every `Depends:` relationship |
| **Risk classification** | Every tool rated as Critical / High / Medium / Low based on what breaks if you remove it |
| **Category grouping** | 14 categories: Security, Databases, AI & LLM, Containers, VPN, Remote Access, etc. |
| **Deletion impact** | Click any tool to see exactly which other tools break if you delete it |
| **Multi-select search** | Type to search, select multiple tools, see their combined dependency graph |
| **Filter by anything** | Filter by category, package manager source, or risk level |
| **Dark / Light theme** | Toggle via the settings gear dropdown (dark by default) |
| **Live rescan** | Click the refresh button to rescan your system without restarting |
| **AI enrichment** | Pluggable provider registry — Ollama, Gemini, or add your own |
| **Enrich All** | Batch-enrich all non-apt tools with progress tracking, minimize to background |
| **Stats display** | Live enrichment stats in the toolbar: `enriched/total \| links` |
| **JSON export** | Export the full scan to JSON for scripting or further analysis |
| **Zero dependencies** | Pure Python standard library. Frontend loads D3.js and Three.js from CDN. |

### Keyboard Shortcuts

| Key | Action |
|-----|--------|
| **ESC** | Reset view / minimize enrich progress popup |

---

## Views

### 1D — List View (default)

A flat list of every installed tool, grouped by category.

- Tool names are **colored by category** (e.g., red = security, blue = containers)
- Each row shows: name, version, source, description, risk badge
- Click any tool to open the detail side panel
- When tools are selected via search, non-related tools are dimmed

### 2D — Force-Directed Graph

An interactive D3.js force graph with optimized performance.

- **Drag** nodes to rearrange
- **Scroll** to zoom in/out
- **Click** a node to isolate its connections — unrelated nodes and links fade out, connected node labels appear
- Node **size** = risk level (bigger = more critical)
- Node **color** = category
- White **border** on nodes = manually installed by user (not an auto-dependency)
- Press **ESC** to reset the view

### 3D — Three.js Graph

A full 3D force graph you can orbit around.

- **Left-click drag** to rotate the view
- **Scroll** to zoom
- **Right-click drag** to pan
- **Hover** nodes for tooltip with full details
- **Click** a node to filter the graph to only that node and its direct connections (subgraph isolation)
- Selected node shown in white with larger size; neighbors retain category colors
- Press **ESC** to restore the full graph

---

## Search & Multi-Select

The search bar in the toolbar supports **multi-select**:

1. **Type** to search — a dropdown appears with matching tools
2. **Click** a tool in the dropdown to select it (checkbox toggles on)
3. **Select multiple tools** — each appears as a colored chip below the search bar
4. **All selected tools** and their direct dependencies are highlighted; everything else fades out
5. Click a chip's **x** to deselect
6. Press **ESC** to clear all selections and restore the full view

This works across all three views (1D, 2D, 3D).

---

## AI Enrichment — Provider Registry

ToolMap uses a **pluggable provider registry** for AI enrichment. Each provider is a single dictionary entry in `ai_enricher.py` — adding a new AI backend requires zero changes to the server or frontend.

### Supported Providers

| Provider | Type | Setup | Data Privacy |
|----------|------|-------|-------------|
| **Ollama** | Local LLM | Install Ollama + pull a model | 100% local, nothing leaves your machine |
| **Gemini** | Cloud API | Get a free API key from Google | Only tool name/version/source sent |

### Backend Selection

In the AI Settings panel (gear icon → AI Settings), you can choose:

- **Auto** — tries Ollama first, falls back to Gemini
- **Ollama only** — local models only
- **Gemini only** — cloud API only

### Setting Up Ollama (Recommended)

[Ollama](https://ollama.ai) runs LLMs locally on your machine. Free and private.

```bash
# Install Ollama
curl -fsSL https://ollama.ai/install.sh | sh

# Pull a model (llama3.2 is fast and good for this)
ollama pull llama3.2

# Verify it's running:
curl http://127.0.0.1:11434/api/tags
```

Once running, ToolMap detects it automatically. Select your preferred model from the dropdown in AI Settings.

### Setting Up Gemini API Key

1. Go to [Google AI Studio](https://aistudio.google.com/apikey)
2. Click **"Create API Key"**
3. Copy the key
4. In ToolMap, click the **gear icon** → **AI Settings**
5. Paste your key in the Gemini field and click **Save**

**Free tier**: ~1,500 requests/day for `gemini-2.0-flash`. More than enough since enrichment is cached.

### Using AI Enrichment

**Single tool**: Click any tool → side panel → **Enrich** button

**Batch enrich**: Click **Enrich All** in the toolbar → choose scope (all non-apt tools) → runs in background. You can minimize the progress popup (minimize button or ESC) and continue browsing — a blinking indicator in the toolbar shows it's still running.

The AI provides: description, use case, related tools, risk notes, and latest version.

### Settings Storage

Settings are stored locally at `~/.cache/toolmap/settings.json` using a versioned format (v2) with automatic migration from older formats. Your API keys never leave your machine except when sent to the respective cloud API.

---

## Adding a New AI Provider

The provider registry pattern makes it trivial to add new AI backends. In `ai_enricher.py`, add one entry to the `PROVIDERS` dict:

```python
PROVIDERS = {
    # ... existing providers ...
    "my_provider": {
        "label": "My Provider",
        "type": "cloud",          # "cloud" or "local"
        "default_batch_size": 10,
        "needs_key": True,        # True = requires API key
        "inter_batch_delay": 1.0,
        "settings": [
            {"key": "model", "label": "Model", "type": "select",
             "options_fn": lambda cfg: ["model-a", "model-b"],
             "default": "model-a"}
        ],
        "check_available": lambda cfg: cfg.get("key") is not None,
        "query": _query_my_provider,  # your query function
    },
}
```

Then write a `_query_my_provider(prompt, config, max_tokens)` function that returns the AI response as a string.

**That's it.** Zero changes to `server.py` or the frontend — the UI dynamically renders settings, dropdowns, and backend options from the registry.

---

## Live Rescan

Click the **refresh button** in the toolbar to rescan your system in real-time. This picks up newly installed packages, removed packages, and version changes. The graph re-renders automatically.

---

## CLI Options

```
toolmap [OPTIONS]
```

| Option | Description |
|--------|-------------|
| `--port PORT` | Port for the web server (default: `8384`) |
| `--no-browser` | Start server without auto-opening the browser |
| `--export-json FILE` | Export scan results to a JSON file and exit |
| `--scan-only` | Print a text summary of all tools and exit |
| `--version` | Show version number |

### Examples

```bash
# Launch with default settings (opens browser)
toolmap

# Run on a custom port
toolmap --port 9000

# Run headless (e.g., on a remote server, then access via SSH tunnel)
toolmap --no-browser --port 8384

# Export scan data for use in scripts
toolmap --export-json my-tools.json

# Quick text summary
toolmap --scan-only
```

---

## Supported Package Managers

| Manager | What it scans | Notes |
|---------|--------------|-------|
| **apt / dpkg** | System packages | Focuses on manually-installed packages + their direct dependencies |
| **snap** | Snap applications | All user-facing snaps (skips core/base snaps) |
| **pip** | Python packages | Notable packages (AI SDKs, web frameworks, crypto libs, etc.) |
| **npm** | Global npm packages | Packages installed with `npm install -g` |
| **flatpak** | Flatpak applications | All flatpak apps |
| **pipx** | pipx tools | CLI tools installed via pipx |

Each tool is also checked against **systemd services** to identify which tools are running as background daemons.

---

## Project Structure

```
toolmap/
  pyproject.toml          # Package metadata, pip installable
  run.py                  # Standalone launcher
  launch.sh               # Shell launcher script
  LICENSE                 # MIT
  MANIFEST.in             # Include templates in package
  toolmap/
    __init__.py           # Version
    __main__.py           # python -m toolmap
    cli.py                # CLI argument parsing
    server.py             # HTTP server + generic provider API endpoints
    scanner.py            # System scanner (apt, snap, pip, npm, flatpak, pipx)
    ai_enricher.py        # Provider registry + AI integration
    templates/
      index.html          # Full frontend (D3.js, Three.js, all views)
```

---

## Security & Privacy

- **Local only**: The server binds to `127.0.0.1` (localhost). Never exposed to your network.
- **Read-only**: ToolMap never installs, removes, or modifies any packages. It only reads.
- **No telemetry**: Zero data collection. No analytics. No phone-home.
- **No accounts**: No login, no signup, no cloud.
- **AI is optional**: The graph works fully without any AI backend.
- **Ollama stays local**: If you use Ollama, all AI processing happens on your machine.
- **Gemini is minimal**: If you use Gemini, only tool name/version/source is sent.
- **Keys stored locally**: API keys are stored in `~/.cache/toolmap/settings.json` on your machine only.
- **Open source**: MIT licensed. Read every line of code.

---

## License

MIT — see [LICENSE](LICENSE)

---

Built with Python, D3.js, and Three.js. Zero dependencies required.
