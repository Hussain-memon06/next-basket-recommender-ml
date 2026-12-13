"""Audit local publication candidates without staging, printing data or sending files."""

import json
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = {".venv", "data", "artifacts", "experiment_results", "__pycache__", ".ipynb_checkpoints"}
PERSONAL = {
    "AGENTS.md",
    "01_explore_orders.ipynb",
    "reports/figures/recommendations.png",
    "PROJECT_PROGRESS.md",
    "summary.md",
    "docs/cv.md",
    "docs/learning.md",
    "inspect_workbook.py",
    ".streamlit/secrets.toml",
}
BINARY = {
    ".db",
    ".parquet",
    ".xlsx",
    ".xls",
    ".sqlite",
    ".sqlite3",
    ".joblib",
    ".pkl",
    ".pickle",
    ".key",
    ".p12",
    ".pfx",
    ".pem",
    ".log",
    ".zip",
}
SECRET = re.compile(
    r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|"
    r"(?:gh[pousr]_\w{30,}|github_pat_\w{40,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{28,})|"
    r"(?i:\b(?:postgres(?:ql)?|mysql|https?)://[^/\s:@]+:[^/\s@]+@|"
    r"\b(?:password|basket_token|api_key|access_token|secret_key)\s*[:=]\s*['\"][^\s'\"]{4,}['\"])"
)


def check():
    if (ROOT / ".git").exists():
        names = (
            subprocess.check_output(
                [
                    "git",
                    "--no-optional-locks",
                    "ls-files",
                    "-z",
                    "--cached",
                    "--others",
                    "--exclude-standard",
                ],
                cwd=ROOT,
            )
            .decode("utf8")
            .split("\0")
        )
        candidates = {ROOT / n for n in names if n}
    else:
        # A fresh review archive may be inside an unrelated parent repository.
        candidates = {p for p in ROOT.rglob("*") if p.is_file() or p.is_symlink()}
    errors = []
    links = books = 0
    for p in sorted(candidates):
        rel = p.relative_to(ROOT)
        if (
            PRIVATE.intersection(rel.parts)
            or rel.as_posix() in PERSONAL
            or p.suffix.lower() in BINARY
            or p.name.startswith(".env")
            and p.name != ".env.example"
            or p.suffix.lower() == ".csv"
            and rel.parts[:2] != ("reports", "verified")
            or not p.is_file()
            or p.is_symlink()
        ):
            errors.append(f"Private, missing or unexpected file: {rel}")
            continue
        if rel.parts[:2] == ("reports", "figures") and p.suffix == ".png":
            continue
        if p.stat().st_size > 5_000_000:
            errors.append(f"Review large file: {rel}")
            continue
        try:
            text = p.read_text(encoding="utf8")
        except UnicodeDecodeError:
            errors.append(f"Review binary file: {rel}")
            continue
        if SECRET.search(text):
            errors.append(f"Review possible credential in {rel}")
        if rel.as_posix() == "reports/verified/verification.json" and "illustrations" in json.loads(
            text
        ):
            errors.append("Individual cases must be withheld")
        if p.suffix == ".ipynb":
            books += 1
            notebook = json.loads(text)
            if "widgets" in notebook.get("metadata", {}) or any(
                cell.get("outputs") or cell.get("attachments") for cell in notebook["cells"]
            ):
                errors.append(f"Clear notebook outputs and attachments: {rel}")
        if p.suffix == ".md":
            for href in re.findall(r"\]\(([^)]+)\)", text):
                url = urlsplit(href)
                if url.scheme or not url.path:
                    continue
                target = (p.parent / unquote(url.path)).resolve()
                links += 1
                if target not in candidates and not any(
                    target in item.parents for item in candidates
                ):
                    errors.append(f"Broken or private link in {rel}: {href}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Reviewed {len(candidates)} candidate paths, {books} notebooks, {links} relative links.")


if __name__ == "__main__":
    check()
