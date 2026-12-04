"""Select platform: writable value-list props."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity

from ._platform_helpers import lookup_role_method, make_platform_setup
from .entity import UniHomeEntity


class UniHomeSelect(UniHomeEntity, SelectEntity):
    async_select_option = lookup_role_method("value", "option", use_labels=True)

    @property
    def options(self) -> list[str]:
        return [d for _, d in self.labels()]

    @property
    def current_option(self) -> str | None:
        v = self.pv()
        return None if v is None else self.label_of("value", v)


async_setup_entry = make_platform_setup("select", UniHomeSelect, esphome=True)
