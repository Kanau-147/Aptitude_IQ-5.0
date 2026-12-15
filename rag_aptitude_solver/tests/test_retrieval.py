"""Unit tests for core/retrieval.py (hybrid ranking, filtering, confidence, reference distinction)."""
from __future__ import annotations

import unittest

import tests.mocks  # noqa: F401
from core.retrieval import calibrate_confidence, compute_keyword_overlap, retrieve, tokenize_keywords
from tests.mocks import FakeMatch, FakePineconeIndex


class TestRetrieval(unittest.TestCase):
    def test_hybrid_reranking_promotes_keyword_and_note_match(self):
        idx = FakePineconeIndex()
        bank_match = FakeMatch(
            "q1",
            0.70,
            {"question": "Find speed of car in m/s.", "topic": "Aptitude"},
        )
        note_match = FakeMatch(
            "n1",
            0.66,
            {
                "text": "Train passing a pole: distance equals length of train. Convert m/s to km/h by multiplying 18/5.",
                "topic": "Time, Speed and Distance",
                "section": "Train Formulas",
                "source": "tsd.md",
                "chunk": 0,
            },
        )
        idx.query_responses = [[note_match], [bank_match, note_match]]

        out = retrieve(
            "A train 240 m long passes a pole in 12 seconds. Find its speed in km/h.",
            index=idx,
            query_vector=[0.1] * 768,
        )
        self.assertTrue(out.sufficient)
        self.assertEqual(out.chunks[0].chunk_id, "n1")
        self.assertTrue(out.chunks[0].is_curated_note)

    def test_metadata_scope_filtering_excludes_non_core_bank(self):
        idx = FakePineconeIndex()
        other_bank = FakeMatch(
            "q_eng",
            0.80,
            {"question": "Strength of concrete beam M20.", "topic": "Civil Engineering", "subject": "engineering"},
        )
        core_bank = FakeMatch(
            "q_apt",
            0.60,
            {"question": "A train crosses a bridge.", "topic": "Aptitude", "subject": "aptitude"},
        )
        idx.query_responses = [[], [other_bank, core_bank]]

        out = retrieve("Find speed of train crossing bridge.", scope="core", index=idx, query_vector=[0.1] * 768)
        ids = [c.chunk_id for c in out.chunks]
        self.assertNotIn("q_eng", ids)
        self.assertIn("q_apt", ids)

    def test_confidence_calibration_levels(self):
        idx = FakePineconeIndex()
        # Only question bank -> low confidence
        idx.query_responses = [[], [FakeMatch("q1", 0.65, {"question": "Sample bank Q", "topic": "Aptitude"})]]
        low_out = retrieve("Find simple interest on 5000.", index=idx, query_vector=[0.1] * 768)
        self.assertEqual(low_out.confidence, "low")

        # 1 curated note at 0.48 -> medium
        idx.query_responses = [
            [FakeMatch("n1", 0.48, {"text": "SI formula", "topic": "SI", "chunk": 0})],
            [],
        ]
        med_out = retrieve("Find simple interest on 5000.", index=idx, query_vector=[0.1] * 768)
        self.assertEqual(med_out.confidence, "medium")

        # 2 curated notes >= 0.55 -> high
        idx.query_responses = [
            [
                FakeMatch("n1", 0.72, {"text": "SI formula", "topic": "SI", "chunk": 0}),
                FakeMatch("n2", 0.68, {"text": "SI solved example", "topic": "SI", "chunk": 1}),
            ],
            [],
        ]
        high_out = retrieve("Find simple interest on 5000.", index=idx, query_vector=[0.1] * 768)
        self.assertEqual(high_out.confidence, "high")

    def test_keyword_overlap_scoring(self):
        q_tokens = tokenize_keywords("compound interest annual rate")
        score = compute_keyword_overlap(q_tokens, "Compound interest annual formula", "Simple and Compound Interest", "Formulas")
        self.assertGreater(score, 0.5)

    def test_verify_index_compatibility_dimension_and_cosine_metric(self):
        from core.clients import verify_index_compatibility

        good_idx = FakePineconeIndex(dimension=768, metric="cosine")
        info = verify_index_compatibility(index=good_idx)
        self.assertTrue(info["ok"])
        self.assertEqual(info["dimension"], 768)
        self.assertEqual(info["metric"], "cosine")
        self.assertTrue(info["metric_verified"])

        wrong_dim = FakePineconeIndex(dimension=384, metric="cosine")
        with self.assertRaises(ValueError):
            verify_index_compatibility(index=wrong_dim)

        wrong_metric = FakePineconeIndex(dimension=768, metric="euclidean")
        with self.assertRaises(ValueError):
            verify_index_compatibility(index=wrong_metric)

    def test_subject_filter_supports_canonical_and_legacy_metadata(self):
        idx = FakePineconeIndex()
        idx.upsert(
            [
                {
                    "id": "quant-new",
                    "values": [0.1] * 768,
                    "metadata": {
                        "text": "Simple interest formula SI = PRT/100.",
                        "topic": "Simple and Compound Interest",
                        "section": "SI",
                        "source": "si.md",
                        "subject": "Quantitative Aptitude",
                        "chunk": 0,
                    },
                },
                {
                    "id": "quant-legacy",
                    "values": [0.1] * 768,
                    "metadata": {
                        "text": "Compound interest formula A = P(1 + r/100)^n.",
                        "topic": "Simple and Compound Interest",
                        "section": "CI",
                        "source": "ci.md",
                        "subject": "aptitude",
                        "chunk": 1,
                    },
                },
                {
                    "id": "math-only",
                    "values": [0.1] * 768,
                    "metadata": {
                        "text": "Quadratic equation roots formula.",
                        "topic": "Quadratic Equations",
                        "section": "Roots",
                        "source": "qe.md",
                        "subject": "Mathematics",
                        "chunk": 0,
                    },
                },
            ]
        )
        out = retrieve(
            "Find simple interest and compound interest",
            subject_filter="Quantitative Aptitude",
            index=idx,
            query_vector=[0.1] * 768,
        )
        ids = {c.chunk_id for c in out.chunks}
        self.assertIn("quant-new", ids)
        self.assertIn("quant-legacy", ids)
        self.assertNotIn("math-only", ids)

    def test_local_kb_fallback_without_pinecone_credentials(self):
        import os
        from unittest.mock import patch

        from core.config import load_settings, sync_streamlit_secrets

        with patch.dict(
            os.environ,
            {
                "PINECONE_API_KEY": "",
                "PINECONE_HOST": "",
                "GROQ_API_KEY": "",
                "GEMINI_API_KEY": "AIzaTestOnlyLocalPlaceholder12345678",
                "LLM_PROVIDER": "",
            },
            clear=False,
        ):
            # Auto-selects first configured provider when LLM_PROVIDER is unset
            s = load_settings()
            self.assertFalse(s.is_pinecone_configured())
            self.assertEqual(s.llm_provider, "gemini")

            out = retrieve("Find percentage increase and successive percentage change formula.")
            self.assertTrue(out.sufficient)
            self.assertTrue(out.chunks)
            self.assertTrue(any("percentage" in c.source.lower() for c in out.chunks))

            # Scope "core" excludes Mathematics
            math_out = retrieve(
                "Find roots of a quadratic equation using discriminant formula.",
                scope="core",
            )
            self.assertTrue(
                all(c.subject != "Mathematics" for c in math_out.chunks),
                "Expected scope='core' to exclude Mathematics chunks",
            )

            # Subject filter restricts to Mathematics
            math_only = retrieve(
                "Find roots of a quadratic equation using discriminant formula.",
                subject_filter="Mathematics",
            )
            self.assertTrue(math_only.sufficient)
            self.assertTrue(all(c.subject == "Mathematics" for c in math_only.chunks))

            # Unrelated question does not pass local KB retrieval
            unrelated = retrieve("Explain photosynthesis in chloroplast membranes.")
            self.assertFalse(unrelated.sufficient)

    def test_sync_streamlit_secrets_handles_flat_and_nested_sections(self):
        import os
        from unittest.mock import patch

        from core.config import sync_streamlit_secrets

        fake_secrets = {
            "GEMINI_API_KEY": "AIzaSecretFromStreamlit1234567890",
            "llm": {"OPENROUTER_API_KEY": "sk-or-v1-nestedsecret1234567890", "OPENROUTER_MODEL": "qwen/qwen3-32b:free"},
        }
        with patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "your_gemini_api_key_here",
                "OPENROUTER_API_KEY": "",
                "OPENROUTER_MODEL": "keep-existing-model",
            },
            clear=False,
        ):
            count = sync_streamlit_secrets(fake_secrets)
            self.assertEqual(count, 2)
            self.assertEqual(os.environ["GEMINI_API_KEY"], "AIzaSecretFromStreamlit1234567890")
            self.assertEqual(os.environ["OPENROUTER_API_KEY"], "sk-or-v1-nestedsecret1234567890")
            self.assertEqual(os.environ["OPENROUTER_MODEL"], "keep-existing-model")


if __name__ == "__main__":
    unittest.main()
