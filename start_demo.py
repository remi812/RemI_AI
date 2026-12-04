"""Подготовить окружение Python и запустить локальное демо из папки проекта."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv


ROOT = Path(__file__).resolve().parent
ENVIRONMENT = ROOT / ".local" / "demo-venv"


def configure():
    config = ROOT / ".env"
    try:
        template = (ROOT / ".env.example").read_bytes()
        with config.open("xb") as output:
            output.write(template)
    except FileExistsError:
        return True
    print("Создан файл .env. Заполните PGUSER и PGPASSWORD по инструкции в README.md, "
          "сохраните файл и запустите демо ещё раз.", flush=True)
    if os.name == "nt":
        subprocess.Popen(["notepad.exe", str(config)])
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setup-only", action="store_true", help="подготовить базу без запуска сайта")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 10):
        parser.exit(1, "Для этой сборки нужен Python 3.10. Проверьте раздел запуска в README.md.\n")
    try:
        if not configure():
            return 2
        interpreter = ENVIRONMENT / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not interpreter.is_file():
            print("Создаём локальное окружение Python…", flush=True)
            venv.EnvBuilder(with_pip=True).create(ENVIRONMENT)
        print("Проверяем зависимости Python…", flush=True)
        packages = [str(interpreter), "-m", "pip", "--disable-pip-version-check", "install",
                    "--quiet", "-r", str(ROOT / "requirements.txt")]
        if subprocess.run(packages, cwd=ROOT).returncode:
            parser.exit(1, "Не удалось установить зависимости. Проверьте вывод pip и доступ к PyPI.\n")
        command = [str(interpreter), "-X", "utf8", str(ROOT / "scripts" / "setup_demo.py")]
        if args.setup_only:
            command.append("--setup-only")
        return subprocess.call(command, cwd=ROOT)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Ошибка запуска демо: {error}\n")
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
