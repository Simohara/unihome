"""The real Mijia Root must be treated as a CA even when cryptography refuses to parse it."""
from __future__ import annotations

import hashlib
import ssl

from unihome.account_providers import MIJIA_ROOT_DER_SHA256
from unihome.transports.central_mips import CertBundle
from unihome.transports.central_mips.certs import build_ssl_context_with_pin, is_ca_cert

from .fakes import Pki

# Public Xiaomi root shipped with XiaoMi/ha_xiaomi_home (cert/mihome_ca.cert). Its signature
# AlgorithmIdentifier carries an explicit NULL parameter, which recent cryptography rejects
# ("ExtraData" at TbsCertificate::signature_alg) while OpenSSL accepts it.
MIJIA_ROOT_PEM = b"""-----BEGIN CERTIFICATE-----
MIIBazCCAQ+gAwIBAgIEA/UKYDAMBggqhkjOPQQDAgUAMCIxEzARBgNVBAoTCk1p
amlhIFJvb3QxCzAJBgNVBAYTAkNOMCAXDTE2MTEyMzAxMzk0NVoYDzIwNjYxMTEx
MDEzOTQ1WjAiMRMwEQYDVQQKEwpNaWppYSBSb290MQswCQYDVQQGEwJDTjBZMBMG
ByqGSM49AgEGCCqGSM49AwEHA0IABL71iwLa4//4VBqgRI+6xE23xpovqPCxtv96
2VHbZij61/Ag6jmi7oZ/3Xg/3C+whglcwoUEE6KALGJ9vccV9PmjLzAtMAwGA1Ud
EwQFMAMBAf8wHQYDVR0OBBYEFJa3onw5sblmM6n40QmyAGDI5sURMAwGCCqGSM49
BAMCBQADSAAwRQIgchciK9h6tZmfrP8Ka6KziQ4Lv3hKfrHtAZXMHPda4IYCIQCG
az93ggFcbrG9u2wixjx1HKW4DUA5NXZG0wWQTpJTbQ==
-----END CERTIFICATE-----
"""


def test_fixture_is_the_pinned_mijia_root() -> None:
    der = ssl.PEM_cert_to_DER_cert(MIJIA_ROOT_PEM.decode("ascii"))
    assert hashlib.sha256(der).hexdigest() == MIJIA_ROOT_DER_SHA256


def test_mijia_root_is_a_ca() -> None:
    assert is_ca_cert(MIJIA_ROOT_PEM) is True


def test_mijia_root_bundle_verifies_the_chain_instead_of_pinning_the_root() -> None:
    client = Pki().client_bundle()
    bundle = CertBundle(ca_pem=MIJIA_ROOT_PEM, cert_pem=client.cert_pem, key_pem=client.key_pem)
    ctx, pin = build_ssl_context_with_pin(bundle)
    # Before the fix the root was taken for a TOFU leaf: CERT_NONE plus a pin of the root's
    # own fingerprint, which no hub leaf can ever match (SSLCertVerificationError on every connect).
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert pin is None


def test_garbage_is_not_a_ca() -> None:
    assert is_ca_cert(b"-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n") is False
