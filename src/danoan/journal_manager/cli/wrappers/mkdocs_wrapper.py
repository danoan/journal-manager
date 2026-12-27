from pathlib import Path
import os
import subprocess
import sys

# Run this file (see the end) with the interpreter that runs journal-manager.
# With pipx, the mkdocs script is not in PATH.
MKDOCS = [sys.executable, __file__]


def create(journal_location: Path):
    """
    Create a mkdocs journal.
    """
    subprocess.run([*MKDOCS, "new", journal_location])


def build(journal_location: Path, build_location: Path):
    """
    Build a static html page with mkdocs.
    """
    cwd = os.getcwd()

    os.chdir(journal_location)
    # By default, mkdocs uses a clean build. Files present in the
    # build location are removed before the new build starts.
    subprocess.run([*MKDOCS, "build", "-d", build_location])

    os.chdir(cwd)


if __name__ == "__main__":
    # Do the same as the mkdocs script. `python -m mkdocs` would also import
    # python files from the journal folder, e.g. a logging.py.
    from mkdocs.__main__ import cli

    sys.argv[0] = "mkdocs"  # mkdocs-material checks this name
    cli()
