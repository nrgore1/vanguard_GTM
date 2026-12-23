"""Apply only reviewed auth changes to Vanguard's pinned production overlay."""
from pathlib import Path
import sys


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError("A production authentication anchor changed; review the overlay")
    return text.replace(before, after, 1)


def segment(content, start, end):
    a = content.index(start)
    return content[a:content.index(end, a)]


def reconcile(installed, source):
    app = installed / "app.py"
    current = app.read_text()
    tracked = (source / "app.py").read_text()
    assert 'app.include_router(founder_router(' in current and 'app.mount("/marketing"' in current
    current = replace_once(current, 'MARKETING_MARKER = "wos-marketing:"',
                           'from .marketing_password import MARKETING_MARKER, account_password_version')
    anchors = [
        ("def signed_in_user(", "def current_user("),
        ('@api.post("/auth/login")', '@api.get("/me")'),
        ('@api.patch("/users/{uid}")', '@api.delete("/users/{uid}")'),
    ]
    for start, end in anchors:
        current = replace_once(current, segment(current, start, end), segment(tracked, start, end))
    app.write_text(current)

    db = installed / "db.py"
    old = '    "users": [("work_scope", "TEXT NOT NULL DEFAULT \'portfolio\'")],'
    new = segment((source / "db.py").read_text(), '    "users": [("work_scope"', '    "tasks":')
    db.write_text(replace_once(db.read_text(), old + "\n", new))

    security = installed / "security.py"
    start, end = "def _session_secret(", "def generate_password("
    content = security.read_text()
    security.write_text(replace_once(content, segment(content, start, end),
                                    segment((source / "security.py").read_text(), start, end)))


if __name__ == "__main__":
    reconcile(Path(sys.argv[1]), Path(sys.argv[2]))
