"""What the file system of the machine running the tests can do (macOS and Windows differ from Linux)."""
import os
import shutil
import stat
import sys
import tempfile
import unicodedata
from pathlib import Path

POSIX_MODES = os.name != "nt"  # Windows has no 0o600/0o700 permission bits


def distinct_names(a: str, b: str) -> bool:
    """Whether two directory names that differ only in case or Unicode normalisation can exist side by side."""
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / a).mkdir()
        try:
            (Path(t) / b).mkdir()
        except FileExistsError:
            return False
        return True


CASE_SENSITIVE = distinct_names("Vorlesung", "vorlesung")
NFD_DISTINCT = distinct_names("Übung", unicodedata.normalize("NFD", "Übung"))


def rmtree(path) -> None:
    """shutil.rmtree that also removes read-only files (git objects on Windows)."""
    def retry(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    else:
        shutil.rmtree(path, onerror=retry)
