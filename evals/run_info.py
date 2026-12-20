import subprocess
from pathlib import Path

EVALS = Path(__file__).parent


def git_sha():
    """Current commit, plus "-dirty" if uncommitted changes mean the commit isn't exactly what ran."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=EVALS.parent, capture_output=True, text=True, check=True).stdout.strip()
    # Results files are output, not code, so they don't count.
    return git("rev-parse", "HEAD") + ("-dirty" if git("status", "--porcelain", "--", ".", ":!evals/results") else "")
