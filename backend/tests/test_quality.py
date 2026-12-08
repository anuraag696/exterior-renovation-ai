"""Unit tests for image quality validation (Requirement 5.1)."""

import unittest
import numpy as np
from PIL import Image, ImageFilter

from backend.app.cv.quality import validate_image_quality
from backend.app.cv.samples import ensure_sample_houses
from backend.app.config import SAMPLES_DIR


class TestImageQualityGate(unittest.TestCase):
    def test_rejects_low_resolution_image(self):
        tiny = Image.new("RGB", (200, 150), (180, 180, 180))
        res = validate_image_quality(tiny)
        self.assertFalse(res.usable)
        self.assertIsNotNone(res.rejection_reason)
        self.assertTrue(any("Resolution" in c.metric and not c.passed for c in res.checks))
        self.assertGreater(len(res.guidance), 0)

    def test_rejects_dark_night_image(self):
        dark = Image.fromarray(np.full((500, 700, 3), 12, dtype=np.uint8), mode="RGB")
        res = validate_image_quality(dark)
        self.assertFalse(res.usable)
        self.assertTrue(any("Brightness" in c.metric and not c.passed for c in res.checks))

    def test_rejects_severely_blurred_image(self):
        ensure_sample_houses()
        img = Image.open(SAMPLES_DIR / "sample_modern_duplex.jpg")
        blurred = img.filter(ImageFilter.GaussianBlur(radius=14))
        res = validate_image_quality(blurred)
        self.assertFalse(res.usable)
        self.assertTrue(any("Sharpness" in c.metric and not c.passed for c in res.checks))

    def test_accepts_clear_sample_exterior(self):
        ensure_sample_houses()
        img = Image.open(SAMPLES_DIR / "sample_modern_duplex.jpg")
        res = validate_image_quality(img)
        self.assertTrue(res.usable)
        self.assertGreaterEqual(res.score, 60)
        self.assertTrue(all(c.passed for c in res.checks))


if __name__ == "__main__":
    unittest.main()
