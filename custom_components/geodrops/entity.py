"""GeoDropsEntity class."""
from __future__ import annotations

from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GeoDropsDataUpdateCoordinator


class GeoDropsEntity(CoordinatorEntity):
    """GeoDropsEntity class."""

    def __init__(
        self,
        coordinator: GeoDropsDataUpdateCoordinator,
        entity_description,
        serial: str,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        device_data = coordinator.data.get(serial, {})
        self.serial = serial
        self._attr_unique_id = f"{DOMAIN}_{serial}_{entity_description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=f"GeoDrops {serial}",
            model=str(v) if (v := device_data.get("mfgPn")) is not None else "GeoDrops Sensor",
            manufacturer="GeoDrops",
            # Shows on the device details page independent of the friendly
            # name, so the physical device is still identifiable after a
            # rename.
            serial_number=serial,
        )
