/* UniFi Doorbell. The server selects the camera. The browser only requests
 * microphone access when the user explicitly starts a call or local test.
 */
(() => {
  "use strict";
  const TAG = "unifi-doorbell";
  if (customElements.get(TAG)) return;

  const codec = {
    codec: "opus", sampleRate: 48000, numberOfChannels: 1, bitrate: 32000,
    opus: { format: "opus", frameDuration: 20000 },
  };
  const page = `
<style>
:host{display:block;color:#f5f8fc;--shade:#a6b8c8;--line:#314255;--mint:#61deb6;--ink:#131f2e}
*{box-sizing:border-box}
 [hidden]{display:none!important}
main{background:#0b1521;min-height:calc(100dvh - var(--header-height,56px));padding:clamp(10px,1.5vw,25px);font:500 clamp(14px,1.4vw,18px)/1.36 Roboto,system-ui,sans-serif}
header,.row,.buttons,button{display:flex;align-items:center;gap:10px}
header,.row{justify-content:space-between}
header{margin-bottom:14px}
h1,h2,p{margin:0}
h1{font-size:clamp(20px,2.1vw,30px);letter-spacing:-.03em}
h2{font-size:1.1em;color:var(--shade);font-weight:500}
small{font-size:.87em;color:var(--shade)}
article{display:grid;grid-template-columns:minmax(0,1.95fr) minmax(255px,1fr);gap:clamp(12px,1.5vw,22px);align-items:start}
section{min-width:0}
aside{display:grid;gap:12px}
.box{padding:clamp(14px,1.55vw,24px);background:var(--ink);border:1px solid var(--line);border-radius:18px}
.feed{position:relative;background:#060b12;border-radius:18px;overflow:hidden;display:grid;place-items:center;aspect-ratio:4/3;max-height:calc(100dvh - 310px);width:100%;min-height:220px}
video{width:100%;height:100%;object-fit:contain;position:absolute;inset:0}
.tag{position:absolute;top:12px;left:12px;background:#07101bd9;border-radius:26px;padding:6px 12px;display:flex;gap:8px;align-items:center;color:#e3edf6;font-size:.87em}
#dot{background:#f1ad6e;width:9px;height:9px;border-radius:50%}
#dot.on{background:var(--mint)}
#fallback{width:100%;height:100%;position:absolute;inset:0;overflow:auto}
#retry{z-index:1}
button{color:#f4f8fc;background:#25394f;border:1px solid #ffffff0f;font:inherit;min-height:54px;padding:11px 15px;border-radius:14px;cursor:pointer;line-height:1.15;justify-content:center;touch-action:manipulation}
button:active{filter:brightness(.85)}
button:focus-visible{outline:3px solid #fff;outline-offset:3px}
button:disabled{opacity:.52;cursor:default}
ha-icon{--mdc-icon-size:24px;flex-shrink:0}
.buttons{margin-top:12px;flex-wrap:wrap}
.buttons button{flex:1}
#back{font-size:.9em;padding:8px 13px;min-height:42px}
#call{background:var(--mint);color:#082923;font-weight:650}
#call.end,#confirm{background:#c9444c;color:white}
#listen.active{background:#345e86}
.gate{color:#94cfff;--mdc-icon-size:30px}
#gate-name{overflow-wrap:anywhere}
#state{font-size:clamp(22px,2.25vw,34px);line-height:1.4;font-weight:600;margin:6px 0 14px}
#open{background:#badcff;color:#10273c;font-weight:600;width:100%}
#choice button{padding:10px 6px}
#test{width:100%;min-height:46px;margin:12px 0 0}
.meter{height:7px;overflow:hidden;background:#304052;margin:12px 0;border-radius:4px}
.meter div{height:100%;background:var(--mint);width:0}
#prompt{margin-top:10px;color:#d4e5f4;font-size:.92em}
#prompt:empty{display:none}
#info{margin-top:8px;min-height:1.5em;color:var(--shade);font-size:.91em;overflow-wrap:anywhere}
#info.error{color:#ffb6ac}
#support{display:block}
#micstate{margin:8px 0;font-size:1.04em}
#notice{display:flex;align-items:center;gap:10px;background:var(--ink);color:#c3d5e7;padding:9px 14px;border-radius:12px;margin-bottom:12px}
#notice[data-state=active]{background:#194537;color:#a6f1d8}
#notice[data-state=ringing],#notice[data-state=connecting]{background:#41311e;color:#ffda99}
#notice[data-state=missed]{background:#46292d;color:#ffc2bb}
#callState,#history li span{overflow-wrap:anywhere}
#callTime,#history time{flex:none;font-size:.88em;font-variant-numeric:tabular-nums;margin-left:auto}
#notice[data-state=idle] #callTime{max-width:52%;overflow-wrap:anywhere;text-align:right}
#history{padding-block:0}
#history summary{padding:13px 0;cursor:pointer}
#history ul{margin:0;padding:0}
#history li{display:flex;align-items:center;gap:8px;border-top:1px solid var(--line);padding:10px 0;font-size:.92em}
#history time{color:var(--shade)}
@media(max-width:720px){article{grid-template-columns:1fr}
.feed{min-height:180px;max-height:43dvh}
header{margin-bottom:10px}
button{padding:10px;min-height:48px}
.box{padding:14px}
aside{gap:10px}
}
@media(max-height:670px) and (min-width:721px){main{padding:10px}
header{margin-bottom:8px}
.box{padding:12px}
.buttons{margin-top:9px}
#state{margin:3px 0 8px}
button{min-height:47px}
aside{gap:8px}
.feed{max-height:calc(100dvh - 275px)}
}
</style>
<main>
<header>
  <h1 data-label="title"></h1>
  <button id="back" hidden><ha-icon icon="mdi:arrow-left"></ha-icon><span data-label="back"></span></button>
</header>
<div id="notice" role="status" aria-atomic="true" hidden>
  <ha-icon id="callIcon"></ha-icon><strong id="callState"></strong><span id="callTime"></span>
</div>
<article>
  <section>
    <div class="feed">
      <video muted autoplay playsinline disablepictureinpicture></video>
      <div id="fallback" hidden></div>
      <div class="tag"><span id="dot"></span><span id="live"></span></div>
      <button id="retry" hidden><ha-icon icon="mdi:refresh"></ha-icon><span data-label="retry"></span></button>
    </div>
    <div class="buttons">
      <button id="listen" disabled><ha-icon></ha-icon><span></span></button>
      <button id="call" disabled><ha-icon></ha-icon><span></span></button>
    </div>
    <p id="info" role="status"></p>
  </section>
  <aside>
    <div id="gate" class="box" hidden>
      <div class="row"><h2 id="gate-name"></h2><ha-icon class="gate" icon="mdi:gate"></ha-icon></div>
      <div id="state" aria-live="polite"></div>
      <button id="open" disabled><ha-icon icon="mdi:gate-open"></ha-icon><span data-label="openGate"></span></button>
      <div id="choice" hidden>
        <p data-label="confirmGate"></p>
        <div class="buttons">
          <button id="cancel" data-label="cancel"></button>
          <button id="confirm" data-label="confirm" disabled></button>
        </div>
      </div>
      <p id="prompt" role="status"></p>
    </div>
    <div class="box">
      <div class="row"><h2 data-label="mic"></h2><ha-icon id="mic" icon="mdi:microphone-off"></ha-icon></div>
      <div id="micstate" aria-live="polite"></div>
      <div class="meter"><div id="level"></div></div>
      <small id="support"></small>
      <button id="test" disabled><ha-icon></ha-icon><span></span></button>
    </div>
    <details id="history" class="box" hidden>
      <summary data-label="history"></summary>
      <ul id="recent"></ul>
    </details>
  </aside>
</article>
</main>`;

  // English fallback and Polish. The template is static, all values use textContent.
  const labels = {
    title: ["Video doorbell", "Wideodomofon"],
    back: ["Back", "Wróć"],
    ring: ["Someone rang the doorbell", "Ktoś nacisnął dzwonek"],
    idle: ["No active call", "Brak aktywnej rozmowy"],
    tablet: ["Tablet", "Tablet"],
    phone: ["Phone", "Telefon"],
    browser: ["Browser", "Przeglądarka"],
    reserving: ["Someone is connecting…", "Ktoś się łączy…"],
    activeCall: ["On the call", "Rozmawia"],
    anonymousCall: ["Call in progress", "Rozmowa w toku"],
    answered: ["Answered", "Odebrano"],
    tabletActive: ["Call in progress on the tablet", "Rozmowa na tablecie"],
    tabletAnswered: ["Answered on the tablet", "Odebrano na tablecie"],
    missed: ["Unanswered in HA", "Nieodebrane w HA"],
    inUse: ["In use", "Zajęte"],
    history: ["Recent calls in HA", "Ostatnie połączenia w HA"],
    retry: ["Reconnect", "Ponów połączenie"],
    listen: ["Listen", "Odsłuch"],
    mute: ["Mute", "Wycisz odsłuch"],
    talk: ["Talk", "Rozmawiaj"],
    end: ["End call", "Zakończ"],
    mic: ["Microphone", "Mikrofon"],
    off: ["Off", "Wyłączony"],
    test: ["Test microphone · 5 s", "Test mikrofonu · 5 s"],
    stopTest: ["Stop test", "Zatrzymaj test"],
    openGate: ["Open gate", "Otwórz bramę"],
    confirmGate: ["Open this gate?", "Otworzyć tę bramę?"],
    cancel: ["Cancel", "Anuluj"],
    confirm: ["Open now", "Otwórz teraz"],
    closed: ["Closed", "Zamknięta"],
    open: ["Open", "Otwarta"],
    opening: ["Opening", "Otwieranie"],
    closing: ["Closing", "Zamykanie"],
    unknown: ["Unavailable", "Brak danych"],
    canceled: ["Canceled. No command sent.", "Anulowano. Nie wysłano polecenia."],
    expired: ["Confirmation expired.", "Potwierdzenie wygasło."],
    sending: ["Sending command…", "Wysyłam polecenie…"],
    sent: ["Command sent. Check the gate.", "Wysłano polecenie. Sprawdź stan bramy."],
    unconfirmed: ["No confirmation. Check the gate.", "Brak potwierdzenia. Sprawdź bramę."],
    intro: ["Listen plays doorbell audio. Talk also turns on the microphone.", "Odsłuch włącza dźwięk z dzwonka. Rozmawiaj włącza też mikrofon."],
    checking: ["Checking audio support…", "Sprawdzam obsługę rozmów…"],
    unsupported: ["Microphone access or Opus unavailable. Check HTTPS and browser support.", "Brak dostępu do mikrofonu lub kodera Opus. Sprawdź HTTPS i przeglądarkę."],
    ready: ["Ready to talk. The microphone test stays local.", "Możesz rozmawiać. Test mikrofonu działa lokalnie."],
    unavailable: ["Check the UniFi Doorbell integration and permissions.", "Sprawdź integrację UniFi Doorbell i uprawnienia."],
    cameraConnecting: ["Connecting to camera…", "Łączenie z kamerą…"],
    live: ["Live · WebRTC", "Na żywo · WebRTC"],
    fps: [" fps", " kl./s"],
    noRtc: ["WebRTC unavailable", "Brak WebRTC"],
    fallback: ["WebRTC failed. The backup view may be delayed.", "Nie udało się połączyć przez WebRTC. Widok zapasowy może mieć opóźnienie."],
    listenAgain: ["Tap Listen again.", "Dotknij ponownie przycisku odsłuchu."],
    connecting: ["Connecting…", "Łączenie…"],
    testPrompt: ["Speak a few words. This test sends no audio.", "Powiedz kilka słów. Ten test niczego nie wysyła."],
    permission: ["Allow microphone access if prompted.", "Zezwól na użycie mikrofonu, jeśli przeglądarka o to poprosi."],
    timeout: ["Connection timed out.", "Przekroczono czas łączenia."],
    suspended: ["The browser suspended audio.", "Przeglądarka wstrzymała dźwięk."],
    disconnected: ["Microphone disconnected.", "Mikrofon został odłączony."],
    encoderError: ["Cannot encode Opus audio.", "Nie można zakodować głosu w Opus."],
    lag: ["Audio latency is too high. Try again.", "Za duże opóźnienie. Spróbuj ponownie."],
    frames: ["Audio frames sent by HA · ", "Ramki dźwięku wysłane przez HA · "],
    sendFailed: ["Audio transmission failed", "Błąd transmisji dźwięku"],
    local: ["Local test · ", "Test lokalny · "],
    talking: ["Talking · ", "Nadajesz · "],
    noAudio: ["No audio frames. Check the microphone.", "Brak ramek audio. Sprawdź dostęp do mikrofonu."],
    testOk: ["Microphone works. No audio sent.", "Mikrofon działa. Test lokalny, bez transmisji."],
    testFailed: ["No sound detected. Check the microphone.", "Brak wykrytego głosu. Sprawdź mikrofon."],
    limit: ["Call ended after 2 minutes.", "Zakończono po 2 minutach."],
    denied: ["Microphone permission denied. Check the app and device settings.", "Brak zgody na mikrofon. Sprawdź ustawienia aplikacji i urządzenia."],
    startFailed: ["Could not start audio", "Nie można uruchomić dźwięku"],
    busy: ["Someone else is using the intercom.", "Ktoś już korzysta z domofonu."],
    changed: ["The camera changed. Refresh the dashboard before calling.", "Zmieniono kamerę. Odśwież panel przed rozmową."],
    testStopped: ["Test stopped.", "Test zatrzymany."],
    ended: ["Call ended. ", "Rozmowa zakończona. "],
  };

  function shortName(name) {
    const first = name?.trim().split(/\s+/, 1)[0];
    if (!first || first.includes("@")) return "";
    return [...first.replace(/\p{C}/gu, "")].slice(0, 32).join("");
  }

  class UniFiDoorbell extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" }).innerHTML = page;
      this.el = selector => this.shadowRoot.querySelector(selector);
      this.video = this.el("video");
      this.visibility = () => document.hidden ? this.leave() : this.launch();
      this.el("#back").onclick = () => {
        if (!this.config?.back_path) return;
        this.leave();
        history.pushState(null, "", this.config.back_path);
        window.dispatchEvent(new CustomEvent("location-changed"));
      };
      this.el("#listen").onclick = () => this.listen(this.video.muted);
      for (const id of ["test", "call"]) {
        this.el("#" + id).onclick = event => {
          if (this.mic) this.stopMic();
          else if (event.isTrusted) this.startMic(id === "test");
        };
      }
      this.el("#retry").onclick = () => { this.leave(); this.launch(); };
      this.el("#open").onclick = () => this.askGate();
      this.el("#cancel").onclick = () => this.resetGate(this.t("canceled"));
      this.el("#confirm").onclick = event => this.openGate(event);
    }

    setConfig({ gate, ring, back_path, camera, source }) {
      if (camera !== undefined) throw new Error("Select the camera in the UniFi Doorbell integration.");
      if (gate != null && (typeof gate !== "string" || !/^cover\.[a-z0-9_]+$/.test(gate))) {
        throw new Error("gate must be a cover entity ID.");
      }
      if (ring != null && (typeof ring !== "string" || !/^event\.[a-z0-9_]+$/.test(ring))) {
        throw new Error("ring must be an event entity ID.");
      }
      if (back_path != null && (typeof back_path !== "string" || !/^\/(?!\/)[^\s\\\x00-\x1f]*$/.test(back_path))) {
        throw new Error("back_path must be a local path starting with /.");
      }
      if (source != null && !["tablet", "phone", "browser"].includes(source)) {
        throw new Error("source must be tablet, phone or browser.");
      }
      this.config = { gate, ring, back_path, source };
      if (this.call?.state === "idle") this.renderCalls();
      this.el("#gate").hidden = !gate;
      this.el("#back").hidden = !back_path;
      this.resetGate("");
      this.updateGate();
      this.updateRing();
      this.launch();
    }

    getCardSize() { return 9; }

    set hass(hass) {
      const userChanged = this.h?.user?.name !== hass.user?.name;
      this.h = hass;
      const language = /^pl(?:-|$)/i.test(hass.locale?.language || hass.language) ? 1 : 0;
      if (language !== this.language) {
        this.language = language;
        for (const node of this.shadowRoot.querySelectorAll("[data-label]")) {
          node.textContent = this.t(node.dataset.label);
        }
        this.renderCalls();
        this.buttons();
      } else if (userChanged && this.call?.state === "idle") this.renderCalls();
      this.updateGate();
      this.updateRing();
      if (hass.connected === false) { this.leave(); return; }
      if (this.fallback) this.fallback.hass = hass;
      this.launch();
    }

    connectedCallback() {
      document.addEventListener("visibilitychange", this.visibility);
      this.updateRing();
      this.launch();
    }

    disconnectedCallback() {
      document.removeEventListener("visibilitychange", this.visibility);
      clearTimeout(this.ringTimer);
      this.ring = null;
      this.leave();
    }

    t(key) { return labels[key][this.language || 0]; }
    txt(id, value) { this.el("#" + id).textContent = value; }
    info(value, error = false) {
      this.txt("info", value);
      this.el("#info").classList.toggle("error", error);
    }

    updateRing() {
      const last = this.config?.ring && this.h?.states[this.config.ring]?.state;
      if (last === this.ring) return;
      this.ring = last;
      clearTimeout(this.ringTimer);
      const left = Date.parse(last) + 30000 - Date.now();
      if (left > 0 && left <= 30000) {
        this.ringTimer = setTimeout(() => this.renderCalls(), left);
      }
      this.renderCalls();
    }

    callSource() {
      if (this.config.source) return this.config.source;
      const ua = navigator.userAgent || "";
      if (window.fully || /Fully|SM-X20[05]|iPad|Tablet/i.test(ua) ||
          (/Android/i.test(ua) && !/Mobile/i.test(ua)) ||
          (/Macintosh/i.test(ua) && navigator.maxTouchPoints > 1)) return "tablet";
      return /Mobile|iPhone|Android/i.test(ua) ? "phone" : "browser";
    }

    get occupied() {
      return this.call?.state === "active" || this.call?.state === "connecting";
    }

    callText(call) {
      if (call.state === "ringing") return this.t("ring");
      if (call.state === "connecting") return this.t("reserving");
      if (call.state === "missed") return this.t("missed");
      if (call.state === "idle") return this.t("idle");
      const active = call.state === "active";
      const name = shortName(call.name);
      if (name) return this.t(active ? "activeCall" : "answered") + " · " + name;
      if (call.source === "tablet") return this.t(active ? "tabletActive" : "tabletAnswered");
      const label = this.t(active ? "anonymousCall" : "answered");
      return ["phone", "browser"].includes(call.source) ? label + " · " + this.t(call.source) : label;
    }

    callTime(call) {
      if (call.state === "idle") {
        const name = shortName(this.h?.user?.name);
        const device = this.t(this.callSource());
        return name && name !== device ? name + " · " + device : device;
      }
      const stamp = call.answered_at ?? call.ring_at ?? call.ended_at;
      if (stamp == null) return "";
      const recent = call.state === "ended" || call.state === "missed";
      return new Intl.DateTimeFormat(this.language ? "pl-PL" : "en-US", {
        ...(recent && { day: "numeric", month: "short" }), hour: "2-digit", minute: "2-digit",
      }).format(stamp * 1000);
    }

    renderCalls() {
      // The configured event remains a fallback. A delayed ring must not
      // replace an answer, even if the answer came just a few seconds ago.
      let call = this.call;
      const ring = Date.parse(this.ring);
      const age = Date.now() - ring;
      const last = Math.max(call?.ring_at || 0, call?.answered_at || 0, call?.ended_at || 0);
      if (!this.occupied && age >= 0 && age < 30000 && (!last || ring > last * 1000)) {
        call = { state: "ringing", ring_at: ring / 1000 };
      }
      const notice = this.el("#notice");
      notice.hidden = !call;
      if (call) {
        const icon = {
          idle: "phone-outline", ringing: "bell-ring", connecting: "phone-forward",
          active: "phone-in-talk", ended: "phone-incoming", missed: "phone-missed",
        }[call.state];
        notice.setAttribute("data-state", call.state);
        this.el("#callIcon").setAttribute("icon", "mdi:" + icon);
      }
      this.txt("callState", call ? this.callText(call) : "");
      this.txt("callTime", call ? this.callTime(call) : "");
      const recent = this.call?.history || [];
      this.el("#history").hidden = !recent.length;
      this.el("#recent").replaceChildren(...recent.map(item => {
        const row = document.createElement("li");
        const label = document.createElement("span");
        const time = document.createElement("time");
        label.textContent = this.callText(item);
        time.textContent = this.callTime(item);
        row.append(label, time);
        return row;
      }));
    }

    setCall(call) {
      this.call = call;
      // Another screen may have answered during the local permission prompt.
      // Once /start was sent, rely on its ownership check (we may be the owner).
      if (this.occupied && this.mic && !this.mic.test && !this.mic.requested) {
        this.stopMic(this.t("busy"), true);
      }
      this.renderCalls();
      this.buttons();
    }

    async watchCalls(run) {
      const current = () => this.run === run;
      try {
        const unsub = await this.h.connection.subscribeMessage(call => {
          if (current()) this.setCall(call);
        }, { type: "unifi_doorbell/subscribe" });
        if (current()) run.unsubscribe = unsub;
        else await unsub();
      } catch {
        // Fall back to the same authenticated read if subscriptions fail.
        const poll = async () => {
          if (!current()) return;
          let status;
          try { status = await this.rpc("status"); } catch {}
          if (!current()) return;
          this.setCall(status?.camera === run.camera ? status.call : null);
          run.callTimer = setTimeout(poll, 3000);
        };
        if (current()) run.callTimer = setTimeout(poll, 3000);
      }
    }

    updateGate() {
      const gate = this.config?.gate;
      const cover = gate && this.h?.states[gate];
      const state = cover?.state;
      this.allowed = state === "closed" && !!(cover.attributes.supported_features & 1) && !!this.h.connected;
      this.el("#open").disabled = !this.allowed || !!this.gateBusy;
      if (!this.allowed && this.confirmUntil) this.resetGate("");
      if (!gate) return;
      this.txt("gate-name", cover?.attributes.friendly_name || gate);
      this.txt("state", this.t(["closed", "open", "opening", "closing"].includes(state) ? state : "unknown"));
    }

    resetGate(message) {
      clearTimeout(this.cancelTimer);
      clearTimeout(this.readyTimer);
      this.confirmUntil = 0;
      this.el("#choice").hidden = true;
      this.el("#open").hidden = false;
      this.el("#confirm").disabled = true;
      this.txt("prompt", message);
    }

    askGate() {
      if (!this.allowed || this.gateBusy || this.confirmUntil) return;
      this.resetGate("");
      this.el("#choice").hidden = false;
      this.el("#open").hidden = true;
      this.confirmUntil = Date.now() + 10000;
      this.readyTimer = setTimeout(() => this.el("#confirm").disabled = false, 1000);
      this.cancelTimer = setTimeout(() => this.resetGate(this.t("expired")), 10000);
    }

    async openGate(event) {
      const gate = this.config?.gate;
      if (!event.isTrusted || !gate || document.hidden || this.el("#confirm").disabled ||
          Date.now() >= this.confirmUntil || !this.allowed || this.gateBusy ||
          !this.h.connected || this.h.states[gate]?.state !== "closed") return;
      this.resetGate(this.t("sending"));
      this.gateBusy = true;
      this.updateGate();
      try {
        await this.h.callService("cover", "open_cover", { entity_id: gate });
        if (gate === this.config.gate) this.txt("prompt", this.t("sent"));
      } catch {
        if (gate === this.config.gate) this.txt("prompt", this.t("unconfirmed"));
      } finally {
        setTimeout(() => { this.gateBusy = false; this.updateGate(); }, 4500);
      }
    }

    launch() {
      if (!this.config || !this.h || this.h.connected === false || !this.isConnected || document.hidden || this.run) return;
      const run = this.run = {};
      this.info(this.t("intro"));
      this.txt("micstate", this.t("off"));
      this.txt("support", this.t("checking"));
      this.txt("live", this.t("cameraConnecting"));
      this.el("#retry").hidden = true;
      this.connect(run);
    }

    leave() {
      const run = this.run;
      this.run = null;
      clearTimeout(run?.callTimer);
      if (run?.unsubscribe) Promise.resolve(run.unsubscribe()).catch(() => {});
      this.stopMic();
      this.closeStream();
      this.resetGate("");
      this.ready = this.capable = false;
      this.setCall(null);
    }

    async connect(run) {
      // Viewing does not depend on microphone access or browser encoder support.
      let status;
      try {
        status = await this.rpc("status");
        if (!/^camera\.[a-z0-9_]+$/.test(status.camera)) throw new Error();
      } catch {
        if (this.run !== run) return;
        this.txt("live", this.t("unknown"));
        this.txt("support", this.t("unavailable"));
        this.info(this.t("unavailable"), true);
        this.el("#retry").hidden = false;
        return;
      }
      if (this.run !== run) return;
      run.camera = status.camera;
      if (status.call) {
        this.setCall(status.call);
        this.watchCalls(run);
      }
      this.receive(run);
      let supported = false;
      try {
        supported = !!(isSecureContext && navigator.mediaDevices?.getUserMedia && window.AudioData &&
          window.AudioEncoder && (await AudioEncoder.isConfigSupported(codec)).supported);
      } catch {}
      if (this.run !== run) return;
      this.capable = supported;
      this.ready = supported && status.ready === true;
      this.txt("support", this.t(!supported ? "unsupported" : this.ready ? "ready" : "unavailable"));
      this.buttons();
    }

    closeStream() {
      const rx = this.rx;
      this.rx = null;
      if (rx) {
        clearTimeout(rx.timer);
        clearInterval(rx.stats);
        rx.pc?.close();
        rx.unsub?.().catch(() => {});
        rx.stream?.getTracks().forEach(track => track.stop());
      }
      this.video.srcObject = null;
      this.video.muted = true;
      this.video.onplaying = this.video.onresize = null;
      this.fallback = null;
      this.el("#fallback").replaceChildren();
      this.el("#fallback").hidden = true;
      this.el("#dot").classList.remove("on");
      this.el("#listen").disabled = true;
    }

    async receive(run) {
      const camera = run.camera;
      const rx = this.rx = {};
      const current = () => this.rx === rx && this.run === run;
      const fail = () => { if (current()) this.failed(run); };
      rx.timer = setTimeout(fail, 18000);
      try {
        const { configuration, dataChannel } = await this.h.callWS({
          type: "camera/webrtc/get_client_config", entity_id: camera,
        });
        if (!current()) return;
        const pc = rx.pc = new RTCPeerConnection(configuration);
        const stream = rx.stream = new MediaStream();
        if (dataChannel) pc.createDataChannel(dataChannel);
        pc.addTransceiver("audio", { direction: "recvonly" });
        pc.addTransceiver("video", { direction: "recvonly" });

        const local = [], remote = [];
        let sid, answered = false;
        const send = candidate => this.h.callWS({
          type: "camera/webrtc/candidate", entity_id: camera, session_id: sid, candidate,
        }).catch(() => {});
        const add = c => pc.addIceCandidate(c.sdpMid == null && c.sdpMLineIndex == null
          ? { ...c, sdpMid: "0" } : c).catch(() => {});
        pc.onicecandidate = ({ candidate }) => {
          if (!candidate?.candidate || !current()) return;
          if (sid) send(candidate.toJSON());
          else local.push(candidate.toJSON());
        };
        pc.onconnectionstatechange = () => { if (pc.connectionState === "failed") fail(); };
        pc.ontrack = ({ track }) => {
          if (!current()) return;
          stream.addTrack(track);
          this.buttons();
          this.video.play().catch(() => {});
        };
        this.video.onplaying = this.video.onresize = () => {
          if (!current() || !this.video.videoWidth || this.video.paused || rx.live) return;
          clearTimeout(rx.timer);
          rx.live = true;
          this.el("#dot").classList.add("on");
          this.txt("live", this.t("live"));
          this.buttons();
          this.watchStream(rx, current, fail);
        };
        this.video.muted = true;
        this.video.srcObject = stream;
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        if (!current()) return;
        const unsub = await this.h.connection.subscribeMessage(async ev => {
          if (!current()) return;
          try {
            if (ev.type === "session") {
              sid = ev.session_id;
              local.splice(0).forEach(send);
            }
            if (ev.type === "answer") {
              await pc.setRemoteDescription({ type: "answer", sdp: ev.answer });
              answered = true;
              remote.splice(0).forEach(add);
            }
            if (ev.type === "candidate") {
              if (answered) add(ev.candidate);
              else remote.push(ev.candidate);
            }
            if (ev.type === "error") fail();
          } catch { fail(); }
        }, { type: "camera/webrtc/offer", entity_id: camera, offer: offer.sdp });
        if (!current()) { await unsub(); return; }
        rx.unsub = unsub;
      } catch { fail(); }
    }

    watchStream(rx, current, fail) {
      let previous, stalls = 0;
      rx.stats = setInterval(async () => {
        if (!current()) return;
        try {
          const stats = await rx.pc.getStats();
          if (!current()) return;
          let frames = 0, audio = 0;
          stats.forEach(v => {
            if (v.type !== "inbound-rtp") return;
            if (v.kind === "video") frames += v.framesDecoded || 0;
            if (v.kind === "audio") audio += v.packetsReceived || 0;
          });
          const now = performance.now();
          if (previous) {
            const delta = frames - previous.frames;
            stalls = delta > 0 ? 0 : stalls + 1;
            if (stalls >= 4) { fail(); return; }
            if (delta > 0) {
              const fps = Math.round(delta * 1000 / (now - previous.now));
              this.txt("live", "WebRTC · " + fps + this.t("fps") + (audio > previous.audio ? " · audio" : ""));
            }
          }
          previous = { frames, audio, now };
        } catch {}
      }, 3000);
    }

    async failed(run) {
      this.stopMic();
      this.closeStream();
      this.buttons();
      this.txt("live", this.t("noRtc"));
      this.el("#retry").hidden = false;
      this.info(this.t("fallback"), true);
      try {
        const helpers = await window.loadCardHelpers();
        if (run !== this.run) return;
        const card = helpers.createCardElement({
          type: "picture-entity", entity: run.camera, camera_view: "live", show_name: false,
          show_state: false, tap_action: { action: "none" }, hold_action: { action: "none" },
        });
        this.fallback = card;
        card.hass = this.h;
        this.el("#fallback").replaceChildren(card);
        this.el("#fallback").hidden = false;
      } catch {}
    }

    listen(enabled) {
      this.video.muted = !enabled;
      if (enabled) this.video.play().catch(() => {
        this.video.muted = true;
        this.buttons();
        this.info(this.t("listenAgain"), true);
      });
      this.buttons();
    }

    buttons() {
      const audio = !!this.rx?.stream?.getAudioTracks().some(track => track.readyState === "live");
      const talking = !!this.mic && !this.mic.test;
      const testing = !!this.mic?.test;
      const button = (id, label, icon, disabled) => {
        const btn = this.el("#" + id);
        btn.querySelector("span").textContent = this.t(label);
        btn.querySelector("ha-icon").setAttribute("icon", "mdi:" + icon);
        btn.disabled = disabled;
      };
      button("listen", this.video.muted ? "listen" : "mute", this.video.muted ? "volume-high" : "volume-off", !audio);
      this.el("#listen").classList.toggle("active", !this.video.muted);
      button("call", talking ? "end" : this.occupied ? "inUse" : "talk", talking ? "phone-hangup" : "phone",
        !talking && (this.occupied || !audio || !this.rx?.live || !this.ready || testing));
      this.el("#call").classList.toggle("end", talking);
      if (this.ready) this.txt("support", this.t(this.occupied && !talking ? "busy" : "ready"));
      button("test", testing ? "stopTest" : "test", "waveform", talking || !this.capable);
    }

    rpc(command, data = {}) {
      return this.h.callWS({ type: "unifi_doorbell/" + command, ...data });
    }

    async startMic(test) {
      if (this.mic || document.hidden || !this.capable ||
          (!test && (this.occupied || !this.ready || !this.rx?.live || !this.run?.camera))) return;
      const m = this.mic = { test, max: 0, encoded: 0, sent: 0, inflight: 0, frames: [], clock: 0 };
      const current = () => m === this.mic;
      const error = key => { if (current()) this.stopMic(this.t(key), true); };
      this.buttons();
      this.txt("micstate", this.t("connecting"));
      this.info(this.t(test ? "testPrompt" : "permission"));
      m.timeout = setTimeout(() => error("timeout"), 20000);
      try {
        const ctx = m.ctx = new AudioContext({ sampleRate: 48000, latencyHint: "interactive" });
        ctx.resume().catch(() => error("suspended"));
        if (!test) this.listen(true);
        const stream = await navigator.mediaDevices.getUserMedia({
          video: false,
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
        });
        if (!current()) { stream.getTracks().forEach(track => track.stop()); return; }
        m.stream = stream;
        stream.getAudioTracks()[0].onended = () => error("disconnected");
        if (ctx.sampleRate !== 48000) throw new Error("sample_rate");
        if (!test) {
          // The server compares this camera to its own configuration before starting.
          m.requested = true;
          const res = await this.rpc("start", { camera: this.run.camera, source: this.callSource() });
          if (!res.session) throw new Error("no_session");
          if (!current()) { this.rpc("stop", { session: res.session }).catch(() => {}); return; }
          m.session = res.session;
        }
        m.encoder = new AudioEncoder({
          error: () => error("encoderError"),
          output: chunk => {
            if (!current()) return;
            m.encoded++;
            if (test) return;
            const data = new Uint8Array(chunk.byteLength);
            chunk.copyTo(data);
            m.frames.push(btoa(String.fromCharCode(...data)));
            if (m.frames.length < 3) return;
            if (m.inflight >= 8) { error("lag"); return; }
            m.inflight++;
            this.rpc("send", { session: m.session, frames: m.frames.splice(0) }).then(r => {
              if (!current()) return;
              m.inflight--;
              m.sent += r.sent;
              if (m.sent === 3 || m.sent % 24 === 0) this.info(this.t("frames") + m.sent);
            }).catch(() => error("sendFailed"));
          },
        });
        m.encoder.configure(codec);
        const source = m.source = ctx.createMediaStreamSource(stream);
        const handle = pcm => {
          if (!current()) return;
          let peak = 0;
          for (let i = 0; i < pcm.length; i++) peak = Math.max(peak, Math.abs(pcm[i]));
          m.max = Math.max(m.max, peak);
          if (m.clock % 5 === 0) this.el("#level").style.width = Math.min(100, Math.sqrt(peak) * 140) + "%";
          const frame = new AudioData({
            format: "f32", sampleRate: 48000, numberOfFrames: 960, numberOfChannels: 1,
            timestamp: 20000 * m.clock++, data: pcm,
          });
          try { m.encoder.encode(frame); }
          catch { error("encoderError"); }
          finally { frame.close(); }
        };
        m.node = await this.makeSlicer(ctx, handle);
        if (!current()) { m.node.disconnect(); return; }
        const mute = m.mute = ctx.createGain();
        mute.gain.value = 0;
        source.connect(m.node);
        m.node.connect(mute);
        mute.connect(ctx.destination);
        clearTimeout(m.timeout);
        this.el("#mic").setAttribute("icon", "mdi:microphone");
        m.started = Date.now();
        const tick = () => {
          if (!current()) return;
          const seconds = Math.floor((Date.now() - m.started) / 1000);
          const elapsed = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
          this.txt("micstate", test ? this.t("local") + (5 - seconds) + " s" : this.t("talking") + elapsed);
          if (seconds >= 3 && (!m.encoded || (!test && !m.sent))) error("noAudio");
        };
        tick();
        m.tick = setInterval(tick, 500);
        m.timeout = setTimeout(() => {
          if (!current()) return;
          const detected = m.max > 0.004 && m.encoded;
          this.stopMic(this.t(test ? (detected ? "testOk" : "testFailed") : "limit"));
        }, test ? 5000 : 119000);
        if (navigator.wakeLock && !test) navigator.wakeLock.request("screen").then(lock => {
          if (current()) m.lock = lock;
          else lock.release();
        }).catch(() => {});
      } catch (e) {
        if (e.code === "camera_changed") error("changed");
        else if (e.code === "busy") error("busy");
        else error(e.name === "NotAllowedError" ? "denied" : "startFailed");
      }
    }

    async makeSlicer(ctx, handle) {
      // Each chunk carries one 20 ms mono frame at 48 kHz.
      const proc = `class FrameSlicer extends AudioWorkletProcessor {
        constructor() { super(); this.buf = new Float32Array(960); this.n = 0; }
        process(inputs) {
          const samples = inputs[0]?.[0];
          if (samples) for (const x of samples) {
            this.buf[this.n++] = x;
            if (this.n === 960) { this.port.postMessage(this.buf); this.n = 0; }
          }
          return true;
        }
      }
      registerProcessor("frame-slicer", FrameSlicer);`;
      try {
        const url = URL.createObjectURL(new Blob([proc], { type: "text/javascript" }));
        try { await ctx.audioWorklet.addModule(url); }
        finally { URL.revokeObjectURL(url); }
        const node = new AudioWorkletNode(ctx, "frame-slicer", {
          numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1, channelCountMode: "explicit",
        });
        node.port.onmessage = event => handle(event.data);
        return node;
      } catch {
        // Older WebViews and environments that reject blob worklets.
        const buf = new Float32Array(960);
        let n = 0;
        const node = ctx.createScriptProcessor(1024, 1, 1);
        node.onaudioprocess = event => {
          for (const x of event.inputBuffer.getChannelData(0)) {
            buf[n++] = x;
            if (n === 960) { handle(buf); n = 0; }
          }
        };
        return node;
      }
    }

    stopMic(message, error = false) {
      const m = this.mic;
      if (!m) return;
      this.mic = null;
      clearTimeout(m.timeout);
      clearInterval(m.tick);
      m.stream?.getTracks().forEach(track => track.stop());
      m.source?.disconnect();
      m.node?.disconnect();
      m.mute?.disconnect();
      if (m.encoder && m.encoder.state !== "closed") m.encoder.close();
      m.ctx?.close().catch(() => {});
      m.lock?.release().catch(() => {});
      if (m.session) this.rpc("stop", { session: m.session }).catch(() => {});
      if (!m.test) this.listen(false);
      this.txt("micstate", this.t("off"));
      this.el("#mic").setAttribute("icon", "mdi:microphone-off");
      this.el("#level").style.width = "0%";
      this.info(message || (m.test ? this.t("testStopped") : this.t("ended") + this.t("frames") + m.sent), error);
      this.buttons();
    }
  }

  customElements.define(TAG, UniFiDoorbell);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: TAG, name: "UniFi Doorbell" });
})();
