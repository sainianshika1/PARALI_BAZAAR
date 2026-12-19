"""Offline unit tests for scripts/setup_s3.py planning and provisioning logic."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from botocore.exceptions import ClientError

from scripts import setup_s3


def _client_error(code: str, status: int) -> ClientError:
    return ClientError(
        {
            "Error": {"Code": code, "Message": code},
            "ResponseMetadata": {"HTTPStatusCode": status},
        },
        "HeadBucket",
    )


class TestSetupS3(unittest.TestCase):
    def test_validate_bucket_name(self) -> None:
        self.assertEqual(setup_s3.validate_bucket_name("parali-bazaar-demo-1"), "parali-bazaar-demo-1")
        with self.assertRaises(setup_s3.SetupError):
            setup_s3.validate_bucket_name("Invalid_Bucket")
        with self.assertRaises(setup_s3.SetupError):
            setup_s3.validate_bucket_name("bad..name")

    def test_rejects_wildcard_and_invalid_cors_origins(self) -> None:
        with self.assertRaises(setup_s3.SetupError):
            setup_s3.validate_origins(["*"])
        with self.assertRaises(setup_s3.SetupError):
            setup_s3.validate_origins(["https://*.example.com"])
        with self.assertRaises(setup_s3.SetupError):
            setup_s3.validate_origins(["localhost:5173"])

    def test_security_configs_are_locked_down(self) -> None:
        pab = setup_s3.build_public_access_block()
        self.assertTrue(all(pab.values()))
        self.assertEqual(len(pab), 4)
        self.assertEqual(
            setup_s3.build_ownership_controls(),
            {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]},
        )
        cors = setup_s3.build_cors_configuration(["http://localhost:5173"])
        self.assertEqual(cors["CORSRules"][0]["AllowedMethods"], ["POST", "GET", "HEAD"])
        self.assertEqual(cors["CORSRules"][0]["AllowedOrigins"], ["http://localhost:5173"])

    def test_build_plan_new_bucket_does_not_mutate(self) -> None:
        sts = MagicMock()
        sts.get_caller_identity.return_value = {"Account": "123456789012", "Arn": "arn:aws:iam::123456789012:user/dev"}
        s3 = MagicMock()
        s3.head_bucket.side_effect = _client_error("404", 404)

        plan = setup_s3.build_plan(
            s3_client=s3,
            sts_client=sts,
            bucket="parali-bazaar-test",
            region="ap-south-1",
            origins=["http://localhost:5173"],
        )
        self.assertFalse(plan["bucket_exists"])
        s3.create_bucket.assert_not_called()
        s3.put_public_access_block.assert_not_called()

    def test_build_plan_rejects_foreign_bucket(self) -> None:
        sts = MagicMock()
        sts.get_caller_identity.return_value = {"Account": "123456789012", "Arn": "arn:aws:iam::123456789012:user/dev"}
        s3 = MagicMock()
        s3.head_bucket.side_effect = _client_error("AccessDenied", 403)

        with self.assertRaises(setup_s3.SetupError):
            setup_s3.build_plan(
                s3_client=s3,
                sts_client=sts,
                bucket="someone-elses-bucket",
                region="ap-south-1",
                origins=["http://localhost:5173"],
            )

    def test_apply_plan_configures_bucket_idempotently(self) -> None:
        s3 = MagicMock()
        s3.get_public_access_block.return_value = {"PublicAccessBlockConfiguration": setup_s3.build_public_access_block()}
        s3.get_bucket_ownership_controls.return_value = {"OwnershipControls": setup_s3.build_ownership_controls()}
        s3.get_bucket_encryption.return_value = {"ServerSideEncryptionConfiguration": setup_s3.build_encryption_configuration()}
        s3.get_bucket_cors.return_value = setup_s3.build_cors_configuration(["http://localhost:5173"])
        s3.get_bucket_tagging.return_value = {"TagSet": setup_s3.build_tag_set()}

        plan = {
            "bucket": "parali-bazaar-test",
            "region": "ap-south-1",
            "account": "123456789012",
            "bucket_exists": False,
            "cors_origins": ["http://localhost:5173"],
            "environment": "hackathon",
        }
        result = setup_s3.apply_plan(s3_client=s3, plan=plan)
        self.assertEqual(result["status"], "verified")
        s3.create_bucket.assert_called_once()
        s3.put_public_access_block.assert_called_once()
        s3.put_bucket_ownership_controls.assert_called_once()
        s3.put_bucket_encryption.assert_called_once()
        s3.put_bucket_cors.assert_called_once()
        s3.put_bucket_tagging.assert_called_once()


if __name__ == "__main__":
    unittest.main()
