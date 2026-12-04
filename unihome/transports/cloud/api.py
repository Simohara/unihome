"""Cloud API surface shared by the OAuth2 and legacy (RC4) clients.

Subclasses implement :meth:`CloudApi._call` (one authenticated JSON request
returning the decoded body). Everything MIoT-specific lives here once.
"""
from __future__ import annotations

import abc
import re
import time
from collections.abc import Iterable
from typing import Any

from unihome.core.types import ActionCall, DeviceInfo, PropKey, PropValue, TransportKind
from unihome.transports.base import DEVICE_OFFLINE_CODES, DeviceOffline, TransportError

# MIoT code used when the cloud answers but leaves a requested prop out.
CODE_NO_RESULT = -1
# MIoT spec profile suffix for BLE Mesh devices (e.g. :0000C801, :0000C802).
_MESH_URN_RE = re.compile(r":0000[cC]8[0-9a-fA-F]{2}$")
_PID_PROTOCOLS = {"6": "ble", "16": "mesh", "17": "mesh", "3": "zigbee", "0": "wifi"}


class CloudError(TransportError):
    def __init__(self, msg: str, *, code: int | None = None, status: int | None = None) -> None:
        super().__init__(msg)
        self.code = code
        self.status = status


class CloudDeviceOffline(CloudError, DeviceOffline):
    """The cloud answered that the device is offline (see ``DEVICE_OFFLINE_CODES``)."""

    def __init__(self, msg: str, *, code: int | None = None, status: int | None = None) -> None:
        CloudError.__init__(self, msg, code=code, status=status)


class AuthError(CloudError):
    """Credentials missing, expired beyond refresh, or rejected. Needs the user."""


class TwoFactorRequired(AuthError):
    def __init__(self, url: str) -> None:
        super().__init__("account login needs 2-step verification in a browser")
        self.url = url  # verification page the user must open


def _result(body: Any, what: str) -> Any:
    if not isinstance(body, dict):
        raise CloudError(f"{what}: unexpected reply type {type(body).__name__}")
    code = body.get("code", 0)
    if code not in (0, None):
        # JSON may carry any type here: only an int code can be an offline code
        if type(code) is int and code in DEVICE_OFFLINE_CODES:
            raise CloudDeviceOffline(f"{what}: device offline (cloud code {code})", code=code)
        raise CloudError(f"{what}: cloud code {code} {body.get('message', '')}".strip(), code=code)
    return body.get("result")


# what int() raises on a JSON value: missing key, null/list/dict, "abc"/NaN, +-Infinity
_BAD_ROW = (KeyError, TypeError, ValueError, OverflowError)


def _rows(res: Any) -> list[dict[str, Any]]:
    """The object entries of a JSON list result; any other shape gives ``[]``."""
    return [r for r in res if isinstance(r, dict)] if isinstance(res, list) else []


def _str_list(v: Any) -> list[str]:
    return [str(x) for x in v] if isinstance(v, list) else []


def device_rows(res: Any, what: str) -> list[dict[str, Any]]:
    """Device entries of a device-list result (``{"list": [...]}``)."""
    if not res:   # null / empty result: no devices
        return []
    if not isinstance(res, dict):
        raise CloudError(f"{what}: unexpected result type {type(res).__name__}")
    return _rows(res.get("list"))


def _opt_str(v: Any) -> str | None:
    if v in (None, "", 0, "0"):
        return None
    return str(v)


def _infer_protocol(did: str, urn: str, raw: dict[str, Any]) -> str:
    explicit = str(raw.get("protocol") or "").strip().lower()
    if explicit:
        return explicit
    if did.startswith("blt."):
        return "ble"
    if urn and _MESH_URN_RE.search(urn):
        return "mesh"
    pid = raw.get("pid")
    if pid is not None:
        mapped = _PID_PROTOCOLS.get(str(pid).strip())
        if mapped:
            return mapped
    return ""


_KEY_ALIAS_RE = re.compile(r"\.s\d+$")


def is_key_alias_did(did: str) -> bool:
    """``<did>.sN``: Mi Home's per-key name entry of a multi-key switch, not a device.

    The parent did already exposes every key (siid 2..N); ha_xiaomi_home folds these rows into
    the parent the same way. Kept as devices they duplicate the parent's full spec and can only
    be routed through the cloud (the central hub and miio LAN do not know the alias did).
    """
    return bool(_KEY_ALIAS_RE.search(did))


def parse_device(d: dict[str, Any]) -> DeviceInfo | None:
    if not isinstance(d, dict):
        return None
    did = d.get("did")
    model = d.get("model")
    if not did or not model:
        return None
    did_s = str(did)
    if is_key_alias_did(did_s):
        return None
    urn_s =str(d.get("spec_type") or d.get("urn") or "")
    online = d.get("isOnline", d.get("is_online"))
    known = {"did", "model", "name", "spec_type", "urn", "token", "localip", "local_ip",
             "mac", "parent_id", "isOnline", "is_online", "protocol"}
    return DeviceInfo(
        did=did_s,
        model=str(model),
        name=str(d.get("name") or ""),
        urn=urn_s,
        token=_opt_str(d.get("token")),
        ip=_opt_str(d.get("localip") or d.get("local_ip")),
        mac=_opt_str(d.get("mac")),
        parent_did=_opt_str(d.get("parent_id")),
        protocol=_infer_protocol(did_s, urn_s, d),
        online=None if online is None else bool(online),
        extra={k: v for k, v in d.items() if k not in known},
    )


class CloudApi(abc.ABC):
    """Paths are relative to the API base (which ends in ``/app``)."""

    style: str = ""
    path_prop_get: str
    path_prop_set: str
    path_action: str
    max_batch: int = 100

    @abc.abstractmethod
    async def _call(self, path: str, payload: dict[str, Any]) -> Any: ...

    async def open(self) -> None:  # pragma: no cover - default no-op
        return None

    async def close(self) -> None:  # pragma: no cover - default no-op
        return None

    @abc.abstractmethod
    async def device_list(self) -> list[DeviceInfo]: ...

    async def prop_get(self, keys: Iterable[PropKey], source: TransportKind) -> list[PropValue]:
        keys = list(keys)
        out: list[PropValue] = []
        for i in range(0, len(keys), self.max_batch):
            chunk = keys[i:i + self.max_batch]
            params = [{"did": k.did, "siid": k.siid, "piid": k.piid} for k in chunk]
            try:
                res = _result(await self._call(self.path_prop_get, {"datasource": 1, "params": params}),
                              "prop/get")
            except DeviceOffline as e:
                # the cloud reached us and says the device is offline: a per-prop answer
                out.extend(PropValue(k, None, code=e.code or CODE_NO_RESULT, source=source)
                           for k in chunk)
                continue
            by_key: dict[tuple[str, int, int], tuple[Any, int, float | None]] = {}
            now_wall = time.time()
            for r in _rows(res):
                try:
                    raw_ut = r.get("updateTime", r.get("update_time"))
                    ut = (
                        float(raw_ut)
                        if isinstance(raw_ut, (int, float)) and not isinstance(raw_ut, bool) and raw_ut > 1_000_000_000
                        else None
                    )
                    by_key[(str(r["did"]), int(r["siid"]), int(r["piid"]))] = (
                        r.get("value"), int(r.get("code", 0) or 0), ut)
                except _BAD_ROW:
                    continue
            seen_ut: dict[tuple[str, int, int], float] = getattr(self, "_motion_ut", None) or {}
            self._motion_ut = seen_ut
            for k in chunk:
                got = by_key.get((k.did, k.siid, k.piid))
                if got is None:
                    out.append(PropValue(k, None, code=CODE_NO_RESULT, source=source))
                else:
                    val, code, ut = got
                    # Upstream MIoT-Spec-V2 bug on lumi.sensor_motion.* (ha_xiaomi_home #1167):
                    # siid=2, piid=1 stays stuck at True forever with a stale updateTime.
                    if k.did.startswith("lumi.") and k.siid == 2 and k.piid == 1 and val is True and ut is not None:
                        prev_ut = seen_ut.get((k.did, 2, 1))
                        seen_ut[(k.did, 2, 1)] = ut
                        if (now_wall - ut) > 90.0 or (prev_ut is not None and ut <= prev_ut and (now_wall - ut) > 5.0):
                            val = False
                    out.append(PropValue(k, val, code=code, source=source))
        return out

    async def prop_set(self, values: Iterable[PropValue], source: TransportKind) -> list[PropValue]:
        values = list(values)
        out: list[PropValue] = []
        for i in range(0, len(values), self.max_batch):
            chunk = values[i:i + self.max_batch]
            params = [{"did": v.key.did, "siid": v.key.siid, "piid": v.key.piid, "value": v.value}
                      for v in chunk]
            try:
                res = _result(await self._call(self.path_prop_set, {"params": params}), "prop/set")
            except DeviceOffline as e:
                out.extend(PropValue(v.key, v.value, code=e.code or CODE_NO_RESULT, source=source)
                           for v in chunk)
                continue
            codes = {}
            for r in _rows(res):
                try:
                    codes[(str(r["did"]), int(r["siid"]), int(r["piid"]))] = int(r.get("code", 0) or 0)
                except _BAD_ROW:
                    continue
            for v in chunk:
                code = codes.get((v.key.did, v.key.siid, v.key.piid), CODE_NO_RESULT)
                # MIoT code 1 means "accepted, executing asynchronously" (standard for BLE Mesh).
                if code == 1:
                    code = 0
                out.append(PropValue(v.key, v.value, code=code, source=source))
        return out

    # ---- account-level reads used by sync_account ----
    path_homes = "/v2/homeroom/gethome"
    path_beaconkey = "/v2/device/blt_get_beaconkey"
    path_scenes_list = "/appgateway/miot/appsceneservice/AppSceneService/GetSceneList"
    path_scene_run = "/appgateway/miot/appsceneservice/AppSceneService/RunScene"

    def account_uid(self) -> str:
        """Xiaomi user id if the auth style knows it without a request."""
        return ""

    async def get_homes(self) -> list[dict[str, Any]]:
        payload = {"fg": True, "fetch_share": True, "fetch_share_dev": True,
                   "limit": 300, "app_ver": 7}
        res = _result(await self._call(self.path_homes, payload), "gethome") or {}
        return _rows(res.get("homelist") if isinstance(res, dict) else None)

    async def list_scenes(self, home_id: str | None = None) -> list[dict[str, Any]]:
        """Manual Mi Home scenes for one home (or the whole account when ``home_id`` is omitted)."""
        payload: dict[str, Any] = {}
        if home_id:
            payload["home_id"] = str(home_id)
        res = _result(await self._call(self.path_scenes_list, payload), "list_scenes")
        if isinstance(res, list):
            return _rows(res)
        if isinstance(res, dict):
            for key in ("scene_info_list", "list", "scenes"):
                if isinstance(res.get(key), list):
                    return _rows(res[key])
        return []

    async def run_scene(self, scene_id: str, *, home_id: str = "") -> dict[str, Any]:
        """Trigger one manual Mi Home scene in the cloud."""
        sid = str(scene_id or "").strip()
        if not sid:
            raise CloudError("run_scene: scene_id is required")
        payload: dict[str, Any] = {"scene_id": sid, "trigger_key": "user.click"}
        if home_id:
            payload["home_id"] = str(home_id)
        res = _result(await self._call(self.path_scene_run, payload), "run_scene")
        return res if isinstance(res, dict) else {"result": res}

    async def ble_bindkey(self, did: str) -> str | None:
        res = _result(await self._call(self.path_beaconkey, {"did": did, "pdid": 1}), "beaconkey")
        key = res.get("beaconkey") if isinstance(res, dict) else None
        return str(key) if key else None

    async def central_cert(self, csr_pem: bytes) -> str | None:
        """Sign a central-hub client CSR. Only the OAuth API supports it."""
        return None

    async def action(self, call: ActionCall) -> dict[str, Any]:
        payload = {"params": {"did": call.did, "siid": call.siid, "aiid": call.aiid,
                              "in": list(call.params)}}
        res = _result(await self._call(self.path_action, payload), "action")
        return res if isinstance(res, dict) else {"result": res}
