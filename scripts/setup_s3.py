"""Idempotent private S3 bucket planner and provisioner for PARALI_BAZAAR.

Defaults to read-only planning mode. Pass ``--apply`` only after reviewing the
printed plan and obtaining explicit approval to create or update AWS resources.
Never deletes buckets or unrelated objects, and never prints credentials.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

DEFAULT_CORS_ORIGINS: Tuple[str, ...] = (
    "http://localhost:5173",
    "http://localhost:5174",
)
DEFAULT_PROJECT_TAGS: Dict[str, str] = {
    "Project": "PARALI_BAZAAR",
    "Component": "listing-images",
    "ManagedBy": "scripts/setup_s3.py",
}
_BUCKET_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")


class SetupError(RuntimeError):
    """Actionable, non-secret error raised during S3 planning or setup."""


def validate_bucket_name(bucket: str) -> str:
    value = (bucket or "").strip()
    if not _BUCKET_NAME_RE.fullmatch(value) or ".." in value:
        raise SetupError(
            "Invalid S3 bucket name. Use 3-63 lowercase letters, digits, hyphens, or dots."
        )
    return value


def validate_origins(origins: Sequence[str]) -> List[str]:
    cleaned: List[str] = []
    for raw in origins:
        origin = raw.strip().rstrip("/")
        if not origin:
            continue
        if origin == "*" or "*" in origin:
            raise SetupError(
                "Wildcard CORS origins are disallowed; pass explicit http(s):// origins."
            )
        if not (origin.startswith("http://") or origin.startswith("https://")):
            raise SetupError(f"CORS origin must start with http:// or https://: {origin}")
        if origin not in cleaned:
            cleaned.append(origin)
    if not cleaned:
        raise SetupError("At least one explicit CORS origin is required.")
    return cleaned


def build_cors_configuration(origins: Sequence[str]) -> Dict[str, Any]:
    validated = validate_origins(origins)
    return {
        "CORSRules": [
            {
                "ID": "parali-bazaar-presigned-post-get",
                "AllowedOrigins": validated,
                "AllowedMethods": ["POST", "GET", "HEAD"],
                "AllowedHeaders": ["Content-Type", "Cache-Control"],
                "ExposeHeaders": ["ETag"],
                "MaxAgeSeconds": 300,
            }
        ]
    }


def build_encryption_configuration() -> Dict[str, Any]:
    return {
        "Rules": [
            {
                "ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"},
                "BucketKeyEnabled": True,
            }
        ]
    }


def build_public_access_block() -> Dict[str, bool]:
    return {
        "BlockPublicAcls": True,
        "IgnorePublicAcls": True,
        "BlockPublicPolicy": True,
        "RestrictPublicBuckets": True,
    }


def build_ownership_controls() -> Dict[str, Any]:
    return {"Rules": [{"ObjectOwnership": "BucketOwnerEnforced"}]}


def build_tag_set(extra_tags: Optional[Dict[str, str]] = None) -> List[Dict[str, str]]:
    merged = dict(DEFAULT_PROJECT_TAGS)
    if extra_tags:
        merged.update(extra_tags)
    return [{"Key": k, "Value": v} for k, v in sorted(merged.items())]


def _get_caller_identity(sts_client: Any) -> Dict[str, str]:
    try:
        identity = sts_client.get_caller_identity()
    except NoCredentialsError as exc:
        raise SetupError(
            "AWS credentials are unavailable. Configure AWS CLI/SSO/env vars or an IAM role."
        ) from exc
    except (ClientError, BotoCoreError) as exc:
        raise SetupError(f"Failed to verify AWS caller identity: {exc}") from exc
    return {
        "account": identity["Account"],
        "arn": identity["Arn"],
    }


def _check_bucket_ownership(
    s3_client: Any,
    bucket: str,
    expected_account: str,
) -> Tuple[bool, Optional[str]]:
    """Return (exists, region_or_none); raise if bucket exists under another owner."""
    try:
        s3_client.head_bucket(
            Bucket=bucket,
            ExpectedBucketOwner=expected_account,
        )
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"404", "NoSuchBucket", "NotFound"} or status == 404:
            return False, None
        if code in {"403", "AccessDenied"} or status == 403:
            raise SetupError(
                f"Bucket '{bucket}' exists or access was denied for account {expected_account}. "
                "Verify bucket ownership and IAM permissions before proceeding."
            ) from exc
        raise SetupError(f"head_bucket failed for '{bucket}': {code or status}") from exc

    loc = s3_client.get_bucket_location(
        Bucket=bucket,
        ExpectedBucketOwner=expected_account,
    )
    region = loc.get("LocationConstraint") or "us-east-1"
    return True, region


def build_plan(
    *,
    s3_client: Any,
    sts_client: Any,
    bucket: str,
    region: str,
    origins: Sequence[str],
    environment: str = "hackathon",
) -> Dict[str, Any]:
    validated_bucket = validate_bucket_name(bucket)
    validated_origins = validate_origins(origins)
    identity = _get_caller_identity(sts_client)
    exists, existing_region = _check_bucket_ownership(
        s3_client, validated_bucket, identity["account"]
    )
    if exists and existing_region and existing_region != region:
        raise SetupError(
            f"Bucket '{validated_bucket}' already exists in region '{existing_region}', "
            f"which differs from requested region '{region}'."
        )

    actions: List[str] = []
    if not exists:
        actions.append(f"create_bucket({validated_bucket}, region={region})")
    actions.extend(
        [
            "put_public_access_block(all four flags = True)",
            "put_bucket_ownership_controls(BucketOwnerEnforced; ACLs disabled)",
            "put_bucket_encryption(SSE-S3 AES256, BucketKeyEnabled=True)",
            f"put_bucket_cors(origins={validated_origins}, methods=[POST, GET, HEAD])",
            f"put_bucket_tagging(Project=PARALI_BAZAAR, Environment={environment})",
        ]
    )

    return {
        "bucket": validated_bucket,
        "region": region,
        "account": identity["account"],
        "caller_arn": identity["arn"],
        "bucket_exists": exists,
        "cors_origins": validated_origins,
        "environment": environment,
        "planned_actions": actions,
    }


def apply_plan(
    *,
    s3_client: Any,
    plan: Dict[str, Any],
) -> Dict[str, Any]:
    bucket = plan["bucket"]
    region = plan["region"]
    account = plan["account"]

    if not plan["bucket_exists"]:
        create_kwargs: Dict[str, Any] = {"Bucket": bucket}
        if region != "us-east-1":
            create_kwargs["CreateBucketConfiguration"] = {
                "LocationConstraint": region
            }
        s3_client.create_bucket(**create_kwargs)

    s3_client.put_public_access_block(
        Bucket=bucket,
        ExpectedBucketOwner=account,
        PublicAccessBlockConfiguration=build_public_access_block(),
    )
    s3_client.put_bucket_ownership_controls(
        Bucket=bucket,
        ExpectedBucketOwner=account,
        OwnershipControls=build_ownership_controls(),
    )
    s3_client.put_bucket_encryption(
        Bucket=bucket,
        ExpectedBucketOwner=account,
        ServerSideEncryptionConfiguration=build_encryption_configuration(),
    )
    s3_client.put_bucket_cors(
        Bucket=bucket,
        ExpectedBucketOwner=account,
        CORSConfiguration=build_cors_configuration(plan["cors_origins"]),
    )
    s3_client.put_bucket_tagging(
        Bucket=bucket,
        ExpectedBucketOwner=account,
        Tagging={"TagSet": build_tag_set({"Environment": plan["environment"]})},
    )

    return verify_bucket(s3_client=s3_client, bucket=bucket, account=account)


def verify_bucket(*, s3_client: Any, bucket: str, account: str) -> Dict[str, Any]:
    pab = s3_client.get_public_access_block(
        Bucket=bucket, ExpectedBucketOwner=account
    ).get("PublicAccessBlockConfiguration", {})
    ownership = s3_client.get_bucket_ownership_controls(
        Bucket=bucket, ExpectedBucketOwner=account
    ).get("OwnershipControls", {})
    encryption = s3_client.get_bucket_encryption(
        Bucket=bucket, ExpectedBucketOwner=account
    ).get("ServerSideEncryptionConfiguration", {})
    cors = s3_client.get_bucket_cors(
        Bucket=bucket, ExpectedBucketOwner=account
    ).get("CORSRules", [])
    tags = s3_client.get_bucket_tagging(
        Bucket=bucket, ExpectedBucketOwner=account
    ).get("TagSet", [])

    return {
        "bucket": bucket,
        "public_access_block": pab,
        "ownership_controls": ownership,
        "encryption": encryption,
        "cors_rule_count": len(cors),
        "tag_count": len(tags),
        "status": "verified",
    }


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Plan (default) or apply private S3 bucket setup for PARALI_BAZAAR."
    )
    parser.add_argument(
        "--bucket",
        default=os.environ.get("PARALI_S3_BUCKET", ""),
        help="Target S3 bucket name (or set PARALI_S3_BUCKET).",
    )
    parser.add_argument(
        "--region",
        default=os.environ.get("AWS_REGION", ""),
        help="Target AWS region (or set AWS_REGION).",
    )
    parser.add_argument(
        "--origin",
        action="append",
        dest="origins",
        default=[],
        help="Explicit allowed CORS origin (repeatable). Defaults to localhost:5173/5174.",
    )
    parser.add_argument(
        "--environment",
        default=os.environ.get("APP_ENVIRONMENT", "hackathon"),
        help="Environment tag value (default: hackathon).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Execute the planned S3 configuration changes (otherwise read-only plan).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if not args.bucket or not args.region:
        print(
            "Error: --bucket (or PARALI_S3_BUCKET) and --region (or AWS_REGION) are required.",
            file=sys.stderr,
        )
        return 2

    origins = args.origins if args.origins else list(DEFAULT_CORS_ORIGINS)
    session = boto3.Session(region_name=args.region)
    sts_client = session.client("sts")
    s3_client = session.client("s3", region_name=args.region)

    try:
        plan = build_plan(
            s3_client=s3_client,
            sts_client=sts_client,
            bucket=args.bucket,
            region=args.region,
            origins=origins,
            environment=args.environment,
        )
        if not args.apply:
            print(json.dumps({"mode": "plan", **plan}, indent=2))
            return 0
        result = apply_plan(s3_client=s3_client, plan=plan)
        print(json.dumps({"mode": "apply", **result}, indent=2))
        return 0
    except SetupError as exc:
        print(f"Setup error: {exc}", file=sys.stderr)
        return 1
    except (ClientError, BotoCoreError) as exc:
        print(f"AWS error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
