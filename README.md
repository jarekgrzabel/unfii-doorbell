# UniFi Doorbell

[Polska instrukcja](README.pl.md) · [Add to HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) · [Set up in Home Assistant](https://my.home-assistant.io/redirect/config_flow_start/?domain=unifi_doorbell) · [Agent setup guide](docs/AGENT_SETUP.md)

See who's at the door, talk to them and open a gate from the same Home Assistant dashboard. When someone answers, the other screens show who's talking. This community integration handles **one UniFi Protect camera or doorbell** and one active call at a time. [Available features](#device-compatibility) depend on your device and stream.

![Incoming call on the English tablet card with Talk, Listen and optional gate controls](docs/images/tablet-en.png)

*The 0.5.0 card rendered offline with a simulated ring, a fictional gate and a generated illustration in place of camera footage. [Polish screenshot](docs/images/tablet-pl.png).*

Start with the [basic card](#first-installation). Add [phone alerts and iPhone Live Activities](#phone-notifications), [automatic wake and return on a Fully Kiosk tablet](#fully-kiosk-tablet) or [gate control](#optional-controls) as needed. These features work without importing automations. You choose the devices and permissions in your own HA instance.

**HACS installs the integration and its English/Polish card.** Home Assistant (HA) registers the card automatically. You choose where to place it. The package installs no streaming server, Docker container or extra Python packages.

The [manifest](custom_components/unifi_doorbell/manifest.json) tells HA which integrations to load, including UniFi Protect and WebRTC. You still need to connect HA to your Protect console. UniFi Doorbell reuses that connection. You need no second API key or Protect app on your phone.

**Language.** The card uses the HA interface language on each device. It shows Polish for Polish locales and English otherwise. The gate name comes from your HA entity. Set **Notification language** separately in **UniFi Doorbell → Configure**. This one setting covers all selected phones and Live Activities.

## Want help from an AI assistant?

Give your assistant the [setup guide](docs/AGENT_SETUP.md) and this prompt. Enter any credentials directly in HA.

> Follow the UniFi Doorbell setup guide for my installed version. Check compatibility in read-only mode first. Show me which devices and settings would change, how to undo each change and what needs my approval. Leave the gate, microphone and notifications alone during discovery.

## Device compatibility

Starting with 0.6.0, setup checks the entities in Home Assistant and the capabilities reported by Protect. A camera can appear in setup even if its model name is missing or unfamiliar.

| Device | Test status |
| --- | --- |
| G4 Doorbell Pro PoE | Live video, two-way audio and rings verified on hardware in earlier releases. |
| G4 Doorbell Pro (Wi-Fi) | Ready for testing. Two-way audio and rings still need confirmation on this model. |
| Other Protect doorbells and cameras | Untested. Check each feature separately in **Diagnostics**. |

- **Video and listening** work independently of the speaker. **Listen** needs a live audio track from the camera.
- **Talk** needs a matching speaker, WebRTC with audio and a compatible Protect talkback session. Setup never opens that session. The card requests it when you tap **Talk**.
- **Phone alerts and automatic tablet wake** need an enabled Protect doorbell event on the same device. Without it, open the card manually. You can still talk if the audio checks pass.

## Before installing

| Requirement | What to check |
| --- | --- |
| Home Assistant | Core **2026.12.0 or later**. Use HACS / Marketplace or install manually. |
| [UniFi Protect](https://www.home-assistant.io/integrations/unifiprotect/) | Set up the official HA integration with its Protect API key. Enable the main camera (`camera`) and its RTSPS stream. For calls, enable stream audio and the speaker (`media_player`) on the same device. The Protect account needs permission to start talkback. |
| [WebRTC](https://www.home-assistant.io/integrations/web_rtc/) | For calls, HA must deliver **live video and audio** to the card. Home Assistant OS and the official HA Container normally set up [go2rtc](https://www.home-assistant.io/integrations/go2rtc/) automatically with `default_config:`. If you use another setup, verify that HA has a working WebRTC provider for the camera. A separate WebRTC add-on is usually unnecessary. |
| Network for calls | HA sends your voice to the private IPv4 address supplied by Protect over **UDP 7004** using unencrypted Opus/RTP. Use a trusted local network. If you have VLANs, check the route from HA to that address. Never forward this port from the internet. |
| Each phone, tablet or browser | Open HA over **HTTPS**. Grant the signed-in HA user camera access and permission to control the speaker if selected. For calls, use a browser with WebCodecs Opus encoding and allow microphone access. In Fully Kiosk, grant access in Android and in Fully. |

## First installation

1. [Open in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=jarekgrzabel&repository=unfii-doorbell&category=integration) or open **HACS → ⋮ → Custom repositories**. Add `https://github.com/jarekgrzabel/unfii-doorbell` as **Integration**. The spelling is intentional.
2. Download **UniFi Doorbell** and restart Home Assistant Core. For a manual installation, copy `custom_components/unifi_doorbell` into the `custom_components/` folder in your HA configuration directory and restart Core.
3. Go to **Settings → Devices & services → Add integration → UniFi Doorbell**. Choose the main camera. If your doorbell has a separate package camera, select the one facing the visitor.
4. On **Camera features**, review WebRTC, the doorbell event, camera microphone and speaker with talkback API. A question mark means Protect did not report a capability. For calls, select the speaker. Only enabled speakers on the same device and Protect integration entry qualify. Leave it blank or continue without one for video and listening where available. To change your selection later, use **Reconfigure**.
5. On the same screen, **Fast video startup (recommended)** is checked by default. When you finish setup, HA enables [stream preloading](#fast-video-startup) for the selected camera only. Clear the checkbox during initial setup to keep the camera's current setting, even if preloading is already on.
6. If HA reports **WebRTC unavailable**, check the camera stream and wait for HA to finish starting. On this separate screen, leave the preview checkbox unchecked and submit the form to retry. Check it to save with preview only for now.
7. Reload the HA page on every device. Edit a dashboard, add a **Manual** card, preferably in a **Panel** view, and paste the YAML below. A fresh installation needs no separate JavaScript resource.

```yaml
type: custom:unifi-doorbell-live
```

## Fast video startup

HA's [Preload stream](https://www.home-assistant.io/integrations/camera/#streaming-video) setting keeps the camera stream running on the server between visits. This can shorten the wait for live video. The gain depends on the camera, network and client. Preloading uses extra local bandwidth and server resources even when the dashboard is closed. It leaves the tablet free to sleep and never starts a call or turns on your phone or tablet microphone.

To turn preloading on or off later, open **Settings → Devices & services → UniFi Doorbell → Configure** and change **Fast video startup (recommended)**. You can also use **Reconfigure** and select the same camera. This setting applies to every dashboard using that camera. Switching cameras leaves the previous camera's setting intact.

## Diagnostics and first call

Open **Diagnostics** on each client. Check **Speaker**, **Doorbell event** and **Doorbell audio**. The card checks the live stream and browser on that device. Opening the dashboard or diagnostics leaves the microphone off.

While WebRTC connects, the card requests one snapshot through HA. If the image arrives first, a **Snapshot** label distinguishes it from live video. The card discards the still as soon as video starts, when the view closes or after six seconds. If the snapshot fails, WebRTC continues.

**Preload stream** shows the HA setting when the card opens. **Unavailable** means the card could not read it. Opening the card never changes this setting.

**Card start to first video frame** measures the wait from starting the card to displaying live video. **WebRTC offer to answer** measures just the signaling exchange. Both values are in milliseconds and stay on the current client. To compare startup times, reopen the card on the same device with preloading **On** and **Off**.

1. Look for **WebRTC**, a frame rate and **audio**. Tap **Listen** to hear the visitor. A fallback picture or HLS stream alone cannot enable **Talk**.
2. For two-way audio, tap **Test microphone** and speak for five seconds. This test stays on the device.
3. Tap **Talk** and ask someone at the door to confirm they can hear you. **Talkback API** indicates whether the Protect client can request a session. HA checks the returned Opus/RTP session at this point. **Audio to doorbell** shows whether HA sent packets. Only the visitor can confirm audibility.
4. Tap **End call**. Open cards should return to **No active call** without a name. A tablet opened automatically on a ring returns to its previous dashboard.

| Symptom | Next step |
| --- | --- |
| Camera missing | Check that the official Protect integration is loaded and the main camera entity is enabled and available. |
| Speaker missing | Check the camera's device page in HA. Enable its speaker entity if available. If a previously selected speaker was removed or disabled, use **Reconfigure** to select a matching speaker or clear the field for preview. |
| Doorbell event shows **Manual use only** | Enable the Protect doorbell event on the same device if available. A motion event cannot trigger ring alerts. |
| WebRTC unavailable or silent | Check the Protect stream and audio settings. Wait for HA startup, then tap **Reconnect**. If HA offers only HLS, check your WebRTC provider. Reloading go2rtc can interrupt other live views. |
| Unsupported Protect session | The session must use Opus over RTP on local UDP port 7004. The card disables **Talk** for this connection. You can keep watching and listening. |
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

On phones without Live Activities, **Preview** opens the card silently. If HA detects a speaker and talkback support, **Answer** also appears. It opens the card and highlights **Talk** once the stream is ready. Tap **Talk** to enable the microphone. All selected phones receive updates when someone answers, the call ends or the ring goes unanswered.

If HA detects that talkback is unavailable, the alert omits **Answer**. Both the standard alert and the Live Activity open the preview.

### iPhone and Apple Watch

Use iOS 17.2 or later, update the HA Companion App and allow [Live Activities](https://companion.home-assistant.io/docs/notifications/live-activities/) for Home Assistant in iPhone settings. The app needs a stable connection to HA. Set up remote access to use it away from home.

With Live Activities enabled, each ring sends a standard alert with an optional image and **no action buttons**, plus a separate Live Activity on the iPhone. A paired Apple Watch can [mirror the alert](https://support.apple.com/en-us/108369). Reading it on the watch dismisses the alert on the phone. The Live Activity has its own tag and stays available separately. Apple Watch does not support intercom audio. Use the card on a phone or tablet to talk.

1. **Ring** the doorbell. The Live Activity shows the incoming call without a countdown. Tap it on the iPhone to open the dashboard. With preview only, the activity opens the camera and you can skip step 2.
2. **Answer** on any phone or tablet. Once HA sends the first audio packets, the activity shows elapsed call time and the speaker's HA first name, if available.
3. **End the call** or let it ring unanswered for 45 seconds. HA requests removal of the activity and [updates the standard alert](https://companion.home-assistant.io/docs/notifications/notifications-basic/#replacing) to show an ended or missed call.

Delivery, updates and removal can be delayed or fail. Check the card for current call status.

## Fully Kiosk tablet

You can use **one Android tablet** with or without phone notifications. Enable the Protect ring event. Disable any other automation that opens the intercom on this tablet.

1. Enable **Remote Admin** in Fully Kiosk Browser (requires Fully Plus) and add the official [Fully Kiosk Browser integration](https://www.home-assistant.io/integrations/fully_kiosk/) to HA. Sign in to HA in Fully and verify that the tablet user can open the doorbell dashboard, view the camera and control the speaker if selected.
2. Open **Settings → Devices & services → UniFi Doorbell → Configure**. Select **Fully Kiosk tablet** (`tablet_id`). Enter the same trusted **Home Assistant address on the tablet** (`tablet_origin`) that Fully uses, such as `https://ha.example.org:8123`. Include the port if needed. Omit credentials, paths and parameters.
3. Set **Doorbell dashboard path** (`dashboard_path`) to the view with the card, such as `/lovelace/doorbell`. Phones and the tablet share this path. Save. Clear the tablet selection to disable automatic switching.

### Test a ring

1. Leave a different HA dashboard open in Fully and let the screen sleep. Ring the doorbell. The tablet should wake, dismiss the screensaver if necessary and bring Fully to the foreground. The card fills the browser window in the automatically opened view. The microphone stays off and the gate stays untouched.
2. If calls are available, answer on the tablet or a phone, then end the call. The tablet should return to the dashboard it displayed before the ring. You can also tap **Back** or let the ring go unanswered for 45 seconds.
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

## Upgrading to 0.6.2

1. Wait for calls to finish and download 0.6.2 in HACS. **Upgrading preserves your current camera settings**, including preloading.
2. **If 0.6.0 or 0.6.1 is running**, you can use the new card without restarting Core. Reload only UniFi Doorbell in **Settings → Devices & services**, then refresh the HA page on each client, including Fully. Open the card manually to check **Diagnostics → Preload stream**. The automatic fullscreen tablet view hides diagnostics.
3. **The new setup and settings controls need a Core restart.** Until then, HACS may show a pending restart and the backend will report its previous version. Earlier backends need a Core restart before using this release.
4. If an older card persists, use `custom:unifi-doorbell-live`. If you previously added a manual JavaScript resource, update it in place to `/unifi_doorbell/unifi-doorbell-live.js?v=0.6.2` and refresh each client. Avoid duplicate resources.

## Privacy and support

The browser sends your voice over the authenticated HA connection. UniFi Doorbell 0.6.2 keeps no audio recordings or call history and leaves Protect recording settings unchanged. Your device may retain notifications. A still-running 0.2.0 or 0.2.1 backend can keep the last ten calls in memory until a restart or integration reload.

Hanging up, hiding the card or disconnecting stops transmission. Calls last up to two minutes. HA closes a voice session after four seconds without audio frames.

To [report compatibility](https://github.com/jarekgrzabel/unfii-doorbell/issues), share the product model, Wi-Fi or PoE variant, software versions (integration, HA, Protect and browser) and separate results for video, listening, speech heard at the door and ring detection. Mark untested features explicitly.

For errors, include only the redacted message. Omit names, entity IDs, device identifiers, IP and MAC addresses, logs, signed links, configuration exports, backups and camera images. Use the [English](docs/images/tablet-en.png) or [Polish](docs/images/tablet-pl.png) demo if you need to point out a control.

## Development

```sh
python3 -B -m unittest discover -s tests
node --test tests/test_panel.cjs
```

Offline tests simulate devices. The HA compatibility tests use the versions in the GitHub Actions workflow. Before publishing, stage the intended files and run `python3 -B tests/test_public_files.py`. This checks the Git index for common HA exports, credential patterns and screenshot metadata. Review the diff and visible image content separately. This repository is a custom integration and does not include an open-source license.
