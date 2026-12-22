# UniFi Doorbell

![UniFi Doorbell](https://raw.githubusercontent.com/jarekgrzabel/unfii-doorbell/main/custom_components/unifi_doorbell/brand/icon.png)

[Polska instrukcja](README.pl.md) · [Add to HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) · [Set up in Home Assistant](https://my.home-assistant.io/redirect/config_flow_start/?domain=unifi_doorbell)

Answer a **UniFi Protect G4 Doorbell Pro PoE** from a Home Assistant dashboard. See the visitor, check who answered, talk both ways and optionally open a gate without leaving the call. The integration includes a dashboard card in English and Polish. The microphone stays off until you tap **Talk** or **Test microphone**.

**Upgrading to 0.2.1** — Download the update in HACS, restart Home Assistant Core and reload the dashboard on each phone and tablet. Keep your existing integration and card settings.

## Who answered?

Open the same card on each device. Home Assistant pushes live call updates over its authenticated WebSocket to users with doorbell access. Open **Recent calls in HA** to see the last ten completed or missed calls. HA keeps this history in memory until you reload the integration or restart HA.

- **Who answers** — On phones, tablets and browsers, HA uses the first name from the signed-in account. When idle, the card shows that name next to the device type when available. Use a separate HA account for each person. Devices sharing an account show the same name.
- **Shared tablet** — For a neutral label, create a dedicated HA user named **Tablet**, give it camera read and speaker control permissions and sign in with that account on the tablet. The integration does not create accounts. If you use your personal account, everyone sees your name whenever someone answers on that tablet.
- **Answered** — A call counts as answered once HA sends the first audio packets to the doorbell. Watching video, listening or testing the microphone leaves the call available to others. Only one person can talk at a time.
- **Unanswered in HA** — Enable the UniFi Protect ring event entity on the same doorbell for automatic ring detection. After 45 seconds without an answer through this integration, the call is marked as missed in HA. Calls answered in the Protect app are invisible to this integration.

## Before installing

- Home Assistant Core 2026.12 or later, HACS or Marketplace, and the built-in [UniFi Protect integration](https://www.home-assistant.io/integrations/unifiprotect/) with a working public API connection. Enable the main camera and speaker entities for the same doorbell. The existing Protect account must be able to start talkback.
- The camera must provide live WebRTC video **and audio** to Home Assistant. The built-in go2rtc integration can supply the stream. No extra go2rtc server, API key in dashboard YAML or public RTP port is needed.
- Use HTTPS and a browser with microphone access and WebCodecs Opus encoding. In Fully Kiosk Browser, allow microphone access both in Android and in Fully. The Home Assistant user needs camera read and speaker control permissions.
- The integration supports one doorbell. The original implementation was tested with two-way speech on a Galaxy Tab A8 running Fully Kiosk and HA Core 2026.12.2. Other doorbell models are not enabled.

## Install from a custom repository

1. [Open in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) or open HACS → ⋮ → **Custom repositories**. Add `https://github.com/jarekgrzabel/unfii-doorbell` as **Integration**. The spelling of the repository URL is intentional.
2. Find **UniFi Doorbell**, download it, then restart Home Assistant Core.
3. Go to **Settings → Devices & services → Add integration → UniFi Doorbell**. Pick the main camera and speaker from the same doorbell.
4. Refresh the browser or reload Fully. The integration registers the included card automatically. Add a **Manual** card, preferably in a **Panel** view, with the following YAML.

```yaml
type: custom:unifi-doorbell
```

For manual installation, copy only `custom_components/unifi_doorbell` into the Home Assistant configuration directory under `custom_components/`, then follow steps 2–4 starting at the restart. To change the doorbell later, use **Reconfigure** and reload your dashboards.

## Optional controls

Replace the example IDs with your own. Omit any option you do not use.

```yaml
type: custom:unifi-doorbell
gate: cover.example_gate
ring: event.example_doorbell
back_path: /lovelace/overview
```

| Setting | Effect |
| --- | --- |
| `gate` | Adds a two-step **Open gate** button for a closed cover that supports opening. **Open now** sends a real `cover.open_cover` command as the signed-in user. Confirmation expires after ten seconds. |
| `ring` | Provides a fallback banner for up to 30 seconds after the selected doorbell event. Shared call status takes priority. Choose a ring-only event entity. |
| `back_path` | Adds a **Back** button that ends audio and returns to a local HA path. |
| `source` | Overrides the detected device type with `tablet`, `phone` or `browser`. This type identifies the answering device only when HA has no usable account name. Omit it on a shared view. |

Answering a call leaves the gate untouched. The integration sends no push notifications and preserves your existing automations. Waking a tablet or opening the view on a ring requires a separate automation.

## Test a call

1. Check that the live indicator shows a frame rate and **audio**. Tap **Listen** to hear the visitor.
2. Tap **Test microphone** and speak. This five-second test stays on your device.
3. Have someone ring the bell. Tap **Talk** on one phone and check speech with the visitor. The other phone and tablet should show who answered. A rising frame count means HA sent packets. Only the person at the door can confirm audibility.
4. To check the gate UI without moving it, choose **Open gate → Cancel**. Tap **End call** and check the history on another device. Repeat from the tablet and verify that both phones show the name of the account signed in on the tablet.

## Privacy and troubleshooting

- The browser sends voice over the authenticated HA connection. HA reuses its Protect client and sends unencrypted Opus/RTP over the local network to the private IPv4 address returned by Protect, UDP port 7004. Use this on a trusted network. The integration does not record audio or change Protect recording settings.
- Calls stop on hang-up, a hidden or closed card, a disconnected client or after two minutes. HA closes an idle voice session after four seconds.
- **WebRTC unavailable** — allow HA to finish startup, then tap **Reconnect**. If the camera still only offers HLS, reloading the go2rtc integration entry restored WebRTC in testing. Reloading it can interrupt other live views. The built-in camera can report `two_way_audio: false` because this integration sends audio separately.
- **Talk disabled** — check HTTPS, browser Opus support, microphone permissions, HA user permissions and the camera's live audio track. If the visitor hears nothing, check the Protect permissions and local route from HA to the device.
- **Card not found** — check that the integration is configured, then fully reload your browser. The card loads with the integration. No separate frontend resource is required.

For issues include the HA, Protect, browser and HACS versions and the visible error. Keep credentials, private URLs, screenshots of visitors and session data out of public reports.

## Development

```sh
python3 -B -m unittest discover -s tests
node --test tests/test_panel.cjs
```

The offline tests use simulated devices. The config-flow contract test also needs `homeassistant==2026.12.2` and `uiprotect==25.8.1`. The repository is intended for use as a custom integration and does not include an open-source license.
