# UniFi Doorbell

![UniFi Doorbell](https://raw.githubusercontent.com/jarekgrzabel/unfii-doorbell/main/custom_components/unifi_doorbell/brand/icon.png)

[Polska instrukcja](README.pl.md) · [Add to HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) · [Set up in Home Assistant](https://my.home-assistant.io/redirect/config_flow_start/?domain=unifi_doorbell)

Answer a **UniFi Protect G4 Doorbell Pro PoE** from a Home Assistant dashboard. See the visitor, see who is speaking, talk both ways and optionally open a gate without leaving the call. The integration includes a dashboard card in English and Polish. The microphone stays off until you tap **Talk** or **Test microphone**.

**Upgrading to 0.2.3** — Download the update in HACS. From 0.2.x, fully reload each client to use the new card. If an old client still displays past calls, follow the steps below. Your next Core restart activates the Python update. Until then a 0.2.0 or 0.2.1 backend can still keep the last ten calls in memory. Upgrading from 0.1.x requires a Core restart to enable shared status.

**Future card-only updates** — Once Core is running the 0.2.3 backend, you can download a compatible UI update, reload just UniFi Doorbell in **Settings → Devices & services** and refresh the HA pages. The integration checks the card file contents on reload. Wait for any call to end first, as reloading stops it. Python updates still require a Core restart.

## Live call status

Open the same card on each device. HA shares the current status with users who have doorbell access. The integration keeps no call history. Calls answered in the Protect app are invisible to it.

- **No active call** — No name is shown. Hanging up immediately returns all cards to this state, including cards opened later.
- **Ringing** — Enable the UniFi Protect ring event entity on the same doorbell. The card shows a ring for up to 45 seconds. If nobody answers, it returns to idle.
- **Connecting** — One person can start a call at a time. Their name stays hidden while the connection opens.
- **On the call** — Once HA sends the first audio packets to the doorbell, the card shows the first name from the HA account signed in on the answering phone, tablet or browser. Watching video, listening or testing the microphone does not count as answering.

Use separate HA accounts for each person. For a shared tablet, you can create a dedicated HA user named **Tablet**, give it camera read and speaker control permissions and sign in with that account. If you use your personal account, everyone sees your name while someone talks from the tablet.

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
type: custom:unifi-doorbell-live
```

The previous card type `custom:unifi-doorbell` remains supported. If an older copy is already registered in the app, add `/unifi_doorbell/unifi-doorbell-live.js?v=0.2.3` as a JavaScript module in the dashboard resources and switch the card type to `custom:unifi-doorbell-live`. Reload the HA page on every device. Once the new backend is running it loads the card automatically, so you can remove the extra resource.

For manual installation, copy only `custom_components/unifi_doorbell` into the Home Assistant configuration directory under `custom_components/`, then follow steps 2–4 starting at the restart. To change the doorbell later, use **Reconfigure** and reload your dashboards.

## Optional controls

Replace the example IDs with your own. Omit any option you do not use.

```yaml
type: custom:unifi-doorbell-live
gate: cover.example_gate
back_path: /lovelace/overview
```

| Setting | Effect |
| --- | --- |
| `gate` | Adds a two-step **Open gate** button for a closed cover that supports opening. **Open now** sends a real `cover.open_cover` command as the signed-in user. Confirmation expires after ten seconds. |
| `ring` | Legacy fallback only. A setting such as `ring: event.example_doorbell` applies only to older integrations without live status (0.1.x). Omit it on 0.2.3. |
| `back_path` | Adds a **Back** button that ends audio and returns to a local HA path. |
| `source` | Overrides the detected device type with `tablet`, `phone` or `browser`. This type identifies the answering device only when HA has no usable account name. Omit it on a shared view. |

Answering a call leaves the gate untouched. The integration sends no push notifications and preserves your existing automations. Waking a tablet or opening the view on a ring requires a separate automation.

## Test a call

1. Check that the live indicator shows a frame rate and **audio**. Tap **Listen** to hear the visitor.
2. Tap **Test microphone** and speak. This five-second test stays on your device.
3. Have someone ring the bell. Tap **Talk** on one phone and check speech with the visitor. The other phone and tablet should show who answered. A rising frame count means HA sent packets. Only the person at the door can confirm audibility.
4. To check the gate UI without moving it, choose **Open gate → Cancel**. Tap **End call**. Verify that every card shows **No active call** without a name, even after reloading. Repeat from the tablet and check the name on both phones during the call.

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
