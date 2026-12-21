"""Regression tests for the local review dashboard server."""

import json
import threading
from hashlib import sha256
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from review_server import create_server


@pytest.fixture
def server_environment(tmp_path):
    """Create isolated benchmark and dashboard directories."""

    data_root = tmp_path / "benchmark"
    dashboard_root = tmp_path / "dashboard"

    data_root.mkdir()
    dashboard_root.mkdir()

    dataset = data_root / "sample"
    dataset.mkdir()

    pages = [
        {
            "source_filename": "science.pdf",
            "sha256": "a" * 64,
            "page_number": 1,
            "language": "guj",
            "extraction_method": "ocr_tesserocr",
            "text": "પ્રકાશસંશ્લેષણ",
            "issues": [],
        },
        {
            "source_filename": "science.pdf",
            "sha256": "a" * 64,
            "page_number": 2,
            "language": "hin",
            "extraction_method": "ocr_tesserocr",
            "text": "प्रकाश संश्लेषण",
            "issues": [],
        },
        {
            "source_filename": "science.pdf",
            "sha256": "a" * 64,
            "page_number": 3,
            "language": "eng",
            "extraction_method": "pypdf",
            "text": "Photosynthesis",
            "issues": [],
        },
    ]

    pages_path = dataset / "pages.json"

    pages_path.write_text(
        json.dumps(pages, ensure_ascii=False),
        encoding="utf-8",
    )

    nested = data_root / "parent" / "nested"
    nested.mkdir(parents=True)

    (nested / "pages.json").write_text(
        "[]",
        encoding="utf-8",
    )

    broken = data_root / "broken"
    broken.mkdir()

    (broken / "pages.json").write_text(
        "{invalid json",
        encoding="utf-8",
    )

    (dashboard_root / "index.html").write_text(
        "<html><body>Review Dashboard</body></html>",
        encoding="utf-8",
    )

    (dashboard_root / "style.css").write_text(
        "body { margin: 0; }",
        encoding="utf-8",
    )

    (dashboard_root / "app.js").write_text(
        "console.log('dashboard');",
        encoding="utf-8",
    )

    (dashboard_root / "private.txt").write_text(
        "PRIVATE DASHBOARD FILE",
        encoding="utf-8",
    )

    (tmp_path / "secret.txt").write_text(
        "PRIVATE EXTERNAL FILE",
        encoding="utf-8",
    )

    return {
        "data_root": data_root,
        "dashboard_root": dashboard_root,
        "pages_path": pages_path,
        "pages": pages,
    }


@pytest.fixture
def running_server(server_environment):
    """Start and stop an isolated localhost HTTP server."""

    server = create_server(
        data_root=server_environment["data_root"],
        dashboard_root=server_environment["dashboard_root"],
        host="127.0.0.1",
        port=0,
    )

    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.01},
        daemon=True,
    )

    thread.start()

    host, port = server.server_address

    environment = {
        **server_environment,
        "base_url": f"http://{host}:{port}",
        "server": server,
    }

    try:
        yield environment

    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _server_request(environment, path, method="GET"):
    """Return status, headers and raw response body."""

    request = Request(
        environment["base_url"] + path,
        method=method,
    )

    try:
        with urlopen(request, timeout=5) as response:
            return (
                response.status,
                response.headers,
                response.read(),
            )

    except HTTPError as response:
        with response:
            return (
                response.code,
                response.headers,
                response.read(),
            )


def _server_json(environment, path, method="GET"):
    """Read a UTF-8 JSON API response."""

    status, headers, body = _server_request(
        environment,
        path,
        method,
    )

    content_type = headers.get(
        "Content-Type",
        "",
    ).lower()

    assert "application/json" in content_type
    assert "charset=utf-8" in content_type

    return status, json.loads(
        body.decode("utf-8")
    )


def _server_dataset_url(endpoint, dataset_id):
    return endpoint + "?" + urlencode({
        "id": dataset_id,
    })


def test_review_server_health(running_server):
    status, data = _server_json(
        running_server,
        "/api/health",
    )

    assert status == 200
    assert data["status"] == "ok"


def test_review_server_localhost_binding(running_server):
    host, port = (
        running_server["server"].server_address
    )

    assert host == "127.0.0.1"
    assert port > 0


@pytest.mark.parametrize(
    "host",
    [
        "0.0.0.0",
        "192.168.1.10",
        "",
    ],
)
def test_review_server_rejects_nonlocal_binding(
    server_environment,
    host,
):
    with pytest.raises(ValueError):
        create_server(
            data_root=server_environment["data_root"],
            dashboard_root=server_environment["dashboard_root"],
            host=host,
            port=0,
        )


def test_review_server_dataset_discovery(running_server):
    status, data = _server_json(
        running_server,
        "/api/datasets",
    )

    assert status == 200

    datasets = data["datasets"]

    assert len(datasets) == 3

    assert {
        d["dataset_id"]
        for d in datasets
    } == {
        "sample",
        "parent/nested",
        "broken",
    }

    assert all(
        d["file_count"] == 1
        for d in datasets
    )


def test_review_server_dataset_loading(running_server):
    status, data = _server_json(
        running_server,
        "/api/dataset?id=sample",
    )

    assert status == 200
    assert data["dataset_id"] == "sample"
    assert data["file_count"] == 1
    assert data["errors"] == []
    assert len(data["data"]["pages"]) == 3


def test_review_server_multilingual_content(running_server):
    status, data = _server_json(
        running_server,
        "/api/dataset?id=sample",
    )

    assert status == 200

    pages = data["data"]["pages"]

    assert pages[0]["text"] == "પ્રકાશસંશ્લેષણ"
    assert pages[1]["text"] == "प्रकाश संश्लेषण"
    assert pages[2]["text"] == "Photosynthesis"


def test_review_server_nested_dataset(running_server):
    path = _server_dataset_url(
        "/api/dataset",
        "parent/nested",
    )

    status, data = _server_json(
        running_server,
        path,
    )

    assert status == 200
    assert data["dataset_id"] == "parent/nested"
    assert data["data"]["pages"] == []
    assert data["errors"] == []


def test_review_server_dataset_statistics(running_server):
    status, data = _server_json(
        running_server,
        "/api/statistics?id=sample",
    )

    assert status == 200
    assert data["dataset_id"] == "sample"
    assert data["overview"]["loaded_files"] == 1
    assert data["overview"]["error_count"] == 0
    assert data["drafts"] is None

    assert data["pages"]["total"] == 3

    assert data["pages"]["by_language"] == {
        "eng": 1,
        "hin": 1,
        "guj": 1,
    }

    assert data["pages"]["by_method"] == {
        "ocr_tesserocr": 2,
        "pypdf": 1,
    }


def test_review_server_empty_statistics(running_server):
    path = _server_dataset_url(
        "/api/statistics",
        "parent/nested",
    )

    status, data = _server_json(
        running_server,
        path,
    )

    assert status == 200
    assert data["pages"]["total"] == 0
    assert data["pages"]["by_language"] == {}
    assert data["drafts"] is None


def test_review_server_invalid_dataset_file(running_server):
    status, data = _server_json(
        running_server,
        "/api/dataset?id=broken",
    )

    assert status == 200
    assert data["dataset_id"] == "broken"
    assert data["data"] == {}
    assert len(data["errors"]) == 1

    assert data["errors"][0]["category"] == "pages"


def test_review_server_invalid_file_statistics(running_server):
    status, data = _server_json(
        running_server,
        "/api/statistics?id=broken",
    )

    assert status == 200
    assert data["overview"]["file_count"] == 1
    assert data["overview"]["loaded_files"] == 0
    assert data["overview"]["error_count"] == 1
    assert data["pages"] is None


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/dataset",
        "/api/statistics",
    ],
)
def test_review_server_missing_dataset_id(
    running_server,
    endpoint,
):
    status, data = _server_json(
        running_server,
        endpoint,
    )

    assert status == 400
    assert isinstance(data["error"], str)


@pytest.mark.parametrize(
    "query",
    [
        "?id=",
        "?id=%20",
        "?id=sample&id=broken",
        "?unknown=sample",
    ],
)
def test_review_server_invalid_query(
    running_server,
    query,
):
    status, data = _server_json(
        running_server,
        "/api/dataset" + query,
    )

    assert status == 400
    assert isinstance(data["error"], str)


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/dataset",
        "/api/statistics",
    ],
)
def test_review_server_unknown_dataset(
    running_server,
    endpoint,
):
    status, data = _server_json(
        running_server,
        endpoint + "?id=missing",
    )

    assert status == 404
    assert isinstance(data["error"], str)


@pytest.mark.parametrize(
    "dataset_id",
    [
        "..",
        "../outside",
        "../../outside",
        "/outside",
        "C:/outside",
        "..\\outside",
        "sample/../../outside",
    ],
)
def test_review_server_unsafe_dataset_id(
    running_server,
    dataset_id,
):
    path = _server_dataset_url(
        "/api/dataset",
        dataset_id,
    )

    status, data = _server_json(
        running_server,
        path,
    )

    assert status == 400
    assert isinstance(data["error"], str)


def test_review_server_unknown_api(running_server):
    status, data = _server_json(
        running_server,
        "/api/unknown",
    )

    assert status == 404
    assert isinstance(data["error"], str)


@pytest.mark.parametrize(
    "path,mime,expected",
    [
        (
            "/",
            "text/html",
            "Review Dashboard",
        ),
        (
            "/style.css",
            "text/css",
            "margin: 0",
        ),
        (
            "/app.js",
            "text/javascript",
            "console.log",
        ),
    ],
)
def test_review_server_static_assets(
    running_server,
    path,
    mime,
    expected,
):
    status, headers, body = _server_request(
        running_server,
        path,
    )

    assert status == 200
    assert mime in headers["Content-Type"]
    assert expected in body.decode("utf-8")


@pytest.mark.parametrize(
    "path",
    [
        "/private.txt",
        "/secret.txt",
        "/../secret.txt",
        "/%2e%2e/secret.txt",
        "/%2e%2e%2fsecret.txt",
        "/benchmark/sample/pages.json",
        "/review_server.py",
        "/.git/config",
    ],
)
def test_review_server_blocks_arbitrary_files(
    running_server,
    path,
):
    status, headers, body = _server_request(
        running_server,
        path,
    )

    assert status in (400, 404)
    assert b"PRIVATE EXTERNAL FILE" not in body
    assert b"PRIVATE DASHBOARD FILE" not in body


def test_review_server_missing_static_asset(running_server):
    path = (
        running_server["dashboard_root"]
        / "style.css"
    )

    path.unlink()

    status, _, _ = _server_request(
        running_server,
        "/style.css",
    )

    assert status == 404


@pytest.mark.parametrize(
    "method",
    [
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
    ],
)
def test_review_server_read_only_methods(
    running_server,
    method,
):
    status, headers, body = _server_request(
        running_server,
        "/api/dataset?id=sample",
        method,
    )

    assert status == 405
    assert "GET" in headers.get("Allow", "")


def test_review_server_fresh_data_loading(running_server):
    status, before = _server_json(
        running_server,
        "/api/statistics?id=sample",
    )

    assert status == 200
    assert before["pages"]["total"] == 3

    running_server["pages_path"].write_text(
        "[]",
        encoding="utf-8",
    )

    status, after = _server_json(
        running_server,
        "/api/statistics?id=sample",
    )

    assert status == 200
    assert after["pages"]["total"] == 0


def test_review_server_fresh_dataset_discovery(
    running_server,
):
    status, before = _server_json(
        running_server,
        "/api/datasets",
    )

    assert status == 200
    assert len(before["datasets"]) == 3

    new_dataset = (
        running_server["data_root"]
        / "new_dataset"
    )

    new_dataset.mkdir()

    (new_dataset / "pages.json").write_text(
        "[]",
        encoding="utf-8",
    )

    status, after = _server_json(
        running_server,
        "/api/datasets",
    )

    assert status == 200
    assert len(after["datasets"]) == 4


def test_review_server_file_preservation(running_server):
    root = running_server["data_root"]

    before = {
        path: sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }

    for endpoint in (
        "/api/health",
        "/api/datasets",
        "/api/dataset?id=sample",
        "/api/statistics?id=sample",
        "/api/dataset?id=broken",
    ):
        status, _ = _server_json(
            running_server,
            endpoint,
        )

        assert status == 200

    after = {
        path: sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }

    assert before == after


def test_review_server_response_content_length(
    running_server,
):
    status, headers, body = _server_request(
        running_server,
        "/api/dataset?id=sample",
    )

    assert status == 200

    assert int(
        headers["Content-Length"]
    ) == len(body)


def test_review_server_no_cache(running_server):
    status, headers, _ = _server_request(
        running_server,
        "/api/statistics?id=sample",
    )

    assert status == 200
    assert "no-store" in headers.get(
        "Cache-Control",
        "",
    )


def test_review_server_repeated_requests(running_server):
    path = "/api/statistics?id=sample"

    first_status, first = _server_json(
        running_server,
        path,
    )

    second_status, second = _server_json(
        running_server,
        path,
    )

    assert first_status == second_status == 200
    assert first == second


def test_review_server_root_dataset(running_server):
    root = running_server["data_root"]

    (root / "pages.json").write_text(
        "[]",
        encoding="utf-8",
    )

    status, data = _server_json(
        running_server,
        "/api/dataset?id=.",
    )

    assert status == 200
    assert data["dataset_id"] == "."
    assert data["data"]["pages"] == []


def test_review_server_empty_inventory(running_server):
    root = running_server["data_root"]

    for path in root.rglob("pages.json"):
        path.unlink()

    status, data = _server_json(
        running_server,
        "/api/datasets",
    )

    assert status == 200
    assert data["datasets"] == []


def test_review_server_error_does_not_expose_root(
    running_server,
):
    status, data = _server_json(
        running_server,
        "/api/dataset?id=missing",
    )

    assert status == 404

    assert str(
        running_server["data_root"]
    ) not in data["error"]