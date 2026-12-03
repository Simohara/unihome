"""tests/dedup2 reuses the Home Assistant stubs and the offline hass fixture of tests/rev4."""
from tests.rev4.conftest import hass  # noqa: F401  (HA stubs on sys.path + the offline hass fixture)
