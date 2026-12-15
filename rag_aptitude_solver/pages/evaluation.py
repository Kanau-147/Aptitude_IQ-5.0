"""Evaluation dashboard page (Algorithm 3)."""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from core import config
from core.evaluation import (
    evaluate,
    evaluate_retrieval_only,
    load_offtopic_set,
    load_test_set,
    save,
)


def render() -> None:
    st.header("System Evaluation & Benchmark")
    st.caption(
        "Measures Answer Accuracy, Recall@K, Groundedness (via a different judge model), "
        "Off-Topic Refusal Rate, Latency, and Failure Rate."
    )

    items = load_test_set()
    off_items = load_offtopic_set()
    topics = sorted({i["topic"] for i in items})

    prep_count = sum(1 for i in items if i.get("provenance", "prepared_with_kb") == "prepared_with_kb")
    indep_count = len(items) - prep_count
    st.info(
        f"Test set loaded: **{len(items)} questions** ({prep_count} prepared alongside notes, "
        f"{indep_count} independently sourced) across {len(topics)} topics, plus **{len(off_items)} off-topic questions**. "
        "Note: Results on notes-aligned sets are optimistic and should not be cited as proof of general 100% accuracy."
    )

    chosen_topics = st.multiselect("Filter topics", topics, default=topics)
    subset = [i for i in items if i["topic"] in chosen_topics]

    col1, col2 = st.columns(2)
    run_judge = col1.checkbox("Enable different-model groundedness judging", value=True)
    run_offtopic = col2.checkbox("Include off-topic refusal benchmark", value=True)

    btn_full, btn_ret = st.columns(2)
    if btn_full.button(f"Run Full Evaluation ({len(subset)} questions)", type="primary", disabled=not subset, use_container_width=True):
        bar = st.progress(0.0, text="Starting evaluation...")
        live_table = st.empty()
        rows_so_far = []

        def _on_step(n: int, total: int, ir) -> None:
            bar.progress(n / total, text=f"Evaluated {n}/{total}")
            rows_so_far.append(
                {
                    "#": ir.id,
                    "Topic": ir.topic,
                    "Expected": ir.expected,
                    "Predicted": ir.predicted[:60],
                    "Correct": "Yes" if ir.correct else "No",
                    "Recall": ir.recall_at_k,
                }
            )
            live_table.dataframe(rows_so_far, hide_index=True, use_container_width=True)

        try:
            results, summary = evaluate(subset, judge=run_judge, offtopic=run_offtopic, progress=_on_step)
            csv_path, json_path = save(results, summary)
            st.session_state.last_eval = (results, summary, str(csv_path), str(json_path))
            live_table.empty()
        except Exception as exc:
            st.error(f"Evaluation failed: {exc}")

    if btn_ret.button("Run Retrieval-Only Benchmark (No LLM Quota)", disabled=not subset, use_container_width=True):
        with st.spinner("Running retrieval benchmark..."):
            try:
                ret_summary = evaluate_retrieval_only(subset)
                st.session_state.last_ret_eval = ret_summary
            except Exception as exc:
                st.error(f"Retrieval benchmark failed: {exc}")

    if "last_ret_eval" in st.session_state:
        rs = st.session_state.last_ret_eval
        st.subheader("Retrieval-Only Benchmark")
        rc = st.columns(4)
        rc[0].metric("Questions", rs["questions"])
        rc[1].metric(f"Mean Recall@{config.TOP_K}", f"{rs['mean_recall_at_k']:.1%}")
        rc[2].metric("Mean Top Similarity", f"{rs['mean_top_score']:.3f}")
        rc[3].metric("Threshold Pass Rate", f"{rs['sufficient_rate']:.1%}")

    if "last_eval" in st.session_state:
        results, summary, csv_path, json_path = st.session_state.last_eval
        st.subheader("Latest Evaluation Summary")
        m = st.columns(6)
        m[0].metric("Accuracy", f"{summary['answer_accuracy']:.1%}")
        m[1].metric(f"Recall@{summary['top_k']}", f"{summary['recall_at_k']:.1%}")
        m[2].metric("Groundedness", "—" if summary["groundedness"] is None else f"{summary['groundedness']:.1%}")
        m[3].metric("Off-Topic Refusal", "—" if summary["refusal_rate"] is None else f"{summary['refusal_rate']:.1%}")
        m[4].metric("Failure Rate", f"{summary['failure_rate']:.1%}")
        m[5].metric("Median Latency", f"{summary['median_latency_s']:.2f}s")

        st.caption(
            f"Models: {summary.get('models_used')} · Judge: {summary.get('judge_models')} · "
            f"Provenance: {summary.get('provenance')}"
        )

        st.subheader("Topic-Wise Breakdown")
        tb_rows = [
            {
                "Topic": t,
                "Questions": d["total"],
                "Correct": d["correct"],
                "Accuracy": f"{d['accuracy']:.1%}",
                "Mean Recall@K": f"{d['mean_recall']:.2f}",
            }
            for t, d in sorted(summary.get("topic_breakdown", {}).items())
        ]
        st.dataframe(tb_rows, hide_index=True, use_container_width=True)

        failed = [r for r in results if not r.correct]
        if failed:
            st.subheader(f"Failed Questions ({len(failed)})")
            st.dataframe(
                [
                    {
                        "#": r.id,
                        "Topic": r.topic,
                        "Question": r.question,
                        "Expected": r.expected,
                        "Predicted": r.predicted,
                        "Status": r.status,
                        "Error": r.error,
                    }
                    for r in failed
                ],
                hide_index=True,
                use_container_width=True,
            )

        st.subheader("Per-Question Results")
        st.dataframe(
            [
                {
                    "#": r.id,
                    "Topic": r.topic,
                    "Expected": r.expected,
                    "Predicted": r.predicted,
                    "Correct": r.correct,
                    f"Recall@{summary['top_k']}": r.recall_at_k,
                    "Grounded": r.grounded,
                    "Latency (s)": r.latency_s,
                    "Top Score": r.top_score,
                }
                for r in results
            ],
            hide_index=True,
            use_container_width=True,
        )

        d1, d2 = st.columns(2)
        p_csv = Path(csv_path)
        p_json = Path(json_path)
        if p_csv.exists():
            d1.download_button("Export CSV", p_csv.read_bytes(), p_csv.name, "text/csv", use_container_width=True)
        if p_json.exists():
            d2.download_button("Export JSON", p_json.read_bytes(), p_json.name, "application/json", use_container_width=True)

    # Previous saved runs
    saved_jsons = sorted(config.EVAL_RESULTS_DIR.glob("eval_*.json"), reverse=True)
    if saved_jsons:
        with st.expander(f"Saved Historical Evaluation Runs ({len(saved_jsons)})"):
            hist_rows = []
            for p in saved_jsons[:15]:
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    s = data.get("summary", {})
                    hist_rows.append(
                        {
                            "File": p.name,
                            "Timestamp": s.get("timestamp", ""),
                            "Questions": s.get("questions", 0),
                            "Accuracy": f"{s.get('answer_accuracy', 0):.1%}",
                            "Recall@K": f"{s.get('recall_at_k', 0):.1%}",
                            "Median Latency (s)": s.get("median_latency_s", 0),
                        }
                    )
                except Exception:
                    continue
            st.dataframe(hist_rows, hide_index=True, use_container_width=True)
