import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.services.bulletin_store import clear_all_bulletins, save_bulletins

clear_all_bulletins()

files = [
    ("office tech.pdf", Path("tests/fixtures/bulletins/office-tech.pdf").read_bytes()),
    ("manager 2.pdf", Path("tests/fixtures/bulletins/manager-2.pdf").read_bytes()),
]

saved = save_bulletins(files)
print(json.dumps(saved, indent=2))
