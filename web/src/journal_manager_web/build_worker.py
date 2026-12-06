"""
Entry point executed in a subprocess for each build.

The build is made in a scratch folder and then published to the site folder
served by the http server, the same way the file monitor scripts do it
(rebuild-modified-journals.sh and build-index-page.sh):

    --journal NAME           build one journal and replace site/NAME
    --journals-folder PATH   build every journal found in PATH (active or
                             archived) and the index page, then replace the
                             site content

Running in its own process keeps the web server safe: journal-manager
changes the working directory while building and mkdocs writes straight to
stdout/stderr, which here ends up in the run log.
"""

from danoan.journal_manager.core import model
from danoan.journal_manager.cli.commands import build

import argparse
import logging
from pathlib import Path
import shutil
import sys
from typing import List, Optional


def _remove(path: Path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def _replace(source: Path, destination: Path):
    _remove(destination)
    shutil.move(str(source), str(destination))


def run(
    site: Path,
    work: Path,
    journal: Optional[str],
    journals_folder: Optional[Path],
) -> int:
    if journal:
        instructions = model.BuildInstructions(
            build_location=str(work),
            build_index=False,
            build_inactive=True,
            journals_names_to_build=[journal],
        )
    else:
        instructions = model.BuildInstructions(
            build_location=str(work),
            build_index=True,
            build_inactive=True,
            include_all_folder=str(journals_folder),
        )

    result = build.build(instructions)
    if isinstance(result, build.FailedStep):
        print(f"Build failed: {result.msg}", flush=True)
        return 1

    # mkdocs failures are not reported by journal-manager, so a journal that
    # is expected but has no output was not built.
    built = work / "site"
    expected: List[str] = [
        j.name for j in result["journal_data"]["journals"]
    ]
    failed = [n for n in expected if not (built / n / "index.html").exists()]

    if journal and expected != [journal]:
        print(
            f"Build failed: {journal} was not built.",
            flush=True,
        )
        return 1

    site.mkdir(parents=True, exist_ok=True)
    for name in failed:
        print(f"Build failed for {name}. Its published pages are kept.")
        if (built / name).exists():
            shutil.rmtree(built / name)

    new_entries = sorted(built.iterdir()) if built.exists() else []
    for entry in new_entries:
        _replace(entry, site / entry.name)

    if not journal:
        # Remove what is not part of the build anymore, but keep the
        # journals that failed to build.
        keep = {e.name for e in new_entries} | set(failed)
        for entry in site.iterdir():
            if entry.name not in keep:
                print(f"Removing {entry.name} from the site.")
                _remove(entry)

    if failed:
        return 1
    print("Build finished.", flush=True)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--journal")
    group.add_argument("--journals-folder", type=Path)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    shutil.rmtree(args.work, ignore_errors=True)
    args.work.mkdir(parents=True)
    try:
        return run(args.site, args.work, args.journal, args.journals_folder)
    finally:
        shutil.rmtree(args.work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
