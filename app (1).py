from io import BytesIO
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


# =====================================================================
# Page setup and introduction
# =====================================================================
st.set_page_config(
    page_title="Healthcare Breaches by State",
    layout="wide"
)

FILENAME = "state_analysis.xlsx"
WORKSHEET = "Clean_Data"

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii",
    "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine",
    "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska",
    "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island",
    "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
    "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
USA_CODES = list(STATE_NAMES)


def ordinal(n):
    n = int(n)
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


st.title("Geographic Patterns in Healthcare Data Breaches")
st.caption("Cyber Risk Management | Public HHS OCR breach reports")

st.markdown(
    "**Research question:** How do reported healthcare breach "
    "patterns differ across U.S. states?"
)

st.write(
    "This dashboard uses the cleaned Clean_Data records in "
    "state_analysis.xlsx to compare reported healthcare breaches across "
    "U.S. states. Use the sidebar filters to explore different "
    "submission years, breach types, and other characteristics."
)

st.markdown(
    "**How this page is organized**\n\n"
    "1. Key findings at a glance\n"
    "2. Finding 1 – Where breaches are reported (map and top 10 by count)\n"
    "3. Finding 2 – How many individuals are affected (top 10 by individuals)\n"
    "4. Finding 3 – Counts versus scale (state summary table and scatter plot)\n"
    "5. Supporting context – breach categories, trend over time, breach size\n"
    "6. Risk management recommendations\n"
    "7. Limitations – read before citing any number on this page\n"
    "8. Explore and download the records"
)


# =====================================================================
# Load data
# =====================================================================
@st.cache_data
def load_excel(content):
    return pd.read_excel(BytesIO(content), sheet_name=WORKSHEET)


uploaded = st.sidebar.file_uploader(
    "Optional: upload an Excel workbook",
    type="xlsx"
)

if uploaded is not None:
    content = uploaded.getvalue()
elif Path(FILENAME).exists():
    content = Path(FILENAME).read_bytes()
else:
    st.info(
        f"Add {FILENAME} to the same GitHub repository as this app, "
        "or upload it in the sidebar. The app reads the Clean_Data worksheet."
    )
    st.stop()

try:
    df = load_excel(content)
except Exception as e:
    st.error(f"Unable to read Excel: {e}")
    st.stop()

df.columns = [str(c).strip() for c in df.columns]

if df.empty or df.columns.duplicated().any():
    st.error(
        "Workbook is empty or has duplicate column names. "
        "Check the Excel file."
    )
    st.stop()


def find_col(*names):
    normalized = {
        "".join(c.lower().split()).replace("_", ""): c
        for c in df.columns
    }
    for name in names:
        key = "".join(name.lower().split()).replace("_", "")
        if key in normalized:
            return normalized[key]
    return None


date_col = find_col("Breach Submission Date", "Submission Date")
state_col = find_col("State")
type_col = find_col("Type of Breach", "Breach Type")
count_col = find_col("Individuals Affected", "Number of Individuals Affected")
entity_col = find_col("Covered Entity Type", "Entity Type")
associate_col = find_col("Business Associate Present", "Business Associate Involved")
location_col = find_col("Location of Breached Information", "Location of Breach")
name_col = find_col("Name of Covered Entity", "Covered Entity Name")

# Clean_Data was already cleaned according to the workbook's Cleaning_Log,
# so it is not deduplicated a second time here.
work = df.copy()
full = df.copy()  # unfiltered copy used for the written findings

for frame in (work, full):
    if date_col:
        frame["_date"] = pd.to_datetime(frame[date_col], errors="coerce")
        frame["_year"] = frame["_date"].dt.year
    if count_col:
        frame["_affected"] = pd.to_numeric(
            frame[count_col].astype(str).str.replace(",", "", regex=False),
            errors="coerce"
        )
    if state_col:
        frame["_state"] = frame[state_col].astype("string").str.strip().str.upper()

# Partial-year detection: the latest submission date tells us whether the
# final calendar year in the data is complete.
latest_date = None
partial_year = None
if date_col and full["_date"].notna().any():
    latest_date = full["_date"].max()
    if latest_date < pd.Timestamp(year=latest_date.year, month=12, day=31):
        partial_year = int(latest_date.year)
    first_date = full["_date"].min()


# =====================================================================
# Sidebar filters
# =====================================================================
st.sidebar.header("Interactive filters")

if date_col:
    if partial_year:
        exclude_partial = st.sidebar.checkbox(
            f"Exclude partial-year {partial_year}",
            value=False,
            help=(
                f"Data for {partial_year} end on "
                f"{latest_date:%B %d, %Y}. Tick this box to compare only "
                "complete calendar years."
            )
        )
        if exclude_partial:
            work = work[work["_year"] != partial_year]

    years = sorted(work["_year"].dropna().astype(int).unique().tolist())
    chosen_year = st.sidebar.selectbox(
        "Submission year",
        ["All"] + [str(y) for y in years],
        index=0,
        help="This filter updates every chart and the summary below."
    )
    if chosen_year != "All":
        work = work[work["_year"] == int(chosen_year)]
else:
    st.sidebar.warning(
        "No Breach Submission Date column found; year filter unavailable."
    )

if type_col:
    breach_types = sorted(work[type_col].dropna().astype(str).unique().tolist())
    chosen_type = st.sidebar.selectbox(
        "Breach type",
        ["All"] + breach_types,
        index=0,
        help="This filter updates every chart and the summary below."
    )
    if chosen_type != "All":
        work = work[work[type_col].astype(str) == chosen_type]
else:
    st.sidebar.warning("No breach type column found; breach type filter unavailable.")

for column, label in [
    (state_col, "State"),
    (entity_col, "Covered entity type"),
    (associate_col, "Business associate"),
    (location_col, "Information location"),
]:
    if column:
        options = sorted(work[column].dropna().astype(str).unique().tolist())
        if len(options) <= 150:
            selected = st.sidebar.multiselect(label, options)
            if selected:
                work = work[work[column].astype(str).isin(selected)]

if count_col:
    minimum = st.sidebar.number_input(
        "Minimum individuals affected",
        min_value=0,
        value=0,
        step=500
    )
    work = work[work["_affected"].ge(minimum)]


# =====================================================================
# Pre-compute the full-dataset statistics used in the written findings
# =====================================================================
ready = all([state_col, count_col, type_col, date_col])

if ready:
    in_states = full[full["_state"].isin(STATE_NAMES)]

    full_summary = (
        in_states.groupby("_state")
        .agg(
            Reports=("_state", "size"),
            Total=("_affected", "sum"),
            Largest=("_affected", "max"),
        )
        .reset_index()
        .rename(columns={"_state": "State"})
    )
    full_summary["RankReports"] = (
        full_summary["Reports"].rank(method="min", ascending=False).astype(int)
    )
    full_summary["RankIndividuals"] = (
        full_summary["Total"].rank(method="min", ascending=False).astype(int)
    )
    full_summary["RankGap"] = (
        full_summary["RankReports"] - full_summary["RankIndividuals"]
    )
    full_summary["LargestShare"] = full_summary["Largest"] / full_summary["Total"]

    total_reports = len(in_states)
    total_individuals = full["_affected"].sum()
    median_individuals = full["_affected"].median()
    top3_breach_share = full["_affected"].nlargest(3).sum() / total_individuals

    by_reports = full_summary.sort_values("Reports", ascending=False).reset_index(drop=True)
    by_people = full_summary.sort_values("Total", ascending=False).reset_index(drop=True)
    by_gap = full_summary.sort_values("RankGap", ascending=False).head(3)

    top3_report_share = by_reports["Reports"].head(3).sum() / total_reports

    type_share = full[type_col].value_counts(normalize=True)
    top_type = type_share.index[0]
    top_type_share = type_share.iloc[0]

    ba_share = None
    if associate_col:
        ba_share = (
            full[associate_col].astype(str).str.strip().str.lower().eq("yes").mean()
        )

    def sname(code):
        return STATE_NAMES.get(code, code)


# =====================================================================
# 1. Key findings at a glance
# =====================================================================
st.header("1. Key findings at a glance")
st.caption(
    "Written findings describe the full cleaned dataset "
    "(all years, all states). They do not change with the sidebar filters."
)

if ready:
    f1 = (
        f"**Finding 1 – Reports are concentrated in a few large states.** "
        f"{sname(by_reports.State[0])} had the most reported breaches "
        f"({by_reports.Reports[0]:,}; {by_reports.Reports[0] / total_reports:.1%} of all reports), "
        f"followed by {sname(by_reports.State[1])} ({by_reports.Reports[1]:,}) and "
        f"{sname(by_reports.State[2])} ({by_reports.Reports[2]:,}). "
        f"Together the top three states account for {top3_report_share:.0%} of reports."
    )
    f2 = (
        f"**Finding 2 – The states with the most reports are not the states with the most "
        f"individuals affected.** {sname(by_people.State[0])} ranks 1st by individuals affected "
        f"({by_people.Total[0]:,.0f} summed across reports) but "
        f"{ordinal(by_people.RankReports[0])} by number of reports. "
        f"{sname(by_people.State[1])} ({by_people.Total[1]:,.0f}) and "
        f"{sname(by_people.State[2])} ({by_people.Total[2]:,.0f}) follow."
    )
    gap_text = "; ".join(
        f"{sname(r.State)} ({ordinal(r.RankReports)} by reports, {ordinal(r.RankIndividuals)} "
        f"by individuals, largest single report = {r.LargestShare:.0%} of its total)"
        for r in by_gap.itertuples()
    )
    f3 = (
        f"**Finding 3 – A handful of very large breaches drive state totals.** "
        f"The typical report is small (median {median_individuals:,.0f} individuals), yet the three "
        f"largest reports alone make up {top3_breach_share:.0%} of all individuals affected. "
        f"The biggest gaps between report rank and individuals rank: {gap_text}."
    )
    st.markdown(f1)
    st.markdown(f2)
    st.markdown(f3)
else:
    st.info("State, date, breach type, and individuals-affected columns are needed for the written findings.")


# =====================================================================
# Summary for the current filter selection
# =====================================================================
st.subheader("Summary of the current filter selection")

a, b, c, d = st.columns(4)
a.metric("Matching breach reports", f"{len(work):,}")
b.metric(
    "Individuals affected (sum of reports)",
    f"{work['_affected'].sum():,.0f}" if count_col else "Not available"
)
c.metric(
    "Total records in cleaned dataset",
    f"{len(df):,}",
    help="Exact duplicates were already removed during cleaning (see the workbook's Cleaning_Log)."
)
if latest_date is not None:
    d.metric("Latest submission in data", f"{latest_date:%b %d, %Y}")

st.caption(
    "Individuals affected is a sum across reports, not necessarily "
    "unique people. Report counts do not measure breach probability. "
    "See Limitations (section 7)."
)

if work.empty:
    st.warning(
        "No records match the selected filters. "
        "Change the filters to continue."
    )
    st.stop()


# =====================================================================
# 2. Finding 1 – Where breaches are reported
# =====================================================================
st.header("2. Finding 1 – Where breaches are reported")
if ready:
    st.markdown(f1)

st.subheader("U.S. map of reported healthcare breaches")
st.write(
    "The map shows the number of breach reports associated with "
    "each state under the selected filters. Hover over a state "
    "to see its count."
)

if state_col is None:
    st.warning("A State column is required to display the map.")
else:
    mapped_states = work["_state"][work["_state"].isin(USA_CODES)]
    state_counts = (
        mapped_states.value_counts()
        .rename_axis("State")
        .reset_index(name="Breach reports")
    )

    if state_counts.empty:
        st.info("No reports with mapped state codes match the filters.")
    else:
        state_map = px.choropleth(
            state_counts,
            locations="State",
            locationmode="USA-states",
            color="Breach reports",
            scope="usa",
            color_continuous_scale="Blues",
            labels={"Breach reports": "Reports"}
        )
        state_map.update_layout(height=500, margin=dict(l=0, r=0, t=20, b=0))
        state_map.update_traces(
            hovertemplate="<b>%{location}</b><br>Reported breaches: %{z:,.0f}<extra></extra>"
        )
        st.plotly_chart(state_map, use_container_width=True, key="state_map")
        st.caption(
            "Darker colors indicate more matching breach reports. "
            "Counts are not adjusted for state population or the "
            "number of healthcare organizations."
        )

    omitted = len(work) - len(mapped_states)
    if omitted:
        st.caption(
            f"The map excludes {omitted:,} selected reports with "
            "missing state codes or locations outside the 50 states "
            "and Washington, D.C."
        )

st.subheader("Top 10 states by breach count")
st.write(
    "States are ranked by the number of matching breach reports under "
    "the selected filters."
)

if state_col:
    top10 = (
        work[work["_state"].isin(STATE_NAMES)]
        .groupby("_state")
        .size()
        .sort_values(ascending=False)
        .head(10)
        .rename("Breach reports")
        .rename_axis("State code")
        .reset_index()
    )
    top10["State"] = top10["State code"].map(STATE_NAMES)
    top10 = top10.sort_values("Breach reports", ascending=True)

    if top10.empty:
        st.info("No U.S. state records match the selected filters.")
    else:
        top10_chart = px.bar(
            top10,
            x="Breach reports",
            y="State",
            orientation="h",
            text="Breach reports",
            title="Top 10 states by reported healthcare breaches",
            labels={"Breach reports": "Number of breach reports", "State": "State"}
        )
        top10_chart.update_traces(textposition="outside", cliponaxis=False)
        top10_chart.update_layout(
            height=480,
            margin=dict(l=10, r=35, t=55, b=10),
            yaxis_title=None
        )
        st.plotly_chart(top10_chart, use_container_width=True, key="top10_state_counts")
        st.caption(
            "Counts represent reports in the selected dataset, not breach probability "
            "or risk adjusted for state population or number of healthcare organizations."
        )
else:
    st.info("A State column is required for the top 10 chart.")


# =====================================================================
# 3. Finding 2 – How many individuals are affected
# =====================================================================
st.header("3. Finding 2 – How many individuals are affected")
if ready:
    st.markdown(f2)

st.subheader("Top 10 states by total reported individuals affected")

if state_col and count_col:
    affected_rows = work[work["_state"].isin(USA_CODES) & work["_affected"].notna()]

    top_affected = (
        affected_rows.groupby("_state", as_index=False)["_affected"]
        .sum()
        .rename(columns={"_state": "State", "_affected": "Reported individuals affected"})
        .sort_values(["Reported individuals affected", "State"], ascending=[False, True])
        .head(10)
    )

    if top_affected.empty:
        st.info("No matching reports for the selected filters.")
    else:
        affected_chart = px.bar(
            top_affected,
            x="Reported individuals affected",
            y="State",
            orientation="h",
            color_discrete_sequence=["#3978B5"]
        )
        affected_chart.update_layout(
            yaxis=dict(
                categoryorder="array",
                categoryarray=top_affected["State"].tolist(),
                autorange="reversed"
            ),
            xaxis=dict(tickformat=",.0f"),
            height=460
        )
        affected_chart.update_traces(hovertemplate="%{y}: %{x:,.0f}<extra></extra>")
        st.plotly_chart(affected_chart, use_container_width=True, key="top_affected")
        st.caption(
            "Totals follow the selected filters and cover the 50 states "
            "and Washington, D.C. Totals are sums across reports, "
            "not necessarily unique people or state residents."
        )
else:
    st.info("State and Individuals Affected columns are required.")


# =====================================================================
# 4. Finding 3 – Counts versus scale
# =====================================================================
st.header("4. Finding 3 – Counts versus scale")
if ready:
    st.markdown(f3)

st.subheader("State summary: breach counts vs. individuals affected")

if state_col and count_col:
    summary = (
        work.assign(State=work[state_col].fillna("Unknown/Territory"))
        .groupby("State")
        .agg(
            Reports=("State", "size"),
            Total_individuals=("_affected", "sum"),
            Median_individuals=("_affected", "median"),
            Largest_breach=("_affected", "max"),
        )
        .reset_index()
    )
    summary["Largest breach share of state total"] = (
        summary["Largest_breach"] / summary["Total_individuals"]
    )
    summary = summary.sort_values("Reports", ascending=False)

    st.dataframe(
        summary.style.format({
            "Total_individuals": "{:,.0f}",
            "Median_individuals": "{:,.0f}",
            "Largest_breach": "{:,.0f}",
            "Largest breach share of state total": "{:.1%}",
        }),
        use_container_width=True
    )

    st.plotly_chart(
        px.scatter(
            summary,
            x="Reports",
            y="Total_individuals",
            hover_name="State",
            log_y=True,
            title="Reports vs. total individuals affected by state",
            labels={
                "Reports": "Breach reports",
                "Total_individuals": "Total individuals affected (log scale)",
            },
        ),
        use_container_width=True,
        key="state_scatter"
    )
    st.caption(
        "States far above the trend (such as Minnesota) are usually "
        "driven by one very large breach, not many reports."
    )
else:
    st.info("State and Individuals Affected columns are needed here.")


# =====================================================================
# 5. Supporting context
# =====================================================================
st.header("5. Supporting context")

st.subheader("Breach reports by category")

category_options = [
    x for x in [type_col, state_col, entity_col, associate_col, location_col] if x
]

if category_options:
    category = st.selectbox("Group breach reports by", category_options)
    counts = (
        work[category]
        .fillna("Not reported")
        .astype(str)
        .value_counts()
        .head(20)
        .rename_axis("Category")
        .reset_index(name="Reports")
    )
    st.plotly_chart(
        px.bar(counts, x="Category", y="Reports", title="Number of reported breaches"),
        use_container_width=True
    )
    if ready:
        st.caption(
            f"In the full dataset, {top_type} accounts for {top_type_share:.0%} of reports."
        )
else:
    st.info("No recognized categorical columns available.")

st.subheader("Trend by submission year")

if date_col:
    trend = (
        work.groupby("_year").size().reset_index(name="Reports").sort_values("_year")
    )
    trend_fig = px.line(
        trend,
        x="_year",
        y="Reports",
        markers=True,
        title="Breach reports by submission year",
        labels={"_year": "Year"}
    )
    trend_fig.update_xaxes(dtick=1)

    if partial_year and partial_year in trend["_year"].values:
        point = trend[trend["_year"] == partial_year].iloc[0]
        trend_fig.add_scatter(
            x=[point["_year"]],
            y=[point["Reports"]],
            mode="markers",
            marker=dict(size=13, color="#D9534F", symbol="diamond"),
            name=f"{partial_year} (partial year)",
            hovertemplate=(
                f"{partial_year} (partial year, through {latest_date:%b %d})"
                "<br>Reports: %{y:,.0f}<extra></extra>"
            )
        )
        trend_fig.add_annotation(
            x=point["_year"],
            y=point["Reports"],
            text=f"Partial year<br>(through {latest_date:%b %d})",
            showarrow=True,
            arrowhead=2,
            ax=-60,
            ay=-45
        )
    st.plotly_chart(trend_fig, use_container_width=True, key="trend")
    if partial_year:
        st.caption(
            f"{partial_year} includes only reports submitted through "
            f"{latest_date:%B %d, %Y}, so it should not be compared directly "
            "with full calendar years."
        )
else:
    st.info("A submission date column is needed for this chart.")

st.subheader("Scale of reported breaches")

if count_col:
    valid = work[work["_affected"].notna()]
    st.plotly_chart(
        px.histogram(
            valid,
            x="_affected",
            nbins=30,
            title="Distribution of individuals affected",
            labels={"_affected": "Individuals affected"}
        ),
        use_container_width=True
    )
    st.caption(
        "Most reports are small and a few are enormous, so the histogram is "
        "heavily right-skewed. Use the minimum-individuals filter to look at "
        "the tail."
    )
else:
    st.info("An Individuals Affected column is needed for this chart.")


# =====================================================================
# 6. Risk management recommendations
# =====================================================================
st.header("6. Risk management recommendations")

if ready:
    recs = [
        "**Do not treat a state's report count as an organization's risk (Finding 1).** "
        "Healthcare organizations in higher-count states should prioritize their own "
        "organization-level risk assessments. State totals show where reports are "
        "filed, not the likelihood that a given provider will be breached.",

        f"**Harden against the dominant attack path (Findings 1 and 3).** "
        f"{top_type} accounts for {top_type_share:.0%} of reports, so controls aimed at it "
        "deserve first priority: phishing-resistant multi-factor authentication, timely "
        "patching, tested offline backups, network segmentation, and continuous monitoring.",
    ]
    ba_text = (
        f"About {ba_share:.0%} of reports involve a business associate. "
        if ba_share is not None else ""
    )
    recs.append(
        "**Manage third-party and concentration risk (Findings 2 and 3).** "
        f"{ba_text}The largest state totals are driven by single, very large vendor or "
        "insurer breaches. Organizations should perform vendor due diligence, require "
        "security and breach-notification terms in business associate agreements, "
        "and prepare contingency plans for the failure of a critical vendor."
    )
    recs.append(
        "**Plan for severity as well as frequency (Findings 2 and 3).** "
        "Because a few breaches dominate the number of individuals affected, "
        "incident response, notification, and cyber-insurance planning should "
        "address low-frequency, high-impact events, not just the typical small incident."
    )
    recs.append(
        "**Benchmark before allocating resources by geography (Findings 1 and 2).** "
        "Compare states using rates (for example, reports per number of healthcare "
        "organizations or per capita) before directing spending at a state "
        "because it ranks high in raw counts."
    )
    for i, rec in enumerate(recs, 1):
        st.markdown(f"{i}. {rec}")
else:
    st.info("Recommendations are generated from the full dataset once the required columns are present.")


# =====================================================================
# 7. Limitations
# =====================================================================
st.header("7. Limitations")
st.write(
    "Read these before quoting any number on this page. They apply to the "
    "map, the rankings, and the written findings."
)

# --- Repeated individuals
st.subheader("Repeated individuals")
st.markdown(
    "- **Individuals affected is a sum across reports, not a count of unique people.** "
    "One person whose data were exposed in several breaches is counted every time.\n"
    "- **The same incident can appear in more than one report.** When a vendor "
    "(business associate) is breached, the vendor and its client organizations may each "
    "file a report covering overlapping individuals.\n"
    "- **Duplicate handling.** Exact duplicate rows were removed during cleaning "
    "(see the workbook's Cleaning_Log). Reports from the same entity on the same "
    "date with different counts or breach types were kept as separate reports, so "
    "some overlap may remain."
)

if name_col and count_col:
    repeat = (
        full.groupby(name_col)
        .agg(Reports=(name_col, "size"), Total_individuals=("_affected", "sum"))
        .query("Reports > 1")
        .sort_values("Reports", ascending=False)
    )
    if not repeat.empty:
        st.caption(
            f"In the full dataset, {len(repeat):,} organizations filed more than one "
            f"report, accounting for {int(repeat['Reports'].sum()):,} of "
            f"{len(full):,} reports. Organizations with the most reports:"
        )
        st.dataframe(
            repeat.head(5).style.format({"Total_individuals": "{:,.0f}"}),
            use_container_width=True
        )

# --- State size
st.subheader("Differences in state size")
st.markdown(
    "- **Raw counts are not rates.** Larger states have more people, more "
    "healthcare organizations, and therefore more opportunities to file a report. "
    "Many of the highest-count states are also among the most populous.\n"
    "- **Nothing here is adjusted** for population, number of providers or health plans, "
    "or the size of the healthcare sector in each state. A small state with fewer "
    "reports may have a higher breach rate than a large state with more.\n"
    "- **Small states are volatile.** A single breach can change a small state's "
    "ranking dramatically.\n"
    "- Report counts describe reporting patterns and cannot establish the probability "
    "that a specific organization will be breached."
)

# --- Reporting location
st.subheader("Reporting location")
st.markdown(
    "- **The State field is where the reporting organization is located, not where "
    "the affected patients live or where the breach occurred.** It is the state "
    "recorded in the HHS report.\n"
    "- **Large totals can be assigned to the vendor's state.** For example, "
    "the very large Change Healthcare report is listed under Minnesota, "
    "although the affected individuals are not limited to Minnesota. "
    "This is why a state's individuals-affected total can far exceed its share of "
    "reports, and it means the totals should not be read as the number of state residents harmed.\n"
    "- **Not every report has a mappable state.** Reports with missing or non-state "
    "locations are left out of the map and state rankings."
)

# --- Partial-year 2026
st.subheader("Partial-year 2026 data")
if partial_year and latest_date is not None:
    year_start = pd.Timestamp(year=partial_year, month=1, day=1)
    share_of_year = ((latest_date - year_start).days + 1) / 365
    reports_partial = int((full["_year"] == partial_year).sum())
    full_years = full[full["_year"] < partial_year].groupby("_year").size()
    avg_full = full_years.mean() if not full_years.empty else None

    detail = (
        f"{partial_year} contains {reports_partial:,} reports submitted through "
        f"{latest_date:%B %d, %Y}, roughly {share_of_year:.0%} of the calendar year."
    )
    if avg_full is not None:
        detail += (
            f" By comparison, complete years from {int(full_years.index.min())} to "
            f"{int(full_years.index.max())} averaged {avg_full:,.0f} reports."
        )
    st.markdown(detail)

st.markdown(
    "- **2026 is not a full year.** The data run only through the snapshot "
    "date, so 2026 totals will look lower than a complete year, and comparing "
    "them directly with 2020–2025 understates 2026 activity.\n"
    "- **Do not read a 2026 dip or rise as a trend.** Use the sidebar option "
    "to exclude the partial year when comparing years, and avoid simply scaling 2026 "
    "up to a full year, because breach reporting is not evenly spread across months.\n"
    "- **Recent reports may still be incomplete.** HHS posts reports after a delay, and "
    "counts for recent breaches can be revised as investigations continue, so the most "
    "recent months are the least settled.\n"
    "- **State rankings that include 2026 are mixed-period.** They combine six full years "
    "with part of a seventh."
)

# --- Other
st.subheader("Other data limitations")
st.markdown(
    "- **Large breaches only.** The HHS breach portal lists breaches affecting "
    "500 or more individuals; smaller incidents are not included.\n"
    "- **Extreme values dominate totals.** A few breaches account for a large share of "
    "all individuals affected, so means and sums can mislead. Medians and the "
    "minimum-individuals filter give a more typical picture.\n"
    "- **Snapshot, not a live feed.** The data reflect the HHS current and archived "
    "reports as of the assignment's snapshot date, and the status-based collections can "
    "change over time.\n"
    "- **Association, not causation.** These patterns do not show why states differ."
)


# =====================================================================
# 8. Records and download
# =====================================================================
st.header("8. Explore and download the records")

display_data = work.drop(
    columns=[c for c in ["_date", "_year", "_affected", "_state"] if c in work],
    errors="ignore"
)

st.dataframe(display_data, use_container_width=True)

st.download_button(
    "Download filtered data (CSV)",
    data=display_data.to_csv(index=False).encode("utf-8"),
    file_name="filtered_hhs_breaches.csv",
    mime="text/csv"
)
