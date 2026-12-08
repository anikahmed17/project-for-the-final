from pathlib import Path
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(layout="wide", page_title="Corporate Financial Analytics")

# Resolve path relative to this script so it works reliably on streamlit.app
APP_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_PATH = APP_DIR / "financial report.csv"


@st.cache_data
def load_and_prepare_data(source) -> pd.DataFrame:
    df = pd.read_csv(source)
    df.columns = [c.strip() for c in df.columns]

    required_cols = {
        "Company_Ticker",
        "Company_Name",
        "Sector",
        "Year",
        "Quarter",
        "Period_Ending",
        "Revenue_BDT_Million",
        "Total_Expenses_BDT_Million",
        "Net_Profit_BDT_Million",
        "Net_Profit_Margin_Pct",
    }
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    df["Period_Ending"] = pd.to_datetime(df["Period_Ending"], errors="coerce")
    df = df.dropna(subset=["Period_Ending"]).sort_values(["Period_Ending", "Company_Ticker"]).reset_index(drop=True)
    df["Year"] = df["Year"].astype(int)
    df["Quarter"] = df["Quarter"].astype(str).str.strip()
    df["Year_Quarter"] = df["Year"].astype(str) + "-" + df["Quarter"]
    df["Company_Label"] = df["Company_Ticker"] + " — " + df["Company_Name"]

    for col in [
        "Revenue_BDT_Million",
        "Total_Expenses_BDT_Million",
        "Net_Profit_BDT_Million",
        "Net_Profit_Margin_Pct",
    ]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


st.title("📊 Corporate Financial Analytics Dashboard")

# Sidebar File Uploader Fallback
uploaded_file = st.sidebar.file_uploader(
    "Upload Financial Report CSV (optional)", type=["csv"]
)

try:
    if uploaded_file is not None:
        df = load_and_prepare_data(uploaded_file)
    elif DEFAULT_DATA_PATH.exists():
        df = load_and_prepare_data(DEFAULT_DATA_PATH)
    else:
        st.warning(
            "`financial report.csv` was not found in the repository root. "
            "Please upload the CSV file in the sidebar or commit `financial report.csv` to your repo."
        )
        st.stop()
except Exception as e:
    st.error(f"Error loading financial report dataset: {e}")
    st.stop()

SECTORS = sorted(df["Sector"].dropna().unique().tolist())
YEARS = sorted(df["Year"].dropna().unique().tolist())
QUARTERS = ["Q1", "Q2", "Q3", "Q4"]

st.write(
    f"**{len(df):,}** quarterly records  |  **{df['Company_Ticker'].nunique()}** companies across "
    f"**{len(SECTORS)}** sectors  |  **{min(YEARS)}** to **{max(YEARS)}**"
)

# Sidebar Controls
st.sidebar.header("Filter Options")

year_range = st.sidebar.select_slider(
    "Year Range",
    options=YEARS,
    value=(min(YEARS), max(YEARS)),
)

selected_quarters = st.sidebar.multiselect(
    "Quarters",
    options=QUARTERS,
    default=QUARTERS,
)

selected_sectors = st.sidebar.multiselect(
    "Sectors",
    options=SECTORS,
    default=SECTORS,
)

# Filter companies dynamically based on selected sectors
available_companies = sorted(
    df[df["Sector"].isin(selected_sectors)]["Company_Label"].unique().tolist()
)
selected_companies = st.sidebar.multiselect(
    "Companies (leave empty for all in selected sectors)",
    options=available_companies,
    default=[],
)

agg_mode = st.sidebar.radio(
    "Trend Aggregation",
    options=["Quarterly", "Annual"],
    index=0,
    horizontal=True,
)

# Apply Filters (explicit copy prevents SettingWithCopy issues on cached dataframe)
d = df[
    (df["Year"] >= year_range[0])
    & (df["Year"] <= year_range[1])
    & (df["Quarter"].isin(selected_quarters))
    & (df["Sector"].isin(selected_sectors))
].copy()

if selected_companies:
    d = d[d["Company_Label"].isin(selected_companies)].copy()

if d.empty:
    st.warning("No financial records match the selected filters.")
    st.stop()

# KPI Summary Row
total_rev = d["Revenue_BDT_Million"].sum()
total_exp = d["Total_Expenses_BDT_Million"].sum()
total_profit = d["Net_Profit_BDT_Million"].sum()
weighted_margin = (total_profit / total_rev * 100) if total_rev != 0 else 0.0
median_margin = d["Net_Profit_Margin_Pct"].median()

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total Revenue (BDT M)", f"{total_rev:,.1f}")
col2.metric("Total Expenses (BDT M)", f"{total_exp:,.1f}")
col3.metric("Total Net Profit (BDT M)", f"{total_profit:,.1f}")
col4.metric("Weighted Profit Margin", f"{weighted_margin:.2f}%")
col5.metric("Median Record Margin", f"{median_margin:.2f}%")

# Main Trend Chart: Revenue, Expenses & Net Profit Over Time
st.subheader("Financial Performance Trends")

if agg_mode == "Annual":
    ts = (
        d.groupby("Year", as_index=False)
        .agg(
            Revenue_BDT_Million=("Revenue_BDT_Million", "sum"),
            Total_Expenses_BDT_Million=("Total_Expenses_BDT_Million", "sum"),
            Net_Profit_BDT_Million=("Net_Profit_BDT_Million", "sum"),
        )
        .sort_values("Year")
    )
    x_col = "Year"
else:
    ts = (
        d.groupby(["Period_Ending", "Year_Quarter"], as_index=False)
        .agg(
            Revenue_BDT_Million=("Revenue_BDT_Million", "sum"),
            Total_Expenses_BDT_Million=("Total_Expenses_BDT_Million", "sum"),
            Net_Profit_BDT_Million=("Net_Profit_BDT_Million", "sum"),
        )
        .sort_values("Period_Ending")
    )
    x_col = "Period_Ending"

ts_melted = ts.melt(
    id_vars=[x_col],
    value_vars=["Revenue_BDT_Million", "Total_Expenses_BDT_Million", "Net_Profit_BDT_Million"],
    var_name="Metric",
    value_name="BDT_Million",
)
metric_labels = {
    "Revenue_BDT_Million": "Revenue",
    "Total_Expenses_BDT_Million": "Total Expenses",
    "Net_Profit_BDT_Million": "Net Profit",
}
ts_melted["Metric"] = ts_melted["Metric"].map(metric_labels)

fig_ts = px.line(
    ts_melted,
    x=x_col,
    y="BDT_Million",
    color="Metric",
    markers=True,
    title=f"{agg_mode} Aggregate Revenue, Expenses & Net Profit (BDT Million)",
    color_discrete_map={
        "Revenue": "#1f77b4",
        "Total Expenses": "#d62728",
        "Net Profit": "#2ca02c",
    },
)
fig_ts.update_layout(legend_title_text="", yaxis_title="BDT (Million)", hovermode="x unified")
st.plotly_chart(fig_ts, width="stretch")

# Sector & Profitability Panels
col_left, col_right = st.columns(2)

with col_left:
    sec_summary = (
        d.groupby("Sector", as_index=False)
        .agg(
            Revenue_BDT_Million=("Revenue_BDT_Million", "sum"),
            Net_Profit_BDT_Million=("Net_Profit_BDT_Million", "sum"),
        )
        .sort_values("Revenue_BDT_Million", ascending=True)
    )
    fig_sec = px.bar(
        sec_summary,
        x=["Revenue_BDT_Million", "Net_Profit_BDT_Million"],
        y="Sector",
        barmode="group",
        orientation="h",
        title="Total Revenue & Net Profit by Sector (BDT Million)",
        labels={"value": "BDT (Million)", "variable": "Metric"},
    )
    fig_sec.for_each_trace(
        lambda t: t.update(
            name="Revenue" if t.name == "Revenue_BDT_Million" else "Net Profit"
        )
    )
    st.plotly_chart(fig_sec, width="stretch")

    fig_box = px.box(
        d,
        x="Sector",
        y="Net_Profit_Margin_Pct",
        color="Sector",
        points=False,
        title="Net Profit Margin (%) Distribution by Sector",
        labels={"Net_Profit_Margin_Pct": "Net Profit Margin (%)"},
    )
    fig_box.update_layout(showlegend=False, xaxis_tickangle=-25)
    st.plotly_chart(fig_box, width="stretch")

with col_right:
    # Sector x Year Heatmap of Average Profit Margin
    pv = d.pivot_table(
        index="Sector",
        columns="Year",
        values="Net_Profit_Margin_Pct",
        aggfunc="mean",
    )
    fig_heat = px.imshow(
        pv,
        aspect="auto",
        text_auto=".1f",
        color_continuous_scale="YlGnBu",
        labels=dict(x="Year", y="Sector", color="Margin (%)"),
        title="Mean Net Profit Margin (%) — Sector x Year",
    )
    st.plotly_chart(fig_heat, width="stretch")

    # Quarterly Seasonality Profile
    q_summary = (
        d.groupby("Quarter", as_index=False)
        .agg(
            Mean_Revenue=("Revenue_BDT_Million", "mean"),
            Mean_Profit=("Net_Profit_BDT_Million", "mean"),
        )
    )
    q_summary["Quarter"] = pd.Categorical(q_summary["Quarter"], categories=QUARTERS, ordered=True)
    q_summary = q_summary.sort_values("Quarter")

    fig_q = px.bar(
        q_summary,
        x="Quarter",
        y=["Mean_Revenue", "Mean_Profit"],
        barmode="group",
        title="Quarterly Seasonality — Mean Revenue & Profit per Company (BDT M)",
        labels={"value": "Mean BDT (Million)", "variable": "Metric"},
    )
    fig_q.for_each_trace(
        lambda t: t.update(
            name="Mean Revenue" if t.name == "Mean_Revenue" else "Mean Net Profit"
        )
    )
    st.plotly_chart(fig_q, width="stretch")

# Top Companies & Revenue vs Margin Scatter
st.subheader("Company Leaderboard & Margin Efficiency")
col_bl, col_br = st.columns(2)

comp_summary = (
    d.groupby(["Company_Ticker", "Company_Name", "Sector"], as_index=False)
    .agg(
        Total_Revenue=("Revenue_BDT_Million", "sum"),
        Total_Expenses=("Total_Expenses_BDT_Million", "sum"),
        Total_Net_Profit=("Net_Profit_BDT_Million", "sum"),
        Avg_Margin_Pct=("Net_Profit_Margin_Pct", "mean"),
    )
)

with col_bl:
    top_n = st.slider("Top N Companies by Net Profit", min_value=5, max_value=25, value=10)
    top_comps = comp_summary.sort_values("Total_Net_Profit", ascending=True).tail(top_n)
    fig_top = px.bar(
        top_comps,
        x="Total_Net_Profit",
        y="Company_Ticker",
        color="Sector",
        orientation="h",
        hover_data=["Company_Name", "Total_Revenue", "Avg_Margin_Pct"],
        title=f"Top {top_n} Companies by Cumulative Net Profit (BDT Million)",
        labels={"Total_Net_Profit": "Cumulative Net Profit (BDT M)", "Company_Ticker": "Ticker"},
    )
    st.plotly_chart(fig_top, width="stretch")

with col_br:
    fig_scatter = px.scatter(
        comp_summary,
        x="Total_Revenue",
        y="Avg_Margin_Pct",
        size="Total_Net_Profit",
        color="Sector",
        hover_name="Company_Name",
        hover_data=["Company_Ticker", "Total_Net_Profit"],
        title="Company Scale vs. Profitability (Revenue vs. Avg Margin %)",
        labels={
            "Total_Revenue": "Cumulative Revenue (BDT M)",
            "Avg_Margin_Pct": "Average Net Profit Margin (%)",
        },
    )
    st.plotly_chart(fig_scatter, width="stretch")

# Filterable Summary Table & CSV Export
with st.expander("View Aggregated Company Financial Table"):
    display_df = comp_summary.sort_values("Total_Net_Profit", ascending=False).reset_index(drop=True)
    st.dataframe(
        display_df.style.format(
            {
                "Total_Revenue": "{:,.2f}",
                "Total_Expenses": "{:,.2f}",
                "Total_Net_Profit": "{:,.2f}",
                "Avg_Margin_Pct": "{:.2f}%",
            }
        ),
        width="stretch",
    )
    csv_export = display_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download Filtered Company Summary (CSV)",
        data=csv_export,
        file_name="filtered_financial_summary.csv",
        mime="text/csv",
    )
