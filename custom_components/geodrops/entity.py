"""GeoDropsEntity class."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GeoDropsDataUpdateCoordinator


class GeoDropsEntity(CoordinatorEntity[GeoDropsDataUpdateCoordinator]):
    """Base class for GeoDrops entities (one device per sensor serial)."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: GeoDropsDataUpdateCoordinator,
        entity_description: EntityDescription,
        serial: str,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        device_data = (coordinator.data or {}).get(serial, {})
        self.entity_description = entity_description
        self.serial = serial
        self._attr_unique_id = f"{DOMAIN}_{serial}_{entity_description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=f"GeoDrops {serial}",
            manufacturer="GeoDrops",
            # Shows on the device details page independent of the friendly
            # name, so the physical device is still identifiable after a
            # rename.
            serial_number=serial,
        )
        # Entities are created from the configured serials even when GeoDrops
        # has no data yet, so only set the model when we actually know it;
        # leaving it out keeps whatever the device registry already has.
        if (model := device_data.get("mfgPn")) is not None:
            self._attr_device_info["model"] = str(model)

    @property
    def available(self) -> bool:
        """Unavailable (not merely Unknown) while GeoDrops has no row for this spot."""
        return super().available and self.serial in (self.coordinator.data or {})
