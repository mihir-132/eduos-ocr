"""Read-only local HTTP server for the EduOS review dashboard."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PureWindowsPath
from urllib.parse import parse_qs, urlsplit

from eduos_ocr.review_data import (
    ReviewDataError,
    build_dataset_statistics,
    discover_datasets,
    load_dataset,
)


# --------------------------------------------------
# Server configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent

DEFAULT_DATA_ROOT = PROJECT_ROOT / "accuracy_benchmark"
DEFAULT_DASHBOARD_ROOT = PROJECT_ROOT / "review_dashboard"

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

STATIC_ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}


# --------------------------------------------------
# Request validation
# --------------------------------------------------

def _validate_dataset_id(dataset_id):
    """Validate a dataset identifier without opening files."""

    if not isinstance(dataset_id, str):
        raise ValueError("Dataset ID must be a string.")

    if not dataset_id.strip():
        raise ValueError("Dataset ID cannot be empty.")

    if dataset_id != dataset_id.strip():
        raise ValueError("Invalid dataset ID whitespace.")

    if any(ord(character) < 32 for character in dataset_id):
        raise ValueError("Invalid dataset ID characters.")

    if "\\" in dataset_id or ":" in dataset_id:
        raise ValueError("Invalid dataset ID path.")

    windows_path = PureWindowsPath(dataset_id)

    if windows_path.drive or windows_path.root:
        raise ValueError("Absolute dataset paths are prohibited.")

    if dataset_id == ".":
        return dataset_id

    parts = dataset_id.split("/")

    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("Invalid dataset ID path components.")

    return dataset_id


def _parse_dataset_query(query):
    """Require exactly one dataset ID query parameter."""

    parameters = parse_qs(
        query,
        keep_blank_values=True,
        strict_parsing=True,
        encoding="utf-8",
        errors="strict",
        max_num_fields=10,
    )

    if set(parameters) != {"id"}:
        raise ValueError(
            "Exactly one dataset ID parameter is required."
        )

    values = parameters["id"]

    if len(values) != 1:
        raise ValueError(
            "Exactly one dataset ID is required."
        )

    return _validate_dataset_id(values[0])


# --------------------------------------------------
# HTTP request handler
# --------------------------------------------------

class ReviewRequestHandler(BaseHTTPRequestHandler):
    """Serve approved dashboard assets and read-only API data."""

    server_version = "EduOSReview/1.0"
    sys_version = ""

    def _send_response(
        self,
        status,
        body,
        content_type,
        extra_headers=None,
    ):
        """Send a complete HTTP response."""

        self.send_response(status)

        self.send_header(
            "Content-Type",
            content_type,
        )

        self.send_header(
            "Content-Length",
            str(len(body)),
        )

        self.send_header(
            "Cache-Control",
            "no-store",
        )

        self.send_header(
            "X-Content-Type-Options",
            "nosniff",
        )

        self.send_header(
            "X-Frame-Options",
            "DENY",
        )

        self.send_header(
            "Referrer-Policy",
            "no-referrer",
        )

        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; "
            "object-src 'none'; "
            "base-uri 'none'; "
            "frame-ancestors 'none'",
        )

        if extra_headers:
            for name, value in extra_headers.items():
                self.send_header(name, value)

        self.end_headers()

        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(
        self,
        status,
        payload,
        extra_headers=None,
    ):
        """Serialize a UTF-8 JSON response."""

        body = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

        self._send_response(
            status,
            body,
            "application/json; charset=utf-8",
            extra_headers,
        )

    def _send_error_json(
        self,
        status,
        message,
        extra_headers=None,
    ):
        """Return a structured API error."""

        self._send_json(
            status,
            {"error": message},
            extra_headers,
        )

    def _valid_host(self):
        """Reject requests addressed to non-local hostnames."""

        values = self.headers.get_all("Host", [])

        if len(values) != 1:
            return False

        port = self.server.server_address[1]

        allowed = {
            "127.0.0.1",
            f"127.0.0.1:{port}",
            "localhost",
            f"localhost:{port}",
        }

        return values[0].lower() in allowed

    # ----------------------------------------------
    # Static dashboard assets
    # ----------------------------------------------

    def _serve_static_asset(self, route):
        """Serve only explicitly approved dashboard files."""

        asset = STATIC_ASSETS.get(route)

        if asset is None:
            self._send_error_json(
                404,
                "Resource not found.",
            )
            return

        filename, mime_type = asset

        root = self.server.dashboard_root

        try:
            path = (root / filename).resolve(
                strict=True
            )

            if not path.is_relative_to(root):
                self._send_error_json(
                    404,
                    "Resource not found.",
                )
                return

            if not path.is_file():
                self._send_error_json(
                    404,
                    "Resource not found.",
                )
                return

            body = path.read_bytes()

        except (OSError, RuntimeError, ValueError):
            self._send_error_json(
                404,
                "Dashboard asset not available.",
            )
            return

        self._send_response(
            200,
            body,
            f"{mime_type}; charset=utf-8",
        )

    # ----------------------------------------------
    # Dataset API
    # ----------------------------------------------

    def _serve_dataset_inventory(self):
        """Discover currently available datasets."""

        datasets = discover_datasets(
            self.server.data_root
        )

        self._send_json(
            200,
            {"datasets": datasets},
        )

    def _serve_selected_dataset(
        self,
        route,
        query,
    ):
        """Load one dataset or calculate its statistics."""

        try:
            dataset_id = _parse_dataset_query(query)

        except (ValueError, UnicodeError):
            self._send_error_json(
                400,
                "Invalid dataset ID query.",
            )
            return

        datasets = discover_datasets(
            self.server.data_root
        )

        available_ids = {
            dataset["dataset_id"]
            for dataset in datasets
        }

        if dataset_id not in available_ids:
            self._send_error_json(
                404,
                "Dataset not found.",
            )
            return

        loaded = load_dataset(
            self.server.data_root,
            dataset_id,
        )

        if route == "/api/statistics":
            payload = build_dataset_statistics(
                loaded
            )
        else:
            payload = loaded

        self._send_json(
            200,
            payload,
        )

    # ----------------------------------------------
    # HTTP routing
    # ----------------------------------------------

    def do_GET(self):
        """Handle approved read-only GET requests."""

        if not self._valid_host():
            self._send_error_json(
                400,
                "Invalid request host.",
            )
            return

        try:
            parsed = urlsplit(self.path)

            if parsed.scheme or parsed.netloc:
                self._send_error_json(
                    400,
                    "Invalid request path.",
                )
                return

            route = parsed.path
            query = parsed.query

        except ValueError:
            self._send_error_json(
                400,
                "Invalid request URL.",
            )
            return

        try:
            if route == "/api/health":
                if query:
                    self._send_error_json(
                        400,
                        "Unexpected query parameters.",
                    )
                    return

                self._send_json(
                    200,
                    {"status": "ok"},
                )

            elif route == "/api/datasets":
                if query:
                    self._send_error_json(
                        400,
                        "Unexpected query parameters.",
                    )
                    return

                self._serve_dataset_inventory()

            elif route in (
                "/api/dataset",
                "/api/statistics",
            ):
                self._serve_selected_dataset(
                    route,
                    query,
                )

            elif route in STATIC_ASSETS:
                self._serve_static_asset(route)

            else:
                self._send_error_json(
                    404,
                    "Resource not found.",
                )

        except (BrokenPipeError, ConnectionResetError):
            # The browser disconnected before completion.
            return

        except (ReviewDataError, OSError, ValueError):
            self.log_error(
                "Dashboard data request failed."
            )

            self._send_error_json(
                500,
                "Unable to process dashboard data.",
            )

    def _method_not_allowed(self):
        """Reject unsupported HTTP methods."""

        self._send_error_json(
            405,
            "Only GET requests are supported.",
            {"Allow": "GET"},
        )

    do_POST = _method_not_allowed
    do_PUT = _method_not_allowed
    do_PATCH = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_HEAD = _method_not_allowed
    do_OPTIONS = _method_not_allowed
    do_TRACE = _method_not_allowed
    do_CONNECT = _method_not_allowed


# --------------------------------------------------
# Server creation
# --------------------------------------------------

class ReviewHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server restricted to local review work."""

    daemon_threads = True


def create_server(
    *,
    data_root=DEFAULT_DATA_ROOT,
    dashboard_root=DEFAULT_DASHBOARD_ROOT,
    host=DEFAULT_HOST,
    port=DEFAULT_PORT,
):
    """Create a configurable localhost-only HTTP server."""

    if host != "127.0.0.1":
        raise ValueError(
            "Review server must bind to 127.0.0.1."
        )

    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError(
            "Port must be an integer between 0 and 65535."
        )

    data_root = Path(data_root).resolve()
    dashboard_root = Path(dashboard_root).resolve()

    if not data_root.is_dir():
        raise ValueError(
            "Benchmark data directory does not exist."
        )

    server = ReviewHTTPServer(
        (host, port),
        ReviewRequestHandler,
    )

    server.data_root = data_root
    server.dashboard_root = dashboard_root

    return server


# --------------------------------------------------
# Command-line entry point
# --------------------------------------------------

def main():
    """Start the local EduOS review dashboard."""

    parser = argparse.ArgumentParser(
        description="EduOS local review dashboard"
    )

    parser.add_argument(
        "--data-root",
        type=Path,
        default=DEFAULT_DATA_ROOT,
        help="Benchmark data directory.",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help="Local HTTP port. Default: 8765.",
    )

    args = parser.parse_args()

    try:
        server = create_server(
            data_root=args.data_root,
            port=args.port,
        )

    except (OSError, ValueError) as exc:
        parser.exit(
            1,
            f"Unable to start review server: {exc}\n",
        )

    host, port = server.server_address

    print()
    print("=" * 60)
    print("EduOS Review Dashboard")
    print("=" * 60)
    print(f"Dashboard: http://{host}:{port}/")
    print(f"Health API: http://{host}:{port}/api/health")
    print(f"Data root: {server.data_root}")
    print("Access mode: Localhost / Read-only")
    print("Press Ctrl+C to stop the server.")
    print("=" * 60)
    print()

    try:
        server.serve_forever(
            poll_interval=0.25
        )

    except KeyboardInterrupt:
        print()
        print("Stopping review server...")

    finally:
        server.server_close()
        print("Review server stopped.")


if __name__ == "__main__":
    main()