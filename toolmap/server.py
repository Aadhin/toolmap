"""Lightweight HTTP server to serve the visualization."""

import http.server
import json
import os
import threading
import webbrowser
from functools import partial

from . import scanner


def create_handler(graph_json, html_content):
    """Create a request handler with embedded data."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/" or self.path == "/index.html":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html_content.encode("utf-8"))
            elif self.path == "/data.json":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(json.dumps(graph_json).encode("utf-8"))
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, format, *args):
            pass  # Suppress request logs

    return Handler


def get_html():
    """Return the HTML content for the visualization."""
    html_path = os.path.join(os.path.dirname(__file__), "templates", "index.html")
    with open(html_path, "r") as f:
        return f.read()


def serve(port=8384, no_browser=False):
    """Scan system, start server, and open browser."""
    print("Scanning installed tools...")
    tools = scanner.scan_all()
    print(f"Found {len(tools)} tools across all package managers.")

    graph_json = scanner.tools_to_json(tools)
    print(f"Graph: {len(graph_json['nodes'])} nodes, {len(graph_json['links'])} edges")

    html_content = get_html()
    handler = create_handler(graph_json, html_content)

    server = http.server.HTTPServer(("127.0.0.1", port), handler)
    print(f"\nToolMap running at http://127.0.0.1:{port}")
    print("Press Ctrl+C to stop.\n")

    if not no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping ToolMap server.")
        server.shutdown()
