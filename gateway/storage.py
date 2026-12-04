"""Media storage abstraction: private Cloud Storage or explicitly configured local storage."""

from __future__ import annotations

import os
from pathlib import Path
import hashlib

class MediaStorageError(RuntimeError): pass


class MediaStorage:
    """Stores challan & damage photos in GCS (when GCS_BUCKET is set) or local disk."""

    def __init__(self, local_dir: Path, bucket_name: str | None = None) -> None:
        self.local_dir = local_dir
        self.bucket_name = bucket_name or os.getenv("GCS_BUCKET")

    def save_bytes(self, filename: str, data: bytes, content_type: str = "image/jpeg") -> str:
        """Save durably and return a permanent, authenticated application URL."""
        self._safe_name(filename)
        if self.bucket_name:
            try:
                from google.cloud import storage

                client = storage.Client()
                bucket = client.bucket(self.bucket_name)
                blob = bucket.blob(f"uploads/{filename}")
                blob.upload_from_string(data, content_type=content_type)
            except Exception as exc:
                raise MediaStorageError('Durable image storage is unavailable. The upload was not accepted.') from exc
        self.local_dir.mkdir(parents=True, exist_ok=True)
        (self.local_dir / filename).write_bytes(data)
        return f"/api/uploads/{filename}"

    def _safe_name(self,filename):
        if Path(filename).name!=filename or filename in {'','.','..'} or '\\' in filename:
            raise MediaStorageError('Invalid media filename')

    def local_path(self,filename,expected_hash=None):
        self._safe_name(filename)
        target=self.local_dir/filename
        if not target.exists() and self.bucket_name:
            try:
                from google.cloud import storage
                blob=storage.Client().bucket(self.bucket_name).blob('uploads/'+filename)
                blob.reload()
                if (blob.size or 0)>12*1024*1024: raise MediaStorageError('Stored image is too large')
                data=blob.download_as_bytes()
                self.local_dir.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
            except Exception as exc:
                raise MediaStorageError('The stored image could not be retrieved.') from exc
        if not target.exists(): raise FileNotFoundError(filename)
        if expected_hash and hashlib.sha256(target.read_bytes()).hexdigest()!=expected_hash:
            raise MediaStorageError('The stored image failed its integrity check.')
        return target
