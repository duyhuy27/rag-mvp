#!/bin/bash
# Quick batch ingest for 3 camera repos

set -e

cd "$(dirname "$0")/.."
source .venv/bin/activate

echo "=================================="
echo "🚀 QUICK BATCH INGEST"
echo "=================================="
echo ""

# Repo 1: oh-camerasdk-flutter
echo "📁 [1/3] Ingesting: oh-camerasdk-flutter"
python3 scripts/ingest_local_direct.py \
    "/Users/huangan/VNPTSpace/new/oh-camerasdk-flutter" \
    "camera-flutter" \
    "Flutter SDK for camera integration"

echo ""
echo "✅ Done 1/3"
echo ""

# Repo 2: OHCameraSDK-Android
echo "📁 [2/3] Ingesting: OHCameraSDK-Android"
python3 scripts/ingest_local_direct.py \
    "/Users/huangan/VNPTSpace/new/OHCameraSDK-Android" \
    "camera-android" \
    "Android native camera SDK"

echo ""
echo "✅ Done 2/3"
echo ""

# Repo 3: camera-module-flutter
echo "📁 [3/3] Ingesting: camera-module-flutter"
python3 scripts/ingest_local_direct.py \
    "/Users/huangan/VNPTSpace/new/camera-module-flutter" \
    "camera-module" \
    "Flutter camera module"

echo ""
echo "=================================="
echo "🎉 ALL DONE!"
echo "=================================="
