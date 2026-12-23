"""Test bundled baseline in a temporary directory. Existing repo files are untouched."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile


def main():
    root = Path(__file__).resolve().parent
    godot = os.environ.get("GODOT_BIN", "godot")
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "PsyForge3D"
        with ZipFile(root / "seed/PsyForge3D.zip") as archive:
            for entry in archive.namelist():
                if not (Path(tmp) / entry).resolve().is_relative_to(project):
                    raise ValueError(entry)
            archive.extractall(tmp)
        shutil.copy(root / "check_reference.gd", project)
        for script, extra, expected in [
            ("check.gd", [], "CHECK OK"),
            ("check_reference.gd", ["--", "--session=" + str(root / "examples/session.json")],
             "REFERENCE OK 20/20")
        ]:
            test = subprocess.run([godot, "--headless", "--path", str(project), "-s", script, *extra],
                                  capture_output=True, text=True, timeout=30)
            output = test.stdout + test.stderr
            print(output.strip())
            if test.returncode or expected not in output or "ERROR:" in output:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
