
import html
import os
import time
import threading

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
import pytest


BASE_URL = os.getenv("BASE_URL")

TEST_NOW_MS = 1700000000000
TIMEOUT = 30.0


# ==================================================
# FIXTURES AND HELPERS
# ==================================================

@pytest.fixture(scope="session")
def client():

    if not BASE_URL:
        pytest.fail(
            "BASE_URL environment variable is required."
        )

    with httpx.Client(
        base_url=BASE_URL.rstrip("/"),
        timeout=TIMEOUT,
        follow_redirects=False,
        limits=httpx.Limits(
            max_connections=20,
            max_keepalive_connections=10
        )
    ) as http_client:

        yield http_client


def time_headers(now_ms):

    return {
        "x-test-now-ms": str(now_ms)
    }


def assert_no_store(response):

    cache_control = response.headers.get(
        "cache-control", ""
    )

    directives = [
        directive.strip().lower()
        for directive in cache_control.split(",")
    ]

    assert "no-store" in directives


def assert_json_error(response, status_code):

    assert response.status_code == status_code, (
        response.text
    )

    assert "application/json" in response.headers.get(
        "content-type", ""
    )

    body = response.json()

    assert "error" in body
    assert body["error"]

    assert_no_store(response)


def create_paste(
    client,
    content="Integration test paste",
    ttl_seconds=None,
    max_views=None,
    now_ms=None
):

    payload = {
        "content": content
    }

    if ttl_seconds is not None:
        payload["ttl_seconds"] = ttl_seconds

    if max_views is not None:
        payload["max_views"] = max_views

    headers = (
        time_headers(now_ms)
        if now_ms is not None
        else {}
    )

    response = client.post(
        "/api/pastes",
        json=payload,
        headers=headers
    )

    assert response.status_code == 201, response.text

    assert_no_store(response)

    data = response.json()

    assert isinstance(data["id"], str)
    assert data["id"]

    assert isinstance(data["url"], str)

    parsed_url = urlsplit(data["url"])

    assert parsed_url.scheme in ("http", "https")
    assert parsed_url.netloc
    assert parsed_url.path == f"/p/{data['id']}"

    return data


def get_paste(client, paste_id, now_ms=None):

    headers = (
        time_headers(now_ms)
        if now_ms is not None
        else {}
    )

    return client.get(
        f"/api/pastes/{paste_id}",
        headers=headers
    )


def get_paste_html(client, paste_id, now_ms=None):

    headers = (
        time_headers(now_ms)
        if now_ms is not None
        else {}
    )

    return client.get(
        f"/p/{paste_id}",
        headers=headers
    )


def parse_timestamp(value):

    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


# ==================================================
# HEALTH CHECK
# ==================================================

def test_health_check(client):

    response = client.get("/api/healthz")

    assert response.status_code == 200
    assert response.json()["ok"] is True

    assert_no_store(response)


# ==================================================
# UNLIMITED PASTES
# ==================================================

def test_unlimited_paste(client):

    content = "Unlimited paste\nSecond line"

    paste = create_paste(
        client,
        content=content
    )

    for _ in range(3):

        response = get_paste(client, paste["id"])

        assert response.status_code == 200

        assert response.json() == {
            "content": content,
            "remaining_views": None,
            "expires_at": None
        }

        assert_no_store(response)


def test_unique_paste_ids(client):

    first = create_paste(client, content="Same content")
    second = create_paste(client, content="Same content")

    assert first["id"] != second["id"]


# ==================================================
# VIEW LIMITS
# ==================================================

def test_view_limit_expiry(client):

    paste = create_paste(
        client,
        max_views=2
    )

    first = get_paste(client, paste["id"])

    assert first.status_code == 200
    assert first.json()["remaining_views"] == 1
    assert first.json()["expires_at"] is None

    assert_no_store(first)

    second = get_paste(client, paste["id"])

    assert second.status_code == 200
    assert second.json()["remaining_views"] == 0

    assert_no_store(second)

    third = get_paste(client, paste["id"])

    assert_json_error(third, 404)

    fourth = get_paste(client, paste["id"])

    assert_json_error(fourth, 404)


@pytest.mark.parametrize(
    "html_first",
    [False, True]
)
def test_shared_view_consumption(client, html_first):

    paste = create_paste(
        client,
        max_views=2
    )

    paste_id = paste["id"]

    if html_first:

        first = get_paste_html(client, paste_id)
        second = get_paste(client, paste_id)

        assert second.json()["remaining_views"] == 0

    else:

        first = get_paste(client, paste_id)
        second = get_paste_html(client, paste_id)

        assert first.json()["remaining_views"] == 1

    assert first.status_code == 200
    assert second.status_code == 200

    assert_no_store(first)
    assert_no_store(second)

    json_response = get_paste(client, paste_id)

    assert_json_error(json_response, 404)

    html_response = get_paste_html(client, paste_id)

    assert html_response.status_code == 404

    assert "text/html" in html_response.headers[
        "content-type"
    ]

    assert_no_store(html_response)


# ==================================================
# DETERMINISTIC TTL TESTS
# ==================================================

def test_ttl_expiration_boundary(client):

    ttl = 5

    expires_at_ms = TEST_NOW_MS + ttl * 1000

    paste = create_paste(
        client,
        ttl_seconds=ttl,
        now_ms=TEST_NOW_MS
    )

    before = get_paste(
        client,
        paste["id"],
        now_ms=expires_at_ms - 1
    )

    assert before.status_code == 200, before.text

    body = before.json()

    assert body["remaining_views"] is None

    expected_expiry = datetime.fromtimestamp(
        expires_at_ms / 1000,
        tz=timezone.utc
    )

    assert parse_timestamp(
        body["expires_at"]
    ) == expected_expiry

    assert_no_store(before)

    exact = get_paste(
        client,
        paste["id"],
        now_ms=expires_at_ms
    )

    assert_json_error(exact, 404)

    after = get_paste(
        client,
        paste["id"],
        now_ms=expires_at_ms + 1
    )

    assert_json_error(after, 404)


def test_html_ttl_expiration_boundary(client):

    paste = create_paste(
        client,
        ttl_seconds=5,
        now_ms=TEST_NOW_MS
    )

    expiry = TEST_NOW_MS + 5000

    before = get_paste_html(
        client,
        paste["id"],
        now_ms=expiry - 1
    )

    assert before.status_code == 200

    assert "text/html" in before.headers[
        "content-type"
    ]

    assert_no_store(before)

    exact = get_paste_html(
        client,
        paste["id"],
        now_ms=expiry
    )

    assert exact.status_code == 404

    assert "text/html" in exact.headers[
        "content-type"
    ]

    assert_no_store(exact)


# ==================================================
# COMBINED TTL AND VIEW LIMITS
# ==================================================

def test_combined_limits_views_expire_first(client):

    paste = create_paste(
        client,
        ttl_seconds=60,
        max_views=2,
        now_ms=TEST_NOW_MS
    )

    paste_id = paste["id"]

    for expected_views in [1, 0]:

        response = get_paste(
            client,
            paste_id,
            now_ms=TEST_NOW_MS + 1000
        )

        assert response.status_code == 200

        assert response.json()[
            "remaining_views"
        ] == expected_views

    response = get_paste(
        client,
        paste_id,
        now_ms=TEST_NOW_MS + 2000
    )

    assert_json_error(response, 404)


def test_combined_limits_ttl_expires_first(client):

    paste = create_paste(
        client,
        ttl_seconds=5,
        max_views=10,
        now_ms=TEST_NOW_MS
    )

    paste_id = paste["id"]

    before = get_paste(
        client,
        paste_id,
        now_ms=TEST_NOW_MS + 4999
    )

    assert before.status_code == 200
    assert before.json()["remaining_views"] == 9

    expired = get_paste(
        client,
        paste_id,
        now_ms=TEST_NOW_MS + 5000
    )

    assert_json_error(expired, 404)

    html_response = get_paste_html(
        client,
        paste_id,
        now_ms=TEST_NOW_MS + 5001
    )

    assert html_response.status_code == 404
    assert_no_store(html_response)


def test_expired_request_does_not_consume_view(client):

    paste = create_paste(
        client,
        ttl_seconds=5,
        max_views=2,
        now_ms=TEST_NOW_MS
    )

    paste_id = paste["id"]

    expired = get_paste(
        client,
        paste_id,
        now_ms=TEST_NOW_MS + 5000
    )

    assert_json_error(expired, 404)

    # Rewind only the simulated test clock.
    # The failed request must not have consumed a view.

    valid = get_paste(
        client,
        paste_id,
        now_ms=TEST_NOW_MS + 4999
    )

    assert valid.status_code == 200
    assert valid.json()["remaining_views"] == 1


# ==================================================
# CONCURRENCY
# ==================================================

def test_parallel_view_consumption(client):

    paste = create_paste(
        client,
        max_views=2
    )

    paste_id = paste["id"]

    workers = 10

    barrier = threading.Barrier(workers)

    def fetch_paste(_):

        # Wait until all workers are ready.
        barrier.wait(timeout=15)

        return get_paste(client, paste_id)

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        responses = list(
            executor.map(
                fetch_paste,
                range(workers)
            )
        )

    successful = [
        response
        for response in responses
        if response.status_code == 200
    ]

    unavailable = [
        response
        for response in responses
        if response.status_code == 404
    ]

    statuses = [
        response.status_code
        for response in responses
    ]

    assert len(successful) == 2, statuses
    assert len(unavailable) == 8, statuses

    remaining_views = sorted([
        response.json()["remaining_views"]
        for response in successful
    ])

    assert remaining_views == [0, 1]

    for response in successful:

        assert_no_store(response)

    for response in unavailable:

        assert_json_error(response, 404)

    final = get_paste(client, paste_id)

    assert_json_error(final, 404)


# ==================================================
# INVALID PAYLOADS
# ==================================================

@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"content": ""},
        {"content": "   "},
        {"content": None},
        {"content": 123},
        {"content": True},
        {"content": []},
        {"content": {}},
        {"content": "hello\x00world"},

        {"content": "test", "ttl_seconds": 0},
        {"content": "test", "ttl_seconds": -1},
        {"content": "test", "ttl_seconds": 1.5},
        {"content": "test", "ttl_seconds": "5"},
        {"content": "test", "ttl_seconds": True},

        {"content": "test", "max_views": 0},
        {"content": "test", "max_views": -1},
        {"content": "test", "max_views": 1.5},
        {"content": "test", "max_views": "2"},
        {"content": "test", "max_views": True},

        {
            "content": "test",
            "max_views": 2147483648
        },

        {
            "content": "test",
            "ttl_seconds": 999999999999999
        }
    ]
)
def test_invalid_payloads(client, payload):

    response = client.post(
        "/api/pastes",
        json=payload
    )

    assert_json_error(response, 400)


def test_malformed_json(client):

    response = client.post(
        "/api/pastes",
        content='{"content": ',
        headers={
            "Content-Type": "application/json"
        }
    )

    assert_json_error(response, 400)


def test_explicit_null_limits(client):

    response = client.post(
        "/api/pastes",
        json={
            "content": "Null limits test",
            "ttl_seconds": None,
            "max_views": None
        }
    )

    assert response.status_code == 201

    paste_id = response.json()["id"]

    result = get_paste(client, paste_id)

    assert result.status_code == 200
    assert result.json()["remaining_views"] is None
    assert result.json()["expires_at"] is None


# ==================================================
# TEST CLOCK VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "invalid_timestamp",
    [
        "abc",
        "",
        "-1",
        "123.45",
        "253402300800000"
    ]
)
def test_invalid_test_timestamp(
    client,
    invalid_timestamp
):

    response = client.post(
        "/api/pastes",
        json={"content": "Invalid clock test"},
        headers={
            "x-test-now-ms": invalid_timestamp
        }
    )

    assert_json_error(response, 400)


def test_missing_test_header_uses_real_time(client):

    before_ms = time.time_ns() // 1_000_000

    paste = create_paste(
        client,
        ttl_seconds=300
    )

    after_ms = time.time_ns() // 1_000_000

    response = get_paste(client, paste["id"])

    assert response.status_code == 200

    expires_at = parse_timestamp(
        response.json()["expires_at"]
    )

    expires_at_ms = int(
        expires_at.timestamp() * 1000
    )

    # Allow modest clock skew between client and server.
    tolerance_ms = 10000

    assert (
        before_ms + 300000 - tolerance_ms
        <= expires_at_ms
        <= after_ms + 300000 + tolerance_ms
    )


# ==================================================
# DYNAMIC URL GENERATION
# ==================================================

def test_dynamic_url_matches_request_origin(client):

    paste = create_paste(client)

    expected_origin = urlsplit(BASE_URL)

    actual_url = urlsplit(paste["url"])

    assert actual_url.scheme == expected_origin.scheme
    assert actual_url.netloc == expected_origin.netloc

    assert actual_url.path == f"/p/{paste['id']}"


def test_forwarded_proto_url_generation(client):

    response = client.post(
        "/api/pastes",
        json={
            "content": "Forwarded protocol test"
        },
        headers={
            "x-forwarded-proto": "https"
        }
    )

    assert response.status_code == 201

    paste = response.json()

    parsed = urlsplit(paste["url"])

    assert parsed.scheme == "https"

    assert parsed.netloc == urlsplit(BASE_URL).netloc

    assert parsed.path == f"/p/{paste['id']}"


@pytest.mark.local_only
def test_custom_host_url_generation(client):

    response = client.post(
        "/api/pastes",
        json={
            "content": "Custom host test"
        },
        headers={
            "Host": "preview.example.com",
            "x-forwarded-proto": "https"
        }
    )

    assert response.status_code == 201

    paste = response.json()

    assert paste["url"] == (
        f"https://preview.example.com/p/{paste['id']}"
    )


# ==================================================
# HTML SAFETY AND XSS
# ==================================================

def test_html_xss_escaping(client):

    content = (
        "<script>alert('XSS')</script>\n"
        '<img src=x onerror="alert(1)">\n'
        "<h1>Hello</h1>\n"
        "A & B\n"
        "</pre><script>alert(2)</script>"
    )

    paste = create_paste(
        client,
        content=content
    )

    response = get_paste_html(
        client,
        paste["id"]
    )

    assert response.status_code == 200

    assert "text/html" in response.headers[
        "content-type"
    ]

    assert_no_store(response)

    assert html.escape(content) in response.text

    assert "<script>" not in response.text.lower()
    assert "<img src=x" not in response.text.lower()

    assert "<pre>" in response.text

    json_response = get_paste(
        client,
        paste["id"]
    )

    assert json_response.status_code == 200

    # HTML escaping must not modify stored content.
    assert json_response.json()["content"] == content


def test_content_whitespace_preserved(client):

    content = "    def hello():\n        print('Hello')\n"

    paste = create_paste(
        client,
        content=content
    )

    response = get_paste(client, paste["id"])

    assert response.status_code == 200
    assert response.json()["content"] == content

    html_response = get_paste_html(
        client,
        paste["id"]
    )

    assert html_response.status_code == 200

    assert html.escape(content) in html_response.text


# ==================================================
# MISSING PASTES
# ==================================================

@pytest.mark.parametrize(
    "paste_id",
    [
        "not-a-valid-uuid",
        "00000000-0000-0000-0000-000000000000"
    ]
)
def test_missing_paste(client, paste_id):

    response = get_paste(client, paste_id)

    assert_json_error(response, 404)

    html_response = get_paste_html(
        client,
        paste_id
    )

    assert html_response.status_code == 404

    assert "text/html" in html_response.headers[
        "content-type"
    ]

    assert_no_store(html_response)
