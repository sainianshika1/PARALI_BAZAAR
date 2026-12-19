import json
import struct
import unittest

import cv2
import numpy as np

from backend.services import quality_analyzer as quality


class QualityAnalyzerTests(unittest.TestCase):
    @staticmethod
    def encode_image(extension, pixels):
        success, encoded = cv2.imencode(extension, pixels)
        if not success:
            raise AssertionError("OpenCV could not encode the in-memory test image")
        return encoded.tobytes()

    def test_valid_png_and_jpeg_images(self):
        pixels = np.full((128, 128, 3), 120, dtype=np.uint8)
        for extension, expected_format in ((".png", "png"), (".jpg", "jpeg")):
            with self.subTest(extension=extension):
                result = quality.analyze_quality(self.encode_image(extension, pixels))
                self.assertEqual(result["status"], "visual_metrics_only")
                self.assertEqual(result["image"]["format"], expected_format)
                self.assertEqual(result["image"]["width_px"], 128)
                self.assertEqual(result["image_suitability"]["status"], "review_recommended")
                json.dumps(result, allow_nan=False)

    def test_empty_corrupted_and_unsupported_images_are_rejected(self):
        for image_bytes in (b"", b"\x89PNG\r\n\x1a\n", b"GIF89a" + b"\x00" * 20):
            with self.subTest(image_prefix=image_bytes[:8]):
                with self.assertRaises(quality.InvalidImageError):
                    quality.analyze_quality(image_bytes)

        valid = self.encode_image(".png", np.full((128, 128, 3), 120, dtype=np.uint8))
        with self.assertRaises(quality.InvalidImageError):
            quality.analyze_quality(valid[:24])

    def test_upload_byte_limit_is_enforced(self):
        oversized = b"x" * (quality.MAX_IMAGE_BYTES + 1)
        with self.assertRaisesRegex(quality.InvalidImageError, "byte limit"):
            quality.analyze_quality(oversized)

    def test_image_pixel_limit_is_enforced_from_header(self):
        width = 5000
        height = 5000
        header = (
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I", 13)
            + b"IHDR"
            + struct.pack(">II", width, height)
            + bytes((8, 2, 0, 0, 0))
            + b"\x00\x00\x00\x00"
        )
        with self.assertRaisesRegex(quality.InvalidImageError, "pixel processing limit"):
            quality.analyze_quality(header)

    def test_minimum_image_side_is_enforced(self):
        pixels = np.zeros((63, 64, 3), dtype=np.uint8)
        with self.assertRaisesRegex(quality.InvalidImageError, "at least 64 pixels"):
            quality.analyze_quality(self.encode_image(".png", pixels))

    def test_blur_and_underexposure_are_reported_as_heuristics(self):
        pixels = np.full((128, 128, 3), 40, dtype=np.uint8)
        result = quality.analyze_quality(self.encode_image(".png", pixels))

        self.assertTrue(result["focus_analysis"]["possibly_blurry"])
        self.assertEqual(
            result["exposure_analysis"]["status"],
            "underexposed_by_heuristic",
        )
        self.assertIn("laplacian_variance", result["focus_analysis"])

    def test_overexposure_and_clipped_highlights_are_reported(self):
        pixels = np.full((128, 128, 3), 255, dtype=np.uint8)
        result = quality.analyze_quality(self.encode_image(".png", pixels))

        self.assertEqual(
            result["exposure_analysis"]["status"],
            "overexposed_by_heuristic",
        )
        self.assertEqual(result["exposure_analysis"]["clipped_highlight_percentage"], 100)

    def test_large_image_is_resized_for_processing(self):
        pixels = np.full((1024, 2048, 3), 120, dtype=np.uint8)
        result = quality.analyze_quality(self.encode_image(".png", pixels))

        self.assertTrue(result["image"]["resized"])
        self.assertEqual(result["image"]["width_px"], 2048)
        self.assertEqual(result["image"]["processed_width_px"], 1024)
        self.assertEqual(result["image"]["processed_height_px"], 512)


if __name__ == "__main__":
    unittest.main()
