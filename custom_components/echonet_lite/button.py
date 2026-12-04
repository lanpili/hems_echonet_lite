"""Button platform for the HEMS Echonet Lite integration."""

from dataclasses import dataclass
from typing import override

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from pyhems import EntityDefinition

from .const import DOMAIN
from .discovery import DiscoveryError
from .entity import (
    EchonetLiteDescribedEntity,
    EchonetLiteEntityDescription,
    _get_or_build_device_info,
    build_platform_descriptions,
    setup_common_platform,
)
from .prop import EnumProp
from .runtime import EchonetLiteConfigEntry

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class EchonetLiteButtonEntityDescription(
    ButtonEntityDescription, EchonetLiteEntityDescription
):
    """Entity description that also stores EPC metadata."""

    prop: EnumProp
    press_value: str

    @classmethod
    @override
    def build_from_entity_def(
        cls,
        class_code: int,
        entity_def: EntityDefinition,
    ) -> EchonetLiteButtonEntityDescription:
        """Construct a button description from an EntityDefinition.

        Raises:
            ValueError: If entity has no enum values (unsupported for button)
        """
        if not entity_def.enum_values:
            raise ValueError(
                f"Button entity requires enum values, but {entity_def.id} has none"
            )
        prop = EnumProp.from_entity_def(entity_def)
        return cls(
            key=f"{entity_def.epc:02x}",
            prop=prop,
            # Use the converted key so it matches the codec of ``prop``.
            press_value=prop.options[0],
            **cls._common_kwargs(entity_def),
        )


_DESCRIPTIONS: dict[int, list[EchonetLiteButtonEntityDescription]] = (
    build_platform_descriptions(Platform.BUTTON, EchonetLiteButtonEntityDescription)
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: EchonetLiteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up ECHONET Lite buttons from a config entry."""
    setup_common_platform(
        entry,
        async_add_entities,
        Platform.BUTTON.value,
        _DESCRIPTIONS,
        EchonetLiteButton,
    )
    coordinator = entry.runtime_data.coordinator
    added: set[str] = set()

    @callback
    def add_reconnect_buttons() -> None:
        devices = {
            key: _get_or_build_device_info(coordinator, node)
            for key, node in coordinator.data.items()
        }
        for device in dr.async_entries_for_config_entry(
            dr.async_get(_hass), entry.entry_id
        ):
            for domain, key in device.identifiers:
                if domain == DOMAIN:
                    devices.setdefault(key, DeviceInfo(identifiers={(DOMAIN, key)}))
        new = [
            ReconnectButton(entry, key, devices[key]) for key in devices.keys() - added
        ]
        added.update(devices)
        if new:
            async_add_entities(new)

    entry.async_on_unload(coordinator.async_add_listener(add_reconnect_buttons))
    add_reconnect_buttons()


class EchonetLiteButton(
    EchonetLiteDescribedEntity[EchonetLiteButtonEntityDescription], ButtonEntity
):
    """Representation of a write-only ECHONET Lite property as a button.

    Button entities are used for write-only properties that represent one-shot
    commands (e.g., reset operations). The button press sends a predefined EDT
    value via ECHONET Lite SetC command.
    """

    @override
    async def async_press(self) -> None:
        """Send the button press command via the pyhems runtime client."""
        await self._send_prop(self.description.prop, self.description.press_value)


class ReconnectButton(ButtonEntity):
    """Allow a reconnect when the normal entities are unavailable."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_translation_key = "reconnect"

    def __init__(
        self, entry: EchonetLiteConfigEntry, device_key: str, device_info: DeviceInfo
    ) -> None:
        self._recovery = entry.runtime_data.recovery
        self._device_key = device_key
        self._attr_device_info = device_info
        self._attr_unique_id = f"{device_key}-reconnect"

    @override
    async def async_press(self) -> None:
        try:
            await self._recovery.async_reconnect(self._device_key)
        except DiscoveryError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=err.reason,
            ) from err
