"""Offline tests for private S3 image-storage helpers."""

import base64
import importlib
import json
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import (
    ConnectTimeoutError,
    ConnectionClosedError,
    EndpointConnectionError,
    HTTPClientError,
    NoCredentialsError,
    ReadTimeoutError,
)
from botocore.stub import Stubber

from backend.services import s3_service


LISTING_ID = "c502b04f-d80b-4c44-8afd-52917a9142b3"
OTHER_LISTING_ID = "ab6a56b3-7d33-4a2d-b7a5-75a337c7436f"
BUCKET = "parali-test-private-bucket"
MAX_BYTES = 10 * 1024 * 1024


class _TrackingBody:
    def __init__(self, data):
        self.data = data
        self.read_size = None
        self.closed = False

    def read(self, size):
        self.read_size = size
        if isinstance(self.data, Exception):
            raise self.data
        return self.data

    def close(self):
        self.closed = True


class S3ServiceTests(unittest.TestCase):
    def setUp(self):
        self.aws_environment = patch.dict(
            os.environ,
            {
                "PARALI_S3_BUCKET": BUCKET,
                "AWS_REGION": "us-east-1",
                "AWS_ACCESS_KEY_ID": "test-access-key",
                "AWS_SECRET_ACCESS_KEY": "test-secret-key",
                "AWS_SESSION_TOKEN": "test-session-token",
                "AWS_EC2_METADATA_DISABLED": "true",
                "AWS_CONFIG_FILE": os.devnull,
                "AWS_SHARED_CREDENTIALS_FILE": os.devnull,
            },
        )
        self.aws_environment.start()
        self.addCleanup(self.aws_environment.stop)
        s3_service._S3_CLIENT = None
        s3_service._S3_CLIENT_REGION = None
        self.addCleanup(self._reset_cached_client)

    @staticmethod
    def _reset_cached_client():
        s3_service._S3_CLIENT = None
        s3_service._S3_CLIENT_REGION = None

    @staticmethod
    def _object_key(extension=".jpg", random_id=None, listing_id=LISTING_ID):
        random_id = random_id or str(uuid4())
        return "listings/{}/{}{}".format(listing_id, random_id, extension)

    @staticmethod
    def _new_client():
        session = boto3.Session(
            aws_access_key_id="local-test-access-key",
            aws_secret_access_key="local-test-secret-key",
            aws_session_token="local-test-session-token",
            region_name="us-east-1",
        )
        return session.client(
            "s3",
            config=Config(signature_version="s3v4"),
        )

    def test_import_and_client_initialization_are_lazy(self):
        with patch.object(s3_service.boto3, "client") as client_factory:
            importlib.reload(s3_service)
            self.assertIsNone(s3_service._S3_CLIENT)
            client_factory.assert_not_called()

            client = Mock()
            client.generate_presigned_url.return_value = "https://example.test/signed"
            client_factory.return_value = client
            with patch.dict(
                os.environ,
                {"PARALI_S3_BUCKET": BUCKET, "AWS_REGION": "us-east-1"},
            ):
                s3_service.generate_presigned_download(
                    LISTING_ID,
                    self._object_key(),
                )
            client_factory.assert_called_once()

    def test_client_uses_sigv4_bounded_timeouts_and_retries(self):
        client = Mock()
        with patch.object(s3_service.boto3, "client", return_value=client) as factory:
            actual_client, bucket = s3_service._get_s3_client()

        self.assertIs(actual_client, client)
        self.assertEqual(bucket, BUCKET)
        arguments = factory.call_args.kwargs
        self.assertEqual(arguments["region_name"], "us-east-1")
        self.assertEqual(arguments["config"].signature_version, "s3v4")
        self.assertEqual(arguments["config"].connect_timeout, 5)
        self.assertEqual(arguments["config"].read_timeout, 10)
        self.assertEqual(arguments["config"].retries["mode"], "standard")
        self.assertTrue(
            arguments["config"].retries.get("max_attempts", 0)
            or arguments["config"].retries.get("total_max_attempts", 0)
        )

    def test_missing_configuration_fails_before_client_creation(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch.object(s3_service.boto3, "client") as client_factory:
                with self.assertRaises(s3_service.S3ConfigurationError):
                    s3_service.generate_presigned_upload(
                        LISTING_ID,
                        "image/jpeg",
                        1,
                    )
                client_factory.assert_not_called()

    def test_presigned_post_uses_real_local_policy_for_jpeg_and_png(self):
        client = self._new_client()
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            for content_type, extension in (
                ("image/jpeg", ".jpg"),
                ("image/png", ".png"),
            ):
                with self.subTest(content_type=content_type):
                    before = datetime.now(timezone.utc)
                    result = s3_service.generate_presigned_upload(
                        LISTING_ID,
                        content_type,
                        MAX_BYTES,
                    )
                    after = datetime.now(timezone.utc)

                    self.assertEqual(
                        set(result),
                        {
                            "upload_url",
                            "object_key",
                            "method",
                            "fields",
                            "expires_in",
                            "expires_at",
                        },
                    )
                    self.assertEqual(result["method"], "POST")
                    self.assertEqual(result["expires_in"], 300)
                    self.assertEqual(
                        result["fields"]["Content-Type"],
                        content_type,
                    )
                    self.assertEqual(
                        result["fields"]["key"],
                        result["object_key"],
                    )
                    self.assertTrue(
                        result["object_key"].startswith("listings/{}/".format(LISTING_ID))
                    )
                    self.assertTrue(result["object_key"].endswith(extension))
                    object_uuid = result["object_key"].split("/")[2][:-len(extension)]
                    self.assertEqual(str(UUID(object_uuid)), object_uuid)
                    self.assertEqual(UUID(object_uuid).version, 4)

                    expiry = datetime.fromisoformat(
                        result["expires_at"].replace("Z", "+00:00")
                    )
                    self.assertEqual(expiry.tzinfo, timezone.utc)
                    self.assertGreaterEqual(
                        (expiry - before).total_seconds(),
                        299,
                    )
                    self.assertLessEqual(
                        (expiry - after).total_seconds(),
                        300,
                    )

                    policy = json.loads(
                        base64.b64decode(result["fields"]["policy"]).decode("utf-8")
                    )
                    conditions = policy["conditions"]
                    self.assertIn({"key": result["object_key"]}, conditions)
                    self.assertIn({"Content-Type": content_type}, conditions)
                    self.assertIn(
                        ["content-length-range", 1, MAX_BYTES],
                        conditions,
                    )
                    self.assertNotIn("acl", result["fields"])
                    policy_expiry = datetime.fromisoformat(
                        policy["expiration"].replace("Z", "+00:00")
                    )
                    self.assertGreaterEqual(
                        (policy_expiry - before).total_seconds(),
                        299,
                    )
                    self.assertLessEqual(
                        (policy_expiry - before).total_seconds(),
                        301,
                    )

    def test_upload_validation_rejects_bad_uuid_type_and_size(self):
        invalid_requests = (
            ("not-a-uuid", "image/jpeg", 1),
            (LISTING_ID, "image/gif", 1),
            (LISTING_ID, "image/jpeg", 0),
            (LISTING_ID, "image/jpeg", -1),
            (LISTING_ID, "image/jpeg", True),
            (LISTING_ID, "image/jpeg", 1.5),
            (LISTING_ID, "image/jpeg", MAX_BYTES + 1),
            (LISTING_ID, ["image/jpeg"], 1),
        )
        with patch.object(s3_service.boto3, "client") as client_factory:
            for listing_id, content_type, file_size in invalid_requests:
                with self.subTest(
                    listing_id=listing_id,
                    content_type=content_type,
                    file_size=file_size,
                ):
                    with self.assertRaises(s3_service.S3ValidationError):
                        s3_service.generate_presigned_upload(
                            listing_id,
                            content_type,
                            file_size,
                        )
            client_factory.assert_not_called()

    def test_oversized_upload_uses_specific_exception(self):
        with self.assertRaises(s3_service.S3ImageTooLargeError):
            s3_service.generate_presigned_upload(
                LISTING_ID,
                "image/jpeg",
                MAX_BYTES + 1,
            )

    def test_valid_head_metadata_uses_stubbed_s3_response(self):
        key = self._object_key()
        client = self._new_client()
        response = {
            "ContentLength": 1200,
            "ContentType": "image/jpeg",
            "ETag": '"abc123"',
            "ResponseMetadata": {"HTTPStatusCode": 200},
        }
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            with Stubber(client) as stubber:
                stubber.add_response(
                    "head_object",
                    response,
                    {"Bucket": BUCKET, "Key": key},
                )
                result = s3_service.validate_uploaded_image(LISTING_ID, key)
                stubber.assert_no_pending_responses()
        self.assertEqual(
            result,
            {
                "object_key": key,
                "content_type": "image/jpeg",
                "file_size_bytes": 1200,
                "etag": '"abc123"',
            },
        )

    def test_invalid_listing_key_and_path_traversal_are_rejected(self):
        valid_key = self._object_key()
        invalid_keys = (
            self._object_key(listing_id=OTHER_LISTING_ID),
            "listings/{}/../image.jpg".format(LISTING_ID),
            "listings/{}/not-a-uuid.jpg".format(LISTING_ID),
            "listings/{}/{} .jpg".format(LISTING_ID, uuid4()),
            "listings/{}/{}.gif".format(LISTING_ID, uuid4()),
            "listings/{}/{}".format(LISTING_ID, uuid4()),
            "listings/{}/{}/extra.jpg".format(LISTING_ID, uuid4()),
        )
        with patch.object(s3_service, "_get_s3_client") as client_factory:
            with self.assertRaises(s3_service.S3ValidationError):
                s3_service.validate_uploaded_image("invalid", valid_key)
            for key in invalid_keys:
                with self.subTest(key=key):
                    with self.assertRaises(s3_service.S3ValidationError):
                        s3_service.validate_uploaded_image(LISTING_ID, key)
            client_factory.assert_not_called()

    def test_content_type_must_match_key_extension(self):
        key = self._object_key(extension=".png")
        client = self._new_client()
        response = {
            "ContentLength": 1,
            "ContentType": "image/jpeg",
            "ETag": '"etag"',
            "ResponseMetadata": {"HTTPStatusCode": 200},
        }
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            with Stubber(client) as stubber:
                stubber.add_response(
                    "head_object",
                    response,
                    {"Bucket": BUCKET, "Key": key},
                )
                with self.assertRaises(s3_service.S3ValidationError):
                    s3_service.validate_uploaded_image(LISTING_ID, key)

    def test_missing_object_is_classified_as_not_found(self):
        key = self._object_key()
        client = self._new_client()
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            with Stubber(client) as stubber:
                stubber.add_client_error(
                    "head_object",
                    service_error_code="NoSuchKey",
                    service_message="private detail",
                    http_status_code=404,
                    expected_params={"Bucket": BUCKET, "Key": key},
                )
                with self.assertRaises(s3_service.S3ObjectNotFoundError) as context:
                    s3_service.validate_uploaded_image(LISTING_ID, key)
        self.assertNotIn("private detail", str(context.exception))

    def test_aws_403_is_access_denied_not_missing(self):
        key = self._object_key()
        client = self._new_client()
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            with Stubber(client) as stubber:
                stubber.add_client_error(
                    "head_object",
                    service_error_code="AccessDenied",
                    service_message="secret account detail",
                    http_status_code=403,
                    expected_params={"Bucket": BUCKET, "Key": key},
                )
                with self.assertRaises(s3_service.S3AccessError) as context:
                    s3_service.validate_uploaded_image(LISTING_ID, key)
        self.assertNotIsInstance(
            context.exception,
            s3_service.S3ObjectNotFoundError,
        )
        self.assertNotIn("secret account detail", str(context.exception))

    def test_expired_credentials_are_configuration_errors(self):
        key = self._object_key()
        client = self._new_client()
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            with Stubber(client) as stubber:
                stubber.add_client_error(
                    "head_object",
                    service_error_code="ExpiredToken",
                    service_message="sensitive credential text",
                    http_status_code=403,
                    expected_params={"Bucket": BUCKET, "Key": key},
                )
                with self.assertRaises(s3_service.S3ConfigurationError) as context:
                    s3_service.validate_uploaded_image(LISTING_ID, key)
        self.assertNotIn("sensitive credential text", str(context.exception))

    def test_missing_credentials_are_configuration_errors(self):
        with patch.object(
            s3_service,
            "_get_s3_client",
            return_value=(Mock(), BUCKET),
        ):
            client = s3_service._get_s3_client.return_value[0]
            client.generate_presigned_post.side_effect = NoCredentialsError()
            with self.assertRaises(s3_service.S3ConfigurationError):
                s3_service.generate_presigned_upload(
                    LISTING_ID,
                    "image/jpeg",
                    1,
                )

    def test_connection_errors_and_timeouts_are_unavailable(self):
        key = self._object_key()
        errors = (
            EndpointConnectionError(endpoint_url="https://private.internal"),
            ConnectTimeoutError(endpoint_url="https://private.internal"),
            ReadTimeoutError(
                endpoint_url="https://private.internal",
                error="secret timeout detail",
            ),
            HTTPClientError(error="private transport detail"),
            ConnectionClosedError(
                endpoint_url="https://private.internal",
                request="<sensitive request>",
            ),
        )
        for error in errors:
            with self.subTest(error=type(error).__name__):
                client = self._new_client()
                with patch.object(
                    s3_service,
                    "_get_s3_client",
                    return_value=(client, BUCKET),
                ):
                    with patch.object(client, "head_object", side_effect=error):
                        with self.assertRaises(s3_service.S3UnavailableError) as context:
                            s3_service.validate_uploaded_image(LISTING_ID, key)
                self.assertNotIn("private.internal", str(context.exception))
                self.assertNotIn("secret timeout detail", str(context.exception))
                self.assertNotIn("private transport detail", str(context.exception))

    def test_presigned_get_uses_fixed_expiry_and_exact_key(self):
        key = self._object_key(extension=".png")
        client = Mock()
        client.generate_presigned_url.return_value = "https://example.test/private"
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            result = s3_service.generate_presigned_download(LISTING_ID, key)
        client.generate_presigned_url.assert_called_once_with(
            "get_object",
            Params={"Bucket": BUCKET, "Key": key},
            ExpiresIn=300,
            HttpMethod="GET",
        )
        self.assertEqual(
            set(result),
            {"image_url", "expires_in", "expires_at"},
        )
        self.assertEqual(result["image_url"], "https://example.test/private")
        self.assertEqual(result["expires_in"], 300)
        self.assertTrue(result["expires_at"].endswith("Z"))

    def _get_object_with_body(self, key, body, content_length, content_type="image/jpeg"):
        client = Mock()
        client.get_object.return_value = {
            "Body": body,
            "ContentLength": content_length,
            "ContentType": content_type,
            "ETag": '"test-etag"',
        }
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            result = s3_service.get_image_bytes(LISTING_ID, key)
        return result, client

    def test_get_image_bytes_reads_at_most_limit_plus_one_and_closes(self):
        key = self._object_key()
        image_bytes = b"\xff\xd8locally generated JPEG bytes"
        body = _TrackingBody(image_bytes)
        result, client = self._get_object_with_body(
            key,
            body,
            len(image_bytes),
        )
        self.assertEqual(result, image_bytes)
        self.assertEqual(body.read_size, MAX_BYTES + 1)
        self.assertTrue(body.closed)
        client.get_object.assert_called_once_with(Bucket=BUCKET, Key=key)

    def test_empty_oversized_and_inconsistent_streams_are_rejected_and_closed(self):
        cases = (
            (b"", 1, s3_service.S3ValidationError),
            (b"x" * (MAX_BYTES + 1), MAX_BYTES, s3_service.S3ImageTooLargeError),
            (b"short", 6, s3_service.S3ServiceError),
        )
        for data, content_length, exception_type in cases:
            with self.subTest(content_length=content_length, returned=len(data)):
                body = _TrackingBody(data)
                with self.assertRaises(exception_type):
                    self._get_object_with_body(
                        self._object_key(),
                        body,
                        content_length,
                    )
                self.assertEqual(body.read_size, MAX_BYTES + 1)
                self.assertTrue(body.closed)

    def test_invalid_metadata_closes_body_before_failure(self):
        body = _TrackingBody(b"not read")
        with self.assertRaises(s3_service.S3ValidationError):
            self._get_object_with_body(
                self._object_key(extension=".png"),
                body,
                1,
                content_type="image/jpeg",
            )
        self.assertIsNone(body.read_size)
        self.assertTrue(body.closed)

    def test_stream_read_timeout_is_mapped_and_body_closed(self):
        body = _TrackingBody(
            ReadTimeoutError(
                endpoint_url="https://private.internal",
                error="private read failure",
            )
        )
        client = Mock()
        client.get_object.return_value = {
            "Body": body,
            "ContentLength": 1,
            "ContentType": "image/jpeg",
            "ETag": '"etag"',
        }
        with patch.object(s3_service, "_get_s3_client", return_value=(client, BUCKET)):
            with self.assertRaises(s3_service.S3UnavailableError) as context:
                s3_service.get_image_bytes(LISTING_ID, self._object_key())
        self.assertTrue(body.closed)
        self.assertNotIn("private.internal", str(context.exception))

    def test_explicit_403_response_cannot_become_not_found(self):
        error = s3_service.ClientError(
            {
                "Error": {
                    "Code": "AccessDenied",
                    "Message": "secret AWS detail",
                },
                "ResponseMetadata": {"HTTPStatusCode": 403},
            },
            "HeadObject",
        )
        with self.assertRaises(s3_service.S3AccessError) as context:
            s3_service._raise_s3_error(error)
        self.assertNotIn("secret AWS detail", str(context.exception))

    def test_invalid_aws_credentials_are_configuration_errors(self):
        error = s3_service.ClientError(
            {
                "Error": {
                    "Code": "InvalidAccessKeyId",
                    "Message": "sensitive access key response",
                },
                "ResponseMetadata": {"HTTPStatusCode": 403},
            },
            "HeadObject",
        )
        with self.assertRaises(s3_service.S3ConfigurationError) as context:
            s3_service._raise_s3_error(error)
        self.assertNotIn("sensitive access key response", str(context.exception))


if __name__ == "__main__":
    unittest.main()
