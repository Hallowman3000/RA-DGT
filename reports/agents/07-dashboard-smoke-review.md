# Independent dashboard smoke review

**Agent and assigned task:** Agent 07, independently exercise the Streamlit data, risk, and review pages with representative inputs.

**Files inspected:** `dashboard/app.py`, the data audit manifest, materialized market Parquet, the experiment trace writer, and agent and issue reports.

**Files modified:** This report. The synthetic smoke fixture was created outside the checkout and removed automatically.

**References:** Current dashboard and artifact contracts. Synthetic artifacts tested display mechanics only.

**Implementation decisions and assumptions:** Use Streamlit AppTest instead of a browser session. Use the real market artifact for daily aggregation. Use a tiny synthetic historical-output-shaped fixture with three rows for equity, inventory, and regime probabilities.

| Test | Result |
| --- | --- |
| Data and spreads | PASS. The canonical market artifact rendered the quality table and two Plotly charts. |
| Experiments and risk | PASS. A synthetic summary and Parquet traces rendered the results table, equity and inventory chart, and probability chart. |
| Reviews | PASS. Agent reports and the failure register loaded without an AppTest exception. |
| No run artifact | PASS. The page rendered a missing-run message without an exception. |

**Failure severity:** No smoke-test failures for the configured fixture. An initial populated-run assertion targeted a run still being generated and received the expected missing-artifact state. P2 display limitation: traces are capped at 10,000 rows, which can omit final observations. Document the cap or implement a representative plotted sample and distinguish it from full summary metrics.

**Reproduction:** Run `streamlit.testing.v1.AppTest.from_file("dashboard/app.py").run()`, set the values of the sidebar radio to each page, and assert an empty exception list. Set `RADGT_MARKET` and `RADGT_RUN` to generated artifact roots. The run root must directly contain `summary.json`. For a minimal fixture, put one successful test result in the summary plus corresponding `marks.parquet` and `filtered.parquet` beneath its fold, instrument, and experiment directories.

**Unresolved limitations:** AppTest exercised Python rendering and widget interactions. Browser layout and a completed historical experiment run were beyond this review.

**Final status:** PASS for the three-page smoke check and missing-artifact behavior.
