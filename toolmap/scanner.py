"""System tool scanner - discovers installed packages across package managers."""

import subprocess
from dataclasses import dataclass, field


@dataclass
class Tool:
    name: str
    version: str = ""
    source: str = ""
    category: str = ""
    description: str = ""
    dependencies: list = field(default_factory=list)
    reverse_deps: list = field(default_factory=list)
    risk_level: str = "low"
    is_manual: bool = False
    use_case: str = ""
    related_tools: list = field(default_factory=list)
    ai_source: str = ""


def _run(cmd):
    """Run a shell command and return stdout lines, or empty list on failure."""
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=15
        )
        if result.returncode == 0:
            return result.stdout.strip().splitlines()
    except Exception:
        pass
    return []


def _scan_apt():
    """Scan apt/dpkg installed packages."""
    tools = []
    lines = _run("dpkg-query -W -f='${Package}\\t${Version}\\n' 2>/dev/null")
    for line in lines:
        parts = line.split("\t", 1)
        if len(parts) == 2:
            name, version = parts
            tools.append({"name": name.strip(), "version": version.strip(), "source": "apt"})
    return tools


def _scan_snap():
    """Scan snap packages."""
    tools = []
    lines = _run("snap list 2>/dev/null")
    for line in lines[1:]:  # skip header
        parts = line.split()
        if len(parts) >= 2:
            name, version = parts[0], parts[1]
            if name == "Name":
                continue
            tools.append({"name": name, "version": version, "source": "snap"})
    return tools


def _scan_pip():
    """Scan pip packages."""
    tools = []
    lines = _run("pip list --format=columns 2>/dev/null || pip3 list --format=columns 2>/dev/null")
    for line in lines[2:]:  # skip header + separator
        parts = line.split()
        if len(parts) >= 2:
            tools.append({"name": parts[0], "version": parts[1], "source": "pip"})
    return tools


def _scan_npm():
    """Scan globally installed npm packages."""
    tools = []
    lines = _run("npm list -g --depth=0 2>/dev/null")
    for line in lines[1:]:  # skip first line (path)
        line = line.strip()
        if not line or line.startswith("(empty)"):
            continue
        # Format: `-- package@version
        clean = line.lstrip("+`-─├└│ ").strip()
        if "@" in clean:
            at_idx = clean.rfind("@")
            name = clean[:at_idx]
            version = clean[at_idx + 1:]
            if name:
                tools.append({"name": name, "version": version, "source": "npm"})
    return tools


def _scan_flatpak():
    """Scan flatpak applications."""
    tools = []
    lines = _run("flatpak list --app --columns=application,version 2>/dev/null")
    for line in lines:
        parts = line.split("\t")
        if len(parts) >= 1:
            name = parts[0].strip()
            version = parts[1].strip() if len(parts) >= 2 else ""
            if name:
                tools.append({"name": name, "version": version, "source": "flatpak"})
    return tools


def _scan_pipx():
    """Scan pipx installed packages."""
    tools = []
    lines = _run("pipx list --short 2>/dev/null")
    for line in lines:
        parts = line.strip().split()
        if len(parts) >= 2:
            tools.append({"name": parts[0], "version": parts[1], "source": "pipx"})
        elif len(parts) == 1 and parts[0]:
            tools.append({"name": parts[0], "version": "", "source": "pipx"})
    return tools


def scan_all():
    """Scan all package managers and return a dict of Tool objects keyed by name.

    Returns lightweight scan data: name, version, source only.
    Category, risk, dependencies are left as defaults (for AI enrichment).
    """
    tools = {}
    scanners = [_scan_apt, _scan_snap, _scan_pip, _scan_npm, _scan_flatpak, _scan_pipx]

    for scanner_fn in scanners:
        for item in scanner_fn():
            name = item["name"]
            # If tool already found from another source, keep the first one
            if name not in tools:
                tools[name] = Tool(
                    name=name,
                    version=item["version"],
                    source=item["source"],
                )

    return tools


def tools_to_json(tools):
    """Convert tools dict to JSON-serializable format for the frontend."""
    nodes = []
    links = []

    for name, tool in tools.items():
        node = {
            "id": name,
            "name": name,
            "version": tool.version,
            "source": tool.source,
            "category": tool.category or "Unenriched",
            "description": tool.description,
            "risk_level": tool.risk_level,
            "is_manual": tool.is_manual,
            "dep_count": len(tool.dependencies),
            "rdep_count": len(tool.reverse_deps),
        }
        nodes.append(node)

        for dep in tool.dependencies:
            if dep in tools:
                links.append({"source": name, "target": dep})

    return {"nodes": nodes, "links": links}
