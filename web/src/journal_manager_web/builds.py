"""
Build runs: one subprocess per run, output captured to a log file.
"""

from dataclasses import dataclass, field
from datetime import datetime
import itertools
from pathlib import Path
import subprocess
import sys
import threading
from typing import Dict, List, Optional


@dataclass
class Run:
    id: int
    journals: List[str]  # empty means "all active journals"
    log_path: Path
    started_at: datetime = field(default_factory=datetime.now)
    process: Optional[subprocess.Popen] = None

    @property
    def status(self) -> str:
        if self.process is None:
            return "failed"
        code = self.process.poll()
        if code is None:
            return "running"
        return "succeeded" if code == 0 else "failed"

    @property
    def finished(self) -> bool:
        return self.status != "running"

    @property
    def label(self) -> str:
        return ", ".join(self.journals) if self.journals else "all journals"

    def log(self) -> str:
        try:
            return self.log_path.read_text(errors="replace")
        except FileNotFoundError:
            return ""


class BuildInProgress(Exception):
    pass


class BuildRunner:
    def __init__(
        self, site_folder: Path, journals_folder: Path, work_folder: Path
    ):
        self.site_folder = site_folder
        self.journals_folder = journals_folder
        self.work_folder = work_folder
        self.runs_folder = work_folder / "runs"
        self._runs: Dict[int, Run] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def runs(self) -> List[Run]:
        return sorted(self._runs.values(), key=lambda r: r.id, reverse=True)

    def get(self, run_id: int) -> Optional[Run]:
        return self._runs.get(run_id)

    def start(self, journals: List[str]) -> Run:
        """
        Start a build.

        Raises:
            BuildInProgress if another build is running. Builds share the
            same output folder, so they cannot run concurrently.
        """
        with self._lock:
            if any(not r.finished for r in self._runs.values()):
                raise BuildInProgress()

            self.runs_folder.mkdir(parents=True, exist_ok=True)
            run_id = next(self._ids)
            run = Run(
                run_id, list(journals), self.runs_folder / f"run-{run_id}.log"
            )
            with open(run.log_path, "w") as log:
                try:
                    run.process = subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "journal_manager_web.build_worker",
                            "--site",
                            str(self.site_folder),
                            "--work",
                            str(self.work_folder / f"build-{run_id}"),
                            *(
                                ["--journal", journals[0]]
                                if journals
                                else [
                                    "--journals-folder",
                                    str(self.journals_folder),
                                ]
                            ),
                        ],
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        stdin=subprocess.DEVNULL,
                    )
                except OSError as ex:
                    log.write(f"Could not start the build: {ex}\n")
            self._runs[run_id] = run
            return run

    def retry(self, run_id: int) -> Run:
        run = self.get(run_id)
        if run is None:
            raise KeyError(run_id)
        return self.start(run.journals)
