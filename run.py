#!/usr/bin/env python3
"""
LyrX Local Server Entry Point.

Usage:
    python run.py
    python run.py --host 0.0.0.0 --port 8000
"""

from lyrx_server.cli import main

if __name__ == "__main__":
    main()
