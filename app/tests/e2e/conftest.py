import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

from backend.api.main import create_app
from backend.config import APP_DIR
from tests.fixtures.responses import simulate


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def gemini(monkeypatch):
    return simulate(monkeypatch)


@pytest.fixture
def server_url(settings, gemini):
    if not (APP_DIR / "frontend/dist/index.html").exists():
        pytest.fail("Build the UI first with npm --prefix frontend run build")
    config = uvicorn.Config(create_app(settings), log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    pytest.fail("The test server did not start")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=5)


@pytest.fixture
def page(browser, server_url):
    context = browser.new_context()
    try:
        page = context.new_page()
        page.set_default_timeout(5000)
        page.goto(server_url)
        yield page
    finally:
        context.close()
