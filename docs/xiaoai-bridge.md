# XiaoAI bridge: 小爱 speakers talk to UniHome AI

Say "小爱同学", then "管家, 把客厅灯关了". The speaker transcribes the sentence as usual; UniHome
reads the transcript from the Xiaomi cloud, stops XiaoAI's own reply, asks UniHome AI, and speaks
the answer on the same speaker. Sentences without the trigger word are left to XiaoAI.

Method learned from xiaogpt / MiService / mi-gpt (MIT; behaviour only, no code copied).

## Files

* `unihome/voice/mina.py`: Mina cloud client (token minting, device list, conversation records,
  ubus pause / text-to-speech). Size-capped, type-checked replies; tokens in memory only.
* `unihome/voice/xiaoai_bridge.py`: settings, trigger matching and the poll loop.
* `custom_components/unihome/xiaoai_bridge.py`: HA glue (own private store, session from the
  existing cloud login, AI and speaker callbacks, lifecycle).
* `custom_components/unihome/ws_xiaoai.py`: admin websocket commands.
* Tests: `tests/xiaoai1/` (loopback fake account server + Mina cloud).

## Cloud calls

| What | Call |
|---|---|
| Session | `GET account.xiaomi.com/pass/serviceLogin?sid=micoapi&_json=true` with the existing `passToken`, then the STS `location` + `clientSign` (base64 sha1 of `nonce=<n>&<ssecurity>`) -> `serviceToken` cookie |
| Speakers | `GET api2.mina.mi.com/admin/v2/device_list?master=0` -> `deviceID`, `hardware`, `miotDID` |
| Transcript | `GET userprofile.mina.mi.com/device_profile/v2/conversation?source=dialogu&hardware=..&timestamp=..&limit=2`, cookie `deviceId` |
| Stop XiaoAI | `POST api2.mina.mi.com/remote/ubus` `mediaplayer` / `player_play_operation` `{"action":"pause"}` |
| Speak | MIoT `intelligent-speaker` `play-text` through the UniHome hub; fallback ubus `mibrain` / `text_to_speech` |

## Settings (store `unihome.xiaoai_bridge`)

| Key | Default | Range |
|---|---|---|
| `enabled` | `false` | |
| `speakers` | `[]` | MIoT dids, at most 8, each must be in the account's XiaoAI list |
| `triggers` | `["管家"]` | 1..5 words, 1..8 characters each |
| `interval_s` | `2.0` | clamped to 1..60 s |
| `stop_xiaoai` | `true` | pause XiaoAI at once, twice more while the AI thinks, once before speaking |

Changing them never reloads the config entry.

## Safety limits

* Off by default. No task, timer or request exists unless the bridge is on AND a speaker is
  opted in. Turning the last speaker off ends the loop.
* Rate: one conversation request per opted-in speaker per round; a round is at least
  `interval_s` and at least 0.5 s per speaker. The speaker list is fetched at most once an hour
  (once per 10 minutes when an opted-in speaker is missing from it).
* Backoff: a failing speaker waits round x 2^fails, up to 300 s. A rejected session stops all
  polling for 600 s. No usable session means no network at all; a local re-check every 600 s.
* Utterances already in the cloud when a speaker is first polled are never answered.
* One answer per speaker at a time; triggers heard meanwhile are dropped and counted. The AI call
  times out after 60 s (a fixed apology is spoken), each speaker call after 15 s.
* Answers go through UniHome AI with source `xiaoai`: only devices allowed for AI, and risky
  steps are parked for confirmation in the panel (voice can never confirm them).
* Privacy: no utterance or answer text in the status, the store or any log. Nothing above debug
  in the HA log. Tokens are never logged or shown in a `repr`.

## Limits of this method

* Needs a cloud login that holds a `passToken` (legacy QR / password login). OAuth-only logins,
  including one imported from `xiaomi_home`, cannot read XiaoAI transcripts. See
  `docs/contract-requests/xiaoai1.md` item 3 for keeping the `passToken` across restarts.
* XiaoAI may start its own reply before the pause lands: the transcript has to reach the cloud
  first, then the next poll has to see it (up to one interval).
* The Mina hosts are the ones the upstream projects use (mainland China accounts); other
  regions are untested.

## Websocket commands (admin only)

* `unihome/xiaoai_status` -> `state` (`off`, `polling`, `no_session`, `auth_failed`, `backoff`),
  `running`, `requests`, `settings`, per-speaker counts, `session_ok`.
* `unihome/xiaoai_speakers` -> `speakers: [{did, name, hardware, in_unihome, enabled}]`.
* `unihome/xiaoai_settings_set` `{enabled?, triggers?, interval_s?, stop_xiaoai?}`.
* `unihome/xiaoai_speaker_set` `{did, enabled}`.
