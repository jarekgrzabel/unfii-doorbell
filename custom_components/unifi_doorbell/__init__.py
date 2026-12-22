"""UniFi Doorbell. Home Assistant authenticates both directions of the call."""

import asyncio
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import secrets
from time import time

import probatio as vol

from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.components import frontend, websocket_api as ws
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, STATE_UNAVAILABLE
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.event import TrackStates, async_track_state_change_filtered

from .calls import CallState
from .const import DOMAIN, VERSION
from .targets import PROTECT, resolve_entities
from .transport import Sender

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
FRONTEND = Path(__file__).parent / "frontend"
CARD_FILE = "unifi-doorbell-live.js"
MAX_DURATION = 120
IDLE_TIMEOUT = 4
CALL_CHANGED = f"{DOMAIN}_call_changed"


def _card_url():
    """Recheck the bundled JS on an entry reload, independently of Python."""
    digest = sha256((FRONTEND / CARD_FILE).read_bytes()).hexdigest()[:16]
    return f"/{DOMAIN}/{CARD_FILE}?v={digest}"


def _display_name(user):
    """Share only a short HA display name, never a user ID or email address."""
    parts = (user.name or "").split()
    if not parts or "@" in parts[0]:
        return None
    return "".join(char for char in parts[0] if char.isprintable())[:32] or None


def _watch_rings(hass, bridge):
    """Follow event entity renames and ignore restored/other cameras' events."""
    @callback
    def changed(event):
        state = event.data["new_state"]
        old = event.data["old_state"]
        if (state is None or old is None or state.attributes.get("event_type") != "ring"
                or old.state == state.state):
            return
        try:
            stamp = datetime.fromisoformat(state.state)
            if stamp.tzinfo is None or not -5 <= time() - stamp.timestamp() <= 30:
                return
        except ValueError:
            return
        entity = er.async_get(hass).async_get(state.entity_id)
        pair = resolve_entities(hass, bridge.data)
        if (entity and pair and entity.platform == PROTECT and not entity.disabled
                and entity.device_id == pair[0].device_id
                and entity.config_entry_id == pair[0].config_entry_id):
            bridge.calls.ring(state.attributes.get("event_id") or state.state)

    return async_track_state_change_filtered(
        hass, TrackStates(all_states=False, entities=set(), domains={"event"}), changed
    ).async_remove


def _permitted(conn, camera, speaker) -> bool:
    user = conn.user
    return bool(
        user and user.is_active
        and user.permissions.check_entity(camera, POLICY_READ)
        and user.permissions.check_entity(speaker, POLICY_CONTROL)
    )


def _target(hass, camera, speaker):
    """Resolve the approved pair to a public Protect camera, without new credentials."""
    for entity_id in (camera.entity_id, speaker.entity_id):
        state = hass.states.get(entity_id)
        if not state or state.state == STATE_UNAVAILABLE:
            return None
    entry = hass.config_entries.async_get_entry(camera.config_entry_id)
    if not entry or entry.domain != PROTECT or entry.state.value != "loaded":
        return None
    api = getattr(getattr(entry, "runtime_data", None), "api", None)
    if not api or not getattr(api, "has_public_bootstrap", False):
        return None
    mac = camera.unique_id.partition("_")[0].replace(":", "").lower()
    if len(mac) != 12:
        return None
    for public in api.public_bootstrap.cameras.values():
        if public.mac.replace(":", "").lower() == mac:
            return api, public.id
    return None


class Intercom:
    """One pending or active call. Everything runs on the HA event loop."""

    def __init__(self, hass, data, card_url):
        self.data = data
        self.card_url = card_url
        self.calls = CallState(lambda: async_dispatcher_send(hass, CALL_CHANGED))
        self.entities = None
        self.owner = None
        self.token = None
        self.sender = None
        self.timer = None
        self.deadline = 0.0
        self.last = 0.0

    @callback
    def close(self, disconnected=False):
        if self.owner is not None and not disconnected:
            self.owner.subscriptions.pop((DOMAIN, self.token), None)
        self.owner = self.token = self.entities = None
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.sender:
            self.sender.close()
            self.sender = None
        self.calls.close()

    def reserve(self, conn, entities, source):
        self.owner = conn
        self.entities = entities
        self.token = secrets.token_urlsafe(24)
        # HA invokes subscription callbacks when the WebSocket disconnects.
        conn.subscriptions[(DOMAIN, self.token)] = lambda: self.close(disconnected=True)
        self.calls.reserve(_display_name(conn.user), source)
        return self.token

    def owns(self, conn, token):
        return self.owner is conn and self.token == token

    @callback
    def expire(self):
        loop = asyncio.get_running_loop()
        timeout = min(self.deadline, self.last + IDLE_TIMEOUT)
        if loop.time() >= timeout:
            self.close()
        else:
            self.timer = loop.call_at(timeout, self.expire)


async def async_setup(hass, config):
    """Serve only the bundled frontend directory, once per HA startup."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(f"/{DOMAIN}", str(FRONTEND), False)
    ])
    for handler in (status, subscribe, start, send, stop):
        ws.async_register_command(hass, handler)
    return True


async def async_setup_entry(hass, entry):
    """Bind the singleton session manager to the configured registry entries."""
    card_url = await hass.async_add_executor_job(_card_url)
    if DOMAIN in hass.data:
        return False
    bridge = hass.data[DOMAIN] = Intercom(hass, entry.data, card_url)

    @callback
    def shutdown(_event):
        bridge.close()
        bridge.calls.shutdown()

    entry.async_on_unload(_watch_rings(hass, bridge))
    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown))
    frontend.add_extra_js_url(hass, bridge.card_url)
    async_dispatcher_send(hass, CALL_CHANGED)
    return True


async def async_unload_entry(hass, entry):
    """Close the microphone route before removing the card from new pages."""
    bridge = hass.data[DOMAIN]
    bridge.close()
    bridge.calls.shutdown()
    hass.data.pop(DOMAIN)
    frontend.remove_extra_js_url(hass, bridge.card_url)
    return True


def _ready(hass, conn, msg):
    bridge = hass.data.get(DOMAIN)
    pair = resolve_entities(hass, bridge.data) if bridge else None
    if not pair:
        conn.send_error(msg["id"], "unavailable", "Check the configured doorbell pair.")
        return None
    camera, speaker = pair
    ids = camera.entity_id, speaker.entity_id
    if not _permitted(conn, *ids):
        conn.send_error(msg["id"], "unauthorized", "Doorbell access denied.")
        return None
    target = _target(hass, camera, speaker)
    if not target:
        conn.send_error(msg["id"], "unavailable", "Check the UniFi Protect integration.")
        return None
    return bridge, ids, target


@ws.websocket_command({vol.Required("type"): f"{DOMAIN}/status"})
@callback
def status(hass, conn, msg):
    """Resolve the camera without opening the microphone or a Protect session."""
    if result := _ready(hass, conn, msg):
        bridge, (camera, _speaker), _target_info = result
        conn.send_result(msg["id"], {
            "ready": True, "camera": camera, "version": VERSION,
            "call": bridge.calls.snapshot(),
        })


@ws.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def subscribe(hass, conn, msg):
    """Send an initial snapshot and push changes only to authorized viewers."""
    if not (result := _ready(hass, conn, msg)):
        return
    configured = result[0].data
    key = msg["id"]

    @callback
    def publish():
        bridge = hass.data.get(DOMAIN)
        if not bridge or configured != bridge.data:
            return
        pair = resolve_entities(hass, bridge.data)
        if pair and _permitted(conn, pair[0].entity_id, pair[1].entity_id):
            conn.send_event(key, bridge.calls.snapshot())

    conn.subscriptions[key] = async_dispatcher_connect(hass, CALL_CHANGED, publish)
    conn.send_result(key)
    publish()


@ws.websocket_command({
    vol.Required("type"): f"{DOMAIN}/start",
    vol.Required("camera"): str,
    vol.Optional("source"): vol.In(("phone", "tablet", "browser")),
})
@ws.async_response
async def start(hass, conn, msg):
    """Only allow transmission to the currently displayed, configured doorbell."""
    if not (result := _ready(hass, conn, msg)):
        return
    bridge, ids, target = result
    if msg["camera"] != ids[0]:
        conn.send_error(msg["id"], "camera_changed", "Reload the dashboard.")
        return
    if bridge.owner is not None:
        conn.send_error(msg["id"], "busy", "Doorbell in use.")
        return
    token = bridge.reserve(conn, ids, msg.get("source", "browser"))
    api, camera_id = target
    try:
        async with asyncio.timeout(6):
            session = await api.create_talkback_session_public(camera_id)
        if not bridge.owns(conn, token):
            conn.send_error(msg["id"], "expired", "Session expired.")
            return
        current = _ready(hass, conn, msg)
        if not current:
            return
        if current != result:
            conn.send_error(msg["id"], "camera_changed", "Doorbell changed during setup.")
            return
        now = asyncio.get_running_loop().time()
        bridge.sender = Sender(session, now)
        bridge.last = now
        bridge.deadline = now + MAX_DURATION
        bridge.expire()
        conn.send_result(msg["id"], {"session": token})
    except (ValueError, TypeError, AttributeError):
        conn.send_error(msg["id"], "unsupported", "Unsupported Protect Opus/RTP session.")
    except Exception:
        # Never log or reflect Protect session URLs, error bodies or credentials.
        conn.send_error(msg["id"], "talkback_failed", "Protect could not start talkback.")
    finally:
        if bridge.owns(conn, token) and bridge.sender is None:
            bridge.close()


def _owned(hass, conn, msg):
    bridge = hass.data.get(DOMAIN)
    if bridge and bridge.owns(conn, msg["session"]) and bridge.sender:
        pair = resolve_entities(hass, bridge.data)
        if (pair and (pair[0].entity_id, pair[1].entity_id) == bridge.entities
                and _permitted(conn, *bridge.entities)):
            return bridge
        bridge.close()
    conn.send_error(msg["id"], "expired", "No access to an active session.")
    return None


@ws.websocket_command({
    vol.Required("type"): f"{DOMAIN}/send",
    vol.Required("session"): str,
    vol.Required("frames"): list,
})
@callback
def send(hass, conn, msg):
    """Accept short batches only from the WebSocket that opened this session."""
    bridge = _owned(hass, conn, msg)
    if not bridge:
        return
    now = asyncio.get_running_loop().time()
    if now >= min(bridge.deadline, bridge.last + IDLE_TIMEOUT):
        bridge.close()
        conn.send_error(msg["id"], "expired", "Session timed out.")
        return
    try:
        sent = bridge.sender.send(msg["frames"], now)
    except ValueError:
        bridge.close()
        conn.send_error(msg["id"], "invalid_audio", "Invalid Opus frames.")
        return
    except OSError:
        bridge.close()
        conn.send_error(msg["id"], "transport", "Cannot send audio.")
        return
    bridge.last = now
    if sent:
        bridge.calls.answered()
    conn.send_result(msg["id"], {"sent": sent})


@ws.websocket_command({
    vol.Required("type"): f"{DOMAIN}/stop",
    vol.Required("session"): str,
})
@callback
def stop(hass, conn, msg):
    """Release the session immediately."""
    if bridge := _owned(hass, conn, msg):
        bridge.close()
        conn.send_result(msg["id"], {"stopped": True})
