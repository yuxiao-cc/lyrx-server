"""
Local CLI Entrypoint for LyrX Server.
Defaults to 127.0.0.1:8000; pass --host 0.0.0.0 to expose on LAN.
"""

import argparse
import os

import uvicorn

from lyrx import LyrxSettings


def build_parser() -> argparse.ArgumentParser:
    defaults = LyrxSettings.from_env()
    parser = argparse.ArgumentParser(description="Run local LyrX lyrics API server")
    parser.add_argument("--host", default=defaults.host, help=f"Bind host (default: {defaults.host})")
    parser.add_argument("--port", type=int, default=defaults.port, help=f"Bind port (default: {defaults.port})")
    parser.add_argument("--reload", action="store_true", default=defaults.debug, help="Enable auto-reload")
    parser.add_argument(
        "--cache-db",
        default=defaults.cache_db_path or "",
        help="SQLite cache file path (default: .lyrx_cache.db)",
    )
    parser.add_argument(
        "--no-disk-cache",
        action="store_true",
        help="Disable SQLite persistence and use memory TTLCache only",
    )
    return parser


def main(argv=None) -> None:
    args = build_parser().parse_args(argv)
    if args.no_disk_cache:
        os.environ["LYRX_CACHE_DB_PATH"] = ""
    elif args.cache_db:
        os.environ["LYRX_CACHE_DB_PATH"] = args.cache_db

    print("=" * 50)
    print("LyrX Local Lyrics Server v2.0")
    print("=" * 50)
    print(f"Listening on http://{args.host}:{args.port}")
    print(f"  UI:     http://{args.host}:{args.port}/")
    print(f"  Docs:   http://{args.host}:{args.port}/docs")
    print(f"  Health: http://{args.host}:{args.port}/health")
    print("=" * 50)

    uvicorn.run(
        "lyrx_server.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
