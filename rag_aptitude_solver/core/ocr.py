"""Offline OCR and image/scanned-PDF extraction module.

Uses RapidOCR (ONNX Runtime) and pypdfium2 so photos, screenshots, and scanned
PDFs can be processed offline.

IMPORTANT DISCLOSURE:
Ordinary OCR reliably extracts printed/typed text, but handwriting, complex
geometric diagrams, plots/graphs, and multi-line mathematical figures may not
be interpreted accurately. Always review and correct extracted text before solving.
"""
from __future__ import annotations

import io
import threading
from dataclasses import dataclass, field
from typing import Any

from core.logging_utils import get_logger

logger = get_logger(__name__)

_OCR_LOCK = threading.Lock()
_OCR_ENGINE: Any = None

OCR_LIMITATION_NOTICE = (
    "Note: Offline OCR works best on clear printed or typed text. Handwriting, "
    "complex mathematical diagrams, graphs, and geometric figures may not be read "
    "accurately—please review and edit the extracted text before clicking Solve."
)


@dataclass
class OCRResult:
    text: str
    warnings: list[str] = field(default_factory=list)
    pages_processed: int = 1
    mean_confidence: float | None = None


def get_ocr_engine():
    """Lazily initialize and cache the RapidOCR engine."""
    global _OCR_ENGINE
    with _OCR_LOCK:
        if _OCR_ENGINE is not None:
            return _OCR_ENGINE
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        _OCR_ENGINE = RapidOCR()
        return _OCR_ENGINE


def _inspect_image_quality(pil_image: Any) -> list[str]:
    warnings: list[str] = []
    width, height = pil_image.size
    if width < 320 or height < 120:
        warnings.append(
            f"Low image resolution ({width}x{height}px). Cropping closer or uploading a clearer screenshot may improve OCR."
        )
    try:
        gray = pil_image.convert("L")
        extrema = gray.getextrema()
        if extrema and (extrema[1] - extrema[0]) < 40:
            warnings.append("Low image contrast detected; OCR accuracy may be reduced.")
    except Exception:
        pass
    return warnings


def _run_ocr_on_pil(pil_image: Any, engine: Any) -> tuple[str, float | None]:
    import numpy as np  # type: ignore

    rgb = pil_image.convert("RGB")
    arr = np.array(rgb)
    result, _ = engine(arr)
    if not result:
        return "", None
    lines = []
    scores = []
    for item in result:
        if len(item) >= 2 and item[1]:
            lines.append(str(item[1]).strip())
        if len(item) >= 3 and isinstance(item[2], (int, float)):
            scores.append(float(item[2]))
    mean_conf = (sum(scores) / len(scores)) if scores else None
    return "\n".join(line for line in lines if line), mean_conf


def extract_text_from_image(image_bytes: bytes) -> OCRResult:
    """Extract text from a JPG/JPEG/PNG image with quality checks and rotation fallback."""
    if not image_bytes:
        return OCRResult(text="", warnings=["Uploaded image is empty."])

    try:
        from PIL import Image, ImageOps  # type: ignore
    except ImportError as exc:
        raise RuntimeError("Pillow is required for image processing. Run: pip install pillow") from exc

    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img)
    except Exception as exc:
        raise ValueError(f"Could not decode image file (corrupted or unsupported format): {exc}") from exc

    warnings = _inspect_image_quality(img)
    engine = get_ocr_engine()

    text, conf = _run_ocr_on_pil(img, engine)
    # If nothing detected, try rotated orientations (90, 270, 180) in case the photo is sideways
    if not text.strip():
        for angle in (90, 270, 180):
            rotated = img.rotate(angle, expand=True)
            cand_text, cand_conf = _run_ocr_on_pil(rotated, engine)
            if cand_text.strip():
                text, conf = cand_text, cand_conf
                warnings.append(f"Image appeared rotated; text was recovered after {angle}-degree rotation.")
                break

    if not text.strip():
        warnings.append(
            "No readable text was detected in this image. It may be too blurry, handwritten, or diagram-only."
        )
    elif conf is not None and conf < 0.70:
        warnings.append(
            f"OCR confidence is moderate ({conf:.0%}). Please double-check numbers and mathematical symbols."
        )

    return OCRResult(text=text.strip(), warnings=warnings, pages_processed=1, mean_confidence=conf)


def image_to_text(image_bytes: bytes) -> str:
    """Convenience wrapper returning extracted text string."""
    return extract_text_from_image(image_bytes).text


def ocr_pdf_pages(pdf_bytes: bytes, page_indices: list[int] | None = None, max_pages: int = 40) -> dict[int, str]:
    """Render specified PDF pages (0-based) with pypdfium2 and run offline OCR."""
    try:
        import pypdfium2 as pdfium  # type: ignore
    except ImportError as exc:
        raise RuntimeError("pypdfium2 is required for scanned PDF OCR. Run: pip install pypdfium2") from exc

    engine = get_ocr_engine()
    doc = pdfium.PdfDocument(pdf_bytes)
    total_pages = len(doc)
    targets = page_indices if page_indices is not None else list(range(min(total_pages, max_pages)))

    extracted: dict[int, str] = {}
    for idx in targets[:max_pages]:
        if idx < 0 or idx >= total_pages:
            continue
        page = doc[idx]
        bitmap = page.render(scale=2.0)
        pil_img = bitmap.to_pil()
        page_text, _ = _run_ocr_on_pil(pil_img, engine)
        extracted[idx] = page_text.strip()
        try:
            bitmap.close()
            page.close()
        except Exception:
            pass

    try:
        doc.close()
    except Exception:
        pass
    return extracted
