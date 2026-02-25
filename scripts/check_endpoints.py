#!/usr/bin/env python3
"""Check that new endpoints are registered."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.main import create_app

app = create_app()
print("✅ FastAPI app created successfully")
print(f"  - Total routes: {len(app.routes)}")
print("\n📋 Review/MR endpoints:")
routes = [r for r in app.routes if hasattr(r, 'path') and ('review' in r.path.lower() or 'mr' in r.path.lower())]
for r in sorted(routes, key=lambda x: x.path):
    methods = ', '.join([m for m in r.methods if m != 'HEAD']) if hasattr(r, 'methods') else 'N/A'
    print(f"  • {r.path} [{methods}]")

print("\n📋 Chat endpoints:")
chat_routes = [r for r in app.routes if hasattr(r, 'path') and 'chat' in r.path.lower()]
for r in sorted(chat_routes, key=lambda x: x.path):
    methods = ', '.join([m for m in r.methods if m != 'HEAD']) if hasattr(r, 'methods') else 'N/A'
    print(f"  • {r.path} [{methods}]")
