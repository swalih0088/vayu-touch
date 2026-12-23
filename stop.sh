#!/usr/bin/env bash
# VayuTouch — Instant Stop Script for macOS & Ubuntu/Linux
echo "Stopping VayuTouch..."
pkill -f "VayuTouch.*main\.py" 2>/dev/null || pkill -f "vayu-touch.*main\.py" 2>/dev/null || true
echo "Done! VayuTouch has been stopped."
