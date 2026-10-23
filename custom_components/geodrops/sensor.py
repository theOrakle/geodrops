"""Sensor platform for geodrops."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfTime
from homeassistant.helpers.entity import EntityCategory

from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import GeoDropsConfigEntry, GeoDropsDataUpdateCoordinator
from .entity import GeoDropsEntity
from .enrich import STATUS_OPTIONS

# These fields use -1 as GeoDrops' own "not yet available" sentinel rather
# than SQL NULL (confirmed against a live, freshly-registered device: qcn*
# and moistureIndex all came back as literal -1 while other not-yet-computed
# fields like moisturePct came back as NULL/None). We treat -1 as unknown
# rather than guess at quality thresholds we haven't confirmed against
# mature device data.
_NEGATIVE_ONE_SENTINEL_KEYS = {"qcn", "qcnDepth1", "qcnDepth2", "qcnDepth3", "moistureIndex"}

SENSOR_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        # GeoDrops' single headline moisture number for the probe - their
        # algorithm's representative value across the three depths. The
        # per-depth breakdown below is disabled by default.
        key="moisturePct",
        name="Moisture",
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
    ),
    SensorEntityDescription(
        # NOT a percentage despite the name: live sampling across devices
        # shows this only ever takes integer values -1 (unavailable) through
        # 5 - a small ordinal dryness/quality score, not device_class=MOISTURE.
        key="moistureIndex",
        name="Moisture Index",
        icon="mdi:gauge",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="temperatureCSurface",
        name="Soil Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    # --- Per-depth breakdown: disabled by default; enable per-device if you
    # want the moisture/temperature profile down the probe ---
    SensorEntityDescription(
        key="moisturePctDepth1",
        name="Moisture Depth 1",
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="moisturePctDepth2",
        name="Moisture Depth 2",
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="moisturePctDepth3",
        name="Moisture Depth 3",
        device_class=SensorDeviceClass.MOISTURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="temperatureCDepth1",
        name="Soil Temp Depth 1",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="temperatureCDepth2",
        name="Soil Temp Depth 2",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="temperatureCDepth3",
        name="Soil Temp Depth 3",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="miscBattPercent",
        name="Battery",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="miscSensorSyncDelayHour",
        name="Data Age",
        icon="mdi:clock-outline",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.HOURS,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="avg7dSunExposureHourPerDay",
        name="Avg 7-Day Sun Exposure",
        icon="mdi:white-balance-sunny",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTime.HOURS,
    ),
    SensorEntityDescription(
        key="date",
        name="Last Reading",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        # Also set as DeviceInfo.serial_number (shows on the device details
        # page), but that's easy to miss - this makes the serial visible in
        # the entity list too, so the physical device stays identifiable
        # after the HA device gets renamed.
        key="mfgSn",
        name="Serial Number",
        icon="mdi:identifier",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    # --- Derived fields (see enrich.py for how these are computed) ---
    SensorEntityDescription(
        # Priority-ranked overall status derived from GeoDrops' own
        # `nextAction` maintenance codes - see enrich.py for the mapping.
        key="status",
        name="Status",
        device_class=SensorDeviceClass.ENUM,
        options=list(STATUS_OPTIONS),
        icon="mdi:information-outline",
        translation_key="geodrops_status",
    ),
    SensorEntityDescription(
        # Which depth(s) GeoDrops' own low-moisture flag applies to right
        # now (their threshold, not one we compute ourselves).
        key="lowMoistureDepths",
        name="Low Moisture Depths",
        icon="mdi:water-alert-outline",
    ),
    SensorEntityDescription(
        # depth1 minus depth3: positive means drier near the surface,
        # negative means drier at depth. Diagnostic, off by default.
        key="moistureDepthTrend",
        name="Moisture Depth Trend",
        icon="mdi:swap-vertical",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    # --- Diagnostic extras, off by default; enable per-device if useful ---
    SensorEntityDescription(
        key="qcn",
        name="Sensor Quality (raw)",
        icon="mdi:quality-high",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="qcnDepth1",
        name="Quality Depth 1 (raw)",
        icon="mdi:quality-high",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="qcnDepth2",
        name="Quality Depth 2 (raw)",
        icon="mdi:quality-high",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="qcnDepth3",
        name="Quality Depth 3 (raw)",
        icon="mdi:quality-high",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="deviceRssiDbM",
        name="Signal Strength",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement="dBm",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="irrConfidencePct",
        name="Irrigation Confidence",
        icon="mdi:sprinkler-variant",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="nextAction",
        name="Next Action",
        icon="mdi:information-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GeoDropsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    coordinator = entry.runtime_data
    async_add_entities(
        GeoDropsSensor(
            coordinator=coordinator,
            entity_description=entity_description,
            serial=serial,
        )
        for entity_description in SENSOR_DESCRIPTIONS
        for serial in coordinator.serials
    )


class GeoDropsSensor(GeoDropsEntity, SensorEntity):
    """geodrops sensor class."""

    def __init__(
        self,
        coordinator: GeoDropsDataUpdateCoordinator,
        entity_description: SensorEntityDescription,
        serial: str,
    ) -> None:
        """Initialize the sensor class."""
        super().__init__(coordinator, entity_description, serial)

    @property
    def available(self) -> bool:
        """The serial is known from config, so that sensor never depends on GeoDrops' data."""
        if self.entity_description.key == "mfgSn":
            return True
        return super().available

    @property
    def native_value(self):
        """Return the sensor value."""
        key = self.entity_description.key
        if key == "mfgSn":
            return self.serial
        value = (self.coordinator.data or {}).get(self.serial, {}).get(key)
        if key in _NEGATIVE_ONE_SENTINEL_KEYS and value == -1:
            return None
        return value
