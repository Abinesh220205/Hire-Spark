"""File storage: local disk for development, S3-compatible object storage for production."""
import io
from pathlib import Path

from ..config import get_settings

settings = get_settings()


class LocalStorage:
    def __init__(self) -> None:
        self.root: Path = settings.upload_dir
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, key: str, data: bytes, content_type: str | None = None) -> str:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def read(self, key: str) -> bytes:
        return (self.root / key).read_bytes()

    def exists(self, key: str) -> bool:
        return (self.root / key).is_file()


class S3Storage:
    def __init__(self) -> None:
        import boto3

        self.bucket = settings.s3_bucket
        self.client = boto3.client("s3", region_name=settings.s3_region, endpoint_url=settings.s3_endpoint_url)

    def save(self, key: str, data: bytes, content_type: str | None = None) -> str:
        extra = {"ContentType": content_type} if content_type else {}
        self.client.upload_fileobj(io.BytesIO(data), self.bucket, key, ExtraArgs=extra)
        return key

    def read(self, key: str) -> bytes:
        buf = io.BytesIO()
        self.client.download_fileobj(self.bucket, key, buf)
        return buf.getvalue()

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False


_storage = None


def get_storage():
    global _storage
    if _storage is None or (settings.storage_backend == "local" and _storage.root != settings.upload_dir):
        _storage = S3Storage() if settings.storage_backend == "s3" and settings.s3_bucket else LocalStorage()
    return _storage
