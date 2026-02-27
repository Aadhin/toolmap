"""Lightweight HTTP server to serve the visualization."""

import http.server
import json
import os
import threading
import webbrowser

from . import scanner
from . import ai_enricher


# Shared state
_graph_data = None
_tools = {}  # raw Tool objects from scanner
_html_path = None

# Background enrichment
_enrich_thread = None
_enrich_status = {
    "running": False,
    "batch_current": 0,
    "batch_total": 0,
    "enriched_count": 0,
    "total_tools": 0,
    "done": False,
    "error": None,
}


def _rescan():
    """Rescan the system, merge cached enrichment, and update graph data."""
    global _graph_data, _tools
    _tools = scanner.scan_all()

    # Merge cached enrichment data
    cache = ai_enricher.load_cache()
    for name, tool in _tools.items():
        if name in cache:
            enrichment = cache[name]
            tool.category = enrichment.get("category", "")
            tool.description = enrichment.get("description", "")
            tool.risk_level = enrichment.get("risk_level", "low")
            tool.use_case = enrichment.get("use_case", "")
            tool.ai_source = enrichment.get("ai_source", "")
            deps = enrichment.get("dependencies", [])
            tool.dependencies = [d for d in deps if d in _tools]
            tool.related_tools = enrichment.get("related_tools", [])

    _rebuild_reverse_deps()
    _graph_data = scanner.tools_to_json(_tools)
    return _graph_data


def _rebuild_reverse_deps():
    """Rebuild reverse dependency lists for all tools."""
    for name, tool in _tools.items():
        tool.reverse_deps = []
    for name, tool in _tools.items():
        for dep in tool.dependencies:
            if dep in _tools:
                _tools[dep].reverse_deps.append(name)


def _apply_enrichment(enrichment_results):
    """Apply enrichment results to current tools and rebuild graph data."""
    global _graph_data
    for name, data in enrichment_results.items():
        if name in _tools:
            tool = _tools[name]
            tool.category = data.get("category", tool.category)
            tool.description = data.get("description", tool.description)
            tool.risk_level = data.get("risk_level", tool.risk_level)
            tool.use_case = data.get("use_case", "")
            tool.ai_source = data.get("ai_source", "")
            deps = data.get("dependencies", [])
            tool.dependencies = [d for d in deps if d in _tools]
            tool.related_tools = data.get("related_tools", [])

    _rebuild_reverse_deps()
    _graph_data = scanner.tools_to_json(_tools)
    return _graph_data


def _enrich_background(tool_list, backend, batch_size=None):
    """Run enrichment in a background thread with progress tracking."""
    global _enrich_status
    try:
        _enrich_status["running"] = True
        _enrich_status["done"] = False
        _enrich_status["error"] = None
        _enrich_status["total_tools"] = len(tool_list)
        _enrich_status["enriched_count"] = 0
        _enrich_status["batch_current"] = 0
        _enrich_status["batch_total"] = 0
        _enrich_status["last_tool"] = ""

        def progress_cb(batch_num, total_batches, results_so_far):
            _enrich_status["batch_current"] = batch_num
            _enrich_status["batch_total"] = total_batches
            _enrich_status["enriched_count"] = len(results_so_far)
            if results_so_far:
                _enrich_status["last_tool"] = list(results_so_far.keys())[-1]
            _apply_enrichment(results_so_far)

        results = ai_enricher.enrich_all(tool_list, backend=backend,
                                         progress_callback=progress_cb,
                                         batch_size_override=batch_size)
        _apply_enrichment(results)
        _enrich_status["enriched_count"] = len(results)
        _enrich_status["done"] = True
    except Exception as e:
        _enrich_status["error"] = str(e)
        _enrich_status["done"] = True
    finally:
        _enrich_status["running"] = False


class ToolMapHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            with open(_html_path, "r") as f:
                content = f.read()
            self._respond(200, "text/html", content)
        elif self.path == "/data.json":
            self._respond(200, "application/json", json.dumps(_graph_data))
        elif self.path == "/api/ai-status":
            status = ai_enricher.check_ai_status()
            self._respond(200, "application/json", json.dumps(status))
        elif self.path == "/api/enrich-status":
            self._respond(200, "application/json", json.dumps(_enrich_status))
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode() if content_length else ""

        if self.path == "/api/rescan":
            data = _rescan()
            self._respond(200, "application/json", json.dumps(data))

        elif self.path == "/api/enrich":
            try:
                req = json.loads(body)
                tool_name = req.get("name", "")
                result = ai_enricher.enrich_tool(
                    tool_name,
                    req.get("version", ""),
                    req.get("source", ""),
                    req.get("category", ""),
                )
                if result:
                    _apply_enrichment({tool_name: result})
                self._respond(200, "application/json",
                              json.dumps(result or {"error": "No AI backend available"}))
            except Exception as e:
                self._respond(500, "application/json", json.dumps({"error": str(e)}))

        elif self.path == "/api/enrich-all":
            if _enrich_status["running"]:
                self._respond(200, "application/json",
                              json.dumps({"already_running": True, **_enrich_status}))
                return
            try:
                req = json.loads(body) if body else {}
                source_filter = req.get("source", None)
                backend = req.get("backend", "auto")

                # Validate that requested backend is available
                if backend != "auto" and backend in ai_enricher.PROVIDERS:
                    prov = ai_enricher.PROVIDERS[backend]
                    config = ai_enricher._build_provider_config(backend)
                    if prov["needs_key"] and not config.get("key"):
                        self._respond(400, "application/json",
                                      json.dumps({"error": f"No API key configured for {prov['label']}. Set one in AI Settings."}))
                        return

                # Check that at least one provider is available
                settings = ai_enricher.load_settings()
                provider_order = ai_enricher._resolve_provider_order(backend, settings)
                if not provider_order:
                    self._respond(400, "application/json",
                                  json.dumps({"error": "No AI backend available. Set an API key or start a local provider."}))
                    return

                # Build tool list - optionally filter out apt libs
                tool_list = []
                for t in _tools.values():
                    if source_filter == "non-apt" and t.source == "apt":
                        continue
                    tool_list.append({"name": t.name, "version": t.version, "source": t.source})

                batch_size = req.get("batch_size", None)
                if batch_size is not None:
                    batch_size = max(1, min(int(batch_size), 15))

                global _enrich_thread
                _enrich_thread = threading.Thread(
                    target=_enrich_background,
                    args=(tool_list, backend, batch_size),
                    daemon=True,
                )
                _enrich_thread.start()

                self._respond(200, "application/json", json.dumps({
                    "started": True,
                    "tool_count": len(tool_list),
                }))
            except Exception as e:
                self._respond(500, "application/json", json.dumps({"error": str(e)}))

        elif self.path == "/api/enrich-cancel":
            req = json.loads(body) if body else {}
            force = req.get("force", False)
            ai_enricher.cancel_enrichment()
            if force:
                _enrich_status["running"] = False
                _enrich_status["done"] = True
                _enrich_status["error"] = "Force stopped by user"
            self._respond(200, "application/json", json.dumps({"ok": True, "force": force}))

        elif self.path == "/api/provider-key":
            try:
                req = json.loads(body)
                provider = req.get("provider", "")
                key = req.get("key", "").strip() or None
                if provider not in ai_enricher.PROVIDERS:
                    self._respond(400, "application/json",
                                  json.dumps({"error": f"Unknown provider: {provider}"}))
                    return
                ai_enricher.set_provider_key(provider, key)
                self._respond(200, "application/json",
                              json.dumps({"ok": True, "configured": bool(key)}))
            except Exception as e:
                self._respond(500, "application/json", json.dumps({"error": str(e)}))

        elif self.path == "/api/provider-setting":
            try:
                req = json.loads(body)
                provider = req.get("provider", "")
                setting = req.get("setting", "")
                value = req.get("value", "")
                if provider not in ai_enricher.PROVIDERS:
                    self._respond(400, "application/json",
                                  json.dumps({"error": f"Unknown provider: {provider}"}))
                    return
                ai_enricher.set_provider_setting(provider, setting, value)
                self._respond(200, "application/json",
                              json.dumps({"ok": True, "provider": provider, "setting": setting, "value": value}))
            except Exception as e:
                self._respond(500, "application/json", json.dumps({"error": str(e)}))

        # Keep old endpoints for backwards compatibility during transition
        elif self.path == "/api/set-gemini-key":
            try:
                req = json.loads(body)
                key = req.get("key", "").strip() or None
                ai_enricher.set_provider_key("gemini", key)
                self._respond(200, "application/json",
                              json.dumps({"ok": True, "configured": bool(key)}))
            except Exception as e:
                self._respond(500, "application/json", json.dumps({"error": str(e)}))

        elif self.path == "/api/set-ollama-model":
            try:
                req = json.loads(body)
                model = req.get("model", "").strip()
                if model:
                    ai_enricher.set_provider_setting("ollama", "model", model)
                    self._respond(200, "application/json",
                                  json.dumps({"ok": True, "model": model}))
                else:
                    self._respond(400, "application/json",
                                  json.dumps({"error": "No model specified"}))
            except Exception as e:
                self._respond(500, "application/json", json.dumps({"error": str(e)}))

        else:
            self.send_response(404)
            self.end_headers()

    def _respond(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, format, *args):
        pass


def serve(port=8384, no_browser=False):
    """Scan system, start server, and open browser."""
    global _graph_data, _html_path

    _html_path = os.path.join(os.path.dirname(__file__), "templates", "index.html")

    # Trigger settings migration on startup
    ai_enricher.load_settings()

    print("Scanning installed tools...")
    _rescan()
    node_count = len(_graph_data["nodes"])
    link_count = len(_graph_data["links"])

    # Count enriched vs unenriched
    enriched = sum(1 for n in _graph_data["nodes"] if n["category"] != "Unenriched")
    non_apt = sum(1 for t in _tools.values() if t.source != "apt")
    apt_count = sum(1 for t in _tools.values() if t.source == "apt")
    print(f"Found {node_count} tools ({apt_count} apt, {non_apt} other), {link_count} dependency links.")
    if enriched:
        print(f"  {enriched} enriched from cache, {node_count - enriched} unenriched.")
    else:
        print("  No cached enrichment data. Use 'Enrich All' in the UI.")

    # Check AI status from provider registry
    ai_status = ai_enricher.check_ai_status()
    for pid, pinfo in ai_status["providers"].items():
        if pinfo["available"]:
            if pinfo["type"] == "local":
                models = [s.get("value", "") for s in pinfo.get("settings", []) if s.get("id") == "model"]
                model_str = models[0] if models and models[0] else "auto-detect"
                print(f"{pinfo['label']} detected (model: {model_str})")
            else:
                print(f"{pinfo['label']}: key configured")
        else:
            if pinfo["needs_key"] and not pinfo["key_configured"]:
                print(f"{pinfo['label']}: no key set")
            elif pinfo["type"] == "local":
                print(f"{pinfo['label']}: not detected")

    # Use ThreadingHTTPServer so requests don't block each other
    class ThreadedServer(http.server.ThreadingHTTPServer):
        pass

    for try_port in [port] + list(range(port + 1, port + 20)):
        try:
            server = ThreadedServer(("127.0.0.1", try_port), ToolMapHandler)
            break
        except OSError:
            continue
    else:
        print(f"Error: Could not find a free port near {port}")
        return

    if try_port != port:
        print(f"Port {port} was busy, using {try_port} instead.")
    print(f"\nToolMap running at http://127.0.0.1:{try_port}")
    print("Press Ctrl+C to stop.\n")
    port = try_port

    if not no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ToolMap server.")
        server.shutdown()
