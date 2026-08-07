"""Binary sensor platform for geodrops."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.helpers.entity import EntityCategory

from .const import DOMAIN
from .coordinator import GeoDropsDataUpdateCoordinator
from .entity import GeoDropsEntity

BINARY_SENSOR_DESCRIPTIONS: tuple[BinarySensorEntityDescription, ...] = (
    BinarySensorEntityDescription(
        key="isRaining",
        name="Raining",
        icon="mdi:weather-rainy",
    ),
    BinarySensorEntityDescription(
        key="miscIsBattPoorQuality",
        name="Battery Poor Quality",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(hass, entry, async_add_devices):
    """Set up the binary_sensor platform."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_devices(
        GeoDropsBinarySensor(
            coordinator=coordinator,
            entity_description=entity_description,
            serial=serial,
        )
        for entity_description in BINARY_SENSOR_DESCRIPTIONS
        for serial in coordinator.data
    )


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
        self.entity_description = entity_description
        self.serial = serial

    @property
    def is_on(self) -> bool:
        """Return true if the binary_sensor is on."""
        return bool(self.coordinator.data.get(self.serial, {}).get(self.entity_description.key))
