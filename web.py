#!/usr/bin/env python3
"""
LinkedIn Company Post Scraper & Analyzer - Web Interface

This is the main entry point for the web application.
Run with: python web.py
"""

import uvicorn
from src.web_app import app

if __name__ == "__main__":
    print("=" * 60)
    print("🌐 LinkedIn Company Post Scraper & Analyzer - Web Interface")
    print("   Starting FastAPI server...")
    print("=" * 60)
    
    uvicorn.run(
        "src.web_app:app",
        host="0.0.0.0",
        port=5000,
        reload=True,
        log_level="info"
    )