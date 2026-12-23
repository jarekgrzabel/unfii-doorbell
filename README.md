# UniFi Doorbell

[Polska instrukcja](README.pl.md) · [Add to HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) · [Set up in Home Assistant](https://my.home-assistant.io/redirect/config_flow_start/?domain=unifi_doorbell) · [Agent setup guide](docs/AGENT_SETUP.md)

See who's at the door, talk to them and open a gate from the same Home Assistant dashboard. When someone answers, the other screens show who's talking. This community integration supports **one UniFi Protect G4 Doorbell Pro PoE** and one active call at a time.

![Incoming call on the English tablet card with Talk, Listen and optional gate controls](docs/images/tablet-en.png)

*The 0.5.0 card rendered offline with a simulated ring, a fictional gate and a generated illustration in place of camera footage. [Polish screenshot](docs/images/tablet-pl.png).*

Start with the [basic card](#first-installation). Add [phone alerts and iPhone Live Activities](#phone-notifications), [automatic wake and return on a Fully Kiosk tablet](#fully-kiosk-tablet) or [gate control](#optional-controls) as needed. These features work without importing automations. You choose the devices and permissions in your own HA instance.

**HACS installs the integration and its English/Polish card.** Home Assistant (HA) registers the card automatically. You choose where to place it. The package installs no streaming server, Docker container or extra Python packages.

The [manifest](custom_components/unifi_doorbell/manifest.json) tells HA which integrations to load, including UniFi Protect and WebRTC. You still need to connect HA to your Protect console. UniFi Doorbell reuses that connection. You need no second API key or Protect app on your phone.

**Language.** The card uses the HA interface language on each device. It shows Polish for Polish locales and English otherwise. The gate name comes from your HA entity. Set **Notification language** separately in **UniFi Doorbell → Configure**. This one setting covers all selected phones and Live Activities.

## Want help from an AI assistant?

Give your assistant the [setup guide](docs/AGENT_SETUP.md) and this prompt. Enter any credentials directly in HA.

> Follow the UniFi Doorbell setup guide for my installed version. Check compatibility in read-only mode first. Show me which devices and settings would change, how to undo each change and what needs my approval. Leave the gate, microphone and notifications alone during discovery.

## Before installing

| Requirement | What to check |
| --- | --- |
| Home Assistant | Core **2026.12.0 or later**. Use HACS / Marketplace or install manually. |
| [UniFi Protect](https://www.home-assistant.io/integrations/unifiprotect/) | Set up the official HA integration first with its Protect API key. The account must have permission to start talkback. Enable the main camera (`camera`) and speaker (`media_player`) entities on the **same doorbell**. The camera needs an active RTSPS stream with audio. |
| [WebRTC](https://www.home-assistant.io/integrations/web_rtc/) | HA must deliver **live video and audio** to the card. Home Assistant OS and the official HA Container normally set up [go2rtc](https://www.home-assistant.io/integrations/go2rtc/) automatically with `default_config:`. If you use another setup, verify that HA has a working WebRTC provider for the camera. A separate WebRTC add-on is usually unnecessary. |
| Network | HA sends your voice to the private IPv4 address supplied by Protect over **UDP 7004** using unencrypted Opus/RTP. Use a trusted local network. If you have VLANs, check the route from HA to that address. Never forward this port from the internet. |
| Each phone, tablet or browser | Open HA over **HTTPS**. Use a browser with WebCodecs Opus encoding and allow microphone access. In Fully Kiosk, grant access in Android and in Fully. The signed-in HA user needs permission to view the camera and control the speaker. |

## First installation

1. [Open in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) or open **HACS → ⋮ → Custom repositories**. Add `https://github.com/jarekgrzabel/unfii-doorbell` as **Integration**. The spelling is intentional.
2. Download **UniFi Doorbell** and restart Home Assistant Core. For a manual installation, copy `custom_components/unifi_doorbell` into the `custom_components/` folder in your HA configuration directory and restart Core.
3. Go to **Settings → Devices & services → Add integration → UniFi Doorbell**. Select the main camera and speaker from the same doorbell. Setup checks Protect, the model, the selected entities and the talkback API. To change the selection later, use **Reconfigure**.
4. If HA reports **WebRTC unavailable**, check the camera stream and wait for HA to finish starting. Leave the checkbox unchecked and submit the form to retry. Check the box to save with preview only for now. Talking requires working WebRTC with audio.
5. Reload the HA page on every device. Edit a dashboard, add a **Manual** card, preferably in a **Panel** view, and paste the YAML below. A fresh installation needs no separate JavaScript resource.

```yaml
type: custom:unifi-doorbell-live
```

## Diagnostics and first call

Open **Diagnostics** on each client. The card checks the actual WebRTC connection and browser capabilities on that device. Opening the dashboard or diagnostics leaves the microphone off.

1. Look for **WebRTC**, a frame rate and **audio**. Tap **Listen** to hear the visitor. A fallback picture or HLS stream alone cannot enable **Talk**.
2. Tap **Test microphone** and speak for five seconds. This test stays on the device.
3. Tap **Talk** and ask someone at the door to confirm they can hear you. **Talkback API** indicates whether the Protect client supports calls. **Audio to doorbell** shows whether HA sent packets. Only the visitor can confirm audibility.
4. Tap **End call**. Open cards should return to **No active call** without a name. A tablet opened automatically on a ring returns to its previous dashboard.

| Symptom | Next step |
| --- | --- |
| No camera or speaker to select | Check that the official Protect integration is loaded, the model is supported and both entities are enabled and available. |
| WebRTC unavailable or silent | Check the Protect stream and audio settings. Wait for HA startup, then tap **Reconnect**. If HA offers only HLS, check your WebRTC provider. Reloading go2rtc can interrupt other live views. |
| Talk disabled or the visitor hears nothing | Check HTTPS, microphone permissions, Opus support, HA entity permissions, Protect talkback access and the UDP route. The camera can report `two_way_audio: false` because UniFi Doorbell sends your voice separately. |
| Card missing | Confirm UniFi Doorbell is configured and reload the whole HA page. If upgrading, check the resource instructions below. |

## Live call status

Enable the Protect **ring event** entity on the same doorbell to see incoming rings for up to 45 seconds. While connecting, the card hides the caller's name. **Talking now** shows the first name from the signed-in HA account once HA sends the first audio packets. Watching, listening and testing the microphone leave the call available to others.

Use separate HA accounts for each person. For a shared wall panel, sign in with a dedicated HA user named **Tablet** and grant camera read and speaker control permissions. Calls answered directly in the Protect app are outside this integration.

## Phone notifications

Notifications are **off by default**. Enable the Protect ring event and allow Home Assistant Companion App notifications on each phone. To avoid duplicates, disable any existing automation actions that send the same alert.

1. Open **Settings → Devices & services → UniFi Doorbell → Configure**.
2. Select one or more trusted phones (`mobile_app_*`) with access to the card. Enter the local view path, such as `/lovelace/doorbell`, without the server address or query parameters.
3. Choose English or Polish. The optional camera preview is off by default. The app uses authenticated HA camera access without creating a public snapshot. The image may appear on the lock screen.
4. To show a separate activity on the lock screen, select iPhones from step 2 again under **Live Activities (iPhone)**. This option is off by default.
5. Save. Changes apply without reloading the integration. Clear all phone selections and save to turn alerts off.

Phones without Live Activities keep the standard buttons. **Preview** opens the card silently. **Answer** opens the card and highlights **Talk** once the stream is ready. Tap **Talk** to enable the microphone. All selected phones receive updates when someone answers, the call ends or the ring goes unanswered.

### iPhone and Apple Watch

Use iOS 17.2 or later, update the HA Companion App and allow [Live Activities](https://companion.home-assistant.io/docs/notifications/live-activities/) for Home Assistant in iPhone settings. The app needs a stable connection to HA. Set up remote access to use it away from home.

With Live Activities enabled, each ring sends a standard alert with an optional image and **no action buttons**, plus a separate Live Activity on the iPhone. A paired Apple Watch can [mirror the alert](https://support.apple.com/en-us/108369). Reading it on the watch dismisses the alert on the phone. The Live Activity has its own tag and stays available separately. Apple Watch does not support intercom audio. Use the card on a phone or tablet to talk.

1. **Ring** the doorbell. The Live Activity shows the incoming call without a countdown. Tap it on the iPhone to open the dashboard, then tap **Talk** to answer.
2. **Answer** on any phone or tablet. Once HA sends the first audio packets, the activity shows elapsed call time and the speaker's HA first name, if available.
3. **End the call** or let it ring unanswered for 45 seconds. HA requests removal of the activity and [updates the standard alert](https://companion.home-assistant.io/docs/notifications/notifications-basic/#replacing) to show an ended or missed call.

Delivery, updates and removal can be delayed or fail. Check the card for current call status.

## Fully Kiosk tablet

You can use **one Android tablet** with or without phone notifications. Enable the Protect ring event. Disable any other automation that opens the intercom on this tablet.

1. Enable **Remote Admin** in Fully Kiosk Browser (requires Fully Plus) and add the official [Fully Kiosk Browser integration](https://www.home-assistant.io/integrations/fully_kiosk/) to HA. Sign in to HA in Fully and verify that the tablet user can open the doorbell dashboard, view the camera and control the speaker.
2. Open **Settings → Devices & services → UniFi Doorbell → Configure**. Select **Fully Kiosk tablet** (`tablet_id`). Enter the same trusted **Home Assistant address on the tablet** (`tablet_origin`) that Fully uses, such as `https://ha.example.org:8123`. Include the port if needed. Omit credentials, paths and parameters.
3. Set **Doorbell dashboard path** (`dashboard_path`) to the view with the card, such as `/lovelace/doorbell`. Phones and the tablet share this path. Save. Clear the tablet selection to disable automatic switching.

### Test a ring

1. Leave a different HA dashboard open in Fully and let the screen sleep. Ring the doorbell. The tablet should wake, dismiss the screensaver if necessary and bring Fully to the foreground. The card fills the browser window in the automatically opened view. The microphone stays off and the gate stays untouched.
2. Answer on the tablet or a phone, then end the call. The tablet should return to the dashboard it displayed before the ring. You can also tap **Back** or let the ring go unanswered for 45 seconds.
3. Try navigating elsewhere during a ring. Automatic return only applies while the tablet still shows the marked intercom view. If the previous path was unsupported, the fallback is the home page at the configured HA address. Fully retains its motion and sleep settings and decides when to turn off the screen.

For a 25-second preview without a ring, an HA administrator can send the WebSocket command `unifi_doorbell/tablet_test`. The test wakes the tablet without sending phone alerts or starting the microphone. A real ring takes priority.

## Optional controls

Replace the example IDs with your own. Omit settings you do not use.

```yaml
type: custom:unifi-doorbell-live
gate: cover.example_gate
back_path: /lovelace/overview
```

- `gate` adds **Open gate** when closed and **Close gate** when open, if the cover supports that direction. **Open now** or **Close now** sends one real `cover.open_cover` or `cover.close_cover` command as the signed-in user. Only confirm when you can see that the way is clear. Use **Cancel** to check the controls without moving the gate.
- When HA reports a position, the card requires 0% for closed or 100% for open. Some controllers report “open” even during travel. Intermediate, moving, conflicting or unknown states disable the control. A change of direction or loss of control cancels a pending confirmation. It also expires after ten seconds. The card never retries a command automatically.
- `back_path` sets the local HA destination for **Back** on manually opened cards. The automatic tablet view uses the previous dashboard.
- `source` overrides the device type with `tablet`, `phone` or `browser` when HA has no usable account name. Omit this on shared views.
- `ring` is a fallback for 0.1.x only. Current versions detect the enabled ring event automatically.

## Upgrading to 0.5.1

- **From 0.5.0** — Download 0.5.1 in HACS. When no call is active, reload only the UniFi Doorbell integration and refresh the HA page on each device. The new button works without restarting Core. HACS may still suggest a restart and the loaded Python module may report 0.5.0 until the next Core start.
- **From versions before 0.5.0** — Download 0.5.1 in HACS, restart Core once and reload the HA page on each device, including Fully. Existing phone settings carry over. To enable the tablet, open **Configure** and follow the steps above.
- **If an older card persists** — Use `custom:unifi-doorbell-live`. Only if needed, set the dashboard JavaScript module URL to `/unifi_doorbell/unifi-doorbell-live.js?v=0.5.1`. Update any existing manual resource in place to avoid duplicates. Reload each client. Once the new backend loads the card automatically, remove the extra manual entry.
- **Compatible card-only updates** — With backend 0.2.2 or newer, reload just UniFi Doorbell under **Settings → Devices & services**, then refresh the HA page. Wait for calls to finish first. Changes to Python code take effect at the next Core restart.

## Privacy and support

The browser sends your voice over the authenticated HA connection. UniFi Doorbell 0.5.1 keeps no audio recordings or call history and leaves Protect recording settings unchanged. Your device may retain notifications. A still-running 0.2.0 or 0.2.1 backend can keep the last ten calls in memory until a restart or integration reload.

Hanging up, hiding the card or disconnecting stops transmission. Calls last up to two minutes. HA closes a voice session after four seconds without audio frames.

For issues, include the HA, Protect, browser and HACS versions and a redacted error message. Avoid uploading configuration exports, backups, logs, signed links or real camera images. Use the [English](docs/images/tablet-en.png) or [Polish](docs/images/tablet-pl.png) demo if you need to point out a control.

## Development

```sh
python3 -B -m unittest discover -s tests
node --test tests/test_panel.cjs
```

Offline tests simulate devices. The HA compatibility tests use the versions in the GitHub Actions workflow. Before publishing, stage the intended files and run `python3 -B tests/test_public_files.py`. This checks the Git index for common HA exports, credential patterns and screenshot metadata. Review the diff and visible image content separately. This repository is a custom integration and does not include an open-source license.
