"""Offline unit tests for backend.routes.agent and backend.routes.uploads."""

from __future__ import annotations

import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.agents.coordinator import AgentDependencyError, AgentExecutionError
from backend.routes.agent import router as agent_router
from backend.routes.uploads import router as uploads_router
from backend.services.s3_service import S3ConfigurationError, S3ServiceError


def _make_client() -> TestClient:
    app = FastAPI()
    app.include_router(agent_router)
    app.include_router(uploads_router)
    return TestClient(app)


class AgentRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = _make_client()

    @patch("backend.routes.agent.generate_recommendation")
    def test_helpchat_farmer_question_payload(self, mock_gen) -> None:
        mock_gen.return_value = {
            "status": "success",
            "role": "farmer",
            "recommendation": "Keep residue dry and covered.",
            "advisory_only": True,
            "requires_user_approval": True,
            "model_id": "apac.amazon.nova-lite-v1:0",
        }

        response = self.client.post(
            "/agent/recommend",
            json={
                "role": "farmer",
                "question": "How should I protect crop residue?",
            },
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "success")
        self.assertEqual(body["role"], "farmer")
        self.assertEqual(body["recommendation"], "Keep residue dry and covered.")
        self.assertTrue(body["advisory_only"])
        self.assertTrue(body["requires_user_approval"])
        mock_gen.assert_called_once_with(
            role="farmer",
            question="How should I protect crop residue?",
            context=None,
            tools=[],
        )

    @patch("backend.routes.agent.generate_recommendation")
    def test_dashboard_farmer_ids_mapped_to_context(self, mock_gen) -> None:
        farmer_id = str(uuid4())
        residue_id = str(uuid4())
        mock_gen.return_value = {
            "status": "success",
            "role": "farmer",
            "recommendation": "Compare nearby buyers before accepting.",
            "advisory_only": True,
            "requires_user_approval": True,
            "model_id": "apac.amazon.nova-lite-v1:0",
        }

        response = self.client.post(
            "/agent/recommend",
            json={
                "role": "farmer",
                "farmer_id": farmer_id,
                "residue_id": residue_id,
            },
        )

        self.assertEqual(response.status_code, 200)
        mock_gen.assert_called_once_with(
            role="farmer",
            question=None,
            context={"farmer_id": farmer_id, "residue_id": residue_id},
            tools=[],
        )

    def test_invalid_role_returns_422(self) -> None:
        response = self.client.post("/agent/recommend", json={"role": "admin"})
        self.assertEqual(response.status_code, 422)

    @patch("backend.routes.agent.generate_recommendation")
    def test_dependency_error_returns_503(self, mock_gen) -> None:
        mock_gen.side_effect = AgentDependencyError("strands missing")
        response = self.client.post("/agent/recommend", json={"role": "owner"})
        self.assertEqual(response.status_code, 503)

    @patch("backend.routes.agent.generate_recommendation")
    def test_execution_error_returns_502(self, mock_gen) -> None:
        mock_gen.side_effect = AgentExecutionError("bedrock failed")
        response = self.client.post("/agent/recommend", json={"role": "owner"})
        self.assertEqual(response.status_code, 502)


class UploadPresignRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = _make_client()

    @patch("backend.routes.uploads.generate_presigned_upload")
    def test_presign_valid_jpeg(self, mock_presign) -> None:
        listing_id = str(uuid4())
        mock_presign.return_value = {
            "url": "https://example-bucket.s3.ap-southeast-2.amazonaws.com",
            "fields": {"key": f"listings/{listing_id}/img.jpg"},
            "object_key": f"listings/{listing_id}/img.jpg",
            "expires_in_seconds": 300,
        }

        response = self.client.post(
            "/uploads/presign",
            json={
                "listing_id": listing_id,
                "content_type": "image/jpeg",
                "file_size_bytes": 102400,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["object_key"], f"listings/{listing_id}/img.jpg")
        mock_presign.assert_called_once_with(listing_id, "image/jpeg", 102400)

    def test_presign_rejects_unsupported_content_type(self) -> None:
        response = self.client.post(
            "/uploads/presign",
            json={
                "listing_id": str(uuid4()),
                "content_type": "image/gif",
                "file_size_bytes": 1024,
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_presign_rejects_oversized_file(self) -> None:
        response = self.client.post(
            "/uploads/presign",
            json={
                "listing_id": str(uuid4()),
                "content_type": "image/png",
                "file_size_bytes": 10 * 1024 * 1024 + 1,
            },
        )
        self.assertEqual(response.status_code, 422)

    @patch("backend.routes.uploads.generate_presigned_upload")
    def test_presign_config_error_returns_503(self, mock_presign) -> None:
        mock_presign.side_effect = S3ConfigurationError("bucket missing")
        response = self.client.post(
            "/uploads/presign",
            json={
                "listing_id": str(uuid4()),
                "content_type": "image/png",
                "file_size_bytes": 2048,
            },
        )
        self.assertEqual(response.status_code, 503)

    @patch("backend.routes.uploads.generate_presigned_upload")
    def test_presign_service_error_returns_502(self, mock_presign) -> None:
        mock_presign.side_effect = S3ServiceError("s3 unavailable")
        response = self.client.post(
            "/uploads/presign",
            json={
                "listing_id": str(uuid4()),
                "content_type": "image/png",
                "file_size_bytes": 2048,
            },
        )
        self.assertEqual(response.status_code, 502)

    @patch("backend.routes.uploads.generate_presigned_download")
    def test_download_valid_key_returns_image_url(self, mock_download) -> None:
        listing_id = str(uuid4())
        object_key = f"listings/{listing_id}/photo.jpg"
        mock_download.return_value = {
            "image_url": "https://example-bucket.s3.ap-southeast-2.amazonaws.com/signed",
            "expires_in": 300,
            "expires_at": "2026-12-20T12:00:00Z",
        }

        response = self.client.get(
            "/uploads/download",
            params={"listing_id": listing_id, "object_key": object_key},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("image_url", response.json())
        mock_download.assert_called_once_with(listing_id, object_key)

    @patch("backend.routes.uploads.generate_presigned_download")
    def test_download_invalid_key_returns_422(self, mock_download) -> None:
        mock_download.side_effect = ValueError("invalid object key")
        response = self.client.get(
            "/uploads/download",
            params={"listing_id": str(uuid4()), "object_key": "../bad.jpg"},
        )
        self.assertEqual(response.status_code, 422)

    @patch("backend.routes.uploads.generate_presigned_download")
    def test_download_config_error_returns_503(self, mock_download) -> None:
        mock_download.side_effect = S3ConfigurationError("bucket missing")
        response = self.client.get(
            "/uploads/download",
            params={
                "listing_id": str(uuid4()),
                "object_key": "listings/x/photo.jpg",
            },
        )
        self.assertEqual(response.status_code, 503)

    @patch("backend.routes.uploads.generate_presigned_download")
    def test_download_service_error_returns_502(self, mock_download) -> None:
        mock_download.side_effect = S3ServiceError("s3 unavailable")
        response = self.client.get(
            "/uploads/download",
            params={
                "listing_id": str(uuid4()),
                "object_key": "listings/x/photo.jpg",
            },
        )
        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()
