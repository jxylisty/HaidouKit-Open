from pathlib import Path


FORBIDDEN = [
    "box." + "hexdata.com.cn",
    "Hex" + "Box",
    "hex" + "box",
    "ARAM" + "Assistant",
    "CryptUnprotect" + "Data",
    "account-v1." + "dpapi",
    "E:\\Haidou" + "Kit",
    "E:\\Hex" + "Box_RE",
    "device" + "Credential",
]

SKIP_DIRS = {".git", "__pycache__", "build", "dist", ".pytest_cache"}
TEXT_EXTS = {".py", ".pyw", ".js", ".html", ".css", ".md", ".bat", ".txt"}


def test_open_source_repo_has_zero_private_references():
    root = Path(__file__).resolve().parent
    hits = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name == "test_purity_audit.py" or path.suffix.lower() not in TEXT_EXTS:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for token in FORBIDDEN:
            if token in text:
                hits.append(f"{path.relative_to(root)} contains {token!r}")
    assert hits == []
