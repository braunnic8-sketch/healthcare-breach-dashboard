from io import BytesIO
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


# Project introduction
st.set_page_config(
    page_title="Healthcare Breaches by State",
    layout="wide"
)

st.title("Geographic Patterns in Healthcare Data Breaches")

st.caption(
    "Cyber Risk Management | Public HHS OCR breach reports"
)

st.markdown(
    "**Research question:** How do reported healthcare breach "
    "patterns differ across U.S. states?"
)

st.write(
    "This dashboard compares reported healthcare breaches across "
    "U.S. states. Use the sidebar filters to explore different "
    "submission years, breach types, and other characteristics."
)

FILENAME = "hhs_breaches.xlsx"


# Load the first worksheet
@st.cache_data
def load_excel(content):
    return pd.read_excel(BytesIO(content))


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
        "or upload it in the sidebar."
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


# Identify the source columns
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
count_col = find_col(
    "Individuals Affected",
    "Number of Individuals Affected"
)
entity_col = find_col("Covered Entity Type", "Entity Type")
associate_col = find_col(
    "Business Associate Present",
    "Business Associate Involved"
)
location_col = find_col(
    "Location of Breached Information",
    "Location of Breach"
)

# Cleaning step: remove exact duplicate reports (see Cleaning Log in Excel)
name_col = find_col("Name of Covered Entity")
dedupe_cols = [
    c for c in [name_col, state_col, date_col, count_col, type_col] if c
]
records_before = len(df)
df = df.drop_duplicates(subset=dedupe_cols)
duplicates_removed = records_before - len(df)

work = df.copy()

if date_col:
    work["_date"] = pd.to_datetime(
        work[date_col],
        errors="coerce"
    )
    work["_year"] = work["_date"].dt.year

if count_col:
    work["_affected"] = pd.to_numeric(
        work[count_col]
        .astype(str)
        .str.replace(",", "", regex=False),
        errors="coerce"
    )


# Interactive filters
st.sidebar.header("Interactive filters")

if date_col:
    years = sorted(
        work["_year"].dropna().astype(int).unique().tolist()
    )

    chosen_years = st.sidebar.multiselect(
        "Submission year",
        years,
        default=years
    )

    work = work[work["_year"].isin(chosen_years)]
else:
    st.sidebar.warning(
        "No Breach Submission Date column found; "
        "year filter unavailable."
    )

filter_columns = [
    (state_col, "State"),
    (type_col, "Breach type"),
    (entity_col, "Covered entity type"),
    (associate_col, "Business associate"),
    (location_col, "Information location")
]

for column, label in filter_columns:
    if column:
        options = sorted(
            work[column].dropna().astype(str).unique().tolist()
        )

        if len(options) <= 150:
            selected = st.sidebar.multiselect(label, options)

            if selected:
                work = work[
                    work[column].astype(str).isin(selected)
                ]

if count_col:
    minimum = st.sidebar.number_input(
        "Minimum individuals affected",
        min_value=0,
        value=0,
        step=500
    )

    work = work[work["_affected"].ge(minimum)]


# Summary
st.subheader("Summary")

a, b, c = st.columns(3)

a.metric("Matching breach reports", f"{len(work):,}")

b.metric(
    "Individuals affected (sum of reports)",
    f"{work['_affected'].sum():,.0f}"
    if count_col else "Not available"
)

c.metric(
    "Total records (after removing duplicates)",
    f"{len(df):,}",
    help=f"{duplicates_removed:,} exact duplicate rows removed"
)

st.caption(
    "Individuals affected is a sum across reports, not necessarily "
    "unique people. Report counts do not measure breach probability."
)

if work.empty:
    st.warning(
        "No records match the selected filters. "
        "Change the filters to continue."
    )
    st.stop()


# Nicholas's section: U.S. state map
st.subheader("U.S. map of reported healthcare breaches")

st.write(
    "The map shows the number of breach reports associated with "
    "each state under the selected filters. Hover over a state "
    "to see its count."
)

if state_col is None:
    st.warning("A State column is required to display the map.")
else:
    usa_codes = (
        "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS "
        "KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC "
        "ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY"
    ).split()

    map_states = (
        work[state_col]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    mapped_states = map_states[map_states.isin(usa_codes)]

    state_counts = (
        mapped_states.value_counts()
        .rename_axis("State")
        .reset_index(name="Breach reports")
    )

    if state_counts.empty:
        st.info(
            "No reports with mapped state codes match the filters."
        )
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

        state_map.update_layout(
            height=500,
            margin=dict(l=0, r=0, t=20, b=0)
        )

        state_map.update_traces(
            hovertemplate=(
                "<b>%{location}</b><br>"
                "Reported breaches: %{z:,.0f}<extra></extra>"
            )
        )

        st.plotly_chart(
            state_map,
            use_container_width=True,
            key="nicholas_state_map"
        )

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


# Shariff's section: individuals affected by state
st.subheader("Top 10 States by Total Reported Individuals Affected")

if state_col and count_col:
    affected_states = work[state_col].astype("string").str.strip().str.upper()

    affected_rows = work.assign(_rank_state=affected_states)
    affected_rows = affected_rows[
        affected_rows["_rank_state"].isin(usa_codes)
        & affected_rows["_affected"].notna()
    ]

    top_affected = (
        affected_rows.groupby("_rank_state", as_index=False)["_affected"]
        .sum()
        .rename(columns={
            "_rank_state": "State",
            "_affected": "Reported individuals affected"
        })
        .sort_values(
            ["Reported individuals affected", "State"],
            ascending=[False, True]
        )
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

        affected_chart.update_traces(
            hovertemplate="%{y}: %{x:,.0f}<extra></extra>"
        )

        st.plotly_chart(
            affected_chart,
            use_container_width=True,
            key="shariff_top_affected"
        )

        st.caption(
            "Totals follow the selected filters and cover the 50 states "
            "and Washington, D.C. Totals are sums across reports, "
            "not necessarily unique people or state residents."
        )
else:
    st.info("State and Individuals Affected columns are required.")



# Existing category comparison
st.subheader("Visualization 1: Compare categories")

category_options = [
    x for x in [
        type_col,
        state_col,
        entity_col,
        associate_col,
        location_col
    ] if x
]

if category_options:
    category = st.selectbox(
        "Group breach reports by",
        category_options
    )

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
        px.bar(
            counts,
            x="Category",
            y="Reports",
            title="Number of reported breaches"
        ),
        use_container_width=True
    )
else:
    st.info("No recognized categorical columns available.")


# Existing annual trend
st.subheader("Visualization 2: Trend by submission year")

if date_col:
    trend = (
        work.groupby("_year")
        .size()
        .reset_index(name="Reports")
        .sort_values("_year")
    )

    st.plotly_chart(
        px.line(
            trend,
            x="_year",
            y="Reports",
            markers=True,
            title="Breach reports by submission year",
            labels={"_year": "Year"}
        ),
        use_container_width=True
    )
else:
    st.info("A submission date column is needed for this chart.")


# Existing breach-size distribution
st.subheader("Visualization 3: Scale of reported breaches")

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
else:
    st.info(
        "An Individuals Affected column is needed for this chart."
    )

# Varun's section: state summary and third finding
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
        key="varun_state_scatter"
    )

    st.caption(
        "States far above the trend (such as Minnesota) are usually "
        "driven by one very large breach, not many reports."
    )
else:
    st.info("State and Individuals Affected columns are needed here.")
# Records and download
st.subheader("Explore records")

display_data = work.drop(
    columns=[
        column
        for column in ["_date", "_year", "_affected"]
        if column in work
    ],
    errors="ignore"
)

st.dataframe(
    display_data,
    use_container_width=True
)

st.download_button(
    "Download filtered data (CSV)",
    data=display_data.to_csv(index=False).encode("utf-8"),
    file_name="filtered_hhs_breaches.csv",
    mime="text/csv"
)

st.info(
    "For your final project: select the two most relevant interactive "
    "features and three visualizations, and explain how they answer "
    "your assigned risk management question. Do not infer causal "
    "relationships or breach probabilities from report counts."
)
