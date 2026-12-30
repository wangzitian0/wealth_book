"""File store delegation to `infra2_sdk.storage.S3` against a local stand-in endpoint."""

import asyncio
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from wealth_book.platform import files
from wealth_book.platform.errors import NotFound, Unavailable

BUCKET = "wealth-book-test"
ACCESS_KEY = "test-access-key-secret"
SECRET_KEY = "test-secret-key-value"


def _error_xml(code: str, message: str) -> bytes:
    return f"<Error><Code>{code}</Code><Message>{message}</Message></Error>".encode()


class _FakeS3:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}
        store = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def _send(self, status: int, body: bytes, content_type: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _split(self) -> tuple[str, str]:
                bucket, _, key = self.path.lstrip("/").partition("/")
                return bucket, key

            def do_PUT(self) -> None:
                bucket, key = self._split()
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length)
                if bucket != BUCKET:
                    self._send(404, _error_xml("NoSuchBucket", f"missing {SECRET_KEY}"), "application/xml")
                    return
                store.objects[key] = (body, self.headers.get("Content-Type", ""))
                self.send_response(200)
                self.send_header("ETag", '"test-etag"')
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self) -> None:
                bucket, key = self._split()
                if bucket != BUCKET:
                    self._send(404, _error_xml("NoSuchBucket", f"missing {SECRET_KEY}"), "application/xml")
                    return
                if key not in store.objects:
                    self._send(404, _error_xml("NoSuchKey", f"missing {SECRET_KEY}"), "application/xml")
                    return
                body, content_type = store.objects[key]
                self._send(200, body, content_type)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def s3_env(monkeypatch):
    stand_in = _FakeS3()

    def configure(*, bucket: str = BUCKET, endpoint: str = stand_in.url) -> None:
        monkeypatch.setenv("S3_ENDPOINT", endpoint)
        monkeypatch.setenv("S3_BUCKET", bucket)
        monkeypatch.setenv("S3_ACCESS_KEY", ACCESS_KEY)
        monkeypatch.setenv("S3_SECRET_KEY", SECRET_KEY)
        monkeypatch.setenv("NO_PROXY", "127.0.0.1")
        files._s3.cache_clear()

    configure()
    yield stand_in, configure
    files._s3.cache_clear()
    stand_in.server.shutdown()
    stand_in.server.server_close()


def test_put_and_get_round_trip(s3_env) -> None:
    stand_in, _ = s3_env
    asyncio.run(files.put("files/doc-1", b"%PDF-sample", "application/pdf"))
    assert stand_in.objects["files/doc-1"] == (b"%PDF-sample", "application/pdf")
    assert asyncio.run(files.get("files/doc-1")) == b"%PDF-sample"


def test_get_missing_key_raises_not_found(s3_env) -> None:
    with pytest.raises(NotFound, match="File not found") as failure:
        asyncio.run(files.get("files/missing"))
    assert SECRET_KEY not in str(failure.value)
    assert SECRET_KEY not in str(failure.value.__cause__)


def test_wrong_bucket_raises_unavailable_without_secrets(s3_env, caplog) -> None:
    _, configure = s3_env
    configure(bucket="wrong-bucket")
    with pytest.raises(Unavailable, match="The file store is not available") as put_error:
        asyncio.run(files.put("files/doc-1", b"data", "text/csv"))
    with pytest.raises(Unavailable, match="The file store is not available") as get_error:
        asyncio.run(files.get("files/doc-1"))
    for text in (
        str(put_error.value),
        str(put_error.value.__cause__),
        str(get_error.value),
        str(get_error.value.__cause__),
        caplog.text,
    ):
        assert SECRET_KEY not in text
        assert ACCESS_KEY not in text
