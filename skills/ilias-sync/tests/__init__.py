import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

# Never start the real background PDF-to-Markdown conversion in tests
os.environ.setdefault("ISYNC_NO_MD_CONVERT", "1")
os.environ.setdefault("ISYNC_NO_NEU_SORT", "1")  # end-to-end tests check _neu itself; sorting rules are unit-tested in test_neu_sort
os.environ.setdefault("ISYNC_RETRY_DELAY_S", "0")  # no waiting between fetch retries
os.environ.setdefault("STUDY_NOTES_LANG", os.environ.get("T_LANG", "zh"))  # existing assertions check the Chinese messages
