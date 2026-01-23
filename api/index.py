"""
Vercel Serverless Entry Point
"""
from app.api import app

# Vercel expects a variable named 'app' or 'handler'
# FastAPI app is ASGI compatible
