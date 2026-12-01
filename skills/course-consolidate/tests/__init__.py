import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
os.environ.setdefault("STUDY_NOTES_LANG", os.environ.get("T_LANG", "zh"))  # existing assertions check the Chinese messages
