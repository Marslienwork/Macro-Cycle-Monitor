"""Per-series metadata used for unit and plausible-range checks.

Ranges are sanity bounds wide enough to cover every historical extreme
(e.g. 1980s rates, 2008 spreads, 2020 jobless claims). A value outside the
range almost always means a unit / scaling / parsing error, not a real move.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SeriesSpec:
    series_id: str
    source: str  # "FRED" | "OECD" | "YAHOO"
    description: str
    unit: str  # human-readable unit we expect the value to be in
    min_value: float
    max_value: float
    expected_source_units: str | None = None  # FRED metadata "units" string, checked verbatim
    source_key: str | None = None  # identifier at the source when it differs from series_id
    price_field: str | None = None  # YAHOO only: "Close" or "Adj Close"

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
    SeriesSpec("INDPRO", "FRED", "Industrial production index (monthly)", "index 2017=100", 0.0, 200.0, "Index 2017=100"),
    SeriesSpec("PAYEMS", "FRED", "Nonfarm payrolls (monthly)", "thousands of persons", 20_000.0, 250_000.0, "Thousands of Persons"),
    SeriesSpec("SAHMREALTIME", "FRED", "Real-time Sahm rule indicator (monthly)", "percentage points", -2.0, 12.0, "Percentage Points"),
    SeriesSpec("DEXUSAL", "FRED", "USD per AUD (daily)", "USD per AUD", 0.4, 1.6, "U.S. Dollars to One Australian Dollar"),
]

_OECD = [
    SeriesSpec("OECD_CLI_USA", "OECD", "OECD CLI, amplitude adjusted - United States", "index (long-term avg = 100)", 80.0, 120.0, source_key="USA"),
    SeriesSpec("OECD_CLI_CHN", "OECD", "OECD CLI, amplitude adjusted - China", "index (long-term avg = 100)", 80.0, 120.0, source_key="CHN"),
    SeriesSpec("OECD_CLI_G7", "OECD", "OECD CLI, amplitude adjusted - G7", "index (long-term avg = 100)", 80.0, 120.0, source_key="G7"),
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

ALL_SPECS: dict[str, SeriesSpec] = {s.series_id: s for s in (*_FRED, *_OECD, *_YAHOO)}


def specs_for(source: str) -> list[SeriesSpec]:
    return [s for s in ALL_SPECS.values() if s.source == source]
