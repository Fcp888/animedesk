"""CLI entry point for AnimeDesk (zero-server cross-OS anime command center)."""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path

from . import __version__
from .scanner import scan_root, summarize_library
from .server import create_server
from .sources import fetch_bangumi_data, save_schedule_cache
from .storage import Store


def _utf8_stdio() -> None:
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")


def _emit(payload: object, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif isinstance(payload, str):
        print(payload)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    _utf8_stdio()
    parser = argparse.ArgumentParser(
        prog="animedesk",
        description="Zero-server cross-OS anime command center.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  animedesk serve                           Start local UI and open browser\n"
            "  animedesk serve --port 8765 --no-browser  Start on fixed port without opening browser\n"
            "  animedesk scan \"D:\\Anime\" --json          Read-only scan folder for gaps and duplicates\n"
            "  animedesk refresh-schedule                Fetch and cache latest bangumi-data schedule"
        ),
    )
    parser.add_argument("--version", action="version", version=f"animedesk {__version__}")
    parser.add_argument("--data-dir", type=Path, default=None, help="Override data directory (default ~/.animedesk).")
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="Start localhost desktop UI server.")
    p_serve.add_argument("--port", type=int, default=0, help="Port on 127.0.0.1 (0 picks a free port).")
    p_serve.add_argument("--no-browser", action="store_true", help="Do not auto-open the browser.")

    p_scan = sub.add_parser("scan", help="Read-only scan a local anime folder.")
    p_scan.add_argument("folder", type=Path, help="Folder to scan.")
    p_scan.add_argument("--json", action="store_true", help="Emit JSON output.")

    p_refresh = sub.add_parser("refresh-schedule", help="Fetch live bangumi-data schedule cache.")
    p_refresh.add_argument("--json", action="store_true")

    p_export = sub.add_parser("export", help="Export token-free JSON backup.")
    p_export.add_argument("output", type=Path, help="Destination JSON file.")

    p_import = sub.add_parser("import", help="Preview or apply a JSON backup.")
    p_import.add_argument("input", type=Path, help="Backup JSON file.")
    p_import.add_argument("--apply", action="store_true", help="Apply changes (default is dry-run preview).")
    p_import.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    cmd = args.command or "serve"
    store = Store(data_dir=args.data_dir, seed_demo=(cmd == "serve"))

    try:
        if cmd == "serve":
            port = getattr(args, "port", 0)
            no_browser = getattr(args, "no_browser", False)
            server, _, url = create_server(store, port=port)
            print(f"AnimeDesk {__version__} listening on {url} (Ctrl+C to stop)", flush=True)
            if not no_browser:
                webbrowser.open(url, new=2)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\nStopped.")
            finally:
                server.server_close()
            return 0

        if cmd == "scan":
            files = scan_root(args.folder, store.list_tracked())
            groups = summarize_library(files)
            if args.json:
                _emit({"scanned": len(files), "groups": groups}, True)
            else:
                print(f"Scanned {len(files)} video file(s) across {len(groups)} series:")
                for g in groups:
                    gap = f"  missing={g['missing_episodes']}" if g["missing_episodes"] else ""
                    dup = f"  dup={g['duplicate_episodes']}" if g["duplicate_episodes"] else ""
                    print(f"  - {g['series_title']} ({g['file_count']} files){gap}{dup}")
            return 0

        if cmd == "refresh-schedule":
            data = fetch_bangumi_data()
            save_schedule_cache(store.schedule_cache_path, data)
            _emit({"source": data["source"], "updated_at": data["updated_at"], "items": len(data["items"])}, args.json)
            return 0

        if cmd == "export":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(store.export_backup(), ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"Exported backup to {args.output}")
            return 0

        if cmd == "import":
            payload = json.loads(args.input.read_text(encoding="utf-8"))
            res = store.import_backup(payload, dry_run=not args.apply)
            _emit(res, args.json)
            return 0

        parser.print_help()
        return 2
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    finally:
        store.close()
