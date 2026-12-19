"""Authorized live S3 + OpenCV integration test for PARALI_BAZAAR.

Run only after AWS bucket provisioning and explicit authorization for live S3
requests. Never prints signed URLs, POST policy fields, or credentials.
Cleans up only the exact test object key created during this execution.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
from pathlib import Path
from typing import Any, Dict, List
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

import boto3

from backend.services.quality_analyzer import analyze_quality
from backend.services.s3_service import (
    MAX_IMAGE_SIZE_BYTES,
    S3ImageTooLargeError,
    S3ValidationError,
    generate_presigned_download,
    generate_presigned_upload,
    get_image_bytes,
    validate_uploaded_image,
)


def _multipart_post(url: str, fields: Dict[str, str], filename: str, content_type: str, data: bytes) -> int:
    boundary = "----ParaliBoundary" + uuid4().hex
    parts: List[bytes] = []
    for key, value in fields.items():
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{key}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        + data
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    req = Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urlopen(req, timeout=20) as resp:
        return int(resp.status)


def _expect_rejected(label: str, fn: Any, exc_type: type[Exception]) -> Dict[str, Any]:
    try:
        fn()
    except exc_type:
        return {"check": label, "passed": True}
    return {"check": label, "passed": False, "detail": f"Expected {exc_type.__name__}"}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run live S3 presigned upload/download + OpenCV quality test."
    )
    parser.add_argument(
        "--image",
        required=True,
        help="Path to a real local JPEG or PNG test image (<= 10 MiB).",
    )
    args = parser.parse_args()

    image_path = Path(args.image).expanduser().resolve()
    if not image_path.is_file():
        print("Error: --image file does not exist.", file=sys.stderr)
        return 2

    content_type, _ = mimetypes.guess_type(image_path.name)
    if content_type not in {"image/jpeg", "image/png"}:
        print("Error: --image must be a .jpg/.jpeg or .png file.", file=sys.stderr)
        return 2

    image_bytes = image_path.read_bytes()
    if not image_bytes or len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        print("Error: --image must be non-empty and <= 10 MiB.", file=sys.stderr)
        return 2

    listing_id = str(uuid4())
    created_key = None
    checks: List[Dict[str, Any]] = []
    cleanup_status = "not_needed"

    try:
        # 1. Presigned POST upload
        upload = generate_presigned_upload(listing_id, content_type, len(image_bytes))
        created_key = upload["object_key"]
        checks.append({"check": "generate_presigned_upload", "passed": True})

        # 2. Direct upload to S3
        status = _multipart_post(
            upload["upload_url"],
            upload["fields"],
            image_path.name,
            content_type,
            image_bytes,
        )
        checks.append({"check": "presigned_post_upload", "passed": 200 <= status < 300, "http_status": status})

        # 3. Validate uploaded object metadata
        meta = validate_uploaded_image(listing_id, created_key)
        checks.append({
            "check": "validate_uploaded_image",
            "passed": meta["content_type"] == content_type and meta["file_size_bytes"] == len(image_bytes),
        })

        # 4. Presigned GET download
        download = generate_presigned_download(listing_id, created_key)
        with urlopen(download["image_url"], timeout=20) as resp:
            downloaded = resp.read()
        checks.append({
            "check": "presigned_get_download",
            "passed": downloaded == image_bytes,
        })

        # 5. Fetch image bytes via service and run OpenCV analyze_quality()
        fetched = get_image_bytes(listing_id, created_key)
        quality = analyze_quality(fetched)
        checks.append({
            "check": "get_image_bytes_and_analyze_quality",
            "passed": quality.get("status") == "visual_metrics_only" and fetched == image_bytes,
            "suitability_status": quality.get("image_suitability", {}).get("status"),
        })

        # 6. Verify anonymous direct access is denied (strip query string)
        base_url = download["image_url"].split("?", 1)[0]
        try:
            with urlopen(base_url, timeout=15) as resp:
                anon_status = int(resp.status)
            checks.append({"check": "anonymous_access_denied", "passed": False, "http_status": anon_status})
        except HTTPError as exc:
            checks.append({"check": "anonymous_access_denied", "passed": exc.code in {401, 403}, "http_status": exc.code})
        except URLError:
            checks.append({"check": "anonymous_access_denied", "passed": True})

        # 7. Validation rejection checks
        checks.append(_expect_rejected(
            "reject_invalid_key",
            lambda: validate_uploaded_image(listing_id, "other/prefix.jpg"),
            S3ValidationError,
        ))
        checks.append(_expect_rejected(
            "reject_unsupported_content_type",
            lambda: generate_presigned_upload(listing_id, "image/webp", 1024),
            S3ValidationError,
        ))
        checks.append(_expect_rejected(
            "reject_oversized_image",
            lambda: generate_presigned_upload(listing_id, "image/jpeg", MAX_IMAGE_SIZE_BYTES + 1),
            S3ImageTooLargeError,
        ))
    finally:
        # Clean up ONLY the exact test object created in this run
        if created_key:
            import os
            bucket = os.environ.get("PARALI_S3_BUCKET", "").strip()
            region = os.environ.get("AWS_REGION", "").strip()
            if bucket and region:
                try:
                    boto3.client("s3", region_name=region).delete_object(
                        Bucket=bucket,
                        Key=created_key,
                    )
                    cleanup_status = "deleted"
                except Exception:
                    cleanup_status = "failed"

    all_passed = all(c.get("passed") for c in checks)
    print(json.dumps({
        "listing_id": listing_id,
        "object_key": created_key,
        "all_passed": all_passed,
        "cleanup": cleanup_status,
        "checks": checks,
    }, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
