"""Put the website online: copies site/ to the gh-pages branch, which GitHub Pages serves.

    python -m dewpe.web.export   # only if the data changed
    python scripts/deploy.py
"""

import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


def git(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def main() -> None:
    if not (SITE / "data" / "index.json").exists():
        raise SystemExit("site/data is missing. Run: python -m dewpe.web.export")
    remote = git("remote", "get-url", "origin")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        out = Path(tmp) / "site"
        shutil.copytree(SITE, out)
        (out / ".nojekyll").touch()
        git("init", "-q", "-b", "gh-pages", cwd=out)
        git("config", "user.name", git("config", "user.name"), cwd=out)
        git("config", "user.email", git("config", "user.email"), cwd=out)
        git("-c", "core.autocrlf=false", "add", "-A", cwd=out)
        git("commit", "-q", "-m", f"Site {date.today().isoformat()}", cwd=out)
        # gh-pages only ever holds built files, so replacing it is fine
        # the default buffer is too small to send this many files in one go
        git("-c", "http.postBuffer=268435456", "push", "--force", remote, "gh-pages", cwd=out)
    print("Pushed. GitHub Pages takes a minute or two to update.")


if __name__ == "__main__":
    main()
