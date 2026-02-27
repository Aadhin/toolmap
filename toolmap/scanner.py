"""System tool scanner - discovers installed packages and their dependency relationships."""

import subprocess
import json
import re
from dataclasses import dataclass, field, asdict


@dataclass
class Tool:
    name: str
    version: str = ""
    source: str = ""  # apt, snap, pip, npm, flatpak, manual
    category: str = ""
    description: str = ""
    dependencies: list = field(default_factory=list)
    reverse_deps: list = field(default_factory=list)
    risk_level: str = "low"  # low, medium, high, critical
    is_manual: bool = False  # user-intentionally installed (not auto-dep)


def _run(cmd, timeout=30):
    """Run a shell command and return stdout, or empty string on failure."""
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=timeout
        )
        return result.stdout.strip()
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return ""


def _classify_category(name, description=""):
    """Classify a package into a functional category based on name and description."""
    desc = (description + " " + name).lower()

    security_kw = ["security", "firewall", "antivirus", "edr", "falcon", "crowdstrike",
                    "rapid7", "apparmor", "selinux", "audit", "intrusion", "threat"]
    vpn_kw = ["vpn", "wireguard", "openvpn", "tailscale", "fortinet", "forticlient", "tunnel", "ngrok"]
    container_kw = ["docker", "container", "containerd", "kubernetes", "kubectl", "k8s",
                     "helm", "lens", "podman", "buildx", "compose"]
    db_kw = ["mysql", "postgres", "redis", "mongo", "sqlite", "database", "mariadb", "memcached"]
    lang_kw = ["python", "node", "java", "golang", "ruby", "rust", "perl", "compiler",
               "gcc", "g++", "clang", "jdk", "jre", "openjdk"]
    ide_kw = ["intellij", "vscode", "code", "eclipse", "pycharm", "webstorm", "idle", "editor"]
    ai_kw = ["anthropic", "openai", "claude", "gpt", "gemini", "aider", "llm", "newelle",
             "generative", "ai-", "ml-", "machine-learn"]
    web_kw = ["curl", "wget", "http", "fastapi", "flask", "django", "nginx", "apache2",
              "postman", "api", "uvicorn"]
    build_kw = ["maven", "gradle", "make", "cmake", "build-essential", "npm", "pip",
                "yarn", "cargo", "wails", "nsis", "setuptools", "wheel", "pkg-config"]
    remote_kw = ["ssh", "rdp", "anydesk", "teamviewer", "termius", "cockpit", "remote",
                 "telnet", "vnc", "teams"]
    sysadmin_kw = ["systemd", "cron", "snap", "flatpak", "apt", "dpkg", "ufw", "lvm",
                   "cloud-init", "fwupd", "grub", "initramfs"]
    desktop_kw = ["firefox", "chrome", "chromium", "opera", "libreoffice", "bitwarden",
                  "ticktick", "notes", "evince", "eog", "caffeine", "baobab", "deja-dup"]
    media_kw = ["vlc", "clementine", "pulse", "alsa", "audio", "video", "media",
                "gstreamer", "ffmpeg", "cups", "print"]

    categories = [
        ("Security & Endpoint Protection", security_kw),
        ("VPN & Networking", vpn_kw),
        ("Containerization & Orchestration", container_kw),
        ("Databases", db_kw),
        ("Development Runtimes", lang_kw),
        ("IDEs & Editors", ide_kw),
        ("AI & LLM Tools", ai_kw),
        ("API & Web Tools", web_kw),
        ("Build & Package Tools", build_kw),
        ("Remote Access", remote_kw),
        ("System Administration", sysadmin_kw),
        ("Desktop & Productivity", desktop_kw),
        ("Media & Utilities", media_kw),
    ]

    for category, keywords in categories:
        for kw in keywords:
            if kw in desc:
                return category

    return "System Libraries"


def _classify_risk(name, category, is_service=False):
    """Classify risk level of a tool."""
    critical = ["python3", "openssl", "libc6", "systemd", "apt", "dpkg", "snapd",
                "apparmor", "networkmanager", "grub", "linux-generic", "initramfs-tools"]
    high = ["falcon-sensor", "forticlient", "openssh-server", "docker-ce", "containerd.io",
            "mysql-server", "mysql-community-server", "postgresql", "redis-server",
            "ufw", "lvm2", "openssl", "ir_agent"]
    medium = ["nodejs", "npm", "pip", "cockpit", "azure-cli", "kubectl", "git",
              "curl", "wget", "openvpn", "tailscale"]

    name_lower = name.lower()
    for t in critical:
        if t in name_lower:
            return "critical"
    for t in high:
        if t in name_lower:
            return "high"
    for t in medium:
        if t in name_lower:
            return "medium"
    if category in ("Security & Endpoint Protection", "Databases"):
        return "high"
    if is_service:
        return "medium"
    return "low"


def scan_apt_packages():
    """Scan apt/dpkg installed packages with dependencies."""
    tools = {}

    # Get manually installed packages (user-intentional)
    manual_raw = _run("apt-mark showmanual 2>/dev/null")
    manual_set = set(manual_raw.splitlines()) if manual_raw else set()

    # Get all installed packages with versions and descriptions
    raw = _run("dpkg-query -W -f='${Package}\\t${Version}\\t${binary:Summary}\\n' 2>/dev/null")
    if not raw:
        return tools

    for line in raw.splitlines():
        parts = line.split("\t", 2)
        if len(parts) < 2:
            continue
        name = parts[0].strip()
        version = parts[1].strip() if len(parts) > 1 else ""
        description = parts[2].strip() if len(parts) > 2 else ""

        # Skip lib* and low-level packages for cleaner graph (keep important ones)
        important_libs = ["libreoffice", "libmysqlclient", "libgtk", "libnss3-tools"]
        if name.startswith("lib") and not any(il in name for il in important_libs):
            continue
        # Skip i386, debug, doc, locale packages
        if any(s in name for s in [":i386", "-dbg", "-doc", "-locale-", "-l10n-", "-help-"]):
            continue

        category = _classify_category(name, description)
        is_manual = name in manual_set

        tool = Tool(
            name=name,
            version=version,
            source="apt",
            category=category,
            description=description,
            risk_level=_classify_risk(name, category),
            is_manual=is_manual,
        )
        tools[name] = tool

    # Get dependencies for manually installed packages (to keep graph manageable)
    for pkg_name in list(manual_set & set(tools.keys()))[:200]:
        dep_raw = _run(f"apt-cache depends {pkg_name} 2>/dev/null")
        if dep_raw:
            for line in dep_raw.splitlines():
                line = line.strip()
                if line.startswith("Depends:") or line.startswith("PreDepends:"):
                    dep = line.split(":", 1)[1].strip().strip("<>")
                    if dep in tools:
                        tools[pkg_name].dependencies.append(dep)
                        tools[dep].reverse_deps.append(pkg_name)

    return tools


def scan_snap_packages():
    """Scan snap installed packages."""
    tools = {}
    raw = _run("snap list 2>/dev/null")
    if not raw:
        return tools

    for line in raw.splitlines()[1:]:  # skip header
        parts = line.split()
        if len(parts) < 2:
            continue
        name = parts[0]
        version = parts[1]
        # Skip core/base snaps
        if name in ("bare", "core", "core18", "core20", "core22", "core24",
                     "snapd", "gnome-3-28-1804", "gnome-42-2204", "gnome-46-2404",
                     "gtk-common-themes", "mesa-2404", "mesa-core22", "chromium-ffmpeg"):
            continue

        category = _classify_category(name)
        tool = Tool(
            name=name,
            version=version,
            source="snap",
            category=category,
            description=f"Snap package: {name}",
            risk_level=_classify_risk(name, category),
            is_manual=True,
        )
        # All snaps depend on snapd
        tool.dependencies.append("snapd")
        tools[name] = tool

    return tools


def scan_pip_packages():
    """Scan pip installed packages (user-installed, not system)."""
    tools = {}
    raw = _run("pip3 list --format=json 2>/dev/null")
    if not raw:
        return tools

    try:
        packages = json.loads(raw)
    except json.JSONDecodeError:
        return tools

    # Only include notable packages (skip low-level deps)
    notable = {
        "anthropic", "openai", "google-generativeai", "fastapi", "flask",
        "uvicorn", "starlette", "pydantic", "httpx", "requests", "cryptography",
        "paramiko", "pycryptodome", "bcrypt", "networkx", "pillow", "psutil",
        "PyYAML", "rich", "tqdm", "click", "Jinja2", "aider-chat",
        "google-api-python-client", "grpcio", "protobuf", "pydantic-settings",
        "python-dotenv", "python-multipart",
    }

    for pkg in packages:
        name = pkg["name"]
        if name not in notable:
            continue
        version = pkg["version"]
        category = _classify_category(name)
        tool = Tool(
            name=name,
            version=version,
            source="pip",
            category=category,
            description=f"Python package: {name}",
            risk_level=_classify_risk(name, category),
            is_manual=True,
        )
        tool.dependencies.append("python3")
        tool.dependencies.append("pip")
        tools[name] = tool

    # Add known pip dependency relationships
    pip_deps = {
        "fastapi": ["starlette", "pydantic"],
        "starlette": ["anyio"],
        "uvicorn": ["click"],
        "flask": ["Jinja2", "click"],
        "httpx": ["anyio"],
        "anthropic": ["httpx", "pydantic"],
        "openai": ["httpx", "pydantic"],
        "paramiko": ["cryptography", "bcrypt", "PyNaCl"],
    }
    for pkg, deps in pip_deps.items():
        if pkg in tools:
            for dep in deps:
                if dep in tools:
                    tools[pkg].dependencies.append(dep)
                    tools[dep].reverse_deps.append(pkg)

    return tools


def scan_npm_packages():
    """Scan globally installed npm packages."""
    tools = {}
    raw = _run("npm list -g --depth=0 --json 2>/dev/null")
    if not raw:
        return tools

    try:
        data = json.loads(raw)
        deps = data.get("dependencies", {})
    except json.JSONDecodeError:
        return tools

    for name, info in deps.items():
        if name == "npm":
            continue
        version = info.get("version", "")
        category = _classify_category(name)
        tool = Tool(
            name=name,
            version=version,
            source="npm",
            category=category,
            description=f"npm global package: {name}",
            risk_level=_classify_risk(name, category),
            is_manual=True,
        )
        tool.dependencies.append("nodejs")
        tool.dependencies.append("npm")
        tools[name] = tool

    return tools


def scan_flatpak_packages():
    """Scan flatpak installed apps."""
    tools = {}
    raw = _run("flatpak list --app --columns=name,application,version 2>/dev/null")
    if not raw:
        return tools

    for line in raw.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        name = parts[0].strip()
        app_id = parts[1].strip() if len(parts) > 1 else ""
        version = parts[2].strip() if len(parts) > 2 else ""

        category = _classify_category(name)
        tool = Tool(
            name=name,
            version=version,
            source="flatpak",
            category=category,
            description=f"Flatpak app: {app_id}",
            risk_level=_classify_risk(name, category),
            is_manual=True,
        )
        tool.dependencies.append("flatpak")
        tools[name] = tool

    return tools


def scan_pipx_packages():
    """Scan pipx installed packages."""
    tools = {}
    raw = _run("pipx list --short 2>/dev/null")
    if not raw:
        return tools

    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        name = parts[0]
        version = parts[1]
        category = _classify_category(name)
        tool = Tool(
            name=name,
            version=version,
            source="pipx",
            category=category,
            description=f"pipx package: {name}",
            risk_level=_classify_risk(name, category),
            is_manual=True,
        )
        tool.dependencies.append("python3")
        tool.dependencies.append("pipx")
        tools[name] = tool

    return tools


def scan_services():
    """Identify which tools are running as services."""
    raw = _run("systemctl list-unit-files --state=enabled --type=service --no-pager 2>/dev/null")
    services = set()
    if raw:
        for line in raw.splitlines():
            parts = line.split()
            if parts and parts[0].endswith(".service"):
                services.add(parts[0].replace(".service", ""))
    return services


def scan_all():
    """Run all scanners and merge results into a single tool map."""
    all_tools = {}

    # Scan all sources
    apt_tools = scan_apt_packages()
    snap_tools = scan_snap_packages()
    pip_tools = scan_pip_packages()
    npm_tools = scan_npm_packages()
    flatpak_tools = scan_flatpak_packages()
    pipx_tools = scan_pipx_packages()
    services = scan_services()

    # Merge (later sources override for duplicates)
    all_tools.update(apt_tools)
    all_tools.update(snap_tools)
    all_tools.update(pip_tools)
    all_tools.update(npm_tools)
    all_tools.update(flatpak_tools)
    all_tools.update(pipx_tools)

    # Mark services
    for name, tool in all_tools.items():
        if name in services or name.replace("-", "") in services:
            if tool.risk_level == "low":
                tool.risk_level = "medium"

    # Filter: for apt packages, only keep manually installed + their direct deps
    # This dramatically reduces noise
    manual_apt = {n for n, t in all_tools.items() if t.source == "apt" and t.is_manual}
    dep_of_manual = set()
    for name in manual_apt:
        tool = all_tools[name]
        dep_of_manual.update(tool.dependencies)

    keep = set()
    for name, tool in all_tools.items():
        if tool.source != "apt":
            keep.add(name)
        elif tool.is_manual:
            keep.add(name)
        elif name in dep_of_manual:
            keep.add(name)
        elif tool.risk_level in ("high", "critical"):
            keep.add(name)

    filtered = {n: all_tools[n] for n in keep if n in all_tools}

    return filtered


def tools_to_json(tools):
    """Convert tools dict to JSON-serializable format for the frontend."""
    nodes = []
    links = []
    seen_links = set()

    for name, tool in tools.items():
        node = {
            "id": name,
            "name": name,
            "version": tool.version,
            "source": tool.source,
            "category": tool.category,
            "description": tool.description,
            "risk_level": tool.risk_level,
            "is_manual": tool.is_manual,
            "dep_count": len(tool.dependencies),
            "rdep_count": len(tool.reverse_deps),
        }
        nodes.append(node)

        for dep in tool.dependencies:
            if dep in tools:
                link_key = f"{name}->{dep}"
                if link_key not in seen_links:
                    links.append({"source": name, "target": dep})
                    seen_links.add(link_key)

    return {"nodes": nodes, "links": links}
