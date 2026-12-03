"""events1 tests reuse the offline harness of tests/ha (HA stubs) and the t-e2e loopback guard."""
from tests.ha.conftest import *  # noqa: F401,F403
from tests.te2e.conftest import _loopback_only  # noqa: F401  (sockets may only reach loopback)
