"""CLI entry point for ToolMap."""

import argparse
import json
import sys

from . import __version__


def main():
    parser = argparse.ArgumentParser(
        prog="toolmap",
        description="Interactive visualization of installed tools and their dependencies on Linux.",
    )
    parser.add_argument(
        "--version", action="version", version=f"toolmap {__version__}"
    )
    parser.add_argument(
        "--port", type=int, default=8384,
        help="Port to run the web server on (default: 8384)"
    )
    parser.add_argument(
        "--no-browser", action="store_true",
        help="Don't auto-open the browser"
    )
    parser.add_argument(
        "--export-json", type=str, metavar="FILE",
        help="Export scan results to JSON file instead of starting the server"
    )
    parser.add_argument(
        "--scan-only", action="store_true",
        help="Just scan and print summary, don't start server"
    )

    args = parser.parse_args()

    if args.export_json or args.scan_only:
        from . import scanner
        print("Scanning installed tools...")
        tools = scanner.scan_all()
        graph = scanner.tools_to_json(tools)

        if args.export_json:
            with open(args.export_json, "w") as f:
                json.dump(graph, f, indent=2)
            print(f"Exported {len(graph['nodes'])} tools to {args.export_json}")
        else:
            categories = {}
            for node in graph["nodes"]:
                cat = node["category"]
                categories.setdefault(cat, []).append(node["name"])

            print(f"\nFound {len(graph['nodes'])} tools, {len(graph['links'])} dependency links\n")
            for cat in sorted(categories.keys()):
                tools_list = sorted(categories[cat])
                print(f"  {cat} ({len(tools_list)})")
                for t in tools_list:
                    print(f"    - {t}")
                print()
        return

    from .server import serve
    serve(port=args.port, no_browser=args.no_browser)


if __name__ == "__main__":
    main()
