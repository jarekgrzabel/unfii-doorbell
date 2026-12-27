"""Offline tests for shared camera settings. No camera, stream or HA required."""

import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from test_backend import app


class PreferenceError(Exception):
    """Simulated HA error."""


def load_preload():
    spec = importlib.util.spec_from_file_location(
        "test_doorbell.preload", Path(app.__file__).with_name("preload.py")
    )
    module = importlib.util.module_from_spec(spec)
    stubs = {
        "test_doorbell": app,
        "test_doorbell.targets": app.targets,
        "homeassistant.components.camera": NS(
            get_camera_from_entity_id=None, get_dynamic_camera_stream_settings=None,
        ),
        "homeassistant.components.camera.const": NS(DATA_CAMERA_PREFS="preferences"),
        "homeassistant.components.camera.webrtc": NS(async_call_webrtc_provider=None),
        "homeassistant.exceptions": NS(HomeAssistantError=PreferenceError),
    }
    with patch.dict(sys.modules, stubs):
        spec.loader.exec_module(module)
    return module


preload = load_preload()


class PreloadTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entity = NS(
            id="camera-uuid", entity_id="camera.entry", disabled=False, device_id="device",
            config_entry_id="config", platform="unifiprotect",
        )
        self.updated = AsyncMock(return_value={"preload_stream": True, "orientation": 2})
        self.notify = AsyncMock()
        self.camera = NS(webrtc_provider=NS(async_on_camera_prefs_update=self.notify))
        self.registry = {self.entity.id: self.entity, "device": NS()}
        self.hass = NS(
            registry=NS(async_get=self.registry.get),
            data={"preferences": NS(async_update=self.updated)},
        )
        self.get = self.enterContext(patch.object(
            preload, "get_dynamic_camera_stream_settings",
            AsyncMock(return_value=NS(preload_stream=False, orientation=2)),
        ))
        self.find = self.enterContext(patch.object(
            preload, "get_camera_from_entity_id", MagicMock(return_value=self.camera),
        ))

        async def call_provider(coro, *_):
            await coro

        self.enterContext(patch.object(preload, "async_call_webrtc_provider", call_provider))

    async def test_updates_only_selected_camera_and_preserves_orientation(self):
        self.entity.entity_id = "camera.renamed"
        self.assertTrue(await preload.async_set_preload(self.hass, self.entity.id, True))
        self.updated.assert_awaited_once_with("camera.renamed", preload_stream=True)
        self.find.assert_called_once_with(self.hass, "camera.renamed")
        self.notify.assert_awaited_once_with(self.camera)

    async def test_read_and_unchanged_value_do_not_write_or_restart_provider(self):
        self.get.return_value.preload_stream = True
        self.assertTrue(await preload.async_get_preload(self.hass, self.entity.id))
        self.assertTrue(await preload.async_set_preload(self.hass, self.entity.id, True))
        self.updated.assert_not_awaited()
        self.find.assert_not_called()
        self.notify.assert_not_awaited()

    async def test_explicit_disable_and_no_webrtc_provider(self):
        self.get.return_value.preload_stream = True
        self.updated.return_value = {"preload_stream": False}
        self.camera.webrtc_provider = None
        self.assertTrue(await preload.async_set_preload(self.hass, self.entity.id, False))
        self.updated.assert_awaited_once_with("camera.entry", preload_stream=False)
        self.notify.assert_not_awaited()

    async def test_no_write_to_disabled_foreign_or_replaced_camera(self):
        for field, value in (("id", "replacement"), ("disabled", True), ("platform", "other")):
            with patch.object(self.entity, field, value):
                self.assertIsNone(await preload.async_get_preload(self.hass, "camera-uuid"))
                self.assertFalse(await preload.async_set_preload(self.hass, "camera-uuid", True))
        self.get.assert_not_awaited()

        def replaced(*_):
            self.registry.pop("camera-uuid")
            return NS(preload_stream=False)

        self.get.side_effect = replaced
        self.assertFalse(await preload.async_set_preload(self.hass, "camera-uuid", True))
        self.updated.assert_not_awaited()
        self.notify.assert_not_awaited()

    async def test_unavailable_preferences_or_failed_save(self):
        self.get.side_effect = PreferenceError("private")
        self.assertIsNone(await preload.async_get_preload(self.hass, self.entity.id))
        self.assertFalse(await preload.async_set_preload(self.hass, self.entity.id, True))
        self.updated.assert_not_awaited()
        self.get.side_effect = None
        self.updated.return_value = {"preload_stream": False}
        self.assertFalse(await preload.async_set_preload(self.hass, self.entity.id, True))
        self.updated.side_effect = OSError("private")
        self.assertFalse(await preload.async_set_preload(self.hass, self.entity.id, True))
        self.notify.assert_not_awaited()
