"""Streamlit dashboard of fundamental insights from the papers table."""

from __future__ import annotations

from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

from data_quality_tests import collect_profile, run_tests
from db_connection import connect

NAVY = "#1B4F72"
TEAL = "#0E7C7B"
AMBER = "#C47B2B"
CORAL = "#C45C4A"
PLUM = "#6B5B95"
GREEN = "#2F7D4A"
SLATE = "#5C6B7A"
INK = "#14202B"
PALETTE = [NAVY, TEAL, AMBER, CORAL, PLUM, GREEN, "#2E6F95", "#8C6A3D"]
OA_COLORS = {
    "gold": "#C9A227",
    "green": "#2F7D4A",
    "hybrid": "#2E6F95",
    "bronze": "#B87333",
    "diamond": "#6E8CA0",
    "closed": "#8A8F98",
    "Unknown": "#D0D5DB",
}
TOP_N = 10
CORE_WORK_TYPES = ("preprint", "article", "software", "dataset", "conference-paper")

PAPERS_SQL = """
SELECT
    openalex_id,
    doi,
    title,
    publication_date,
    work_type,
    language,
    source_name,
    source_type,
    oa_status,
    is_oa,
    has_fulltext,
    is_retracted,
    primary_topic,
    primary_subfield,
    primary_field,
    primary_domain,
    first_author,
    lead_country,
    cited_by_count,
    fwci,
    citation_percentile,
    is_top_1_percent,
    is_top_10_percent,
    referenced_works_count,
    author_count,
    institutions_distinct_count,
    countries_distinct_count,
    primary_topic_score,
    landing_page_url,
    ingested_at
FROM papers
"""

QUALITY_FIELDS = (
    ("DOI", "doi"),
    ("First author", "first_author"),
    ("Lead country", "lead_country"),
    ("Source", "source_name"),
    ("Language", "language"),
    ("FWCI", "fwci"),
    ("Citation percentile", "citation_percentile"),
    ("Topic score", "primary_topic_score"),
)


st.set_page_config(
    page_title="AI papers dashboard",
    page_icon="📄",
    layout="wide",
)


def apply_theme() -> None:
    st.markdown(
        """
        <style>
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
            background: #FFFFFF;
        }
        [data-testid="stSidebar"] {
            background: #F7F8FA;
            border-right: 1px solid #E6EAEF;
        }
        h1, h2, h3 { color: #14202B; letter-spacing: -0.02em; }
        .block-container { padding-top: 1.2rem; padding-bottom: 2.5rem; }
        div[data-testid="stTabs"] button { color: #5C6B7A; }
        div[data-testid="stTabs"] button[aria-selected="true"] {
            color: #1B4F72;
            font-weight: 600;
        }
        .kpi-row {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
            gap: 10px;
            margin: 0.4rem 0 1.1rem 0;
        }
        .kpi {
            background: #FFFFFF;
            border: 1px solid #E6EAEF;
            border-radius: 12px;
            padding: 0.75rem 0.8rem 0.8rem 0.8rem;
            min-width: 0;
        }
        .kpi-accent { height: 4px; border-radius: 99px; margin-bottom: 0.45rem; }
        .kpi-label {
            color: #5C6B7A;
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.01em;
        }
        .kpi-value {
            color: #14202B;
            font-size: 1.55rem;
            font-weight: 700;
            line-height: 1.15;
            margin-top: 0.12rem;
            white-space: nowrap;
        }
        .kpi-value.wrap {
            font-size: 1.05rem;
            white-space: normal;
        }
        .kpi-note {
            color: #3D4C5C;
            font-size: 0.82rem;
            margin-top: 0.15rem;
        }
        .metric-strip {
            display: flex;
            flex-wrap: nowrap;
            gap: 8px;
            margin: 0.35rem 0 0.7rem 0;
        }
        .metric-item {
            flex: 1 1 0;
            min-width: 0;
            background: #FFFFFF;
            border: 1px solid #E6EAEF;
            border-radius: 10px;
            padding: 0.7rem 0.45rem 0.75rem 0.45rem;
            text-align: center;
        }
        .metric-label {
            color: #5C6B7A;
            font-size: 0.74rem;
            font-weight: 650;
            white-space: nowrap;
        }
        .metric-value {
            color: #14202B;
            font-size: 1.45rem;
            font-weight: 750;
            line-height: 1.2;
            margin-top: 0.15rem;
            white-space: nowrap;
        }
        .metric-note {
            color: #3D4C5C;
            font-size: 0.74rem;
            margin-top: 0.1rem;
            white-space: nowrap;
        }
        .oa-bar {
            display: flex;
            width: 100%;
            height: 12px;
            border-radius: 99px;
            overflow: hidden;
            background: #EEF1F4;
            margin: 0.15rem 0 0.45rem 0;
        }
        .oa-bar span { display: block; height: 100%; }
        .oa-legend {
            display: flex;
            flex-wrap: wrap;
            gap: 0.55rem 0.9rem;
            margin-bottom: 1rem;
            color: #3D4C5C;
            font-size: 0.8rem;
        }
        .oa-legend b { color: #14202B; font-weight: 700; }
        @media (max-width: 900px) {
            .metric-strip { flex-wrap: wrap; }
            .metric-item { flex: 1 1 30%; }
        }
        .section-label {
            color: #14202B;
            font-size: 1.05rem;
            font-weight: 650;
            margin: 0.8rem 0 0.35rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=300, show_spinner="Loading papers from Neon...")
def load_papers() -> pd.DataFrame:
    """Read the papers table from Neon into a DataFrame."""
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(PAPERS_SQL)
            columns = [desc.name for desc in cur.description]
            rows = cur.fetchall()

    papers = pd.DataFrame(rows, columns=columns)
    if papers.empty:
        return papers

    papers["publication_date"] = pd.to_datetime(papers["publication_date"]).dt.date
    papers["ingested_at"] = pd.to_datetime(papers["ingested_at"], utc=True)
    papers["cited_by_count"] = papers["cited_by_count"].fillna(0).astype(int)
    papers["author_count"] = papers["author_count"].fillna(0).astype(int)
    papers["is_oa"] = papers["is_oa"].fillna(False).astype(bool)
    papers["has_fulltext"] = papers["has_fulltext"].fillna(False).astype(bool)
    papers["is_retracted"] = papers["is_retracted"].fillna(False).astype(bool)
    papers["is_top_1_percent"] = papers["is_top_1_percent"].fillna(False).astype(bool)
    papers["is_top_10_percent"] = papers["is_top_10_percent"].fillna(False).astype(bool)
    papers["countries_distinct_count"] = papers["countries_distinct_count"].fillna(0)
    papers["institutions_distinct_count"] = papers["institutions_distinct_count"].fillna(0)
    papers["referenced_works_count"] = papers["referenced_works_count"].fillna(0)
    return papers


@st.cache_data(ttl=300, show_spinner="Running data quality checks...")
def load_quality() -> tuple[dict, list[dict]]:
    with connect() as conn:
        profile = collect_profile(conn)
        results = run_tests(conn, sample_limit=5)
    return profile, results


def _label(series: pd.Series, missing: str = "Unknown") -> pd.Series:
    return series.fillna(missing).replace("", missing)


def _count_table(series: pd.Series, name: str) -> pd.DataFrame:
    return _label(series).value_counts().rename_axis(name).reset_index(name="papers")


def _pct(part: float, whole: float) -> float:
    return (part / whole * 100) if whole else 0.0


def _daily_summary(papers: pd.DataFrame) -> pd.DataFrame:
    daily = (
        papers.groupby("publication_date", dropna=False)
        .agg(
            papers=("openalex_id", "size"),
            open_access=("is_oa", "sum"),
            full_text=("has_fulltext", "sum"),
            cited=("cited_by_count", lambda values: int((values > 0).sum())),
            avg_authors=("author_count", "mean"),
            preprints=("work_type", lambda values: int((values == "preprint").sum())),
            articles=("work_type", lambda values: int((values == "article").sum())),
        )
        .sort_index()
        .reset_index()
    )
    daily["day"] = pd.to_datetime(daily["publication_date"]).dt.strftime("%Y-%m-%d")
    daily["open_access"] = daily["open_access"].astype(int)
    daily["full_text"] = daily["full_text"].astype(int)
    daily["oa_rate"] = (daily["open_access"] / daily["papers"] * 100).round(1)
    daily["full_text_rate"] = (daily["full_text"] / daily["papers"] * 100).round(1)
    daily["preprint_share"] = (daily["preprints"] / daily["papers"] * 100).round(1)
    daily["avg_authors"] = daily["avg_authors"].round(2)
    daily["change"] = daily["papers"].diff()
    daily["change_pct"] = (daily["papers"].pct_change() * 100).round(1)
    return daily


def _work_type_by_day(papers: pd.DataFrame) -> pd.DataFrame:
    grouped = papers.copy()
    grouped["work_type"] = _label(grouped["work_type"]).where(
        _label(grouped["work_type"]).isin(CORE_WORK_TYPES),
        "other",
    )
    counts = (
        grouped.groupby(["publication_date", "work_type"], dropna=False)
        .size()
        .rename("papers")
        .reset_index()
    )
    counts["day"] = pd.to_datetime(counts["publication_date"]).dt.strftime("%Y-%m-%d")
    return counts


def _chart_theme(chart: alt.Chart) -> alt.Chart:
    return (
        chart.configure_view(strokeWidth=0)
        .configure_axis(
            labelColor=SLATE,
            titleColor=SLATE,
            gridColor="#EEF1F4",
            domainColor="#E5E8EB",
            labelFontSize=12,
            titleFontSize=12,
        )
        .configure_legend(
            labelColor=SLATE,
            titleColor=SLATE,
            orient="top",
            padding=8,
        )
    )


def render_cards(items: list[tuple[str, str, str, str]]) -> None:
    cards = []
    for label, value, note, color in items:
        note_html = f'<div class="kpi-note">{note}</div>' if note else ""
        value_class = "kpi-value wrap" if len(str(value)) > 12 else "kpi-value"
        cards.append(
            f'<div class="kpi">'
            f'<div class="kpi-accent" style="background:{color}"></div>'
            f'<div class="kpi-label">{label}</div>'
            f'<div class="{value_class}">{value}</div>'
            f"{note_html}"
            f"</div>"
        )
    st.markdown(f'<div class="kpi-row">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_horizontal_bar(counts: pd.DataFrame, category: str, height: int = 340) -> None:
    colors = (PALETTE * ((len(counts) // len(PALETTE)) + 1))[: len(counts)]
    chart = (
        alt.Chart(counts)
        .mark_bar(cornerRadiusEnd=3)
        .encode(
            x=alt.X("papers:Q", title="Papers"),
            y=alt.Y(f"{category}:N", sort="-x", title=None),
            color=alt.Color(
                f"{category}:N",
                legend=None,
                scale=alt.Scale(domain=counts[category].tolist(), range=colors),
            ),
            tooltip=[category, "papers"],
        )
        .properties(height=height)
    )
    st.altair_chart(_chart_theme(chart), width="stretch")


def render_volume_trend(daily: pd.DataFrame) -> None:
    line = (
        alt.Chart(daily)
        .mark_line(color=TEAL, strokeWidth=2.8, point=alt.OverlayMarkDef(size=80, filled=True, color=NAVY))
        .encode(
            x=alt.X("day:N", title=None, sort=None),
            y=alt.Y("papers:Q", title="Papers"),
            tooltip=[
                alt.Tooltip("day:N", title="Date"),
                alt.Tooltip("papers:Q", title="Papers"),
                alt.Tooltip("change:Q", title="Change vs prior day"),
                alt.Tooltip("oa_rate:Q", title="Open access %"),
            ],
        )
    )
    labels = (
        alt.Chart(daily)
        .mark_text(dy=-16, color=INK, fontSize=13, fontWeight=600)
        .encode(x=alt.X("day:N", sort=None), y="papers:Q", text="papers:Q")
    )
    chart = (line + labels).properties(height=380)
    st.altair_chart(_chart_theme(chart), width="stretch")


def render_daily_bars(daily: pd.DataFrame) -> None:
    chart = (
        alt.Chart(daily)
        .mark_bar(color=NAVY, cornerRadiusEnd=4)
        .encode(
            x=alt.X("day:N", title=None, sort=None),
            y=alt.Y("papers:Q", title="Papers"),
            tooltip=["day", "papers", "open_access", "cited"],
        )
        .properties(height=300)
    )
    st.altair_chart(_chart_theme(chart), width="stretch")


def render_mix_trend(mix: pd.DataFrame) -> None:
    chart = (
        alt.Chart(mix)
        .mark_bar()
        .encode(
            x=alt.X("day:N", title=None, sort=None),
            y=alt.Y("papers:Q", title="Papers", stack="zero"),
            color=alt.Color(
                "work_type:N",
                title=None,
                scale=alt.Scale(
                    domain=[
                        "preprint",
                        "article",
                        "software",
                        "dataset",
                        "conference-paper",
                        "other",
                    ],
                    range=[NAVY, TEAL, AMBER, CORAL, PLUM, GREEN],
                ),
            ),
            tooltip=["day", "work_type", "papers"],
        )
        .properties(height=340)
    )
    st.altair_chart(_chart_theme(chart), width="stretch")


def render_rate_trend(daily: pd.DataFrame) -> None:
    plot = daily.melt(
        id_vars=["day"],
        value_vars=["oa_rate", "full_text_rate", "preprint_share"],
        var_name="series",
        value_name="rate",
    )
    plot["series"] = plot["series"].map(
        {
            "oa_rate": "Open access %",
            "full_text_rate": "Full text %",
            "preprint_share": "Preprint share %",
        }
    )
    chart = (
        alt.Chart(plot)
        .mark_line(point=True, strokeWidth=2.4)
        .encode(
            x=alt.X("day:N", title=None, sort=None),
            y=alt.Y("rate:Q", title="Percent", scale=alt.Scale(domain=[0, 100])),
            color=alt.Color(
                "series:N",
                title=None,
                scale=alt.Scale(
                    domain=["Open access %", "Full text %", "Preprint share %"],
                    range=[TEAL, AMBER, PLUM],
                ),
            ),
            tooltip=["day", "series", "rate"],
        )
        .properties(height=340)
    )
    st.altair_chart(_chart_theme(chart), width="stretch")


def apply_filters(
    papers: pd.DataFrame,
    start: date,
    end: date,
    work_types: list[str],
    fields: list[str],
    open_access_only: bool,
) -> pd.DataFrame:
    filtered = papers[papers["publication_date"].between(start, end, inclusive="both")]
    if work_types:
        filtered = filtered[_label(filtered["work_type"]).isin(work_types)]
    if fields:
        filtered = filtered[_label(filtered["primary_field"]).isin(fields)]
    if open_access_only:
        filtered = filtered[filtered["is_oa"]]
    return filtered


def render_header(papers: pd.DataFrame) -> None:
    date_min = papers["publication_date"].min()
    date_max = papers["publication_date"].max()
    st.title("AI papers dashboard")
    st.markdown(f"**{date_min}** to **{date_max}**")


def render_access(papers: pd.DataFrame) -> None:
    total = len(papers)
    status = _count_table(papers["oa_status"], "oa_status")
    status["share"] = (status["papers"] / total * 100).round(1)
    segments = []
    legend = []
    for _, row in status.iterrows():
        name = str(row["oa_status"])
        color = OA_COLORS.get(name, SLATE)
        segments.append(
            f'<span style="width:{row["share"]}%;background:{color}" title="{name} {row["share"]:.1f}%"></span>'
        )
        legend.append(
            f'<span><b>{name}</b> {row["share"]:.1f}% · {int(row["papers"]):,}</span>'
        )
    st.markdown(
        f'<div class="oa-bar">{"".join(segments)}</div>'
        f'<div class="oa-legend">{"".join(legend)}</div>',
        unsafe_allow_html=True,
    )


def render_kpis(papers: pd.DataFrame) -> None:
    paper_count = len(papers)
    items = [
        ("Papers", f"{paper_count:,}", "", NAVY),
        (
            "Open access",
            f"{_pct(papers['is_oa'].sum(), paper_count):.1f}%",
            f"{int(papers['is_oa'].sum()):,}",
            TEAL,
        ),
        (
            "Full text",
            f"{_pct(papers['has_fulltext'].sum(), paper_count):.1f}%",
            f"{int(papers['has_fulltext'].sum()):,}",
            AMBER,
        ),
        (
            "Cited",
            f"{_pct((papers['cited_by_count'] > 0).sum(), paper_count):.1f}%",
            f"{int((papers['cited_by_count'] > 0).sum()):,}",
            CORAL,
        ),
        (
            "Solo authored",
            f"{_pct((papers['author_count'] == 1).sum(), paper_count):.1f}%",
            f"{int((papers['author_count'] == 1).sum()):,}",
            PLUM,
        ),
        (
            "International",
            f"{_pct((papers['countries_distinct_count'] > 1).sum(), paper_count):.1f}%",
            f"{int((papers['countries_distinct_count'] > 1).sum()):,}",
            GREEN,
        ),
    ]
    cells = []
    for label, value, note, color in items:
        note_html = f'<div class="metric-note">{note}</div>' if note else ""
        cells.append(
            f'<div class="metric-item" style="border-top:3px solid {color}">'
            f'<div class="metric-label">{label}</div>'
            f'<div class="metric-value">{value}</div>'
            f"{note_html}"
            f"</div>"
        )
    st.markdown(f'<div class="metric-strip">{"".join(cells)}</div>', unsafe_allow_html=True)


def render_trends(papers: pd.DataFrame) -> None:
    daily = _daily_summary(papers)
    mix = _work_type_by_day(papers)
    peak = daily.loc[daily["papers"].idxmax()]
    latest = daily.iloc[-1]
    first = daily.iloc[0]

    st.subheader("Publication trends")
    latest_change = "—" if pd.isna(latest["change_pct"]) else f"{latest['change_pct']:+.1f}%"
    render_cards(
        [
            ("Peak day", peak["day"], f"{int(peak['papers']):,} papers", NAVY),
            ("Latest day", latest["day"], latest_change, TEAL),
            (
                "Open access, latest day",
                f"{latest['oa_rate']:.1f}%",
                f"{latest['oa_rate'] - first['oa_rate']:+.1f} pts",
                GREEN,
            ),
            (
                "Preprint share, latest day",
                f"{latest['preprint_share']:.1f}%",
                f"{latest['preprint_share'] - first['preprint_share']:+.1f} pts",
                AMBER,
            ),
        ]
    )

    st.markdown('<p class="section-label">Daily publication volume</p>', unsafe_allow_html=True)
    render_volume_trend(daily)
    st.markdown('<p class="section-label">Papers by day</p>', unsafe_allow_html=True)
    render_daily_bars(daily)
    st.markdown('<p class="section-label">Access and preprint rates</p>', unsafe_allow_html=True)
    render_rate_trend(daily)
    st.markdown('<p class="section-label">Work-type mix by day</p>', unsafe_allow_html=True)
    render_mix_trend(mix)

    display = daily[
        [
            "day",
            "papers",
            "change",
            "change_pct",
            "open_access",
            "oa_rate",
            "full_text_rate",
            "preprint_share",
            "avg_authors",
            "cited",
        ]
    ].rename(
        columns={
            "day": "date",
            "change": "day change",
            "change_pct": "day change %",
            "open_access": "open access",
            "oa_rate": "open access %",
            "full_text_rate": "full text %",
            "preprint_share": "preprint %",
            "avg_authors": "avg authors",
            "cited": "already cited",
        }
    )
    st.dataframe(display, hide_index=True, width="stretch")


def render_overview(papers: pd.DataFrame) -> None:
    render_trends(papers)
    st.subheader("Work types")
    render_horizontal_bar(
        _count_table(papers["work_type"], "work_type").head(TOP_N),
        "work_type",
    )


def render_topics(papers: pd.DataFrame) -> None:
    st.subheader("Topics")
    topic_count = papers["primary_topic"].nunique(dropna=True)
    top_topic = _count_table(papers["primary_topic"], "primary_topic").iloc[0]
    render_cards(
        [
            ("Distinct topics", f"{topic_count:,}", "", NAVY),
            ("Leading topic", str(top_topic["primary_topic"]), "", TEAL),
            (
                "Leading topic share",
                f"{_pct(top_topic['papers'], len(papers)):.1f}%",
                f"{int(top_topic['papers']):,} papers",
                AMBER,
            ),
        ]
    )

    left, right = st.columns(2)
    with left:
        st.markdown("**Top topics**")
        render_horizontal_bar(
            _count_table(papers["primary_topic"], "primary_topic").head(TOP_N),
            "primary_topic",
        )
    with right:
        st.markdown("**Top subfields**")
        render_horizontal_bar(
            _count_table(papers["primary_subfield"], "primary_subfield").head(TOP_N),
            "primary_subfield",
        )

    field_left, domain_right = st.columns(2)
    with field_left:
        st.markdown("**Research fields**")
        render_horizontal_bar(
            _count_table(papers["primary_field"], "primary_field").head(TOP_N),
            "primary_field",
        )
    with domain_right:
        st.markdown("**Domains**")
        render_horizontal_bar(
            _count_table(papers["primary_domain"], "primary_domain"),
            "primary_domain",
        )

    field_summary = (
        papers.assign(primary_field=_label(papers["primary_field"]))
        .groupby("primary_field", dropna=False)
        .agg(
            papers=("openalex_id", "size"),
            open_access=("is_oa", "mean"),
            avg_citations=("cited_by_count", "mean"),
            avg_authors=("author_count", "mean"),
        )
        .reset_index()
        .sort_values("papers", ascending=False)
        .head(TOP_N)
    )
    field_summary["open_access"] = (field_summary["open_access"] * 100).round(1)
    field_summary["avg_citations"] = field_summary["avg_citations"].round(2)
    field_summary["avg_authors"] = field_summary["avg_authors"].round(2)
    st.markdown("**Field comparison**")
    st.dataframe(
        field_summary.rename(
            columns={
                "primary_field": "field",
                "open_access": "open access %",
                "avg_citations": "avg citations",
                "avg_authors": "avg authors",
            }
        ),
        hide_index=True,
        width="stretch",
    )


def render_journals(papers: pd.DataFrame) -> None:
    st.subheader("Journals and sources")
    named = papers.loc[papers["source_name"].notna()]
    top_sources = _count_table(named["source_name"], "source_name")
    top_two_share = _pct(top_sources.head(2)["papers"].sum(), len(papers))
    render_cards(
        [
            ("Distinct sources", f"{named['source_name'].nunique():,}", "", NAVY),
            ("Top two sources", f"{top_two_share:.1f}%", "", TEAL),
            (
                "Journal papers",
                f"{_pct((papers['source_type'] == 'journal').sum(), len(papers)):.1f}%",
                f"{int((papers['source_type'] == 'journal').sum()):,} papers",
                AMBER,
            ),
        ]
    )

    left, right = st.columns(2)
    with left:
        st.markdown("**Top sources**")
        if top_sources.empty:
            st.info("No source names in the current selection.")
        else:
            render_horizontal_bar(top_sources.head(TOP_N), "source_name")
    with right:
        st.markdown("**Source types**")
        render_horizontal_bar(
            _count_table(papers["source_type"], "source_type"),
            "source_type",
        )

    source_summary = (
        papers.assign(source_type=_label(papers["source_type"]))
        .groupby("source_type", dropna=False)
        .agg(
            papers=("openalex_id", "size"),
            open_access=("is_oa", "mean"),
            full_text=("has_fulltext", "mean"),
            avg_citations=("cited_by_count", "mean"),
        )
        .reset_index()
        .sort_values("papers", ascending=False)
    )
    source_summary["open_access"] = (source_summary["open_access"] * 100).round(1)
    source_summary["full_text"] = (source_summary["full_text"] * 100).round(1)
    source_summary["avg_citations"] = source_summary["avg_citations"].round(2)
    st.markdown("**Source type comparison**")
    st.dataframe(
        source_summary.rename(
            columns={
                "open_access": "open access %",
                "full_text": "full text %",
                "avg_citations": "avg citations",
            }
        ),
        hide_index=True,
        width="stretch",
    )


def render_collaboration(papers: pd.DataFrame) -> None:
    st.subheader("Collaboration")
    render_cards(
        [
            ("Average authors", f"{papers['author_count'].mean():.2f}", "", NAVY),
            ("Median authors", f"{papers['author_count'].median():.0f}", "", TEAL),
            (
                "Average institutions",
                f"{papers['institutions_distinct_count'].mean():.2f}",
                "",
                AMBER,
            ),
            (
                "Average countries",
                f"{papers['countries_distinct_count'].mean():.2f}",
                "",
                PLUM,
            ),
        ]
    )

    buckets = pd.cut(
        papers["author_count"],
        bins=[-0.1, 1, 3, 6, 100],
        labels=["1 author", "2-3 authors", "4-6 authors", "7+ authors"],
    )
    left, right = st.columns(2)
    with left:
        st.markdown("**Team size**")
        render_horizontal_bar(_count_table(buckets.astype(str), "team_size"), "team_size")
    with right:
        st.markdown("**Countries on a paper**")
        country_buckets = pd.cut(
            papers["countries_distinct_count"],
            bins=[-0.1, 0, 1, 2, 100],
            labels=["Unknown", "1 country", "2 countries", "3+ countries"],
        )
        render_horizontal_bar(
            _count_table(country_buckets.astype(str), "country_span"),
            "country_span",
        )

    collab_by_field = (
        papers.assign(primary_field=_label(papers["primary_field"]))
        .groupby("primary_field", dropna=False)
        .agg(
            papers=("openalex_id", "size"),
            avg_authors=("author_count", "mean"),
            international=("countries_distinct_count", lambda values: (values > 1).mean()),
        )
        .reset_index()
        .sort_values("papers", ascending=False)
        .head(TOP_N)
    )
    collab_by_field["avg_authors"] = collab_by_field["avg_authors"].round(2)
    collab_by_field["international"] = (collab_by_field["international"] * 100).round(1)
    st.markdown("**Collaboration by field**")
    st.dataframe(
        collab_by_field.rename(
            columns={
                "primary_field": "field",
                "avg_authors": "avg authors",
                "international": "international %",
            }
        ),
        hide_index=True,
        width="stretch",
    )


def render_impact(papers: pd.DataFrame) -> None:
    st.subheader("Impact")
    cited = papers["cited_by_count"] > 0
    render_cards(
        [
            ("Cited papers", f"{int(cited.sum()):,}", "", CORAL),
            (
                "10+ citations",
                f"{int((papers['cited_by_count'] >= 10).sum()):,}",
                "",
                AMBER,
            ),
            (
                "Average references",
                f"{papers['referenced_works_count'].mean():.1f}",
                "",
                NAVY,
            ),
            (
                "Top 10% cited",
                f"{int(papers['is_top_10_percent'].sum()):,}",
                "",
                TEAL,
            ),
        ]
    )

    cite_buckets = pd.cut(
        papers["cited_by_count"],
        bins=[-0.1, 0, 1, 9, 10000],
        labels=["0 citations", "1 citation", "2-9 citations", "10+ citations"],
    )
    left, right = st.columns(2)
    with left:
        st.markdown("**Citation distribution**")
        render_horizontal_bar(
            _count_table(cite_buckets.astype(str), "citation_band"),
            "citation_band",
        )
    with right:
        st.markdown("**Average citations by field**")
        field_cites = (
            papers.assign(primary_field=_label(papers["primary_field"]))
            .groupby("primary_field", dropna=False)["cited_by_count"]
            .mean()
            .sort_values(ascending=False)
            .head(TOP_N)
            .rename("papers")
            .rename_axis("primary_field")
            .reset_index()
        )
        field_cites["papers"] = field_cites["papers"].round(2)
        chart = (
            alt.Chart(field_cites)
            .mark_bar(cornerRadiusEnd=3)
            .encode(
                x=alt.X("papers:Q", title="Average citations"),
                color=alt.Color(
                    "primary_field:N",
                    legend=None,
                    scale=alt.Scale(
                        domain=field_cites["primary_field"].tolist(),
                        range=(PALETTE * 2)[: len(field_cites)],
                    ),
                ),
                y=alt.Y("primary_field:N", sort="-x", title=None),
                tooltip=["primary_field", "papers"],
            )
            .properties(height=340)
        )
        st.altair_chart(_chart_theme(chart), width="stretch")

    render_top_papers(papers)


def render_geography(papers: pd.DataFrame) -> None:
    st.subheader("Geography")
    missing_country = int(papers["lead_country"].isna().sum())
    render_cards(
        [
            (
                "Lead countries",
                f"{papers['lead_country'].nunique(dropna=True):,}",
                "",
                NAVY,
            ),
            ("Languages", f"{papers['language'].nunique(dropna=True):,}", "", TEAL),
            (
                "Missing lead country",
                f"{_pct(missing_country, len(papers)):.1f}%",
                f"{missing_country:,} papers",
                CORAL,
            ),
        ]
    )

    left, right = st.columns(2)
    with left:
        st.markdown("**Lead countries**")
        countries = _count_table(
            papers.loc[papers["lead_country"].notna(), "lead_country"],
            "lead_country",
        ).head(TOP_N)
        if countries.empty:
            st.info("No lead country values in the current selection.")
        else:
            render_horizontal_bar(countries, "lead_country")
    with right:
        st.markdown("**Languages**")
        render_horizontal_bar(
            _count_table(papers["language"], "language").head(TOP_N),
            "language",
        )


def render_quality(papers: pd.DataFrame) -> None:
    st.subheader("Data quality")

    completeness = []
    total = len(papers)
    for label, column in QUALITY_FIELDS:
        missing = int(papers[column].isna().sum())
        completeness.append(
            {
                "field": label,
                "missing": missing,
                "complete %": round((1 - missing / total) * 100, 1) if total else 0,
            }
        )
    completeness_df = pd.DataFrame(completeness)

    left, right = st.columns(2)
    with left:
        st.markdown("**Field completeness**")
        chart = (
            alt.Chart(completeness_df)
            .mark_bar(cornerRadiusEnd=3)
            .encode(
                x=alt.X(
                    "complete %:Q",
                    title="Complete %",
                    scale=alt.Scale(domain=[0, 100]),
                ),
                y=alt.Y("field:N", sort="-x", title=None),
                color=alt.Color(
                    "complete %:Q",
                    legend=None,
                    scale=alt.Scale(domain=[0, 100], range=[CORAL, TEAL]),
                ),
                tooltip=["field", "missing", "complete %"],
            )
            .properties(height=320)
        )
        st.altair_chart(_chart_theme(chart), width="stretch")
    with right:
        st.markdown("**Missing values**")
        st.dataframe(completeness_df, hide_index=True, width="stretch")
        retracted = int(papers["is_retracted"].sum())
        render_cards([("Retracted papers", f"{retracted:,}", "", CORAL)])

    try:
        profile, results = load_quality()
    except Exception as exc:
        st.error(f"Could not run data quality checks: {exc}")
        return

    failed = sum(1 for result in results if result["status"] == "FAIL")
    render_cards(
        [
            ("Quality checks", f"{len(results)}", "", NAVY),
            ("Failed checks", f"{failed}", "", CORAL if failed else TEAL),
            ("Table rows", f"{int(profile['paper_count']):,}", "", AMBER),
        ]
    )

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "check": result["name"],
                    "status": result["status"],
                    "failing rows": result["failing_row_count"],
                    "description": result["description"],
                }
                for result in results
            ]
        ),
        hide_index=True,
        width="stretch",
    )


def render_top_papers(papers: pd.DataFrame) -> None:
    st.markdown("**Most cited papers**")
    top = papers.sort_values(
        ["cited_by_count", "publication_date"],
        ascending=[False, False],
    ).head(TOP_N)
    display = top[
        [
            "title",
            "cited_by_count",
            "publication_date",
            "work_type",
            "source_name",
            "primary_topic",
            "first_author",
            "lead_country",
            "oa_status",
            "landing_page_url",
        ]
    ].rename(
        columns={
            "cited_by_count": "citations",
            "publication_date": "published",
            "work_type": "type",
            "source_name": "source",
            "primary_topic": "topic",
            "first_author": "first author",
            "lead_country": "country",
            "oa_status": "open access",
            "landing_page_url": "url",
        }
    )
    st.dataframe(
        display,
        hide_index=True,
        width="stretch",
        column_config={
            "url": st.column_config.LinkColumn("url", display_text="Open"),
        },
    )


def render_sidebar(papers: pd.DataFrame) -> pd.DataFrame:
    st.sidebar.header("Filters")
    min_date = papers["publication_date"].min()
    max_date = papers["publication_date"].max()
    selected_dates = st.sidebar.date_input(
        "Publication date",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )
    if isinstance(selected_dates, date):
        start = end = selected_dates
    elif isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
        start, end = selected_dates
    else:
        start, end = min_date, max_date
    if start > end:
        start, end = end, start

    work_types = st.sidebar.multiselect(
        "Work type",
        sorted(_label(papers["work_type"]).unique()),
    )
    fields = st.sidebar.multiselect(
        "Research field",
        sorted(_label(papers["primary_field"]).unique()),
    )
    open_access_only = st.sidebar.checkbox("Open access only")

    if st.sidebar.button("Refresh data"):
        load_papers.clear()
        load_quality.clear()
        st.rerun()

    return apply_filters(
        papers,
        start=start,
        end=end,
        work_types=work_types,
        fields=fields,
        open_access_only=open_access_only,
    )


def main() -> None:
    apply_theme()

    try:
        papers = load_papers()
    except Exception as exc:
        st.error(f"Could not connect to the Neon database: {exc}")
        st.stop()

    if papers.empty:
        st.warning("The papers table is empty. Run the pipeline to load data.")
        st.stop()

    filtered = render_sidebar(papers)
    if filtered.empty:
        st.warning("No papers match the current filters.")
        st.stop()

    render_header(filtered)
    render_kpis(filtered)
    render_access(filtered)

    overview, topics, journals, collaboration, impact, geography, quality = st.tabs(
        [
            "Trends and overview",
            "Topics",
            "Journals and sources",
            "Collaboration",
            "Impact",
            "Geography",
            "Data quality",
        ]
    )
    with overview:
        render_overview(filtered)
    with topics:
        render_topics(filtered)
    with journals:
        render_journals(filtered)
    with collaboration:
        render_collaboration(filtered)
    with impact:
        render_impact(filtered)
    with geography:
        render_geography(filtered)
    with quality:
        render_quality(filtered)


if __name__ == "__main__":
    main()
