"""Generate crisp architectural sample residential exterior photos for instant demo & testing."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List
import numpy as np
from PIL import Image, ImageDraw

from ..config import SAMPLES_DIR


def _sky_gradient(w: int, h: int, top_rgb: tuple, bot_rgb: tuple) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    for c in range(3):
        col = np.linspace(top_rgb[c], bot_rgb[c], h, dtype=np.float32)[:, None]
        arr[:, :, c] = np.broadcast_to(col, (h, w)).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def _draw_window(draw: ImageDraw.ImageDraw, x1: int, y1: int, x2: int, y2: int, frame_col=(48, 54, 62)) -> None:
    # Outer shadow & frame
    draw.rectangle([x1 - 3, y1 - 3, x2 + 3, y2 + 3], fill=(140, 138, 134))
    draw.rectangle([x1, y1, x2, y2], fill=frame_col)
    pad = 5
    # Deep reflective glass
    draw.rectangle([x1 + pad, y1 + pad, x2 - pad, y2 - pad], fill=(34, 52, 70))
    # Subtle sky reflection diagonal
    mx = (x1 + x2) // 2
    draw.polygon(
        [(x1 + pad + 2, y1 + pad + 2), (mx, y1 + pad + 2), (x1 + pad + 18, y2 - pad - 2), (x1 + pad + 2, y2 - pad - 2)],
        fill=(62, 92, 118),
    )
    # Center mullion
    draw.rectangle([mx - 2, y1 + pad, mx + 2, y2 - pad], fill=frame_col)


def _create_modern_duplex(path: Path) -> None:
    w, h = 1000, 680
    img = _sky_gradient(w, h, (118, 168, 222), (218, 232, 245))
    draw = ImageDraw.Draw(img)

    # Lawn & paved driveway
    draw.rectangle([0, 565, w, h], fill=(122, 128, 134))
    draw.rectangle([0, 565, 190, h], fill=(92, 138, 76))
    draw.rectangle([810, 565, w, h], fill=(92, 138, 76))

    # Main house silhouette (130..870 x, 90..575 y)
    # Upper parapet & roof fascia
    draw.rectangle([120, 92, 880, 126], fill=(78, 84, 92))     # Roof edge fascia
    draw.rectangle([136, 126, 864, 178], fill=(214, 210, 202)) # Parapet wall

    # Upper main facade
    draw.rectangle([140, 178, 860, 372], fill=(224, 219, 210))
    # Subtle shadow under upper roof overhang
    draw.rectangle([140, 178, 860, 194], fill=(186, 181, 173))

    # Ground floor main facade
    draw.rectangle([140, 372, 860, 575], fill=(212, 206, 196))
    draw.rectangle([140, 372, 860, 386], fill=(166, 160, 152))

    # Left & right structural pillars
    draw.rectangle([125, 178, 195, 575], fill=(176, 172, 166))
    draw.rectangle([805, 178, 875, 575], fill=(176, 172, 166))

    # Windows upper left & right
    _draw_window(draw, 250, 215, 385, 315)
    _draw_window(draw, 635, 215, 765, 315)

    # Central cantilevered balcony slab & old metal railing
    draw.rectangle([235, 355, 610, 376], fill=(138, 140, 144))
    draw.rectangle([240, 295, 605, 355], fill=(195, 192, 186))
    # Old railing bars
    draw.rectangle([240, 295, 605, 300], fill=(72, 76, 82))
    for rx in range(245, 605, 22):
        draw.rectangle([rx, 295, rx + 3, 355], fill=(72, 76, 82))

    # Ground floor window left + main entrance/gate right
    _draw_window(draw, 250, 420, 395, 515)
    # Porch/Gate portal
    draw.rectangle([555, 405, 760, 575], fill=(92, 88, 84))
    draw.rectangle([570, 420, 745, 575], fill=(124, 96, 72))
    for gx in range(582, 742, 20):
        draw.line([(gx, 425), (gx, 572)], fill=(96, 72, 52), width=2)

    # Plinth line
    draw.rectangle([125, 558, 875, 575], fill=(116, 118, 122))

    img.save(path, format="JPEG", quality=92)


def _create_classic_bungalow(path: Path) -> None:
    w, h = 1000, 680
    img = _sky_gradient(w, h, (132, 182, 228), (232, 238, 244))
    draw = ImageDraw.Draw(img)

    # Garden & pathway
    draw.rectangle([0, 555, w, h], fill=(102, 142, 82))
    draw.polygon([(410, 555), (590, 555), (670, h), (330, h)], fill=(154, 150, 144))

    # Pitched roof edge & parapet
    draw.polygon([(95, 195), (500, 92), (905, 195)], fill=(138, 78, 62))
    draw.rectangle([110, 195, 890, 222], fill=(235, 226, 212))

    # Main wide single+mezzanine bungalow facade
    draw.rectangle([135, 222, 865, 555], fill=(238, 229, 212))
    draw.rectangle([135, 222, 865, 240], fill=(196, 187, 172))

    # Pillars flanking veranda
    draw.rectangle([130, 222, 196, 555], fill=(210, 198, 178))
    draw.rectangle([455, 222, 515, 555], fill=(210, 198, 178))
    draw.rectangle([804, 222, 870, 555], fill=(210, 198, 178))

    # Windows
    _draw_window(draw, 235, 275, 405, 410)
    _draw_window(draw, 555, 275, 695, 395)

    # Veranda balcony / porch parapet
    draw.rectangle([210, 445, 505, 555], fill=(224, 215, 198))
    draw.rectangle([210, 440, 505, 452], fill=(172, 162, 148))

    # Entrance gate / doorway
    draw.rectangle([620, 395, 775, 555], fill=(108, 76, 54))
    draw.rectangle([634, 410, 761, 555], fill=(136, 98, 68))

    img.save(path, format="JPEG", quality=92)


def _create_urban_residence(path: Path) -> None:
    w, h = 1000, 680
    img = _sky_gradient(w, h, (108, 152, 204), (212, 224, 238))
    draw = ImageDraw.Draw(img)

    # Street & boundary pavement
    draw.rectangle([0, 585, w, h], fill=(112, 116, 124))
    draw.rectangle([0, 560, w, 585], fill=(148, 150, 154))

    # 2.5 story compact urban residence
    draw.rectangle([210, 68, 790, 98], fill=(64, 68, 74))      # Roof edge
    draw.rectangle([222, 98, 778, 152], fill=(208, 210, 214))   # Parapet
    draw.rectangle([225, 152, 775, 365], fill=(218, 220, 222))  # Upper floor
    draw.rectangle([225, 365, 775, 562], fill=(198, 200, 204))  # Ground floor

    # Pillars
    draw.rectangle([215, 152, 272, 562], fill=(168, 172, 178))
    draw.rectangle([728, 152, 785, 562], fill=(168, 172, 178))

    # Balcony
    draw.rectangle([295, 290, 595, 365], fill=(182, 186, 190))
    draw.rectangle([295, 290, 595, 296], fill=(56, 60, 66))
    for rx in range(304, 595, 20):
        draw.rectangle([rx, 290, rx + 3, 365], fill=(56, 60, 66))

    # Windows
    _draw_window(draw, 310, 180, 440, 275)
    _draw_window(draw, 585, 180, 700, 285)
    _draw_window(draw, 305, 405, 445, 505)

    # Gate area
    draw.rectangle([535, 398, 715, 562], fill=(74, 78, 86))
    for gx in range(548, 712, 18):
        draw.rectangle([gx, 404, gx + 4, 560], fill=(48, 52, 58))

    img.save(path, format="JPEG", quality=92)


SAMPLE_HOUSES: List[Dict[str, str]] = [
    {
        "id": "sample_modern_duplex",
        "title": "Modern 2-Story Independent House",
        "subtitle": "2,100 sq ft facade • Ideal for stone cladding, glass railing & two-tone paint",
        "filename": "sample_modern_duplex.jpg",
    },
    {
        "id": "sample_classic_bungalow",
        "title": "Classic Porch Bungalow",
        "subtitle": "Wide veranda layout • Ideal for warm sandstone, texture stucco & terracotta",
        "filename": "sample_classic_bungalow.jpg",
    },
    {
        "id": "sample_urban_residence",
        "title": "Compact Urban Residence",
        "subtitle": "Narrow urban plot • Ideal for fluted WPC louvers, tiles & charcoal accents",
        "filename": "sample_urban_residence.jpg",
    },
]


def ensure_sample_houses() -> List[Dict[str, str]]:
    """Ensure sample house JPG assets exist on disk."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    builders = {
        "sample_modern_duplex.jpg": _create_modern_duplex,
        "sample_classic_bungalow.jpg": _create_classic_bungalow,
        "sample_urban_residence.jpg": _create_urban_residence,
    }
    for item in SAMPLE_HOUSES:
        fpath = SAMPLES_DIR / item["filename"]
        if not fpath.exists():
            builders[item["filename"]](fpath)
    return SAMPLE_HOUSES
