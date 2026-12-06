from danoan.journal_manager.core import api

from fastapi.testclient import TestClient
from journal_manager_web.app import create_app
from pathlib import Path
import pytest


@pytest.fixture
def config_folder(tmp_path, monkeypatch):
    folder = tmp_path / "config"
    monkeypatch.setenv(api.ENV_JOURNAL_MANAGER_CONFIG_FOLDER, str(folder))
    return folder


@pytest.fixture
def configured(config_folder, tmp_path):
    api.create_configuration_file(tmp_path / "journals", tmp_path / "templates")


@pytest.fixture
def client(configured, tmp_path):
    return TestClient(
        create_app(site_folder=tmp_path / "site", work_folder=tmp_path / "work")
    )
