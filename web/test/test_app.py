from danoan.journal_manager.core import api

from fastapi.testclient import TestClient
from journal_manager_web.app import create_app
import time


def wait_for_build(client, run_id, timeout=120):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = client.get(f"/builds/{run_id}/status").text
        if 'class="badge running"' not in body:
            return body
        time.sleep(0.5)
    raise AssertionError("build did not finish")


class TestConfiguration:
    def test_missing_env_variable(self, monkeypatch, tmp_path):
        monkeypatch.delenv(api.ENV_JOURNAL_MANAGER_CONFIG_FOLDER, raising=False)
        client = TestClient(create_app(tmp_path / "site", tmp_path / "work"))
        r = client.get("/")
        assert r.status_code == 503
        assert "is not set" in r.text

    def test_missing_config_file(self, config_folder, tmp_path):
        client = TestClient(create_app(tmp_path / "site", tmp_path / "work"))
        r = client.get("/")
        assert r.status_code == 503
        assert "jm setup init" in r.text


class TestJournals:
    def test_empty_list(self, client):
        r = client.get("/")
        assert r.status_code == 200
        assert "no journal registered" in r.text

    def test_create_and_list(self, client, tmp_path):
        r = client.post("/journals/create", data={"title": "My Journal"})
        assert r.status_code == 200
        assert "my-journal" in r.text
        assert (tmp_path / "journals" / "my-journal" / "mkdocs.yml").exists()

    def test_create_duplicate_shows_error(self, client):
        client.post("/journals/create", data={"title": "My Journal"})
        r = client.post("/journals/create", data={"title": "My Journal"})
        assert r.status_code == 200
        assert "registered already" in r.text

    def test_register_missing_folder(self, client, tmp_path):
        r = client.post(
            "/journals/register",
            data={"title": "X", "location_folder": str(tmp_path / "nope")},
        )
        assert "does not exist" in r.text

    def test_register_outside_journals_folder(self, client, tmp_path):
        folder = tmp_path / "elsewhere"
        folder.mkdir()
        r = client.post(
            "/journals/register",
            data={"title": "X", "location_folder": str(folder)},
        )
        assert "directly inside" in r.text

    def test_register_inside_journals_folder(self, client, tmp_path):
        folder = tmp_path / "journals" / "existing"
        folder.mkdir()
        r = client.post(
            "/journals/register",
            data={"title": "Existing", "location_folder": str(folder)},
        )
        assert "existing" in r.text
        assert "file monitor" in r.text

    def test_deregister_is_not_offered(self, client):
        client.post("/journals/create", data={"title": "J"})
        assert "/deregister" not in client.get("/").text
        assert client.post("/journals/j/deregister").status_code == 404

    def test_archive_and_activate_only_change_the_flag(self, client, tmp_path):
        client.post("/journals/create", data={"title": "J"})
        client.post("/builds")
        wait_for_build(client, 1)

        r = client.post("/journals/j/deactivate")
        assert "archived" in r.text
        assert (tmp_path / "site" / "j" / "index.html").exists()
        assert client.get("/builds").text.count('href="/builds/') == 1

        r = client.post("/journals/j/activate")
        assert "archived" not in r.text.split("<table>")[1]

    def test_unknown_journal_shows_error(self, client):
        r = client.post("/journals/ghost/activate")
        assert r.status_code == 200
        assert "not registered" in r.text

    def test_cross_origin_post_is_refused(self, client):
        r = client.post(
            "/journals/create",
            data={"title": "Evil"},
            headers={"origin": "http://evil.example"},
        )
        assert r.status_code == 403


class TestMkdocsEditor:
    def test_edit_and_save(self, client, tmp_path):
        client.post("/journals/create", data={"title": "J"})
        r = client.get("/journals/j/mkdocs")
        assert r.status_code == 200
        assert "site_name" in r.text

        r = client.post(
            "/journals/j/mkdocs", data={"content": "site_name: New\r\n"}
        )
        assert "Saved." in r.text
        saved = (tmp_path / "journals" / "j" / "mkdocs.yml").read_bytes()
        assert saved == b"site_name: New\n"

    def test_empty_content_is_refused(self, client, tmp_path):
        client.post("/journals/create", data={"title": "J"})
        before = (tmp_path / "journals" / "j" / "mkdocs.yml").read_text()
        r = client.post("/journals/j/mkdocs", data={"content": "  "})
        assert "cannot be empty" in r.text
        after = (tmp_path / "journals" / "j" / "mkdocs.yml").read_text()
        assert before == after

    def test_unknown_journal(self, client):
        assert client.get("/journals/ghost/mkdocs").status_code == 404


class TestBuilds:
    def test_build_all_publishes_site_and_index(self, client, tmp_path):
        client.post("/journals/create", data={"title": "J"})
        r = client.post("/builds", follow_redirects=False)
        assert r.status_code == 303

        body = wait_for_build(client, 1)
        assert 'class="badge succeeded"' in body
        site = tmp_path / "site"
        assert (site / "j" / "index.html").exists()
        assert (site / "index.html").exists()
        assert not (tmp_path / "work" / "build-1").exists()

    def test_build_all_keeps_archived_journals(self, client, tmp_path):
        client.post("/journals/create", data={"title": "A"})
        client.post("/journals/create", data={"title": "B"})
        client.post("/journals/b/deactivate")
        client.post("/builds")
        wait_for_build(client, 1)

        site = tmp_path / "site"
        assert (site / "a" / "index.html").exists()
        assert (site / "b" / "index.html").exists()

    def test_build_all_removes_what_is_not_a_journal(self, client, tmp_path):
        client.post("/journals/create", data={"title": "A"})
        site = tmp_path / "site"
        (site / "stale").mkdir(parents=True)
        client.post("/builds")
        wait_for_build(client, 1)
        assert not (site / "stale").exists()
        assert "Removing stale" in client.get("/builds/1/status").text

    def test_build_single_archived_journal(self, client, tmp_path):
        client.post("/journals/create", data={"title": "J"})
        client.post("/journals/j/deactivate")
        client.post("/builds", data={"journal": "j"})
        body = wait_for_build(client, 1)
        assert 'class="badge succeeded"' in body
        assert (tmp_path / "site" / "j" / "index.html").exists()

    def test_build_single_journal_keeps_the_rest(self, client, tmp_path):
        client.post("/journals/create", data={"title": "J"})
        site = tmp_path / "site"
        site.mkdir()
        (site / "index.html").write_text("old index")

        client.post("/builds", data={"journal": "j"})
        body = wait_for_build(client, 1)
        assert 'class="badge succeeded"' in body
        assert (site / "j" / "index.html").exists()
        assert (site / "index.html").read_text() == "old index"

    def test_broken_journal_keeps_published_pages(self, client, tmp_path):
        client.post("/journals/create", data={"title": "J"})
        client.post("/builds")
        wait_for_build(client, 1)
        published = (tmp_path / "site" / "j" / "index.html").read_text()

        (tmp_path / "journals" / "j" / "mkdocs.yml").write_text(
            "site_name: [broken"
        )
        client.post("/builds", data={"journal": "j"})
        body = wait_for_build(client, 2)
        assert 'class="badge failed"' in body
        assert (tmp_path / "site" / "j" / "index.html").read_text() == published

    def test_failed_build_can_be_retried(self, client):
        client.post("/builds", data={"journal": "ghost"})
        body = wait_for_build(client, 1)
        assert 'class="badge failed"' in body
        assert "Retry" in body

        r = client.post("/builds/1/retry", follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/builds/2"
        wait_for_build(client, 2)

    def test_only_one_build_at_a_time(self, client):
        client.post("/journals/create", data={"title": "J"})
        client.post("/builds")
        r = client.post("/builds")
        assert r.status_code == 409
        wait_for_build(client, 1)

    def test_unknown_build(self, client):
        assert client.get("/builds/99").status_code == 404
