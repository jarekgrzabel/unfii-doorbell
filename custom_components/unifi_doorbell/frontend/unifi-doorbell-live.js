/* UniFi Doorbell. The server selects the camera. The browser only requests
 * microphone access when the user explicitly starts a call or local test.
 */
(() => {
  "use strict";
  const TAG = "unifi-doorbell";
  const LIVE_TAG = "unifi-doorbell-live";
  if (customElements.get(LIVE_TAG)) return;
  const nowMs = () => window.performance?.now() ?? Date.now();

  // HA CoverEntityFeature.OPEN and CLOSE. Never toggle on stale state.
  const gateActions = {
    closed: { feature: 1, service: "open_cover", icon: "gate-open", label: "openGate", question: "confirmGate", confirm: "confirm" },
    open: { feature: 2, service: "close_cover", icon: "gate", label: "closeGate", question: "confirmClose", confirm: "closeNow" },
  };

  function gateState(cover) {
    const state = cover?.state;
    if (state === "opening" || state === "closing") return state;
    if (state !== "closed" && state !== "open") return "unknown";
    // Some controllers also report "open" while passing between end stops.
    const position = cover.attributes?.current_position;
    if (position == null || position === (state === "closed" ? 0 : 100)) return state;
    return position > 0 && position < 100 ? "partial" : "unknown";
  }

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
video,#still img{width:100%;height:100%;object-fit:contain;position:absolute;inset:0}
#still{position:absolute;inset:0;background:#060b12;pointer-events:none}
#still .tag{color:#ffda99}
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
#call.answer{box-shadow:0 0 0 2px #0b1521,0 0 0 4px var(--mint)}
#answerHint{margin-top:10px;color:var(--mint);font-weight:600}
#answerHint:empty,#answerHint:not(:empty)+#info:not(.error){display:none}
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
#diagnostics{padding-block:0;min-width:0;overflow-wrap:anywhere}
#diagnostics summary{padding:14px 0;cursor:pointer}
#diagnostics summary:focus-visible{outline:2px solid currentColor}
#diagnostics dl{margin:0;font-size:.88em}
#diagnostics dl div{display:grid;grid-template-columns:38% 1fr;gap:8px;padding:8px 0;border-top:1px solid var(--line)}
#diagnostics dt,#backendNote{color:var(--shade)}
#diagnostics dd{margin:0}
#diagnostics dd[data-tone=ok]{color:var(--mint)}
#diagnostics dd[data-tone=warn]{color:#ffda99}
#backendNote{font-size:.85em;margin:8px 0 12px}
#backendNote:empty{display:none}
#micstate{margin:8px 0;font-size:1.04em}
#notice{display:flex;align-items:center;gap:10px;background:var(--ink);color:#c3d5e7;padding:9px 14px;border-radius:12px;margin-bottom:12px}
#notice[data-state=active]{background:#194537;color:#a6f1d8}
#notice[data-state=ringing],#notice[data-state=connecting]{background:#41311e;color:#ffda99}
#callState{overflow-wrap:anywhere}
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
/* The same panel moves to the browser's top layer for a Fully session. */
main.tablet{position:fixed;inset:0;z-index:2147483647;width:100vw;height:100vh;height:100dvh;
 min-height:0;max-height:none;max-width:none;overflow:auto;overscroll-behavior:contain;
 margin:0;padding:12px;border:0;color:inherit}
.tablet #back{min-height:48px}
.tablet #diagnostics,.tablet #test{display:none}
@media(orientation:portrait){
 .tablet article{grid-template-columns:1fr}
 .tablet aside{grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr))}
 .tablet .feed{max-height:48dvh}
}
@media(min-width:721px) and (orientation:landscape){
 main.tablet{display:grid;grid-template-columns:auto minmax(0,1fr) auto;grid-template-rows:auto minmax(0,1fr);align-items:center;gap:12px}
 .tablet header,.tablet section,.tablet aside{display:contents}
 .tablet h1{grid-area:1/1}
 .tablet #notice{grid-area:1/2;justify-self:center;margin:0}
 .tablet #back{grid-area:1/3}
 .tablet article{grid-area:2/1/3/-1;align-self:stretch;grid-template-columns:minmax(0,1fr) clamp(264px,27vw,352px);
  grid-template-rows:auto auto 1fr auto;gap:12px}
 .tablet .feed{grid-area:1/1/-1/2;align-self:stretch;min-height:0;max-height:none;aspect-ratio:auto}
 .tablet section>.buttons{grid-area:1/2;flex-flow:column-reverse nowrap;align-items:stretch;margin:0}
 .tablet section>.buttons button{min-height:54px;min-height:clamp(54px,9dvh,76px);flex:auto;font-size:1.12em}
 .tablet .box{grid-area:2/2;padding:12px}
 .tablet .meter{margin:8px 0}
 .tablet #info{grid-area:3/2;margin:0}
 .tablet #gate{grid-area:4/2}
 .tablet #state{margin:2px 0 8px}
}
</style>
<main>
<header>
  <h1 data-label="title"></h1>
  <button id="back" hidden><ha-icon icon="mdi:arrow-left"></ha-icon><span data-label="back"></span></button>
</header>
<div id="notice" role="status" aria-atomic="true" hidden>
  <ha-icon id="callIcon"></ha-icon><strong id="callState"></strong>
</div>
<article>
  <section>
    <div class="feed">
      <video muted autoplay playsinline disablepictureinpicture></video>
      <div id="fallback" hidden></div>
      <div class="tag"><span id="dot"></span><span id="live"></span></div>
      <div id="still" hidden><img alt=""><span class="tag" data-label="still"></span></div>
      <button id="retry" hidden><ha-icon icon="mdi:refresh"></ha-icon><span data-label="retry"></span></button>
    </div>
    <div class="buttons">
      <button id="listen" disabled><ha-icon></ha-icon><span></span></button>
      <button id="call" aria-describedby="answerHint" disabled><ha-icon></ha-icon><span></span></button>
    </div>
    <p id="answerHint" role="status" aria-atomic="true"></p>
    <p id="info" role="status"></p>
  </section>
  <aside>
    <div id="gate" class="box" hidden>
      <div class="row"><h2 id="gate-name"></h2><ha-icon class="gate" icon="mdi:gate"></ha-icon></div>
      <div id="state" aria-live="polite"></div>
      <button id="open" disabled><ha-icon></ha-icon><span></span></button>
      <div id="choice" hidden>
        <p></p>
        <div class="buttons">
          <button id="cancel" data-label="cancel"></button>
          <button id="confirm" disabled><span></span></button>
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
    <details class="box" id="diagnostics">
      <summary data-label="diagnostics"></summary>
      <dl>
        <div><dt>UniFi Protect</dt><dd id="diagProtect"></dd></div>
        <div><dt data-label="doorEvent"></dt><dd id="diagRing"></dd></div>
        <div><dt data-label="speaker"></dt><dd id="diagSpeaker"></dd></div>
        <div><dt data-label="talkback"></dt><dd id="diagApi"></dd></div>
        <div><dt>WebRTC</dt><dd id="diagVideo"></dd></div>
        <div><dt data-label="preload"></dt><dd id="diagPreload"></dd></div>
        <div><dt data-label="rtcAnswer"></dt><dd id="diagAnswer"></dd></div>
        <div><dt data-label="firstFrame"></dt><dd id="diagFrame"></dd></div>
        <div><dt data-label="doorAudio"></dt><dd id="diagAudio"></dd></div>
        <div><dt data-label="secureContext"></dt><dd id="diagSecure"></dd></div>
        <div><dt>WebCodecs Opus</dt><dd id="diagCodec"></dd></div>
        <div><dt data-label="mic"></dt><dd id="diagMic"></dd></div>
        <div><dt data-label="outgoing"></dt><dd id="diagSend"></dd></div>
      </dl>
      <p id="backendNote"></p>
    </details>
  </aside>
</article>
</main>`;

  // English fallback and Polish. The template is static, all values use textContent.
  const labels = {
    title: ["Video doorbell", "Wideodomofon"],
    tabletTest: ["Tablet test", "Test tabletu"],
    back: ["Back", "Wróć"],
    ring: ["Ringing · No one has answered yet", "Ktoś dzwoni · Jeszcze nikt nie odebrał"],
    previewRing: ["Ringing · Preview only", "Ktoś dzwoni · Tylko podgląd"],
    idle: ["No active call", "Brak aktywnej rozmowy"],
    phone: ["Phone", "Telefon"],
    browser: ["Browser", "Przeglądarka"],
    activeCall: ["Talking now", "Teraz rozmawia"],
    anonymousCall: ["Call in progress", "Rozmowa w toku"],
    tabletActive: ["Call in progress on the tablet", "Rozmowa na tablecie"],
    inUse: ["In use", "Zajęte"],
    retry: ["Reconnect", "Ponów połączenie"],
    listen: ["Listen", "Odsłuch"],
    mute: ["Mute", "Wycisz odsłuch"],
    talk: ["Talk", "Rozmawiaj"],
    answerWait: ["When the live stream is ready, tap Talk.", "Gdy podgląd będzie gotowy, dotknij „Rozmawiaj”."],
    answerNow: ["Tap Talk to answer and turn on the microphone.", "Dotknij „Rozmawiaj”, aby odebrać i włączyć mikrofon."],
    end: ["End call", "Zakończ"],
    mic: ["Microphone", "Mikrofon"],
    off: ["Off", "Wyłączony"],
    test: ["Test microphone · 5 s", "Test mikrofonu · 5 s"],
    stopTest: ["Stop test", "Zatrzymaj test"],
    openGate: ["Open gate", "Otwórz bramę"],
    confirmGate: ["Open this gate?", "Otworzyć tę bramę?"],
    closeGate: ["Close gate", "Zamknij bramę"],
    confirmClose: ["Close this gate?", "Zamknąć tę bramę?"],
    closeNow: ["Close now", "Zamknij teraz"],
    partial: ["Intermediate position", "Pozycja pośrednia"],
    gateUnavailable: ["Control unavailable", "Sterowanie niedostępne"],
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
    listenOnly: ["Listen plays camera audio.", "Odsłuch włącza dźwięk z kamery."],
    checking: ["Checking audio support…", "Sprawdzam obsługę rozmów…"],
    diagnostics: ["Diagnostics", "Diagnostyka"],
    doorEvent: ["Doorbell event", "Zdarzenie dzwonka"],
    detected: ["Detected", "Wykryto"],
    manual: ["Manual use only. No ring event detected.", "Tylko obsługa ręczna. Nie wykryto zdarzenia dzwonka."],
    speaker: ["Speaker", "Głośnik"],
    noSpeaker: ["Preview only. No speaker available.", "Tylko podgląd. Brak dostępnego głośnika."],
    checkSpeaker: ["Check the speaker selection and its availability in HA.", "Sprawdź wybór i dostępność głośnika w HA."],
    talkUnavailable: ["Preview only. Check speaker access and reload the dashboard.", "Tylko podgląd. Sprawdź dostęp do głośnika i odśwież panel."],
    talkback: ["Talkback API", "API rozmowy"],
    doorAudio: ["Doorbell audio", "Dźwięk z dzwonka"],
    secureContext: ["Secure context", "Bezpieczny kontekst"],
    outgoing: ["Audio to doorbell", "Głos do dzwonka"],
    unchecked: ["Not tested", "Nie sprawdzono"],
    available: ["Available", "Dostępny"],
    secureOk: ["Yes", "Tak"],
    pairOk: ["Camera · HA access verified", "Kamera · HA potwierdził dostęp"],
    unauthorized: ["Check camera access and, if paired, speaker control in HA.", "Sprawdź w HA dostęp do kamery i sterowanie głośnikiem, jeśli go wybrano."],
    invalidPair: ["Select a Protect camera and, optionally, a speaker on the same device.", "Wybierz kamerę Protect i opcjonalnie głośnik tego samego urządzenia."],
    protectUnavailable: ["Set up UniFi Protect in HA and wait for it to load.", "Skonfiguruj UniFi Protect w HA i poczekaj na załadowanie."],
    deviceUnavailable: ["Check that the camera is online in HA.", "Sprawdź, czy kamera jest dostępna w HA."],
    apiUnavailable: ["Check the Protect API key and camera access.", "Sprawdź klucz API Protect i dostęp do kamery."],
    noTalkback: ["Talkback API missing. Check camera access and the HA and Protect versions.", "Brak API rozmowy. Sprawdź dostęp do kamery oraz wersje HA i Protect."],
    legacy: ["More checks will be available after the next planned HA restart.", "Dodatkowe testy będą dostępne po najbliższym planowanym restarcie HA."],
    needHttps: ["Open HA over HTTPS to use the microphone.", "Otwórz HA przez HTTPS, aby korzystać z mikrofonu."],
    noCapture: ["Use a browser with microphone support.", "Użyj przeglądarki obsługującej mikrofon."],
    noCodec: ["Update your browser or WebView for WebCodecs Opus.", "Zaktualizuj przeglądarkę lub WebView, aby korzystać z WebCodecs Opus."],
    rtcFix: ["Wait for HA to start. Check go2rtc and the Protect stream, then reconnect.", "Poczekaj na start HA. Sprawdź go2rtc i strumień Protect, a potem ponów połączenie."],
    noTrack: ["No audio track. Check the main stream and microphone in Protect.", "Brak ścieżki audio. Sprawdź główny strumień i mikrofon w Protect."],
    noDoorMic: ["No audio track. Protect reports no camera microphone.", "Brak ścieżki audio. Protect nie zgłasza mikrofonu kamery."],
    track: ["Audio track present", "Jest ścieżka audio"],
    receiving: ["Receiving audio packets", "Odbieram pakiety audio"],
    quiet: ["Track present, no recent packets", "Jest ścieżka, brak nowych pakietów"],
    micUntested: ["Use Test microphone to check locally.", "Użyj testu mikrofonu na tym urządzeniu."],
    micOk: ["Sound detected", "Wykryto dźwięk"],
    micFailed: ["Check your audio input and microphone permissions.", "Sprawdź źródło dźwięku i uprawnienia mikrofonu."],
    sendUntested: ["Only tested during a call", "Test tylko podczas rozmowy"],
    forwarded: ["HA sent packets. Confirm sound with the visitor.", "HA wysłał pakiety. Sprawdź z gościem, czy Cię słyszy."],
    talkbackFailed: ["Check talkback access in Protect and the local route to UDP 7004.", "Sprawdź uprawnienia do rozmowy w Protect i trasę w sieci lokalnej do UDP 7004."],
    unsupportedSession: ["Unsupported Protect session. Talk requires Opus over RTP on local UDP port 7004.", "Nieobsługiwana sesja Protect. Rozmowa wymaga Opus przez RTP na lokalnym porcie UDP 7004."],
    ready: ["Tap Talk to speak. The microphone test stays local.", "Dotknij „Rozmawiaj”, żeby mówić. Test mikrofonu działa lokalnie."],
    unavailable: ["Check the UniFi Doorbell integration and permissions.", "Sprawdź integrację UniFi Doorbell i uprawnienia."],
    cameraConnecting: ["Connecting to camera…", "Łączenie z kamerą…"],
    still: ["Snapshot · Connecting to live video…", "Zdjęcie · Łączenie z transmisją na żywo…"],
    preload: ["Preload stream", "Wstępne ładowanie strumienia"],
    preloadOn: ["On", "Włączone"],
    preloadOff: ["Off", "Wyłączone"],
    rtcAnswer: ["WebRTC offer to answer", "Czas odpowiedzi WebRTC"],
    firstFrame: ["Card start to first video frame", "Od otwarcia karty do pierwszej klatki"],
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
      // Notification links are display hints only. HA supplies the live call
      // state, and a trusted tap on the card is still needed for the mic.
      this.navigation = () => {
        const params = new URLSearchParams(window.location.search);
        const action = params.get("unifi_doorbell");
        const id = params.get("ud_session");
        const session = action === "tablet" && /^[0-9a-f]{16}$/.test(id) ? id : null;
        if (session !== this.dismissedTablet) this.dismissedTablet = null;
        this.setTablet(session === this.dismissedTablet ? null : session, params.get("ud_test") === "1");
        this.answerRequested = action === "answer";
        this.buttons();
      };
      this.el("#back").onclick = event => this.goBack(event);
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
      this.el("#confirm").onclick = event => this.confirmGate(event);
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
      this.el("#gate").hidden = !gate;
      this.el("#back").hidden = !back_path && !this.tabletSession;
      this.resetGate("");
      this.updateGate();
      this.updateRing();
      this.launch();
    }

    getCardSize() { return 9; }

    set hass(hass) {
      this.h = hass;
      const language = /^pl(?:-|$)/i.test(hass.locale?.language || hass.language) ? 1 : 0;
      if (language !== this.language) {
        this.language = language;
        for (const node of this.shadowRoot.querySelectorAll("[data-label]")) {
          node.textContent = this.t(node.dataset.label);
        }
        this.renderCalls();
        this.buttons();
      }
      this.updateGate();
      this.updateRing();
      if (hass.connected === false) { this.leave(); return; }
      if (this.fallback) this.fallback.hass = hass;
      this.launch();
    }

    connectedCallback() {
      document.addEventListener("visibilitychange", this.visibility);
      window.addEventListener("location-changed", this.navigation);
      window.addEventListener("popstate", this.navigation);
      this.navigation();
      this.updateRing();
      this.launch();
    }

    disconnectedCallback() {
      document.removeEventListener("visibilitychange", this.visibility);
      window.removeEventListener("location-changed", this.navigation);
      window.removeEventListener("popstate", this.navigation);
      this.setTablet(null);
      this.leave();
    }

    setTablet(session, test = false) {
      test = !!session && test;
      if ((this.tabletSession || null) === session && !!this.tabletTest === test) return;
      const main = this.el("main");
      this.clearSnapshot();
      this.tabletSession = session;
      this.tabletTest = test;
      this.stopMic();
      this.video.muted = true;
      this.resetGate("");
      this.updateGate();
      this.el("#back").hidden = !session && !this.config?.back_path;
      this.el("#back").disabled = false;
      this.el("article").inert = false;
      main.classList.toggle("tablet", !!session);
      // Popovers escape HA's stacking contexts without starting a second
      // player. Older WebViews fall back to the fixed CSS layout.
      if (session && main.showPopover) {
        main.setAttribute("popover", "manual");
        try { main.showPopover(); }
        catch { main.removeAttribute("popover"); }
      } else if (!session) {
        main.removeAttribute("popover");
      }
      this.renderCalls();
    }

    async goBack(event) {
      const session = this.tabletSession;
      if (session) {
        const back = this.el("#back");
        if (!event.isTrusted || document.hidden || back.disabled) return;
        back.disabled = true;
        this.el("article").inert = true;
        this.resetGate("");
        let timer, returned = false;
        try {
          // Ask Fully to restore its saved URL before ending a local call
          // (which itself triggers automatic restoration on the server).
          const result = this.rpc("tablet_return", { session });
          this.stopMic();
          // Don't trap the user in fullscreen if the HA connection stalls.
          const timeout = new Promise(resolve => { timer = setTimeout(resolve, 15000); });
          returned = (await Promise.race([result, timeout]))?.returned === true;
        } catch { /* use only the validated local fallback below */ }
        finally { clearTimeout(timer); }
        if (this.tabletSession !== session || !back.disabled) return;
        this.dismissedTablet = session;
        this.setTablet(null);
        this.buttons();
        if (returned || document.hidden || new URLSearchParams(window.location.search).get("ud_session") !== session) return;
      }
      if (!this.config?.back_path) return;
      this.leave();
      history.pushState(null, "", this.config.back_path);
      window.dispatchEvent(new CustomEvent("location-changed"));
    }

    t(key) { return labels[key][this.language || 0]; }
    txt(id, value) { this.el("#" + id).textContent = value; }
    info(value = "", error = false) {
      if (this.run) this.run.hasMessage = !!value;
      this.txt("info", value);
      this.el("#info").classList.toggle("error", error);
    }

    updateRing() {
      // Only a successful pre-0.2 status response enables the local fallback.
      if (!this.run?.legacyRing) return;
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
      if (this.tabletSession) return "tablet";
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
      if (call.state === "tabletTest") return this.t("tabletTest");
      if (call.state === "ringing") return this.t(this.run?.talkIssue ? "previewRing" : "ring");
      if (call.state === "connecting") return this.t("connecting");
      if (call.state !== "active") return this.t("idle");
      if (call.name) return this.t("activeCall") + " · " + call.name;
      if (call.source === "tablet") return this.t("tabletActive");
      const label = this.t("anonymousCall");
      return ["phone", "browser"].includes(call.source) ? label + " · " + this.t(call.source) : label;
    }

    renderCalls() {
      let call = this.call;
      if (!call && this.run?.legacyRing) {
        if (this.mic?.sent) this.run.answeredRing = this.ring;
        const age = Date.now() - Date.parse(this.ring);
        if (age >= 0 && age < 30000 && this.run.answeredRing !== this.ring) call = { state: "ringing" };
      }
      if (this.tabletTest) call = { state: "tabletTest" };
      const notice = this.el("#notice");
      notice.hidden = !call;
      if (call) {
        const icon = {
          idle: "phone-outline", ringing: "bell-ring", connecting: "phone-forward",
          active: "phone-in-talk", tabletTest: "tablet",
        }[call.state];
        notice.setAttribute("data-state", call.state);
        this.el("#callIcon").setAttribute("icon", "mdi:" + icon);
      }
      this.txt("callState", call ? this.callText(call) : "");
    }

    setCall(call) {
      // Drop old servers' history, names and completed call states immediately.
      const state = ["ringing", "connecting", "active"].includes(call?.state) ? call.state : "idle";
      this.call = call ? { state } : null;
      if (state === "active") {
        this.call.name = shortName(call.name);
        this.call.source = call.source;
      }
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
      const state = gateState(cover);
      const action = gateActions[state];
      const supported = action && (cover.attributes?.supported_features & action.feature);
      this.gateAction = supported && this.h.connected && !this.tabletTest && !this.gateBusy ? action : null;
      this.el("#open").disabled = !this.gateAction;
      if (this.pendingGate && (this.pendingGate.action !== this.gateAction || this.pendingGate.gate !== gate)) {
        this.resetGate(this.t("canceled"));
      }
      if (!gate) return;
      this.txt("gate-name", cover?.attributes.friendly_name || gate);
      this.txt("state", this.t(state));
      this.txt("open span", this.t(supported ? action.label : "gateUnavailable"));
      this.el("#open ha-icon").setAttribute("icon", supported ? "mdi:" + action.icon : "mdi:gate-alert");
      this.txt("choice p", supported ? this.t(action.question) : "");
      this.txt("confirm span", supported ? this.t(action.confirm) : "");
    }

    resetGate(message) {
      clearTimeout(this.cancelTimer);
      clearTimeout(this.readyTimer);
      this.pendingGate = null;
      this.confirmUntil = 0;
      this.el("#choice").hidden = true;
      this.el("#open").hidden = false;
      this.el("#confirm").disabled = true;
      this.txt("prompt", message);
    }

    askGate() {
      const action = this.gateAction;
      this.updateGate();
      if (!action || action !== this.gateAction || this.pendingGate || document.hidden) return;
      this.resetGate("");
      this.pendingGate = { gate: this.config.gate, action };
      this.el("#choice").hidden = false;
      this.el("#open").hidden = true;
      this.confirmUntil = Date.now() + 10000;
      this.readyTimer = setTimeout(() => this.el("#confirm").disabled = false, 1000);
      this.cancelTimer = setTimeout(() => this.resetGate(this.t("expired")), 10000);
    }

    async confirmGate(event) {
      // Re-read state and features even if HA has not rendered a new frame yet.
      this.updateGate();
      if (!this.pendingGate || !event.isTrusted || document.hidden || this.el("#confirm").disabled ||
          Date.now() >= this.confirmUntil) return;
      const { gate, action } = this.pendingGate;
      this.resetGate(this.t("sending"));
      this.gateBusy = true;
      this.updateGate();
      try {
        await this.h.callService("cover", action.service, { entity_id: gate });
        if (gate === this.config.gate) this.txt("prompt", this.t("sent"));
      } catch {
        if (gate === this.config.gate) this.txt("prompt", this.t("unconfirmed"));
      } finally {
        setTimeout(() => { this.gateBusy = false; this.updateGate(); }, 4500);
      }
    }

    launch() {
      if (!this.config || !this.h || this.h.connected === false || !this.isConnected || document.hidden || this.run) return;
      const run = this.run = { startedAt: nowMs() };
      this.info();
      this.txt("micstate", this.t("off"));
      this.buttons();
      this.txt("live", this.t("cameraConnecting"));
      this.el("#retry").hidden = true;
      this.connect(run);
    }

    leave() {
      const run = this.run;
      this.run = null;
      clearTimeout(this.ringTimer);
      this.ring = null;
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
      } catch (error) {
        if (this.run !== run) return;
        const issues = {
          unauthorized: "unauthorized", invalid_pair: "invalidPair",
          protect_unavailable: "protectUnavailable", device_unavailable: "deviceUnavailable",
          api_unavailable: "apiUnavailable",
        };
        run.problem = Object.hasOwn(issues, error?.code) ? issues[error.code] : "unavailable";
        this.txt("live", this.t("unknown"));
        this.info(this.t(run.problem), true);
        this.el("#retry").hidden = false;
        this.buttons();
        return;
      }
      if (this.run !== run) return;
      run.camera = status.camera;
      run.talkback = status.talkback_api;
      run.version = status.version;
      run.capabilities = status.capabilities;
      if (run.capabilities) {
        // API presence alone does not establish a usable speaker or session.
        if (!run.capabilities.speaker) run.talkIssue = "noSpeaker";
        else if (run.talkback === false) run.talkIssue = "noTalkback";
        else if (!run.capabilities.talkback || !status.ready) run.talkIssue = "talkUnavailable";
      } else if (!status.ready && run.talkback !== false) run.problem = "unavailable";
      if (status.call) {
        this.setCall(status.call);
        this.watchCalls(run);
      } else if (!("call" in status)) {
        run.legacyRing = true;
        this.updateRing();
      }
      this.receive(run);
      this.startSnapshot(run);
      this.readPreload(run);
      let supported = false;
      try {
        supported = !!(window.AudioData && window.AudioEncoder &&
          (await AudioEncoder.isConfigSupported(codec)).supported);
      } catch {}
      if (this.run !== run) return;
      run.opus = supported;
      this.capable = !!(window.isSecureContext && this.hasCapture && supported && !run.talkIssue);
      this.ready = this.capable && status.ready === true && run.talkback !== false;
      this.buttons();
    }

    async readPreload(run) {
      // The camera preference belongs to HA. Never infer it from startup
      // time or wait for its response before connecting video and audio.
      try {
        const prefs = await this.h.callWS({ type: "camera/get_prefs", entity_id: run.camera });
        if (this.run !== run || typeof prefs?.preload_stream !== "boolean") return;
        run.preload = prefs.preload_stream;
        this.diagnostics();
      } catch { /* Missing access or command leaves only this row unavailable. */ }
    }

    async startSnapshot(run) {
      // One authorized still while WebRTC starts. Never delay the offer,
      // persist an image or reuse the previous visitor's preview.
      if (!this.rx || this.rx.live || !this.h.fetchWithAuth || !window.AbortController) return;
      const request = this.snapshot = { controller: new AbortController() };
      const current = () => this.snapshot === request && this.run === run;
      const discard = () => { if (current()) this.clearSnapshot(); };
      request.timer = setTimeout(discard, 6000);
      try {
        const response = await this.h.fetchWithAuth("/api/camera_proxy/" + run.camera, {
          cache: "no-store", signal: request.controller.signal,
        });
        if (!current() || !response.ok) return discard();
        const blob = await response.blob();
        if (!current() || !/^image\/(jpeg|png|webp)$/i.test(blob.type)) return discard();
        const img = this.el("#still img");
        img.onload = () => { if (current()) this.el("#still").hidden = false; };
        img.onerror = discard;
        request.url = URL.createObjectURL(blob);
        img.src = request.url;
      } catch { discard(); }
    }

    clearSnapshot() {
      const request = this.snapshot;
      if (!request) return;
      this.snapshot = null;
      clearTimeout(request.timer);
      request.controller.abort();
      this.el("#still").hidden = true;
      const img = this.el("#still img");
      img.onload = img.onerror = null;
      img.removeAttribute("src");
      if (request.url) URL.revokeObjectURL(request.url);
    }

    closeStream() {
      this.clearSnapshot();
      const rx = this.rx;
      this.rx = null;
      if (rx) {
        clearTimeout(rx.timer);
        clearInterval(rx.stats);
        if (rx.frameRequest != null) this.video.cancelVideoFrameCallback?.(rx.frameRequest);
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
          track.onended = () => { if (current()) this.buttons(); };
          this.buttons();
          this.video.play().catch(() => {});
        };
        const firstFrame = () => {
          if (!current() || rx.live) return;
          rx.firstFrameMs = Math.round(nowMs() - run.startedAt);
          rx.frameRequest = null;
          this.clearSnapshot();
          clearTimeout(rx.timer);
          rx.live = true;
          this.el("#dot").classList.add("on");
          this.txt("live", this.t("live"));
          this.buttons();
          this.watchStream(rx, current, fail);
        };
        this.video.muted = true;
        this.video.srcObject = stream;
        // A resize or the arrival of an audio track can precede decoded video.
        // Count only this stream's first frame, never the temporary still.
        if (this.video.requestVideoFrameCallback) {
          rx.frameRequest = this.video.requestVideoFrameCallback(firstFrame);
        } else {
          this.video.onplaying = this.video.onresize = () => {
            if (this.video.videoWidth && !this.video.paused && this.video.readyState >= 2) firstFrame();
          };
        }
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        if (!current()) return;
        const offeredAt = nowMs();
        const unsub = await this.h.connection.subscribeMessage(async ev => {
          if (!current()) return;
          try {
            if (ev.type === "session") {
              sid = ev.session_id;
              local.splice(0).forEach(send);
            }
            if (ev.type === "answer") {
              rx.answerMs = Math.round(nowMs() - offeredAt);
              this.diagnostics();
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
            const receiving = audio > previous.audio;
            if (rx.receiving !== receiving) {
              rx.receiving = receiving;
              this.buttons();
            }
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
      run.rtcFailed = true;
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
      if (enabled && !this.hasAudio) return;
      this.video.muted = !enabled;
      if (enabled) this.video.play().catch(() => {
        this.video.muted = true;
        this.buttons();
        this.info(this.t("listenAgain"), true);
      });
      this.buttons();
    }

    get hasCapture() {
      return !!(navigator.mediaDevices?.getUserMedia && window.AudioContext);
    }

    get hasAudio() {
      return !!this.rx?.stream?.getAudioTracks().some(track => track.readyState === "live");
    }

    // Use read-only HA checks, stream stats and user-initiated audio. Opening the panel
    // cannot ask for microphone permission or start a Protect session.
    diagnostics() {
      const run = this.run || {};
      const show = (field, key, tone = "") => {
        const node = this.el("#diag" + field);
        node.textContent = this.t(key);
        node.setAttribute("data-tone", tone);
      };
      const pending = this.run && !run.problem ? "connecting" : "unchecked";
      const browser = !window.isSecureContext ? "needHttps" : !this.hasCapture ? "noCapture" :
        run.opus === false ? "noCodec" : null;
      const caps = run.capabilities;
      const missingAudio = caps?.microphone === false ? "noDoorMic" : "noTrack";
      const media = run.rtcFailed ? "rtcFix" : this.rx?.live && !this.hasAudio ? missingAudio : null;
      const issue = run.problem || run.talkIssue || (run.talkback === false ? "noTalkback" : null) || browser || media;
      const hint = this.occupied && !this.mic ? "busy" : issue ||
        (run.input === "denied" ? "denied" : this.ready && this.rx?.live ? "ready" : "checking");
      this.txt("support", (this.tabletSession || this.mic) && hint === "ready" ? "" : this.t(hint));
      show("Protect", run.problem || (run.camera ? "pairOk" : pending), run.problem ? "warn" : run.camera ? "ok" : "");
      for (const [field, present, label, missing] of [
        ["Ring", caps?.ring, "detected", "manual"], ["Speaker", caps?.speaker, "available", "checkSpeaker"],
      ]) {
        if (present == null) show(field, "unchecked");
        else show(field, present ? label : missing, present ? "ok" : "warn");
      }
      if (run.talkback === true) show("Api", "available", "ok");
      else if (run.talkback === false) show("Api", "noTalkback", "warn");
      else show("Api", "unchecked");
      const version = /^0\.[12]\.\d+$/.test(run.version) ? run.version : "";
      this.txt("backendNote", version ? "UniFi Doorbell " + version + " · " + this.t("legacy") : "");
      if (run.rtcFailed) show("Video", "rtcFix", "warn");
      else if (this.rx?.live) show("Video", "live", "ok");
      else show("Video", pending);
      if (run.preload === true) show("Preload", "preloadOn", "ok");
      else if (run.preload === false) show("Preload", "preloadOff");
      else show("Preload", "unknown");
      for (const [field, ms] of [["Answer", this.rx?.answerMs], ["Frame", this.rx?.firstFrameMs]]) {
        this.txt("diag" + field, Number.isFinite(ms) ? ms + " ms" : "—");
      }
      if (!this.hasAudio) show("Audio", this.rx?.live ? missingAudio : "unchecked", this.rx?.live ? "warn" : "");
      else if (this.rx.receiving === true) show("Audio", "receiving", "ok");
      else show("Audio", this.rx.receiving === false ? "quiet" : "track");
      show("Secure", window.isSecureContext ? "secureOk" : "needHttps", window.isSecureContext ? "ok" : "warn");
      if (!window.isSecureContext || run.opus == null) show("Codec", "unchecked");
      else show("Codec", run.opus ? "available" : "noCodec", run.opus ? "ok" : "warn");
      const input = run.input || (run.talkIssue || browser ? "unchecked" : "micUntested");
      show("Mic", input, input === "micOk" ? "ok" : ["micUntested", "checking", "unchecked"].includes(input) ? "" : "warn");
      const output = run.output || run.talkIssue;
      show("Send", output || "sendUntested", output === "forwarded" ? "ok" : output ? "warn" : "");
      return issue;
    }

    answerPrompt(issue) {
      const state = this.call?.state;
      if (state === "idle" || state === "active" || (this.mic && !this.mic.test)) {
        this.answerRequested = false;
      }
      const call = this.el("#call");
      const show = this.answerRequested && state === "ringing" && !this.mic && !issue;
      call.classList.toggle("answer", !!show && !call.disabled);
      const hint = this.el("#answerHint");
      const text = show ? this.t(call.disabled ? "answerWait" : "answerNow") : "";
      if (hint.textContent !== text) hint.textContent = text;
    }

    buttons() {
      const audio = this.hasAudio;
      if (!audio) this.video.muted = true;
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
        !talking && (this.tabletTest || this.occupied || !audio || !this.rx?.live || !this.ready || testing));
      this.el("#call").classList.toggle("end", talking);
      const issue = this.diagnostics();
      this.answerPrompt(issue);
      if (this.run && !this.run.hasMessage) {
        const intro = this.ready && !this.tabletTest ? "intro" : "listenOnly";
        this.txt("info", this.rx?.live && audio && !this.occupied ? this.t(intro) : "");
      }
      button("test", testing ? "stopTest" : "test", "waveform", talking || !this.capable);
    }

    rpc(command, data = {}) {
      return this.h.callWS({ type: "unifi_doorbell/" + command, ...data });
    }

    async startMic(test) {
      if (this.mic || this.tabletTest || document.hidden || !this.capable || !this.run ||
          (!test && (this.occupied || !this.ready || !this.rx?.live || !this.hasAudio || !this.run?.camera))) return;
      const m = this.mic = { test, max: 0, encoded: 0, sent: 0, inflight: 0, frames: [], clock: 0 };
      const run = this.run;
      run.input = "checking";
      if (!test) run.output = null;
      const current = () => m === this.mic;
      const error = key => {
        if (!current()) return;
        if (key === "denied") run.input = "denied";
        else if (key === "unsupportedSession" || key === "talkUnavailable") {
          // Keep the live stream and gate available, but don't retry an
          // incompatible session until a new connection checks capabilities.
          run.talkIssue = key;
          this.ready = this.capable = false;
          this.renderCalls();
        } else if (key === "sendFailed" || key === "talkbackFailed" || (key === "noAudio" && m.encoded)) {
          run.output = "talkbackFailed";
        } else if (!["busy", "changed"].includes(key)) run.input = "micFailed";
        this.stopMic(this.t(key), true);
      };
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
          const request = { camera: this.run.camera };
          if (!this.run.legacyRing) request.source = this.callSource();
          const res = await this.rpc("start", request);
          if (!res.session) throw new Error("no_session");
          if (!current()) { this.rpc("stop", { session: res.session }).catch(() => {}); return; }
          m.session = res.session;
          run.talkback = true;
          this.diagnostics();
        }
        m.encoder = new AudioEncoder({
          error: () => error("encoderError"),
          output: chunk => {
            if (!current()) return;
            m.encoded++;
            if (m.max > 0.004 && run.input !== "micOk") {
              run.input = "micOk";
              this.diagnostics();
            }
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
              if (m.sent > 0 && !run.output) {
                run.output = "forwarded";
                this.diagnostics();
              }
              if (this.run?.legacyRing && m.sent === 3) this.renderCalls();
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
          if (test && !detected) run.input = "testFailed";
          this.stopMic(this.t(test ? (detected ? "testOk" : "testFailed") : "limit"));
        }, test ? 5000 : 119000);
        if (navigator.wakeLock && !test) navigator.wakeLock.request("screen").then(lock => {
          if (current()) m.lock = lock;
          else lock.release();
        }).catch(() => {});
      } catch (e) {
        if (e.code === "camera_changed") error("changed");
        else if (e.code === "busy") error("busy");
        else if (m.requested && e.code === "unsupported") error("unsupportedSession");
        else if (m.requested && e.code === "api_unavailable") error("talkUnavailable");
        else if (m.requested && !m.session) error("talkbackFailed");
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
      if (this.run?.input === "checking") this.run.input = null;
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
      this.info(message || (m.test ? this.t("testStopped") : ""), error);
      this.buttons();
    }
  }

  // A web view may still have the original element registered. It cannot
  // be redefined, so new dashboards always use a distinct live element.
  customElements.define(LIVE_TAG, UniFiDoorbell);
  if (!customElements.get(TAG)) customElements.define(TAG, class extends UniFiDoorbell {});
  window.customCards = window.customCards || [];
  const index = window.customCards.findIndex(card => card.type === TAG || card.type === LIVE_TAG);
  const liveCard = { type: LIVE_TAG, name: "UniFi Doorbell" };
  if (index < 0) window.customCards.push(liveCard);
  else window.customCards[index] = liveCard;
})();
