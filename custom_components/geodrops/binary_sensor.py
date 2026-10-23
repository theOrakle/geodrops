"""Binary sensor platform for geodrops."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import GeoDropsConfigEntry, GeoDropsDataUpdateCoordinator
from .entity import GeoDropsEntity

BINARY_SENSOR_DESCRIPTIONS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key="isRaining",
        name="Raining",
        icon="mdi:weather-rainy",
    ),
    BinarySensorEntityDescription(
        # True while this spot's moisture index has latched dry (see the
        # dry/wet thresholds in options), the reading is trustworthy, and
        # it isn't raining - i.e. this spot is voting for irrigation.
        # Computed in coordinator._apply_irrigation_decision().
        key="needsWater",
        name="Needs Water",
        icon="mdi:water-alert",
    ),
    BinarySensorEntityDescription(
        key="miscIsBattPoorQuality",
        name="Battery Poor Quality",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    # --- Derived from GeoDrops' `nextAction` codes, see enrich.py ---
    BinarySensorEntityDescription(
        # ATT_DW_NEW - the app's "Action Required: Learn Max Moisture". Moisture
        # stays Unknown until the max-moisture (deep water) test is run in the
        # GeoDrops app, so this is a real to-do, not a passive state. Kept a
        # primary (non-diagnostic) PROBLEM entity so it shows on the device
        # page and can drive a notification.
        key="maxMoistureRequired",
        name="Max Moisture Required",
        icon="mdi:water-plus",
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    BinarySensorEntityDescription(
        # True while ATT_SS_NEW/ATT_DW_NEW/MEM_T_LRN are active - explains
        # why moisture briefly reads Unknown rather than looking like a
        # fault.
        key="calibrating",
        name="Calibrating",
        icon="mdi:progress-clock",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BinarySensorEntityDescription(
        key="wickRenewalNeeded",
        name="Wick Renewal Needed",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    BinarySensorEntityDescription(
        key="maintenanceRequired",
        name="Maintenance Required",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GeoDropsConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the binary_sensor platform."""
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [
        GeoDropsBinarySensor(
            coordinator=coordinator,
            entity_description=entity_description,
            serial=serial,
        )
        for entity_description in BINARY_SENSOR_DESCRIPTIONS
        for serial in coordinator.serials
    ]
    # One hub-level rollup that ORs every spot's vote together - this is the
    # entity an OpenSprinkler automation keys on.
    entities.append(GeoDropsIrrigationNeeded(coordinator, entry.entry_id))
    async_add_entities(entities)


class GeoDropsBinarySensor(GeoDropsEntity, BinarySensorEntity):
    """geodrops binary_sensor class."""

    def __init__(
        self,
        coordinator: GeoDropsDataUpdateCoordinator,
        entity_description: BinarySensorEntityDescription,
        serial: str,
    ) -> None:
        """Initialize the binary_sensor class."""
        super().__init__(coordinator, entity_description, serial)

    @property
    def is_on(self) -> bool:
        """Return true if the binary_sensor is on."""
        return bool(self.coordinator.data.get(self.serial, {}).get(self.entity_description.key))


class GeoDropsIrrigationNeeded(CoordinatorEntity, BinarySensorEntity):
    """Fleet-wide 'some zone needs water' rollup.

    Not tied to a single physical device - it lives on a synthetic hub
    device so an automation has one stable entity to trigger OpenSprinkler
    from. State and reasoning are computed in
    GeoDropsDataUpdateCoordinator._apply_irrigation_decision().
    """

    _attr_has_entity_name = True
    _attr_name = "Irrigation Needed"
    _attr_icon = "mdi:sprinkler"

    def __init__(
        self,
        coordinator: GeoDropsDataUpdateCoordinator,
        entry_id: str,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_{entry_id}_irrigation_needed"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_irrigation")},
            name="GeoDrops",
            manufacturer="GeoDrops",
            model="Irrigation decision",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        """Unavailable, not off, when no spot has a trustworthy reading to vote with."""
        return super().available and bool(self.coordinator.irrigation.get("available"))

    @property
    def is_on(self) -> bool:
        """True when at least one spot with a valid reading is dry and dry-weather."""
        return bool(self.coordinator.irrigation.get("needed"))

    @property
    def extra_state_attributes(self) -> dict:
        """Expose which spots are driving (or blocking) the decision."""
        summary = self.coordinator.irrigation
        return {
            "dry_serials": summary.get("dry_serials", []),
            "dry_but_raining_serials": summary.get("dry_but_raining_serials", []),
            "not_reporting_serials": summary.get("not_reporting_serials", []),
            "evaluated_serials": summary.get("evaluated_serials", []),
            "dry_index_threshold": summary.get("dry_index"),
            "wet_index_threshold": summary.get("wet_index"),
        }
