#!/bin/bash
# EcoTrack — Start Backend
echo ""
echo "🌱  Starting EcoTrack Backend..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "   URL:      http://localhost:5000"
echo "   Login:    admin@ecotrack.in / password"
echo "   Database: ecotrack.db (auto-created)"
echo "   Uploads:  ./uploads/"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

cd "$(dirname "$0")"
python3 app.py
