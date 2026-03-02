from __future__ import annotations

import asyncio
import time
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st
import httpx
from tenacity import RetryError

from wb_parser.exporters import export_catalogs
from wb_parser.service import parse_wildberries_catalog

DEFAULT_QUERY = "\u043f\u0430\u043b\u044c\u0442\u043e \u0438\u0437 \u043d\u0430\u0442\u0443\u0440\u0430\u043b\u044c\u043d\u043e\u0439 \u0448\u0435\u0440\u0441\u0442\u0438"

st.set_page_config(page_title="WZL Parser", page_icon=":coat:", layout="wide")

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;700;800&family=Space+Grotesk:wght@500;700&display=swap');

:root {
  --bg1: #f7f4ed;
  --bg2: #dfe9f6;
  --ink: #0f172a;
  --accent: #ff5f2e;
}

html, body, [class*="stApp"] {
  font-family: 'Manrope', sans-serif;
  color: var(--ink);
  background: radial-gradient(circle at 8% 0%, #fff4d6 0%, transparent 36%),
              radial-gradient(circle at 95% 10%, #d7fff0 0%, transparent 32%),
              linear-gradient(135deg, var(--bg1) 0%, var(--bg2) 100%);
}

.block-container {
  padding-top: 2rem;
}

.hero {
  background: rgba(255,255,255,0.78);
  border: 1px solid rgba(15,23,42,0.09);
  border-radius: 24px;
  padding: 1.4rem 1.5rem;
  box-shadow: 0 20px 60px rgba(18, 110, 130, 0.13);
  backdrop-filter: blur(8px);
}

.hero h1 {
  font-family: 'Space Grotesk', sans-serif;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.stat {
  background: rgba(255,255,255,0.88);
  border-radius: 18px;
  border: 1px solid rgba(18, 110, 130, 0.15);
  padding: 0.95rem;
}

.stFormSubmitButton button[kind="secondaryFormSubmit"] {
  border-radius: 999px;
  border: 0;
  background: linear-gradient(135deg, var(--accent), #ff8f5a);
  color: #ffffff !important;
  font-weight: 700;
  padding: 0.65rem 1.25rem;
}

.stDownloadButton > button {
  border-radius: 999px;
  border: 1px solid rgba(15,23,42,0.12);
  color: #0f172a !important;
}

.stFormSubmitButton button[kind="secondaryFormSubmit"]:hover,
.stDownloadButton > button:hover {
  opacity: 0.82;
}

.stCheckbox label,
.stCheckbox label p {
  color: #000000 !important;
}
</style>
""",
    unsafe_allow_html=True,
)

st.markdown(
    """
<div class='hero'>
  <h1>Wildberries Catalog Parser</h1>
  <p>Async parser + polished UI + two XLSX exports (full and filtered).</p>
</div>
""",
    unsafe_allow_html=True,
)

with st.form("parse_form"):
    c1, c2, c3 = st.columns(3)
    with c1:
        query = st.text_input("Search query", value=DEFAULT_QUERY)
    with c2:
        max_pages = st.slider("Max pages", min_value=1, max_value=40, value=15)
    with c3:
        per_page_limit = st.slider("Cards per page", min_value=10, max_value=100, value=100, step=10)
    use_playwright_fallback = st.checkbox("Use browser fallback (Playwright)", value=True)
    submitted = st.form_submit_button("Run parsing")

if submitted:
    clean_query = query.strip()
    if not clean_query:
        st.error("Query is empty. Enter a search phrase and run again.")
        st.stop()

    now = time.time()
    last_run_at = st.session_state.get("last_run_at", 0.0)
    cooldown_sec = 8
    if now - last_run_at < cooldown_sec:
        wait_left = int(cooldown_sec - (now - last_run_at)) + 1
        st.warning(f"Too many quick runs. Wait ~{wait_left}s and try again.")
        st.stop()

    st.session_state["last_run_at"] = now

    try:
        with st.spinner("Collecting products and characteristics..."):
            result = asyncio.run(
                parse_wildberries_catalog(
                    query=clean_query,
                    max_pages=max_pages,
                    per_page_limit=per_page_limit,
                    use_playwright_fallback=use_playwright_fallback,
                )
            )
            full_path, filtered_path, full_df, filtered_df = export_catalogs(result.products, Path("outputs"))
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if code == 429:
            st.error("Wildberries rate limit (429). Wait 30-60s, lower max pages, and run again.")
        else:
            st.error(f"HTTP error {code}: {exc.request.url}")
        st.stop()
    except RuntimeError as exc:
        st.error(str(exc))
        st.stop()
    except RetryError:
        st.error("Request retries were exhausted. Wildberries is temporarily rate-limiting requests. Try again in 1-2 minutes.")
        st.stop()

    avg_rating = float(full_df["rating"].mean()) if not full_df.empty else 0.0
    parse_stats = result.stats or {}

    m1, m2, m3 = st.columns(3)
    m1.markdown(f"<div class='stat'><b>Total products</b><br>{len(full_df)}</div>", unsafe_allow_html=True)
    m2.markdown(f"<div class='stat'><b>Filtered by task</b><br>{len(filtered_df)}</div>", unsafe_allow_html=True)
    m3.markdown(f"<div class='stat'><b>Average rating</b><br>{avg_rating:.2f}</div>", unsafe_allow_html=True)
    st.caption(
        "Search hits: {search_hits} | Detail hits: {detail_hits} | Final products: {final_hits}".format(
            search_hits=parse_stats.get("search_products", 0),
            detail_hits=parse_stats.get("detail_products", 0),
            final_hits=parse_stats.get("final_products", 0),
        )
    )
    if parse_stats.get("playwright_hits", 0):
        st.caption(f"Playwright fallback hits: {parse_stats.get('playwright_hits', 0)}")

    if full_df.empty:
        st.warning(
            "No products were collected. Usually this means temporary WB rate-limit or empty response from detail API. "
            "Try again in 30-60 seconds and reduce Max pages."
        )
        st.stop()

    preview_tab, filtered_tab = st.tabs(["Full catalog", "Filtered catalog"])
    with preview_tab:
        st.dataframe(full_df.head(200), use_container_width=True, hide_index=True)
    with filtered_tab:
        st.dataframe(filtered_df.head(200), use_container_width=True, hide_index=True)

    def to_excel_bytes(frame: pd.DataFrame) -> bytes:
        buffer = BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            frame.to_excel(writer, index=False, sheet_name="catalog")
        return buffer.getvalue()

    d1, d2 = st.columns(2)
    with d1:
        st.download_button(
            label="Download full XLSX",
            data=to_excel_bytes(full_df),
            file_name=full_path.name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    with d2:
        st.download_button(
            label="Download filtered XLSX",
            data=to_excel_bytes(filtered_df),
            file_name=filtered_path.name,
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    st.caption(f"Files were also saved locally to `{full_path.parent}`")
