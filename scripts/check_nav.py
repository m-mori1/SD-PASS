from pathlib import Path
import json


text = Path("templates/base.html").read_text(encoding="utf-8")
nav_lines = text.splitlines()[11:20]
data = [[hex(ord(ch)) for ch in line if ch not in " <>/\\\"{}="] for line in nav_lines]
print(json.dumps(data, ensure_ascii=False))
