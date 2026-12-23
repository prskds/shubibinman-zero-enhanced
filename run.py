"""Run from a checkout without installing: py run.py [info|tiles|play]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from shubibinman.cli import main

raise SystemExit(main())
