"""
Bridge between the web app and journal-manager.

This is the only module of the web package that imports journal-manager.
Everything is exposed as plain data (dataclasses, strings) and failures are
reported as ServiceError, so replacing the library calls by a subprocess
based implementation only requires changing this module (and the build
worker).
"""

from danoan.journal_manager.core import api, exceptions
from danoan.journal_manager.cli.commands import journal_commands as jc

from dataclasses import dataclass
import os
from pathlib import Path
import tempfile
from typing import List, Optional


class ServiceError(Exception):
    """Error with a message that is safe to show to the user."""


@dataclass
class Journal:
    name: str
    title: str
    location_folder: str
    active: bool
    last_edit_date: str


def configuration_problem() -> Optional[str]:
    """
    Return a message describing why journal-manager is not usable, or None.
    """
    try:
        api.get_configuration_file()
    except exceptions.ConfigurationFolderDoesNotExist:
        return (
            f"The environment variable {api.ENV_JOURNAL_MANAGER_CONFIG_FOLDER} "
            "is not set."
        )
    except exceptions.ConfigurationFileDoesNotExist:
        return (
            "The journal-manager configuration file does not exist. "
            "Create it with: jm setup init"
        )
    return None


def journals_folder() -> Path:
    """Folder that holds the journals (the one watched by the file monitor)."""
    return Path(
        _run(api.get_configuration_file).default_journal_folder
    ).expanduser()


def site_folder() -> Path:
    """Folder served by the http server."""
    return Path(
        os.environ.get("JOURNAL_MANAGER_WEB_SITE_FOLDER", "/journals/site")
    ).expanduser()


def work_folder() -> Path:
    """Scratch folder for builds, before they are published to the site."""
    custom = os.environ.get("JOURNAL_MANAGER_WEB_WORK_FOLDER")
    if custom:
        return Path(custom).expanduser()
    return Path(tempfile.gettempdir()) / "journal-manager-web"


def _run(action, *args, **kwargs):
    """Call a journal-manager function translating its errors."""
    try:
        return action(*args, **kwargs)
    except exceptions.DuplicateJournalName as ex:
        raise ServiceError(
            f"A journal named '{ex.name}' is registered already."
        )
    except exceptions.InvalidName as ex:
        names = ", ".join(ex.names) if ex.names else ""
        raise ServiceError(f"Journal not registered: {names}".strip(": "))
    except exceptions.InvalidLocation:
        raise ServiceError("The location does not exist or exists already.")
    except exceptions.InvalidTemplate as ex:
        raise ServiceError(ex.msg or "Invalid template.")
    except (
        exceptions.ConfigurationFolderDoesNotExist,
        exceptions.ConfigurationFileDoesNotExist,
    ):
        raise ServiceError(configuration_problem() or "Not configured.")


# -------------------- Journals --------------------


def list_journals() -> List[Journal]:
    data = _run(api.get_journal_data_file)
    return [
        Journal(
            j.name, j.title, j.location_folder, j.active, j.last_edit_date
        )
        for j in data.list_of_journal_data
    ]


def get_journal(name: str) -> Journal:
    for journal in list_journals():
        if journal.name == name:
            return journal
    raise ServiceError(f"Journal not registered: {name}")


def create_journal(title: str):
    title = title.strip()
    if not title:
        raise ServiceError("The title is required.")
    _run(jc.create.create, title, journals_folder())


def register_journal(location_folder: str, title: str):
    """
    Register a journal folder.

    It must be a direct child of the journals folder, otherwise the file
    monitor and the index page would not see it.
    """
    title = title.strip()
    location = Path(location_folder.strip()).expanduser()
    if not title:
        raise ServiceError("The title is required.")
    if not location.is_dir():
        raise ServiceError(f"The folder {location} does not exist.")
    if location.resolve().parent != journals_folder().resolve():
        raise ServiceError(
            f"The journal folder must be placed directly inside {journals_folder()}."
        )
    _run(jc.register.register, location, title)


def activate_journal(name: str):
    _run(jc.activate.activate, [name])


def deactivate_journal(name: str):
    _run(jc.deactivate.deactivate, [name])


# -------------------- mkdocs.yml --------------------


def _mkdocs_path(name: str) -> Path:
    return Path(get_journal(name).location_folder).expanduser() / "mkdocs.yml"


def read_mkdocs(name: str) -> str:
    path = _mkdocs_path(name)
    if not path.exists():
        raise ServiceError(f"{path} does not exist.")
    return path.read_text()


def write_mkdocs(name: str, content: str):
    if not content.strip():
        raise ServiceError("mkdocs.yml cannot be empty.")
    path = _mkdocs_path(name)
    # Browsers submit forms with CRLF line breaks
    content = content.replace("\r\n", "\n")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(content)
    tmp.replace(path)
