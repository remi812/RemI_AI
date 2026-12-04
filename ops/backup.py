"""Encrypted off-host backup via restic; configuration is supplied by the operator."""
import os
import subprocess
import tempfile
from pathlib import Path

def backup():
    for key in ("PGDATABASE","PGUSER","REMI_BACKUP_RECIPIENT","RESTIC_REPOSITORY","RESTIC_PASSWORD_FILE"):
        if not os.getenv(key):
            raise SystemExit("Missing "+key)
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder)/"remi.dump.gpg"
        with subprocess.Popen(["pg_dump","--format=custom","--no-owner","--no-acl","--no-password"],stdout=subprocess.PIPE) as source:
            try:
                subprocess.run(["gpg","--batch","--encrypt","--recipient",os.environ["REMI_BACKUP_RECIPIENT"],
                                "--output",str(output)],stdin=source.stdout,check=True)
            finally:
                source.stdout.close()
            if source.wait():
                raise RuntimeError("pg_dump failed")
        subprocess.run(["restic","backup","--tag","remi","--","remi.dump.gpg"],cwd=folder,check=True)

if __name__=="__main__":
    backup()
