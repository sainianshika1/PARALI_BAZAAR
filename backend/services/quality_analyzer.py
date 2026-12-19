"""OpenCV image measurements for uploaded crop-residue photos.

The reported values describe visual properties of an image only. They are not
validated residue-quality grades and do not estimate moisture, crop type,
mould, contamination, or chemical composition.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Tuple


MAX_IMAGE_BYTES = 10 * 1024 * 1024
MIN_IMAGE_SIDE_PX = 64
MAX_IMAGE_PIXELS = 20_000_000
MAX_PROCESSED_SIDE_PX = 1024

BLUR_LAPLACIAN_VARIANCE_THRESHOLD = 100.0
DARK_VALUE_THRESHOLD = 50
DARK_REGION_WARNING_PERCENT = 30.0
UNDEREXPOSED_MEAN_VALUE_THRESHOLD = 60.0
OVEREXPOSED_MEAN_VALUE_THRESHOLD = 220.0
CLIPPED_HIGHLIGHT_VALUE_THRESHOLD = 250
MIN_CHROMATIC_SATURATION = 32
MIN_CHROMATIC_PIXEL_PERCENT = 5.0

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8"
_JPEG_SOF_MARKERS = {
    0xC0,
    0xC1,
    0xC2,
    0xC3,
    0xC5,
    0xC6,
    0xC7,
    0xC9,
    0xCA,
    0xCB,
    0xCD,
    0xCE,
    0xCF,
}


class InvalidImageError(ValueError):
    """Raised when image bytes are empty, unsupported, or invalid."""


class ImageAnalysisError(RuntimeError):
    """Raised when image analysis cannot be completed."""


def _jpeg_dimensions(image_bytes: bytes) -> Tuple[int, int]:
    position = 2
    while position < len(image_bytes):
        if image_bytes[position] != 0xFF:
            raise InvalidImageError("The JPEG image header is malformed.")
        while position < len(image_bytes) and image_bytes[position] == 0xFF:
            position += 1
        if position >= len(image_bytes):
            break

        marker = image_bytes[position]
        position += 1
        if marker in {0xD8, 0xD9, 0x01} or 0xD0 <= marker <= 0xD7:
            continue
        if marker == 0xDA:
            break
        if position + 2 > len(image_bytes):
            raise InvalidImageError("The JPEG image header is truncated.")

        segment_length = int.from_bytes(
            image_bytes[position : position + 2],
            byteorder="big",
        )
        if segment_length < 2 or position + segment_length > len(image_bytes):
            raise InvalidImageError("The JPEG image contains an invalid segment.")
        if marker in _JPEG_SOF_MARKERS:
            if segment_length < 8:
                raise InvalidImageError("The JPEG dimensions are incomplete.")
            height = int.from_bytes(
                image_bytes[position + 3 : position + 5],
                byteorder="big",
            )
            width = int.from_bytes(
                image_bytes[position + 5 : position + 7],
                byteorder="big",
            )
            return width, height
        position += segment_length

    raise InvalidImageError("The JPEG image has no valid dimensions.")


def _image_format_and_dimensions(image_bytes: bytes) -> Tuple[str, int, int]:
    if image_bytes.startswith(_PNG_SIGNATURE):
        if len(image_bytes) < 24 or image_bytes[12:16] != b"IHDR":
            raise InvalidImageError("The PNG image header is invalid or truncated.")
        width = int.from_bytes(image_bytes[16:20], byteorder="big")
        height = int.from_bytes(image_bytes[20:24], byteorder="big")
        return "png", width, height
    if image_bytes.startswith(_JPEG_SIGNATURE):
        width, height = _jpeg_dimensions(image_bytes)
        return "jpeg", width, height
    raise InvalidImageError("Unsupported image format; upload a JPEG or PNG image.")


def _validate_dimensions(width: int, height: int) -> None:
    if width <= 0 or height <= 0:
        raise InvalidImageError("The image has invalid dimensions.")
    if width < MIN_IMAGE_SIDE_PX or height < MIN_IMAGE_SIDE_PX:
        raise InvalidImageError(
            f"Both image dimensions must be at least {MIN_IMAGE_SIDE_PX} pixels."
        )
    if width * height > MAX_IMAGE_PIXELS:
        raise InvalidImageError(
            f"The image exceeds the {MAX_IMAGE_PIXELS:,}-pixel processing limit."
        )


def _load_opencv_dependencies() -> Tuple[Any, Any]:
    try:
        import cv2
        import numpy as np
    except ImportError as error:
        raise ImageAnalysisError(
            "Image analysis requires OpenCV and NumPy to be installed."
        ) from error
    return cv2, np


def _percentage_histogram(counts: Any, total: int, np: Any) -> list[float]:
    if total == 0:
        return [0.0 for _ in counts]
    return [
        round(float(count) * 100.0 / total, 3)
        for count in np.asarray(counts).tolist()
    ]


def analyze_quality(image_bytes: bytes) -> Dict[str, Any]:
    """Return visual measurements for one uploaded JPEG or PNG image.

    Metrics are calculated from the decoded image, downscaled to a maximum
    longest side of 1024 pixels when needed. Thresholds are provisional
    image-suitability heuristics, not agricultural quality standards.
    """
    if not isinstance(image_bytes, bytes):
        raise InvalidImageError("image_bytes must be bytes.")
    if not image_bytes:
        raise InvalidImageError("The uploaded image is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise InvalidImageError(
            f"The uploaded image exceeds the {MAX_IMAGE_BYTES:,}-byte limit."
        )

    image_format, header_width, header_height = _image_format_and_dimensions(
        image_bytes
    )
    _validate_dimensions(header_width, header_height)

    cv2, np = _load_opencv_dependencies()
    encoded_image = np.frombuffer(image_bytes, dtype=np.uint8)
    try:
        decoded_image = cv2.imdecode(encoded_image, cv2.IMREAD_UNCHANGED)
    except cv2.error as error:
        raise InvalidImageError("OpenCV could not decode the uploaded image.") from error
    if decoded_image is None or decoded_image.size == 0:
        raise InvalidImageError("The uploaded image is corrupted or unreadable.")
    if decoded_image.dtype != np.uint8:
        raise InvalidImageError("Only 8-bit JPEG and PNG images are supported.")

    if decoded_image.ndim == 2:
        source_height, source_width = decoded_image.shape
        is_grayscale = True
        image_bgr = cv2.cvtColor(decoded_image, cv2.COLOR_GRAY2BGR)
    elif decoded_image.ndim == 3 and decoded_image.shape[2] == 3:
        source_height, source_width = decoded_image.shape[:2]
        is_grayscale = False
        image_bgr = decoded_image
    elif decoded_image.ndim == 3 and decoded_image.shape[2] == 4:
        source_height, source_width = decoded_image.shape[:2]
        if not bool(np.all(decoded_image[:, :, 3] == 255)):
            raise InvalidImageError(
                "Transparent PNG images are not supported; upload an opaque photo."
            )
        is_grayscale = False
        image_bgr = cv2.cvtColor(decoded_image, cv2.COLOR_BGRA2BGR)
    else:
        raise InvalidImageError("The uploaded image has an unsupported channel layout.")

    if source_width != header_width or source_height != header_height:
        raise InvalidImageError(
            "Decoded image dimensions do not match the image header."
        )

    scale = min(1.0, MAX_PROCESSED_SIDE_PX / max(source_width, source_height))
    processed_width = max(1, int(round(source_width * scale)))
    processed_height = max(1, int(round(source_height * scale)))
    resized = scale < 1.0
    try:
        if resized:
            image_bgr = cv2.resize(
                image_bgr,
                (processed_width, processed_height),
                interpolation=cv2.INTER_AREA,
            )
        if min(processed_width, processed_height) < MIN_IMAGE_SIDE_PX:
            raise InvalidImageError(
                "The image is too narrow to retain sufficient detail after resizing."
            )

        hsv_image = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
        gray_image = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        laplacian_variance = float(
            cv2.Laplacian(gray_image, cv2.CV_64F).var()
        )
    except cv2.error as error:
        raise ImageAnalysisError("OpenCV failed while processing the image.") from error

    hue_channel = hsv_image[:, :, 0]
    saturation_channel = hsv_image[:, :, 1]
    value_channel = hsv_image[:, :, 2]
    pixel_count = int(value_channel.size)
    chromatic_mask = saturation_channel >= MIN_CHROMATIC_SATURATION
    chromatic_pixel_count = int(np.count_nonzero(chromatic_mask))
    chromatic_pixel_percentage = (
        float(chromatic_pixel_count) * 100.0 / pixel_count
    )

    hue_edges = np.linspace(0.0, 180.0, 9)
    hue_counts = np.histogram(
        hue_channel[chromatic_mask],
        bins=hue_edges,
    )[0]
    hue_distribution = [
        {
            "hue_range_opencv": [
                round(float(hue_edges[index]), 1),
                round(float(hue_edges[index + 1]), 1),
            ],
            "pixel_percentage_of_chromatic_pixels": percentage,
        }
        for index, percentage in enumerate(
            _percentage_histogram(hue_counts, chromatic_pixel_count, np)
        )
    ]

    channel_edges = [0, 64, 128, 192, 256]
    saturation_counts = np.histogram(
        saturation_channel,
        bins=channel_edges,
    )[0]
    value_counts = np.histogram(value_channel, bins=channel_edges)[0]
    saturation_distribution = _percentage_histogram(
        saturation_counts,
        pixel_count,
        np,
    )
    value_distribution = _percentage_histogram(value_counts, pixel_count, np)

    mean_saturation = float(np.mean(saturation_channel))
    mean_brightness = float(np.mean(value_channel))
    dark_region_percentage = (
        float(np.count_nonzero(value_channel < DARK_VALUE_THRESHOLD))
        * 100.0
        / pixel_count
    )
    clipped_highlight_percentage = (
        float(
            np.count_nonzero(
                value_channel >= CLIPPED_HIGHLIGHT_VALUE_THRESHOLD
            )
        )
        * 100.0
        / pixel_count
    )

    if mean_brightness < UNDEREXPOSED_MEAN_VALUE_THRESHOLD:
        exposure_status = "underexposed_by_heuristic"
    elif mean_brightness > OVEREXPOSED_MEAN_VALUE_THRESHOLD:
        exposure_status = "overexposed_by_heuristic"
    else:
        exposure_status = "within_provisional_range"

    warnings = []
    observations = []
    if laplacian_variance < BLUR_LAPLACIAN_VARIANCE_THRESHOLD:
        warnings.append(
            "The image may be blurry or lack fine detail; the Laplacian score "
            "is below the provisional cutoff."
        )
        observations.append(
            "Low Laplacian variance indicates possible blur or limited image detail."
        )
    if exposure_status == "underexposed_by_heuristic":
        warnings.append(
            "The image appears underexposed by the provisional brightness heuristic."
        )
        observations.append("Mean image brightness is low.")
    elif exposure_status == "overexposed_by_heuristic":
        warnings.append(
            "The image appears overexposed by the provisional brightness heuristic."
        )
        observations.append("Mean image brightness is high.")
    if dark_region_percentage > DARK_REGION_WARNING_PERCENT:
        warnings.append(
            "A large share of pixels are dark; visual detail may be obscured."
        )
        observations.append("More than the provisional dark-area limit is very dark.")
    if chromatic_pixel_percentage < MIN_CHROMATIC_PIXEL_PERCENT:
        warnings.append(
            "The image has little saturated colour, so its hue distribution may "
            "not be informative."
        )
        observations.append("Few pixels meet the provisional colour-saturation cutoff.")
    if is_grayscale:
        warnings.append(
            "The uploaded image is grayscale; hue measurements are not meaningful."
        )
    if resized:
        warnings.append(
            "The image was downscaled for processing; fine details may be reduced."
        )
    if not observations:
        observations.append(
            "No configured blur, brightness, or dark-area warning was triggered."
        )
    observations.append(
        "HSV values describe image pixels only and are not interpreted as crop or "
        "residue properties."
    )

    return {
        "status": "visual_metrics_only",
        "image": {
            "format": image_format,
            "width_px": int(source_width),
            "height_px": int(source_height),
            "processed_width_px": int(processed_width),
            "processed_height_px": int(processed_height),
            "resized": bool(resized),
            "metrics_calculated_on": "decoded uploaded image after safe resizing",
        },
        "color_analysis": {
            "color_space": "OpenCV HSV (H: 0-179, S/V: 0-255)",
            "hue_histogram": {
                "basis": (
                    "Percentages are relative to pixels with saturation at least "
                    f"{MIN_CHROMATIC_SATURATION}."
                ),
                "chromatic_pixel_percentage": round(
                    chromatic_pixel_percentage,
                    3,
                ),
                "bins": hue_distribution,
            },
            "saturation_histogram": {
                "bin_ranges_0_255": [[0, 63], [64, 127], [128, 191], [192, 255]],
                "pixel_percentages": saturation_distribution,
            },
            "value_histogram": {
                "bin_ranges_0_255": [[0, 63], [64, 127], [128, 191], [192, 255]],
                "pixel_percentages": value_distribution,
            },
            "mean_saturation_0_255": round(mean_saturation, 3),
        },
        "focus_analysis": {
            "laplacian_variance": round(laplacian_variance, 3),
            "possibly_blurry": bool(
                laplacian_variance < BLUR_LAPLACIAN_VARIANCE_THRESHOLD
            ),
        },
        "exposure_analysis": {
            "mean_brightness_0_255": round(mean_brightness, 3),
            "dark_region_percentage": round(dark_region_percentage, 3),
            "clipped_highlight_percentage": round(
                clipped_highlight_percentage,
                3,
            ),
            "status": exposure_status,
        },
        "image_suitability": {
            "status": "review_recommended" if warnings else "no_heuristic_warning",
            "warnings": warnings,
        },
        "visual_observations": observations,
        "heuristic_thresholds": {
            "all_thresholds_are_provisional": True,
            "laplacian_variance_blurry_below": (
                BLUR_LAPLACIAN_VARIANCE_THRESHOLD
            ),
            "dark_pixel_value_below_0_255": DARK_VALUE_THRESHOLD,
            "dark_region_warning_above_percent": DARK_REGION_WARNING_PERCENT,
            "underexposed_mean_value_below_0_255": (
                UNDEREXPOSED_MEAN_VALUE_THRESHOLD
            ),
            "overexposed_mean_value_above_0_255": (
                OVEREXPOSED_MEAN_VALUE_THRESHOLD
            ),
            "clipped_highlight_value_at_least_0_255": (
                CLIPPED_HIGHLIGHT_VALUE_THRESHOLD
            ),
            "hue_histogram_saturation_at_least_0_255": (
                MIN_CHROMATIC_SATURATION
            ),
            "low_chromatic_pixel_warning_below_percent": (
                MIN_CHROMATIC_PIXEL_PERCENT
            ),
        },
        "limitations": [
            (
                "Thresholds are provisional image-suitability heuristics, not "
                "scientifically validated residue-quality standards."
            ),
            (
                "Lighting, camera settings, white balance, background, and "
                "viewpoint can change these visual measurements."
            ),
            (
                "This service does not classify crop type or estimate moisture, "
                "mould, contamination, chemical composition, or residue grade."
            ),
        ],
    }