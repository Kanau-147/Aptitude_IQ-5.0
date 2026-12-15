"""Unit tests for core/ingest.py and embedding dimension enforcement."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tests.mocks  # noqa: F401
from core.ingest import (
    chunk_markdown,
    clean_pdf_pages,
    ingest_file,
    normalize_unicode_and_symbols,
    prepare_chunks,
    recursive_split,
)
from tests.mocks import FakePineconeIndex


class TestIngestion(unittest.TestCase):
    def test_unicode_normalization_and_pdf_cleaning(self):
        raw = "\ufb01nd the \u201cvalue\u201d \u2013 10\u22122\u200b"
        cleaned = normalize_unicode_and_symbols(raw)
        self.assertEqual(cleaned, 'find the "value" - 10-2')

        pages = [
            "GAT Aptitude Notes\n1\nThis is a hyphen-\nated word on page one.\nFooter Text",
            "GAT Aptitude Notes\n2\nSecond page content flows\nacross lines cleanly.\nFooter Text",
            "GAT Aptitude Notes\nPage 3 of 3\nThird page text.\nFooter Text",
        ]
        cleaned_pages = clean_pdf_pages(pages)
        self.assertIn("hyphenated", cleaned_pages[0])
        self.assertNotIn("GAT Aptitude Notes", cleaned_pages[0])
        self.assertNotIn("Footer Text", cleaned_pages[1])
        self.assertNotIn("Page 3 of 3", cleaned_pages[2])

    def test_markdown_and_recursive_chunking(self):
        md = (
            "# Topic Title\n\n"
            "## Formulas\n"
            "A = P * (1 + r/100)^n is used for compound interest calculations.\n\n"
            "## Solved Example\n"
            "Question: Find compound interest on 8000 at 10% for 2 years. Answer: 1680.\n"
        )
        chunks = chunk_markdown(
            md,
            topic="Compound Interest",
            source="ci.md",
            subject="aptitude",
            verified=False,
            chunk_size=900,
            chunk_overlap=150,
        )
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].section, "Formulas")
        self.assertEqual(chunks[1].section, "Solved Example")

        long_text = " ".join(f"Sentence number {i} explains a clear mathematical rule." for i in range(40))
        rec_chunks = recursive_split(long_text, chunk_size=300, chunk_overlap=50)
        self.assertGreater(len(rec_chunks), 2)
        self.assertTrue(all(len(c) <= 320 for c in rec_chunks))

    def test_txt_extraction_and_duplicate_replacement_on_reupload(self):
        idx = FakePineconeIndex()
        with tempfile.TemporaryDirectory() as tmp:
            fpath = Path(tmp) / "sample_notes.txt"
            fpath.write_text(
                "Simple interest formula is SI equals P times R times T divided by 100.\n" * 3,
                encoding="utf-8",
            )
            with patch("core.ingest.embed", side_effect=lambda texts, batch_size=64: [[0.01] * 768 for _ in texts]):
                res1 = ingest_file(fpath, source="sample_notes.txt", index=idx)
                self.assertEqual(res1.upserted, res1.chunks)
                self.assertEqual(res1.removed_old, 0)
                self.assertTrue(res1.verified_indexed)

                # Re-upload updated version -> deletes old chunks first, zero duplicates
                fpath.write_text(
                    "Updated simple interest and compound interest formula notes for aptitude.\n" * 3,
                    encoding="utf-8",
                )
                res2 = ingest_file(fpath, source="sample_notes.txt", index=idx)
                self.assertEqual(res2.removed_old, res1.upserted)
                self.assertEqual(len(idx.records), res2.upserted)

    def test_unsupported_extension_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "script.exe"
            bad.write_bytes(b"MZ")
            with self.assertRaises(ValueError):
                prepare_chunks(bad)

    def test_pdf_extraction_with_ocr_fallback_mocked(self):
        import sys
        from types import ModuleType, SimpleNamespace
        from core.ingest import extract_document

        class FakeReader:
            is_encrypted = False

            def __init__(self, _path):
                self.pages = [
                    SimpleNamespace(extract_text=lambda: "Page 1 typed content about simple interest formula SI = PRT/100."),
                    SimpleNamespace(extract_text=lambda: ""),  # scanned page triggers OCR
                ]

        fake_pypdf = ModuleType("pypdf")
        fake_pypdf.PdfReader = FakeReader  # type: ignore[attr-defined]

        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"pypdf": fake_pypdf}), patch(
            "core.ingest.ocr_pdf_pages", return_value={1: "Scanned page OCR text for compound interest."}
        ):
            pdf_path = Path(tmp) / "notes.pdf"
            pdf_path.write_bytes(b"%PDF-1.4\n%fake-pdf")
            pages, ocr_cnt, warns = extract_document(pdf_path)
            self.assertEqual(len(pages), 2)
            self.assertEqual(ocr_cnt, 1)
            self.assertIn("compound interest", pages[1])
            self.assertTrue(warns)

    def test_image_ocr_empty_and_rotation_mocked(self):
        import sys
        from types import ModuleType
        from core.ocr import extract_text_from_image

        class FakeGray:
            def getextrema(self):
                return (10, 240)

        class FakeImageObj:
            size = (800, 400)

            def __init__(self, angle=0):
                self.angle = angle

            def convert(self, mode):
                return FakeGray() if mode == "L" else self

            def rotate(self, angle, expand=True):
                return FakeImageObj(angle=angle)

        fake_pil = ModuleType("PIL")
        fake_image_mod = ModuleType("PIL.Image")
        fake_image_mod.open = lambda _bio: FakeImageObj(0)  # type: ignore[attr-defined]
        fake_ops_mod = ModuleType("PIL.ImageOps")
        fake_ops_mod.exif_transpose = lambda img: img  # type: ignore[attr-defined]
        fake_pil.Image = fake_image_mod  # type: ignore[attr-defined]
        fake_pil.ImageOps = fake_ops_mod  # type: ignore[attr-defined]

        fake_np = ModuleType("numpy")
        fake_np.array = lambda img: img  # type: ignore[attr-defined]

        def fake_engine(arr):
            if getattr(arr, "angle", 0) == 90:
                return ([(None, "A train 240m long passes a pole", 0.94)], None)
            return ([], None)

        with patch.dict(
            sys.modules,
            {"PIL": fake_pil, "PIL.Image": fake_image_mod, "PIL.ImageOps": fake_ops_mod, "numpy": fake_np},
        ), patch("core.ocr.get_ocr_engine", return_value=fake_engine):
            res = extract_text_from_image(b"\x89PNG\r\n\x1a\nfake")
            self.assertIn("240m", res.text)
            self.assertTrue(any("rotated" in w.lower() for w in res.warnings))

    def test_embedding_dimension_verification(self):
        from core.clients import embed

        class FakeEmbedder:
            def __init__(self, dim):
                self.dim = dim

            def encode(self, texts, **kwargs):
                return [[0.1] * self.dim for _ in texts]

        with patch("core.clients.get_embedder", return_value=FakeEmbedder(768)):
            vecs = embed(["hello world"])
            self.assertEqual(len(vecs[0]), 768)

        with patch("core.clients.get_embedder", return_value=FakeEmbedder(384)):
            with self.assertRaises(ValueError):
                embed(["hello world"])

    def test_ingest_enforces_4_subject_scope_and_rich_metadata(self):
        idx = FakePineconeIndex()
        with tempfile.TemporaryDirectory() as tmp:
            bad_doc = Path(tmp) / "physics_notes.txt"
            bad_doc.write_text("Ohm's law and quantum tunneling in electric circuits.\n" * 3, encoding="utf-8")
            with self.assertRaises(ValueError):
                prepare_chunks(bad_doc, subject="Physics", topic="Ohm's Law")

            good_doc = Path(tmp) / "algebra_notes.md"
            good_doc.write_text("# Quadratic Equations\n\n## Discriminant\nFor ax^2 + bx + c = 0, D = b^2 - 4ac.\n", encoding="utf-8")
            with patch("core.ingest.embed", side_effect=lambda texts, batch_size=64: [[0.01] * 768 for _ in texts]):
                res = ingest_file(good_doc, source="algebra_notes.md", subject="Mathematics", index=idx)
            self.assertEqual(res.subject, "Mathematics")
            rec = next(iter(idx.records.values()))
            for key in ("text", "topic", "section", "source", "subject", "chunk", "record_type", "verified", "content_hash", "document_id", "chunk_id", "subtopic", "content_type", "embedding_model", "version"):
                self.assertIn(key, rec.metadata)


if __name__ == "__main__":
    unittest.main()
