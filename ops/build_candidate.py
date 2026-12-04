"""Build a repeatable source archive from the current checkout, including local edits."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = (
    "app/*.py", "app/pages/*.html", "app/static/*.css", "app/static/*.html", "app/static/*.js",
    "run_local.py", "requirements*.txt", "README.md", "CHECKLIST.md", "demo/index.html", "demo/README.md",
    "start_demo.py", "start_demo.sh", "start_demo.cmd",
    ".env.example", "scripts/setup_demo.py", "scripts/setup_demo.sh", "scripts/setup_demo.cmd",
    "database/course_catalog.json", "database/download_pilot_model.py", "database/README.md",
    "ops/*.py", "ops/*.sql", "ops/*.service", "ops/*.timer", "ops/*.lock",
    "ops/Caddyfile", "ops/RELEASE.md", "tests/*.py", "tests/*.cjs", "tests/*.tsv",
)
MIGRATIONS = (1, 3, 5, 6, 7, 8, 9, 17, 18, 19, 20, 21, 22, 23, 24)


def build(output):
    files = set()
    for pattern in (*PATTERNS, *(f"database/{v:02}_*.sql" for v in MIGRATIONS)):
        matches = list(ROOT.glob(pattern))
        if not matches:
            raise FileNotFoundError(pattern)
        files.update(matches)
    hashes = {}
    with ZipFile(output, "x") as archive:
        for path in sorted(files, key=lambda p: p.relative_to(ROOT).as_posix()):
            name = path.relative_to(ROOT).as_posix()
            data = path.read_bytes()
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
            hashes[name] = hashlib.sha256(data).hexdigest()
        archive.writestr(ZipInfo("SOURCE_SHA256.json"), json.dumps(hashes, ensure_ascii=False,
                         indent=2).encode("utf-8"), compress_type=ZIP_DEFLATED)
    print(f"{len(files)} files, SHA-256 {hashlib.sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    build(parser.parse_args().archive)
