# ToolMap

Interactive 2D/3D visualization of installed tools and their dependency relationships on Linux.

![Python](https://img.shields.io/badge/python-3.9+-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Platform](https://img.shields.io/badge/platform-Linux-lightgrey)

## What it does

ToolMap scans your Linux system for all installed packages (apt, snap, pip, npm, flatpak, pipx) and generates an interactive force-directed graph showing:

- **Tool relationships** - which tools depend on which
- **Risk levels** - critical, high, medium, low (shown by node size)
- **Categories** - color-coded by purpose (Security, Databases, AI, etc.)
- **Impact analysis** - click any tool to see what breaks if you remove it
- **2D and 3D views** - switch between D3.js force graph and Three.js 3D graph

## Install

```bash
pip install toolmap
```

Or install in an isolated environment:
```bash
pipx install toolmap
```

Or run from source:
```bash
git clone https://github.com/toolmap/toolmap.git
cd toolmap
python -m toolmap.cli
```

## Usage

```bash
# Launch interactive visualization (opens browser)
toolmap

# Use a different port
toolmap --port 9000

# Don't auto-open browser
toolmap --no-browser

# Export scan data to JSON
toolmap --export-json tools.json

# Just print summary
toolmap --scan-only
```

## Features

- **Zero dependencies** - uses only Python standard library + CDN-loaded D3.js/Three.js
- **Fast scanning** - scans all package managers in seconds
- **Interactive graph** - drag nodes, zoom, hover for details, click for deep info
- **Search & filter** - filter by category, source, risk level, or search by name
- **Side panel** - click any tool to see its full dependency tree and deletion impact
- **2D/3D toggle** - switch between flat and spatial views
- **Export** - save scan results as JSON for further analysis

## Supported Package Managers

| Manager | What it scans |
|---------|--------------|
| apt/dpkg | System packages (focuses on manually-installed) |
| snap | All snap applications |
| pip | Notable Python packages |
| npm | Global npm packages |
| flatpak | Flatpak applications |
| pipx | pipx-installed tools |

## Security

- Runs entirely locally - no data leaves your machine
- Binds to `127.0.0.1` only (not exposed to network)
- Read-only - never modifies any packages
- MIT licensed - inspect the source freely

## License

MIT
