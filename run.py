#!/usr/bin/env python3
"""Standalone launcher for ToolMap."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from toolmap.cli import main
main()
