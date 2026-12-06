from journal_manager_web import services
from journal_manager_web.builds import BuildInProgress, BuildRunner

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

HERE = Path(__file__).parent


def create_app(
    site_folder: Optional[Path] = None, work_folder: Optional[Path] = None
) -> FastAPI:
    app = FastAPI(title="journal-manager web")
    templates = Jinja2Templates(directory=HERE / "templates")
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    # Created lazily because the configuration may not exist at startup.
    state: dict = {}

    def runner() -> BuildRunner:
        if "runner" not in state:
            state["runner"] = BuildRunner(
                site_folder or services.site_folder(),
                services.journals_folder(),
                work_folder or services.work_folder(),
            )
        return state["runner"]

    def render(request: Request, name: str, status_code: int = 200, **ctx):
        return templates.TemplateResponse(
            request, name, ctx, status_code=status_code
        )

    # -------------------- Guards --------------------

    @app.middleware("http")
    async def same_origin_only(request: Request, call_next):
        """
        Reject cross-site state changing requests. The app has no login, so
        this keeps other web pages from driving it through the browser.
        """
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and urlparse(origin).netloc != request.headers.get(
                "host"
            ):
                return Response("Cross-origin request refused.", 403)
        return await call_next(request)

    def not_configured(request: Request):
        problem = services.configuration_problem()
        if problem:
            return render(request, "not_configured.html", 503, problem=problem)
        return None

    # -------------------- Journals --------------------

    def journals_partial(
        request: Request,
        error: Optional[str] = None,
        notice: Optional[str] = None,
        run_id: Optional[int] = None,
    ):
        return render(
            request,
            "_journals.html",
            journals=services.list_journals(),
            error=error,
            notice=notice,
            run_id=run_id,
        )

    def journal_action(request: Request, action, *args, notice=None):
        try:
            action(*args)
        except services.ServiceError as ex:
            return journals_partial(request, str(ex))
        return journals_partial(request, notice=notice)

    def state_change(request: Request, action, name: str):
        """
        Apply an activate/deactivate and update the published site.

        The file monitor does not watch the journal registry, so the site
        has to be rebuilt here to add or remove the journal and refresh
        the index page.
        """
        try:
            action(name)
        except services.ServiceError as ex:
            return journals_partial(request, str(ex))
        try:
            run = runner().start([])
        except BuildInProgress:
            return journals_partial(
                request,
                notice="Saved. A build is running: run Build all when it "
                "finishes to update the site.",
            )
        return journals_partial(
            request, notice="Saved. Rebuilding the site:", run_id=run.id
        )

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        if (resp := not_configured(request)) is not None:
            return resp
        return render(
            request,
            "index.html",
            journals=services.list_journals(),
            error=None,
            runner=runner(),
        )

    FILE_MONITOR_NOTICE = (
        "Done. The file monitor will pick the journal up and publish it."
    )

    @app.post("/journals/create", response_class=HTMLResponse)
    def create_journal(request: Request, title: str = Form("")):
        return journal_action(
            request,
            services.create_journal,
            title,
            notice=FILE_MONITOR_NOTICE,
        )

    @app.post("/journals/register", response_class=HTMLResponse)
    def register_journal(
        request: Request,
        title: str = Form(""),
        location_folder: str = Form(""),
    ):
        return journal_action(
            request,
            services.register_journal,
            location_folder,
            title,
            notice=FILE_MONITOR_NOTICE,
        )

    @app.post("/journals/{name}/activate", response_class=HTMLResponse)
    def activate(request: Request, name: str):
        return state_change(request, services.activate_journal, name)

    @app.post("/journals/{name}/deactivate", response_class=HTMLResponse)
    def deactivate(request: Request, name: str):
        return state_change(request, services.deactivate_journal, name)

    # -------------------- mkdocs.yml --------------------

    def editor_page(
        request: Request,
        name: str,
        content: Optional[str] = None,
        message: Optional[str] = None,
        error: Optional[str] = None,
    ):
        try:
            journal = services.get_journal(name)
            if content is None:
                content = services.read_mkdocs(name)
        except services.ServiceError as ex:
            return render(request, "error.html", 404, error=str(ex))
        return render(
            request,
            "mkdocs.html",
            journal=journal,
            content=content,
            message=message,
            error=error,
        )

    @app.get("/journals/{name}/mkdocs", response_class=HTMLResponse)
    def edit_mkdocs(request: Request, name: str):
        if (resp := not_configured(request)) is not None:
            return resp
        return editor_page(request, name)

    @app.post("/journals/{name}/mkdocs", response_class=HTMLResponse)
    def save_mkdocs(request: Request, name: str, content: str = Form("")):
        try:
            services.write_mkdocs(name, content)
        except services.ServiceError as ex:
            return editor_page(request, name, content, error=str(ex))
        return editor_page(
            request,
            name,
            content,
            message="Saved. The file monitor rebuilds the journal.",
        )

    # -------------------- Builds --------------------

    @app.get("/builds", response_class=HTMLResponse)
    def builds(request: Request):
        if (resp := not_configured(request)) is not None:
            return resp
        return render(request, "builds.html", runner=runner())

    @app.post("/builds")
    def start_build(request: Request, journal: str = Form("")):
        if (resp := not_configured(request)) is not None:
            return resp
        try:
            run = runner().start([journal] if journal else [])
        except BuildInProgress:
            return render(
                request,
                "error.html",
                409,
                error="A build is running already. Wait for it to finish.",
            )
        return RedirectResponse(f"/builds/{run.id}", status_code=303)

    @app.get("/builds/{run_id}", response_class=HTMLResponse)
    def build_page(request: Request, run_id: int):
        run = runner().get(run_id)
        if run is None:
            return render(request, "error.html", 404, error="Unknown build.")
        return render(request, "build.html", run=run)

    @app.get("/builds/{run_id}/status", response_class=HTMLResponse)
    def build_status(request: Request, run_id: int):
        run = runner().get(run_id)
        if run is None:
            return render(request, "error.html", 404, error="Unknown build.")
        return render(request, "_run.html", run=run)

    @app.post("/builds/{run_id}/retry")
    def retry_build(request: Request, run_id: int):
        try:
            run = runner().retry(run_id)
        except KeyError:
            return render(request, "error.html", 404, error="Unknown build.")
        except BuildInProgress:
            return render(
                request,
                "error.html",
                409,
                error="A build is running already. Wait for it to finish.",
            )
        return RedirectResponse(f"/builds/{run.id}", status_code=303)

    return app


app = create_app()


def main():
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser(description="journal-manager web UI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
