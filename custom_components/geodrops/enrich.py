"""Derive richer status fields from GeoDrops' raw `nextAction` code string.

`nextAction` is a comma-delimited set of maintenance/status codes (e.g.
"DW_M_LOW12,CHK_M_HWR,"). Meanings below were reverse-engineered by
correlating each code against `qcn`/`moistureIndex` across the live fleet
table (see geodrops-prod.db_public.p_sensor_unified) rather than guessed:

- ATT_DW_NEW: the GeoDrops app shows this as "Max Moisture Required /
  Action Required: Learn Max Moisture" (confirmed against a screenshot
  cross-checked with live rows, 2026-09-18). It does NOT clear on its own -
  moisture stays NULL / qcn -1 until the user runs the max-moisture (deep
  water) test, so it is surfaced as a warning, not a passive state.
- ATT_SS_NEW: new-sensor state, also 100% correlated with qcn == -1 and
  moisturePct == NULL. Believed to need a user step too (a soil reset) but
  not yet confirmed against the app, so it is still reported as calibrating.
- MEM_T_LRN: temperature learning/calibration phase. Also correlated with
  qcn == -1.
- DW_RENEW: dry-wick component flagged for physical replacement. Data
  keeps flowing (qcn ~1) but degraded.
- CHK_M_HWR / CHK_T_HWR / NULL_HWR: hardware check requested.
- ERR_LOSS / ERR_NULL: hardware error (rare).
- DW_M_LOW<digits>: GeoDrops' per-depth "this depth reads lower than
  expected" flag. NOTE it is *not* a root-zone dryness signal - across the
  fleet it fires on ~11% of readings that are still at moistureIndex 4
  (~88% moisture), and often just means one depth has drifted below the
  others. The irrigation decision keys on `moistureIndex`, not this. We
  still surface which depths it names for context.
- LAX_M_EVA<digits>: informational evaporation-lag note, not actionable.
"""
from __future__ import annotations

_MAX_MOISTURE_CODES = {"ATT_DW_NEW"}
_CALIBRATING_CODES = {"ATT_SS_NEW", "ATT_DW_NEW", "MEM_T_LRN"}
_RENEW_CODES = {"DW_RENEW"}
_HARDWARE_CODES = {"CHK_M_HWR", "CHK_T_HWR", "NULL_HWR"}
_ERROR_CODES = {"ERR_LOSS", "ERR_NULL"}
_LOW_MOISTURE_PREFIX = "DW_M_LOW"

STATUS_OPTIONS = (
    "ok",
    "low_moisture",
    "calibrating",
    "max_moisture_required",
    "wick_renewal_needed",
    "hardware_check",
    "error",
)


def _parse_codes(raw_next_action: str | None) -> set[str]:
    if not raw_next_action:
        return set()
    return {code for code in raw_next_action.split(",") if code}


def _low_moisture_depths(codes: set[str]) -> list[int]:
    depths: set[int] = set()
    for code in codes:
        if code.startswith(_LOW_MOISTURE_PREFIX):
            depths.update(int(digit) for digit in code[len(_LOW_MOISTURE_PREFIX):])
    return sorted(depths)


def enrich_device_data(row: dict) -> dict:
    """Return a copy of a device's raw BigQuery row with derived fields added."""
    codes = _parse_codes(row.get("nextAction"))
    low_depths = _low_moisture_depths(codes)

    if codes & _ERROR_CODES:
        status = "error"
    elif codes & _HARDWARE_CODES:
        status = "hardware_check"
    elif codes & _RENEW_CODES:
        status = "wick_renewal_needed"
    elif codes & _MAX_MOISTURE_CODES:
        status = "max_moisture_required"
    elif codes & _CALIBRATING_CODES:
        status = "calibrating"
    elif low_depths:
        status = "low_moisture"
    else:
        status = "ok"

    depth1 = row.get("moisturePctDepth1")
    depth3 = row.get("moisturePctDepth3")
    depth_trend = depth1 - depth3 if depth1 is not None and depth3 is not None else None

    # A reading we'd trust to drive irrigation: not mid-calibration, not
    # faulted, GeoDrops' quality score says the value is real (qcn <= 0 <=>
    # moisturePct/moistureIndex are NULL/-1 fleet-wide), and we actually have
    # a moistureIndex to test.
    idx = row.get("moistureIndex")
    reading_valid = (
        status not in ("calibrating", "max_moisture_required", "error", "hardware_check")
        and isinstance(row.get("qcn"), int)
        and row["qcn"] >= 1
        and isinstance(idx, int)
        and idx >= 0
    )

    enriched = dict(row)
    enriched["status"] = status
    enriched["lowMoistureDepths"] = ", ".join(str(d) for d in low_depths) if low_depths else "None"
    enriched["calibrating"] = bool(codes & _CALIBRATING_CODES)
    enriched["maxMoistureRequired"] = bool(codes & _MAX_MOISTURE_CODES)
    enriched["wickRenewalNeeded"] = bool(codes & _RENEW_CODES)
    enriched["maintenanceRequired"] = bool(codes & (_HARDWARE_CODES | _ERROR_CODES))
    enriched["moistureDepthTrend"] = depth_trend
    enriched["readingValid"] = reading_valid
    # isDry / needsWater are filled in by the coordinator, which owns the
    # hysteresis latch and the configured thresholds.
    enriched["isDry"] = None
    enriched["needsWater"] = False
    return enriched


def resolve_dry_latch(
    moisture_index: object,
    previous: bool,
    dry_index: int,
    wet_index: int,
) -> bool:
    """Hysteresis: is this spot currently on the 'dry' side of the band?

    Latches True at/below `dry_index`, clears only at/above `wet_index`, and
    holds its previous value both in the dead band between them and whenever
    the index is missing (-1 / None during a calibration blip).
    """
    if not isinstance(moisture_index, int) or moisture_index < 0:
        return previous
    if moisture_index <= dry_index:
        return True
    if moisture_index >= wet_index:
        return False
    return previous
