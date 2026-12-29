import json
import os
import shutil
import subprocess
import sys

import pytest
from jinja2 import Environment, PackageLoader


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
def test_file_monitor_rescans_after_directory_change(tmp_path):
    root = tmp_path / "journal with spaces"
    other = tmp_path / "other journal"
    root.mkdir()
    other.mkdir()
    existing = root / "index.md"
    existing.touch()
    (other / "index.md").touch()
    empty = root / "empty"
    empty.mkdir()
    new = empty / "new folder"
    log = tmp_path / "watch.jsonl"
    fake_entr = tmp_path / "entr"
    fake_entr.write_text(
        "#!" + sys.executable + "\n"
        "import json, pathlib, sys\n"
        f"log = pathlib.Path({str(log)!r})\n"
        "paths = sys.stdin.read().splitlines()\n"
        "count = len(log.read_text().splitlines()) if log.exists() else 0\n"
        'with log.open("a") as f:\n'
        '    f.write(json.dumps(paths) + "\\n")\n'
        "if count == 0:\n"
        f"    pathlib.Path({str(new)!r}).mkdir()\n"
        f'    pathlib.Path({str(new / "new file.md")!r}).touch()\n'
        "    sys.exit(2)\n"
        "sys.exit(0 if count == 1 else 4)\n"
    )
    fake_entr.chmod(0o755)
    env = Environment(
        loader=PackageLoader(
            "danoan.journal_manager.assets", package_path="templates"
        )
    )
    script = tmp_path / "file-monitor.sh"
    script.write_text(
        env.get_template("file-monitor/file-monitor.tpl.sh").render(
            data={"journals_files_folder": [root, other]}
        )
    )
    result = subprocess.run(
        ["bash", str(script)],
        env={**os.environ, "PATH": f'{tmp_path}:{os.environ["PATH"]}'},
        capture_output=True,
        text=True,
        timeout=4,
    )
    assert result.returncode == 0, result.stderr
    before, after = [
        set(json.loads(line)) for line in log.read_text().splitlines()
    ]
    assert {str(root), str(other), str(existing), str(empty)} <= before
    assert str(new) not in before
    assert {str(new), str(new / "new file.md")} <= after
    assert before <= after


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")
def test_directory_events_do_not_rebuild_or_remove_site(tmp_path):
    root = tmp_path / "journal"
    root.mkdir()
    site = tmp_path / "site"
    site.mkdir()
    sentinel = site / "index.html"
    sentinel.write_text("keep")
    env = Environment(
        loader=PackageLoader(
            "danoan.journal_manager.assets", package_path="templates"
        )
    )
    action = tmp_path / "file-monitor-action.sh"
    action.write_text(
        env.get_template("file-monitor/file-monitor-action.tpl.sh").render(
            data={"journals_files_folder": [root], "journals_site_folder": site}
        )
    )
    fake_jm = tmp_path / "jm"
    fake_jm.write_text("#!/bin/bash\nexit 1\n")
    fake_jm.chmod(0o755)
    result = subprocess.run(
        ["bash", str(action), str(root)],
        env={**os.environ, "PATH": f'{tmp_path}:{os.environ["PATH"]}'},
        capture_output=True,
        text=True,
        timeout=4,
    )
    assert result.returncode == 0, result.stderr
    assert sentinel.read_text() == "keep"
    assert not (tmp_path / "output").exists()
