"""Attach versioned workspace navigation to the tested existing Vanguard SPA."""
from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
public = Path(sys.argv[2])
shell = root / "index.html"
html = shell.read_text()
assert html.count("</head>") == 1 and 'id="root"' in html
assert "vanguard-workspaces-v1.js" not in html
for filename in ("vanguard-workspaces-v1.css", "vanguard-workspaces-v1.js"):
    shutil.copyfile(public / filename, root / "assets" / filename)
links = ('<link rel="stylesheet" href="/assets/vanguard-workspaces-v1.css">'
         '<script src="/assets/vanguard-workspaces-v1.js" defer></script>')
shell.write_text(html.replace("</head>", links + "</head>", 1))
