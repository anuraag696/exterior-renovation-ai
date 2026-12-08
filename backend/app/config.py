"""Application configuration and defaults for the Exterior House Renovation system."""

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
UPLOADS_DIR = DATA_DIR / "uploads"
RENDERS_DIR = DATA_DIR / "renders"
SAMPLES_DIR = Path(__file__).resolve().parent / "sample_houses"

for _dir in (DATA_DIR, PROJECTS_DIR, UPLOADS_DIR, RENDERS_DIR, SAMPLES_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# Optional external AI Vision / Image Generation provider key
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_VISION_MODEL: str = os.getenv("GEMINI_VISION_MODEL", "gemini-2.5-flash")
GEMINI_IMAGE_MODEL: str = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")

# Image quality thresholds (Requirement 5.1)
MIN_IMAGE_WIDTH = 480
MIN_IMAGE_HEIGHT = 360
MIN_SHARPNESS_LAPLACIAN_VAR = 28.0
MIN_BRIGHTNESS = 35.0
MAX_BRIGHTNESS = 235.0
MIN_CONTRAST_STD = 18.0

# Reference dimension defaults in feet for perspective & scale calibration (Requirement 5.5)
REFERENCE_OBJECT_DEFAULTS_FT = {
    "standard_door": {"width_ft": 3.0, "height_ft": 7.0, "label": "Standard Door (3 ft x 7 ft)"},
    "standard_window": {"width_ft": 4.0, "height_ft": 4.0, "label": "Standard Window (4 ft x 4 ft)"},
    "floor_height": {"width_ft": 10.0, "height_ft": 10.0, "label": "Single Floor Height (10 ft)"},
    "gate_standard": {"width_ft": 10.0, "height_ft": 6.0, "label": "Main Gate (10 ft x 6 ft)"},
}
