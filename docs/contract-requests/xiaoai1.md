# Contract requests from lane xiaoai1 (R12)

The XiaoAI bridge is built from new files only. To make it reachable and to survive a restart,
three small edits are needed in files this lane does not own.

## 1. Setup hook (`custom_components/unihome/__init__.py`, owner: stab1 / integrate)

After `attach_ai(hass, rt)` in `async_setup_entry`:

```python
from .xiaoai_bridge import async_attach as attach_xiaoai

await attach_xiaoai(hass, rt)    # XiaoAI bridge: off by default, starts only if a speaker is opted in
```

Without it the bridge starts only when the panel first calls one of its websocket commands, so
opted-in speakers stay silent after an HA restart until then. Unload needs no edit: the manager
registers its own `entry.async_on_unload` callback.

## 2. Websocket registration (`custom_components/unihome/websocket.py`, owner: dedup2 / integrate)

```python
from .ws_xiaoai import XIAOAI_COMMANDS
...
COMMANDS = (..., *XIAOAI_COMMANDS)
```

Commands: `unihome/xiaoai_status`, `unihome/xiaoai_speakers`, `unihome/xiaoai_settings_set`,
`unihome/xiaoai_speaker_set` (all admin only).

## 3. Keep the account `passToken` (`unihome/transports/cloud/legacy.py`, owner: cloud)

The Mina (XiaoAI) API needs a service token for the account service id `micoapi`. It is minted
from the account `passToken` without asking for the password again (MiService / xiaogpt do the
same). `LegacyAuth._finish` stores `ssecurity` + `serviceToken` only, so after a restart the
`passToken` is gone and the bridge reports `no_session`.

Request: in `LegacyAuth._finish`, also store `"pass_token": step2.get("passToken")` (from the
login reply body, or the `passToken` cookie of the account host) when present. The token store is
already private; nothing logs it. The bridge reads `token["pass_token"]` first and the legacy
session's cookie jar second (`custom_components/unihome/xiaoai_bridge.py:account_session_source`).

OAuth-only logins (including a session imported from `xiaomi_home`) carry no `passToken`; the
bridge cannot read XiaoAI conversations with them and says so (`session_ok: false`).

## 4. Panel UI (`custom_components/unihome/frontend/`, owner: ui5)

A small card on the AI page: the bridge switch, the trigger word list, the speaker list from
`unihome/xiaoai_speakers` with one opt-in switch each, and the state/`session_ok` from
`unihome/xiaoai_status`.
