"""Per-series metadata used for unit and plausible-range checks.

Ranges are sanity bounds wide enough to cover every historical extreme
(e.g. 1980s rates, 2008 spreads, 2020 jobless claims). A value outside the
range almost always means a unit / scaling / parsing error, not a real move.
"""

from __future__ import annotations

from dataclasses import dataclass

# Marker for expected_source_units: the source unit must match ^Index \d{4}=100$ (any base year).
INDEX_BASE_UNITS = "Index YYYY=100"


@dataclass(frozen=True)
class SeriesSpec:
    series_id: str
    source: str  # "FRED" | "OECD" | "YAHOO" | "FRB" | "MOEA" | "NDC" | "WB"
    description: str
    unit: str  # human-readable unit we expect the value to be in
    min_value: float
    max_value: float
    expected_source_units: str | None = None  # FRED metadata "units" string, checked verbatim
    source_key: str | None = None  # identifier at the source when it differs from series_id
    price_field: str | None = None  # YAHOO only: "Close" or "Adj Close"
    oecd_measure: str | None = None  # OECD only: SDMX MEASURE code ("LI", "BCICP")

    @property
    def key(self) -> str:
        """Identifier used to query the source."""
        return self.source_key or self.series_id


_FRED = [
    SeriesSpec("T10Y3M", "FRED", "10Y minus 3M Treasury spread (daily)", "percent", -5.0, 6.0, "Percent"),
    SeriesSpec("GS10", "FRED", "10Y Treasury constant maturity (monthly)", "percent", 0.0, 20.0, "Percent"),
    SeriesSpec("TB3MS", "FRED", "3M Treasury bill secondary market (monthly)", "percent", -0.5, 20.0, "Percent"),
    SeriesSpec("BAA10Y", "FRED", "Moody's Baa yield minus 10Y Treasury (daily)", "percent", 0.0, 10.0, "Percent"),
    SeriesSpec("BAMLH0A0HYM2", "FRED", "ICE BofA US High Yield OAS (daily)", "percent", 0.0, 25.0, "Percent"),
    SeriesSpec("ICSA", "FRED", "Initial jobless claims, SA (weekly)", "persons", 100_000, 7_000_000, "Number"),
    SeriesSpec("PERMIT", "FRED", "Building permits, SAAR (monthly)", "thousands of units", 300.0, 3_000.0, "Thousands of Units"),
    # Index series: any base year passes the unit check (FRED rebases, e.g. 2017=100 -> 2022=100);
    # a base-year change is logged as a notice, see macro_cycle.base_years.
    SeriesSpec("INDPRO", "FRED", "Industrial production index (monthly)", "index (base year per FRED units)", 0.0, 200.0, INDEX_BASE_UNITS),
    SeriesSpec("PAYEMS", "FRED", "Nonfarm payrolls (monthly)", "thousands of persons", 20_000.0, 250_000.0, "Thousands of Persons"),
    SeriesSpec("SAHMREALTIME", "FRED", "Real-time Sahm rule indicator (monthly)", "percentage points", -2.0, 12.0, "Percentage Points"),
    SeriesSpec("DEXUSAL", "FRED", "USD per AUD (daily)", "USD per AUD", 0.4, 1.6, "U.S. Dollars to One Australian Dollar"),
    # Regional Fed manufacturing surveys: diffusion index = % reporting increase - % reporting
    # decrease, so it is bounded by construction to [-100, 100]; 0 (not 50) is the dividing line.
    SeriesSpec("NOCDFSA066MSFRBPHI", "FRED", "Philadelphia Fed manufacturing: current new orders, diffusion index, SA (monthly)",
               "diffusion index", -100.0, 100.0, "Index"),
    SeriesSpec("NOCDISA066MSFRBNY", "FRED", "NY Fed Empire State manufacturing: current new orders, diffusion index, SA (monthly)",
               "diffusion index", -100.0, 100.0, "Index"),
]

_OECD = [
    SeriesSpec("OECD_CLI_USA", "OECD", "OECD CLI, amplitude adjusted - United States", "index (long-term avg = 100)", 80.0, 120.0, source_key="USA", oecd_measure="LI"),
    SeriesSpec("OECD_CLI_CHN", "OECD", "OECD CLI, amplitude adjusted - China", "index (long-term avg = 100)", 80.0, 120.0, source_key="CHN", oecd_measure="LI"),
    SeriesSpec("OECD_CLI_G7", "OECD", "OECD CLI, amplitude adjusted - G7", "index (long-term avg = 100)", 80.0, 120.0, source_key="G7", oecd_measure="LI"),
    # Composite business confidence, amplitude adjusted, OECD harmonised (same dataflow as the CLI).
    # Same normalisation as the CLI (long-term average 100), so the same sanity band applies.
    SeriesSpec("OECD_BCI_CHN", "OECD", "OECD composite business confidence (BCICP), amplitude adjusted - China",
               "index (long-term avg = 100)", 80.0, 120.0, source_key="CHN", oecd_measure="BCICP"),
    # OECD total is not available in DSD_STES@DF_CLI 4.1 (checked 2026-12-09); removed by user decision.
]

_YAHOO = [
    # Yahoo history starts 1928; the 1932 low was 4.40, so the floor is 1, not 10.
    SeriesSpec("^GSPC", "YAHOO", "S&P 500 index close", "index points", 1.0, 20_000.0, price_field="Close"),
    SeriesSpec("^VIX", "YAHOO", "CBOE VIX close", "index points (vol %)", 5.0, 100.0, price_field="Close"),
    SeriesSpec("GC=F", "YAHOO", "Gold front-month futures close", "USD per troy oz", 100.0, 20_000.0, price_field="Close"),
    SeriesSpec("HG=F", "YAHOO", "Copper front-month futures close", "USD per lb", 0.3, 20.0, price_field="Close"),
    SeriesSpec("DX-Y.NYB", "YAHOO", "US Dollar Index close", "index points", 50.0, 200.0, price_field="Close"),
    # Dividend-adjusted (total-return) prices: early history is scaled down by reinvested
    # distributions, so the floor is well below the ETFs' nominal trading range.
    SeriesSpec("HYG_ADJ", "YAHOO", "iShares iBoxx HY corporate bond ETF, dividend-adjusted close", "USD (adjusted)",
               5.0, 200.0, source_key="HYG", price_field="Adj Close"),
    SeriesSpec("IEF_ADJ", "YAHOO", "iShares 7-10Y Treasury ETF, dividend-adjusted close", "USD (adjusted)",
               10.0, 200.0, source_key="IEF", price_field="Adj Close"),
]

# Federal Reserve Board: Gilchrist-Zakrajsek credit spread and excess bond premium (FEDS Notes CSV).
# The source does not state units. Observed 1973-01..2026-10: gz_spread 0.56..7.84, ebp -1.07..3.42,
# est_prob 0.014..0.9997 -> spreads are in percentage points (basis points would be 56..784) and the
# recession probability is a fraction in [0, 1]. Bounds: spread must be positive; EBP allowed
# roughly double its observed extremes; probability bounded by definition.
_FRB = [
    SeriesSpec("GZ_SPREAD", "FRB", "Gilchrist-Zakrajsek corporate credit spread (monthly)", "percentage points (inferred)",
               0.0, 15.0, source_key="gz_spread"),
    SeriesSpec("EBP", "FRB", "Excess bond premium (monthly)", "percentage points (inferred)",
               -5.0, 10.0, source_key="ebp"),
    SeriesSpec("EBP_RECESSION_PROB", "FRB", "Model-implied probability of US recession in the next 12 months (EBP model)",
               "probability, fraction 0-1 (inferred)", 0.0, 1.0, source_key="est_prob"),
]

# Taiwan MOEA export orders (外銷訂單), nominal USD millions. Observed 1984-01..2026-10:
# 2,279..123,820 (max 2026-10). Lower bound well below the 1984 level; upper bound ~3x the record.
_MOEA = [
    SeriesSpec("TW_EXPORT_ORDERS", "MOEA", "Taiwan export orders, total (monthly, nominal)", "百萬美元",
               500.0, 400000.0, source_key="外銷訂單金額"),
]

# Taiwan NDC business-cycle monitoring indicator. The composite score sums 9 components scored
# 1..5 each, so it is bounded by construction to [9, 45] (observed 1984-01..2026-10: 9..42).
# The light is stored as a numeric code 藍=1, 黃藍=2, 綠=3, 黃紅=4, 紅=5.
_NDC = [
    SeriesSpec("NDC_SIGNAL_SCORE", "NDC", "Taiwan NDC monitoring indicator, composite score (monthly)", "score (9 components x 1-5)",
               9.0, 45.0, source_key="景氣對策信號綜合分數"),
    SeriesSpec("NDC_SIGNAL_LIGHT", "NDC", "Taiwan NDC monitoring indicator light, coded 藍=1 黃藍=2 綠=3 黃紅=4 紅=5 (monthly)",
               "code 1-5", 1.0, 5.0, source_key="景氣對策信號"),
]

_TW_SPECS = [*_MOEA, *_NDC]

# World Bank Pink Sheet, monthly averages in nominal USD. Columns are found by header name;
# expected_source_units is the units row text under that header. Observed 1960-01..2026-11:
# Copper 607..14,508 $/mt, Gold 35..5,020 $/troy oz. Bounds leave room on both sides
# (gold was fixed at $35 under Bretton Woods, so the floor sits below that).
_WB = [
    SeriesSpec("WB_COPPER", "WB", "Copper, LME grade A, monthly average (World Bank Pink Sheet)", "$/mt",
               200.0, 50000.0, "($/mt)", source_key="Copper"),
    SeriesSpec("WB_GOLD", "WB", "Gold, monthly average (World Bank Pink Sheet)", "$/troy oz",
               20.0, 20000.0, "($/troy oz)", source_key="Gold"),
]

ALL_SPECS: dict[str, SeriesSpec] = {s.series_id: s for s in (*_FRED, *_OECD, *_YAHOO, *_FRB, *_TW_SPECS, *_WB)}


def specs_for(source: str) -> list[SeriesSpec]:
    return [s for s in ALL_SPECS.values() if s.source == source]
