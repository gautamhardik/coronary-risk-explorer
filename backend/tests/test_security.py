"""HTTP hardening: headers, CSP nonces, request IDs, body limits, rate limiting and CORS."""
import os
import re
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from backend.app import config, main
from backend.app.security import RateLimiter, client_key


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def test_security_headers_and_request_id(client):
    r = client.get("/health")
    assert r.status_code == 200
    for header in ("X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy", "Permissions-Policy"):
        assert header in r.headers
    assert re.fullmatch(r"[0-9a-f]{16}", r.headers["X-Request-ID"])
    assert client.get("/health", headers={"X-Request-ID": "trace-42"}).headers["X-Request-ID"] == "trace-42"
    assert client.get("/health", headers={"X-Request-ID": "bad id\nx"}).headers["X-Request-ID"] != "bad id\nx"


def test_pages_have_nonce_csp(client):
    for path in ("/", "/app.html", "/index.html"):
        r = client.get(path)
        csp = r.headers["Content-Security-Policy"]
        nonce = re.search(r"'nonce-([^']+)'", csp).group(1)
        scripts = re.findall(r"<script[^>]*>", r.text)
        assert scripts and all(f'nonce="{nonce}"' in tag for tag in scripts), path
        assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
        # No inline scripts without the nonce, and nothing from another host.
        assert "unsafe-inline" not in csp.split("script-src")[1].split(";")[0] and "https:" not in csp
    assert client.get("/").headers["Content-Security-Policy"] != client.get("/").headers["Content-Security-Policy"]


def test_body_limits(client):
    big = b'{"x": "' + b"a" * (main.MAX_BODY_BYTES + 10) + b'"}'
    r = client.post("/predict", content=big, headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["request_id"]
    chunked = client.post("/predict", content=iter([b"{}"]), headers={"Content-Type": "application/json"})
    assert chunked.status_code == 411


def test_predict_rate_limit(client, monkeypatch):
    limiter = RateLimiter(60)
    limiter.capacity = 2
    monkeypatch.setattr(main, "predict_limiter", limiter)
    codes = [client.post("/predict", json={}).status_code for _ in range(3)]
    assert codes[:2] == [422, 422] and codes[2] == 429
    r = client.post("/predict", json={})
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1


def test_rate_limiter_refills():
    limiter = RateLimiter(60)
    limiter.capacity = 1
    assert limiter.check("a")[0] and not limiter.check("a")[0]
    tokens, stamp = limiter.buckets["a"]
    limiter.buckets["a"] = (tokens, stamp - 2)   # two seconds later: one token per second refilled
    assert limiter.check("a")[0]
    assert limiter.check("b")[0]   # clients are independent
    assert RateLimiter(0).check("a") == (True, 0)   # 0 disables the limit


def test_no_cross_origin_access_by_default(client):
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


def test_errors_carry_request_id_but_no_internals(client, monkeypatch):
    def boom(*_, **__):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(main.engine, "predict", boom)
    patient = client.get("/example-patients").json()["patients"][0]["features"]
    r = client.post("/predict", json=patient, headers={"X-Request-ID": "err-1"})
    assert r.status_code == 500 and "err-1" in r.json()["detail"] and "secret" not in r.text


def test_every_response_has_a_csp(client):
    for path in ("/health", "/js/app.js", "/nope", "/docs", "/performance"):
        csp = client.get(path).headers["Content-Security-Policy"]
        assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp, path


@pytest.mark.parametrize("path", ["/app.html/", "/js/%2e%2e/app.html", "/js/%2e%2e/index.html", "/vendor/%2e%2e/app.html",
                                  "/js/%2e%2e/%2e%2e/preprocessing_config.json", "/..%2fREADME.md"])
def test_no_other_url_serves_the_pages_or_files_outside_the_frontend(client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code in (307, 404) and "<html" not in r.text


def test_predictions_are_not_cached(client):
    assert client.post("/predict", json={}).headers["Cache-Control"] == "no-store"


def test_bad_content_length(client):
    assert client.post("/predict", content=b"{}", headers={"Content-Length": "-5"}).status_code == 400


def test_rate_limiter_memory_is_bounded():
    limiter = RateLimiter(60, max_clients=100)
    for i in range(1000):
        limiter.check(f"client-{i}")
    assert len(limiter.buckets) == 100 and "client-999" in limiter.buckets


def test_client_key_groups_ipv6_subscribers():
    assert client_key("2001:db8:1:2::1") == client_key("2001:db8:1:2:ffff::9") != client_key("2001:db8:1:3::1")
    assert client_key("::ffff:10.0.0.1") == client_key("10.0.0.1") == "10.0.0.1"
    assert client_key("testclient") == "testclient"


def test_log_path_is_encoded(client, caplog):
    with caplog.at_level("INFO", logger="cardio_api.access"):
        client.get("/x%20200%200ms%20request_id=forged")
    assert [m for m in caplog.messages if m.startswith("GET /x%20200%200ms%20request_id%3Dforged 404 ")]


@pytest.mark.parametrize("name, value, read", [
    ("CRE_PREDICT_RATE_PER_MIN", "12O", lambda: config._env_int("CRE_PREDICT_RATE_PER_MIN", 120, 0)),
    ("CRE_PREDICT_RATE_PER_MIN", "-1", lambda: config._env_int("CRE_PREDICT_RATE_PER_MIN", 120, 0)),
    ("CRE_ENABLE_DOCS", "flase", lambda: config._env_bool("CRE_ENABLE_DOCS", True)),
    ("CRE_LOG_LEVEL", "LOUD", lambda: config._env_log_level("CRE_LOG_LEVEL", "INFO")),
])
def test_invalid_settings_stop_the_service(monkeypatch, name, value, read):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        read()


def test_allowed_origin_can_read_rejections():
    """With CRE_ALLOWED_ORIGINS set, 413 and 429 must carry CORS headers too (needs a fresh process: read at import)."""
    code = (
        "from fastapi.testclient import TestClient\n"
        "from backend.app import main\n"
        "c = TestClient(main.app)\n"
        "o = {'Origin': 'https://ok.example', 'Content-Type': 'application/json'}\n"
        "r = c.post('/predict', content=b'x' * (main.MAX_BODY_BYTES + 1), headers=o)\n"
        "assert r.status_code == 413 and r.headers['access-control-allow-origin'] == 'https://ok.example', r.headers\n"
        "r = c.get('/nope', headers={'Origin': 'https://evil.example'})\n"
        "assert 'access-control-allow-origin' not in r.headers\n")
    env = {**os.environ, "CRE_ALLOWED_ORIGINS": "https://ok.example", "PYTHONPATH": str(config.BASE_DIR)}
    done = subprocess.run([sys.executable, "-c", code], env=env, cwd=config.BASE_DIR, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
