"""User-editable source settings (no secrets here; keys belong in .env).

WORLD_BANK_MONTHLY_XLSX_URL
    Optional manual override for the World Bank Pink Sheet monthly file
    (CMO-Historical-Data-Monthly.xlsx). Leave as None to resolve the latest link from the
    World Bank commodity-markets page on every run. When set, this URL is used instead of
    the page, and the run log says so.
"""

from __future__ import annotations

WORLD_BANK_MONTHLY_XLSX_URL: str | None = None
