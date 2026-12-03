"""Throwaway self-signed test certificates (fake, generated per run)."""
import datetime

from tests.helpers import self_signed as _self_signed


def self_signed(cn="test-hub"):
    return _self_signed(cn, valid_for=datetime.timedelta(days=2), valid_before=datetime.timedelta(days=1),
                        serial=None, ca=True)
