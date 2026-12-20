"""Private S3 image storage helpers for listing photos.

The bucket must remain private. Presigned URLs are temporary bearer
credentials, and presigned POSTs can be reused until they expire. Callers must
track issued upload keys and sessions, authorize listings independently, and
protect confirmed objects against replacement.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple
from uuid import UUID, uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    ConnectionClosedError,
    CredentialRetrievalError,
    EndpointConnectionError,
    HTTPClientError,
    NoCredentialsError,
    PartialCredentialsError,
    ReadTimeoutError,
    TokenRetrievalError,
)


MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024
PRESIGNED_URL_EXPIRY_SECONDS = 300
_SUPPORTED_CONTENT_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
}
_OBJECT_KEY_PATTERN = re.compile(
    r"^listings/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
    r"[0-9a-f]{4}-[0-9a-f]{12})/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-"
    r"[89ab][0-9a-f]{3}-[0-9a-f]{12})(\.jpg|\.png)$"
)
_S3_CLIENT: Any = None
_S3_CLIENT_REGION: Optional[str] = None


class S3ServiceError(Exception):
    """Base class for safe, public-facing S3 service errors."""


class S3ConfigurationError(S3ServiceError):
    """Raised when S3 configuration or AWS credentials are unavailable."""


class S3ValidationError(S3ServiceError):
    """Raised when a listing, object key, or image metadata is invalid."""


class S3ObjectNotFoundError(S3ServiceError):
    """Raised when S3 confirms that the requested object does not exist."""


class S3ImageTooLargeError(S3ValidationError):
    """Raised when an image exceeds the service's size limit."""


class S3AccessError(S3ServiceError):
    """Raised when AWS denies access to the requested bucket or object."""


class S3UnavailableError(S3ServiceError):
    """Raised when the S3 service cannot be reached or is temporarily failing."""


def _validated_listing_uuid(listing_id: str) -> str:
    if not isinstance(listing_id, str) or not listing_id:
        raise S3ValidationError("listing_id must be a UUID.")
    try:
        return str(UUID(listing_id))
    except (ValueError, AttributeError) as error:
        raise S3ValidationError("listing_id must be a valid UUID.") from error


def _validated_object_key(listing_id: str, object_key: str) -> Tuple[str, str]:
    listing_uuid = _validated_listing_uuid(listing_id)
    if not isinstance(object_key, str):
        raise S3ValidationError("object_key is invalid.")

    match = _OBJECT_KEY_PATTERN.fullmatch(object_key)
    if match is None or match.group(1) != listing_uuid:
        raise S3ValidationError("object_key is not a valid key for this listing.")
    if str(UUID(match.group(2))) != match.group(2):
        raise S3ValidationError("object_key is not a valid key for this listing.")
    return object_key, match.group(3)


def _get_bucket_and_region() -> Tuple[str, str]:
    bucket = os.environ.get("PARALI_S3_BUCKET", "").strip()
    region = os.environ.get("AWS_REGION", "").strip()
    if not bucket or not region:
        raise S3ConfigurationError(
            "PARALI_S3_BUCKET and AWS_REGION must be configured."
        )
    return bucket, region


def _get_s3_client() -> Tuple[Any, str]:
    global _S3_CLIENT, _S3_CLIENT_REGION
    bucket, region = _get_bucket_and_region()
    if _S3_CLIENT is None or _S3_CLIENT_REGION != region:
        try:
            _S3_CLIENT = boto3.client(
                "s3",
                region_name=region,
                endpoint_url=f"https://s3.{region}.amazonaws.com",  # NEW
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "virtual"},  # NEW
                    connect_timeout=5,
                    read_timeout=10,
                    retries={"max_attempts": 3, "mode": "standard"},
                ),
            )
        except (BotoCoreError, ClientError) as error:
            _raise_s3_error(error)
        _S3_CLIENT_REGION = region
    return _S3_CLIENT, bucket


def _raise_s3_error(error: Exception) -> None:
    if isinstance(error, (NoCredentialsError, PartialCredentialsError,
                          CredentialRetrievalError, TokenRetrievalError)):
        raise S3ConfigurationError("AWS credentials are unavailable or invalid.") from error

    if isinstance(
        error,
        (
            ConnectTimeoutError,
            ConnectionClosedError,
            EndpointConnectionError,
            HTTPClientError,
            ReadTimeoutError,
        ),
    ):
        raise S3UnavailableError("The S3 service is temporarily unavailable.") from error

    if isinstance(error, ClientError):
        response = error.response
        error_code = response.get("Error", {}).get("Code", "")
        status_code = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if error_code in {
            "ExpiredToken",
            "ExpiredTokenException",
            "InvalidToken",
            "TokenRefreshRequired",
            "InvalidAccessKeyId",
            "InvalidSecurity",
            "SignatureDoesNotMatch",
        }:
            raise S3ConfigurationError("AWS credentials have expired or are invalid.") from error
        if error_code == "NoSuchBucket":
            raise S3ConfigurationError("The configured S3 bucket is unavailable.") from error
        if error_code in {"AccessDenied", "AllAccessDisabled"} or status_code in {
            401,
            403,
        }:
            raise S3AccessError("AWS denied access to the requested image.") from error
        if error_code in {"NoSuchKey", "NoSuchObject", "NotFound"} or status_code == 404:
            raise S3ObjectNotFoundError("The requested image was not found.") from error
        if (
            (
                status_code is not None
                and (status_code in {408, 429} or status_code >= 500)
            )
            or error_code
            in {
                "RequestTimeout",
                "RequestTimeoutException",
                "SlowDown",
            }
        ):
            raise S3UnavailableError("The S3 service is temporarily unavailable.") from error
        raise S3ServiceError("The S3 request could not be completed.") from error

    if isinstance(error, BotoCoreError):
        raise S3ServiceError("The S3 request could not be completed.") from error
    raise error


def _perform_s3_request(operation: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return operation(*args, **kwargs)
    except (BotoCoreError, ClientError) as error:
        _raise_s3_error(error)


def _validated_image_metadata(
    response: Dict[str, Any],
    extension: str,
) -> Tuple[str, int, str]:
    content_length = response.get("ContentLength")
    if isinstance(content_length, bool) or not isinstance(content_length, int):
        raise S3ServiceError("S3 returned invalid image metadata.")
    if content_length == 0:
        raise S3ValidationError("The uploaded image is empty.")
    if content_length > MAX_IMAGE_SIZE_BYTES:
        raise S3ImageTooLargeError("The uploaded image exceeds the 10 MiB limit.")

    content_type = response.get("ContentType")
    expected_content_type = {
        ".jpg": "image/jpeg",
        ".png": "image/png",
    }.get(extension)
    if (
        not isinstance(content_type, str)
        or content_type not in _SUPPORTED_CONTENT_TYPES
        or content_type != expected_content_type
    ):
        raise S3ValidationError("The uploaded image content type is invalid.")

    etag = response.get("ETag")
    if not isinstance(etag, str) or not etag:
        raise S3ServiceError("S3 returned invalid image metadata.")
    return content_type, content_length, etag


def _expiry_timestamp() -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=PRESIGNED_URL_EXPIRY_SECONDS
    )
    return expires_at.isoformat().replace("+00:00", "Z")


def generate_presigned_upload(
    listing_id: str,
    content_type: str,
    file_size_bytes: int,
) -> Dict[str, Any]:
    """Create a short-lived, constrained POST for a JPEG or PNG listing image.

    Generating this policy does not mean the image has been uploaded. The POST
    remains reusable until expiry; the backend must track the issued key and
    upload session for the authorized listing.
    """
    listing_uuid = _validated_listing_uuid(listing_id)
    if not isinstance(content_type, str) or content_type not in _SUPPORTED_CONTENT_TYPES:
        raise S3ValidationError("Only image/jpeg and image/png are supported.")
    if isinstance(file_size_bytes, bool) or not isinstance(file_size_bytes, int):
        raise S3ValidationError("file_size_bytes must be an integer.")
    if file_size_bytes <= 0:
        raise S3ValidationError("Image files must not be empty.")
    if file_size_bytes > MAX_IMAGE_SIZE_BYTES:
        raise S3ImageTooLargeError("The image exceeds the 10 MiB limit.")

    object_key = "listings/{}/{}{}".format(
        listing_uuid,
        str(uuid4()),
        _SUPPORTED_CONTENT_TYPES[content_type],
    )
    client, bucket = _get_s3_client()
    try:
        post = client.generate_presigned_post(
            Bucket=bucket,
            Key=object_key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"key": object_key},
                {"Content-Type": content_type},
                ["content-length-range", 1, MAX_IMAGE_SIZE_BYTES],
            ],
            ExpiresIn=PRESIGNED_URL_EXPIRY_SECONDS,
        )
    except (BotoCoreError, ClientError) as error:
        _raise_s3_error(error)

    return {
        "upload_url": post["url"],
        "object_key": object_key,
        "method": "POST",
        "fields": post["fields"],
        "expires_in": PRESIGNED_URL_EXPIRY_SECONDS,
        "expires_at": _expiry_timestamp(),
    }


def validate_uploaded_image(listing_id: str, object_key: str) -> Dict[str, Any]:
    """Validate an object's S3 metadata, not the actual image contents.

    The backend must separately verify that this exact key was issued for the
    authorized listing and upload session, and protect confirmed objects from
    replacement. S3 may return 403 rather than 404 when ListBucket permission
    is unavailable; permission errors are not treated as missing objects.
    """
    validated_key, extension = _validated_object_key(listing_id, object_key)
    client, bucket = _get_s3_client()
    response = _perform_s3_request(
        client.head_object,
        Bucket=bucket,
        Key=validated_key,
    )
    content_type, file_size_bytes, etag = _validated_image_metadata(
        response,
        extension,
    )
    return {
        "object_key": validated_key,
        "content_type": content_type,
        "file_size_bytes": file_size_bytes,
        "etag": etag,
    }


def generate_presigned_download(
    listing_id: str,
    object_key: str,
) -> Dict[str, Any]:
    """Generate a private, short-lived download URL for a validated listing key.

    The caller must authorize access to the listing before invoking this
    function. The returned URL is a temporary bearer credential.
    """
    validated_key, _ = _validated_object_key(listing_id, object_key)
    client, bucket = _get_s3_client()
    try:
        image_url = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": bucket, "Key": validated_key},
            ExpiresIn=PRESIGNED_URL_EXPIRY_SECONDS,
            HttpMethod="GET",
        )
    except (BotoCoreError, ClientError) as error:
        _raise_s3_error(error)

    return {
        "image_url": image_url,
        "expires_in": PRESIGNED_URL_EXPIRY_SECONDS,
        "expires_at": _expiry_timestamp(),
    }


def get_image_bytes(listing_id: str, object_key: str) -> bytes:
    """Fetch bounded JPEG/PNG bytes for ``analyze_quality(image_bytes)``.

    This function validates S3 metadata and transfer size only. Actual image
    decoding and visual analysis remain the responsibility of quality_analyzer.
    """
    validated_key, extension = _validated_object_key(listing_id, object_key)
    client, bucket = _get_s3_client()
    response = _perform_s3_request(
        client.get_object,
        Bucket=bucket,
        Key=validated_key,
    )
    body = response.get("Body")
    if body is None:
        raise S3ServiceError("S3 returned an invalid image response.")

    try:
        if not callable(getattr(body, "read", None)):
            raise S3ServiceError("S3 returned an invalid image response.")
        _validated_image_metadata(response, extension)
        image_bytes = body.read(MAX_IMAGE_SIZE_BYTES + 1)
        if not isinstance(image_bytes, bytes):
            raise S3ServiceError("S3 returned an invalid image response.")
        if not image_bytes:
            raise S3ValidationError("The uploaded image is empty.")
        if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
            raise S3ImageTooLargeError("The uploaded image exceeds the 10 MiB limit.")
        if len(image_bytes) != response["ContentLength"]:
            raise S3ServiceError("S3 returned an inconsistent image response.")
        return image_bytes
    except (BotoCoreError, ClientError) as error:
        _raise_s3_error(error)
    finally:
        close = getattr(body, "close", None)
        if callable(close):
            close()