#!/usr/bin/env python3
"""
LyrX Server Entry Point
Run this to start the lyrics server.

Usage:
    python run.py

Or for production:
    uvicorn app.api:app --host 0.0.0.0 --port 8000
"""

import uvicorn
import config


def main():
    """Run the LyrX server."""
    print("=" * 50)
    print("LyrX Lyrics API Server")
    print("=" * 50)
    print(f"Starting server on http://{config.HOST}:{config.PORT}")
    print()
    print("Endpoints:")
    print(f"  POST http://{config.HOST}:{config.PORT}/api/v1/lyrics")
    print(f"  POST http://{config.HOST}:{config.PORT}/api/v1/search")
    print(f"  GET  http://{config.HOST}:{config.PORT}/health")
    print(f"  GET  http://{config.HOST}:{config.PORT}/docs (Swagger UI)")
    print("=" * 50)
    
    uvicorn.run(
        "app.api:app",
        host=config.HOST,
        port=config.PORT,
        reload=config.DEBUG,
        log_level="info"
    )


if __name__ == "__main__":
    main()
