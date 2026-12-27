/* Offline checks. All media and Home Assistant calls are simulated. */
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const source = fs.readFileSync(require.resolve("../custom_components/unifi_doorbell/frontend/unifi-doorbell-live.js"), "utf8");
const legacyTag = "unifi-doorbell";
const liveTag = "unifi-doorbell-live";
const gate = "cover.example_gate";
const camera = "camera.test_doorbell";
const flush = () => new Promise(resolve => setImmediate(resolve));

function setup(config = { gate }, previous) {
  let now = 0;
  const definitions = new Map(previous ? [[legacyTag, previous]] : []);
  const services = [], requests = [], nodes = {}, timers = [];
  const elem = selector => nodes[selector] ??= {
    disabled: false, hidden: ["#notice", "#gate", "#back"].includes(selector), muted: true,
    textContent: "", style: {}, classList: {
      values: new Set(),
      add(name) { this.values.add(name); },
      remove(name) { this.values.delete(name); },
      toggle(name, on) { if (on) this.add(name); else this.remove(name); },
      contains(name) { return this.values.has(name); },
    },
    querySelector: child => elem(selector + " " + child),
    attributes: {},
    setAttribute(name, value) { this.attributes[name] = value; },
    removeAttribute(name) { delete this.attributes[name]; },
    replaceChildren(...children) { this.children = children; },
    play: async () => {},
  };
  const labels = Array.from(source.matchAll(/data-label="([a-zA-Z]+)"/g), match => ({ dataset: { label: match[1] } }));
  const audio = { requests: 0, stops: 0 };
  const track = { readyState: "live", stop() { audio.stops++; } };
  const mic = { getTracks: () => [track], getAudioTracks: () => [track] };
  const audioNode = () => ({ connect() {}, disconnect() {}, gain: {} });
  function schedule(cb, n) {
    const item = { cb, at: now + n };
    timers.push(item);
    return item;
  }
  function cancel(item) { if (item) item.dead = true; }
  function advance(time) {
    now += time;
    for (const t of timers) {
      if (!t.dead && now >= t.at) { t.dead = true; t.cb(); }
    }
  }
  const browser = new EventTarget();
  const context = {
    URLSearchParams, location: { search: "" }, CustomEvent: Event,
    addEventListener: browser.addEventListener.bind(browser),
    removeEventListener: browser.removeEventListener.bind(browser),
    dispatchEvent: browser.dispatchEvent.bind(browser),
    customCards: previous ? [{ type: legacyTag, name: "UniFi Doorbell" }] : [],
    customElements: {
      get: tag => definitions.get(tag),
      define(tag, ctor) {
        assert.ok(!definitions.has(tag), "duplicate element name");
        assert.ok(!Array.from(definitions.values()).includes(ctor), "duplicate element constructor");
        definitions.set(tag, ctor);
      },
    },
    HTMLElement: class {
      attachShadow() { return this.shadowRoot = { querySelector: elem, querySelectorAll: () => labels }; }
    },
    document: Object.assign(new EventTarget(), { hidden: false }),
    Date: { now: () => now, parse: Date.parse },
    setTimeout: schedule, clearTimeout: cancel, setInterval: schedule, clearInterval: cancel,
    isSecureContext: true, btoa,
    navigator: { mediaDevices: { getUserMedia: async () => { audio.requests++; return mic; } } },
    AudioContext: class {
      sampleRate = 48000;
      async resume() {}
      async close() {}
      createMediaStreamSource() { return audioNode(); }
      createGain() { return audioNode(); }
      createScriptProcessor() { return audioNode(); }
    },
    AudioEncoder: class {
      static async isConfigSupported() { return { supported: true }; }
      constructor({ output }) { this.output = output; }
      configure() {}
      encode() { this.output({ byteLength: 3, copyTo: dst => dst.set([248, 255, 254]) }); }
      close() { this.state = "closed"; }
    },
    AudioData: class { close() {} },
  };
  context.window = context;
  vm.runInNewContext(source, context);
  const Card = context.customElements.get(liveTag);
  const card = new Card();
  card.setConfig(config);
  card.hass = {
    connected: true,
    states: { [gate]: { state: "closed", attributes: { supported_features: 3 } } },
    callService: async (...args) => services.push(args),
    callWS: async message => {
      requests.push(message);
      switch (message.type) {
        case "unifi_doorbell/status": return { ready: true, camera };
        case "unifi_doorbell/start": return { session: "test" };
        case "unifi_doorbell/send": return { sent: message.frames.length };
        case "unifi_doorbell/stop": return { stopped: true };
        default: throw new Error("No WebRTC in this test");
      }
    },
  };
  function stream() {
    card.run = { camera };
    card.rx = { live: true, stream: { getAudioTracks: () => [track], getTracks: () => [] } };
    card.ready = card.capable = true;
    card.buttons();
  }
  return { card, audio, services, requests, nodes, labels, elem, advance, context, stream };
}

test("English controls and gate confirmation follow the HA locale without renaming the gate", () => {
  const { card, labels, elem, stream, services, audio } = setup({ gate, back_path: "/lovelace/overview" });
  const label = key => labels.find(node => node.dataset.label === key).textContent;
  const cover = card.h.states[gate];
  cover.attributes.friendly_name = "Example gate";
  stream();
  card.setCall({ state: "ringing" });
  card.hass = { ...card.h, language: "pl" };
  assert.equal(elem("#call span").textContent, "Rozmawiaj");
  assert.equal(elem("#open span").textContent, "Otwórz bramę");
  card.hass = { ...card.h, locale: { language: "en-GB" } };
  assert.equal(elem("#call span").textContent, "Talk");
  assert.equal(elem("#listen span").textContent, "Listen");
  assert.equal(elem("#state").textContent, "Closed");
  assert.equal(elem("#gate-name").textContent, "Example gate");
  assert.equal(label("back"), "Back");
  assert.equal(label("diagnostics"), "Diagnostics");
  assert.equal(elem("#open span").textContent, "Open gate");
  elem("#open").onclick({ isTrusted: true });
  assert.equal(elem("#choice p").textContent, "Open this gate?");
  assert.equal(elem("#confirm span").textContent, "Open now");
  assert.equal(label("cancel"), "Cancel");
  elem("#cancel").onclick();
  card.mic = { test: false, requested: true };
  card.buttons();
  assert.equal(elem("#call span").textContent, "End call");
  assert.equal(audio.requests, 0);
  assert.deepEqual(services, []);
});

test("Answer deep link waits for live audio and a trusted local tap", async () => {
  const { card, context, elem, services, requests, audio } = setup();
  context.location.search = "?kiosk=1&unifi_doorbell=answer";
  const original = card.h.callWS;
  card.h.callWS = async msg => msg.type === "unifi_doorbell/status"
    ? { ready: true, camera, call: { state: "ringing" } } : original(msg);
  card.h.connection = { async subscribeMessage() { return async () => {}; } };
  card.receive = () => {
    card.rx = { live: false, stream: { getAudioTracks: () => [{ readyState: "live" }], getTracks: () => [] } };
  };
  card.isConnected = true;
  card.connectedCallback();
  await flush();
  assert.match(elem("#answerHint").textContent, /live stream/);
  assert.equal(elem("#call").disabled, true);
  assert.equal(elem("#call").classList.contains("answer"), false);
  card.rx.live = true;
  card.buttons();
  assert.match(elem("#answerHint").textContent, /Tap Talk.*microphone/);
  assert.equal(elem("#call").classList.contains("answer"), true);
  card.hass = { ...card.h, language: "pl" };
  assert.match(elem("#answerHint").textContent, /Rozmawiaj.*mikrofon/);
  elem("#call").onclick({ isTrusted: false });
  assert.equal(audio.requests, 0);
  assert.equal(card.video.muted, true);
  assert.deepEqual(requests.map(m => m.type), ["camera/get_prefs"]);
  assert.equal(services.length, 0);
  elem("#call").onclick({ isTrusted: true });
  await flush();
  assert.equal(audio.requests, 1);
  assert.equal(requests[1].type, "unifi_doorbell/start");
  assert.equal(elem("#answerHint").textContent, "");
  assert.equal(elem("#call").classList.contains("answer"), false);
  card.disconnectedCallback();
});

test("SPA notification links only highlight a pending ring and never invoke a device", () => {
  const { card, context, elem, stream, services, requests, audio } = setup();
  stream();
  card.setCall({ state: "ringing" });
  card.connectedCallback();
  const navigate = (action, event = "location-changed") => {
    context.location.search = "?unifi_doorbell=" + action;
    context.dispatchEvent(new Event(event));
  };
  for (const action of ["preview", "open", "answer", "preview", "answer"]) {
    navigate(action);
    assert.equal(elem("#call").classList.contains("answer"), action === "answer");
  }
  card.setCall({ state: "connecting" });
  assert.equal(elem("#answerHint").textContent, "");
  assert.equal(elem("#call").disabled, true);
  card.setCall({ state: "active", name: "Sam" });
  navigate("answer", "popstate");
  assert.equal(elem("#answerHint").textContent, "");
  assert.equal(elem("#callState").textContent, "Talking now · Sam");
  assert.equal(elem("#call").disabled, true);
  card.setCall({ state: "ended" });
  navigate("answer");
  assert.equal(elem("#callState").textContent, "No active call");
  assert.equal(elem("#answerHint").textContent, "");
  card.setCall({ state: "ringing" });
  assert.equal(elem("#answerHint").textContent, "");
  navigate("answer", "popstate");
  assert.match(elem("#answerHint").textContent, /Tap Talk/);
  card.run.rtcFailed = true;
  card.buttons();
  assert.equal(elem("#answerHint").textContent, "");
  assert.equal(card.video.muted, true);
  assert.equal(audio.requests, 0);
  assert.equal(services.length, 0);
  assert.equal(requests.length, 0);
  card.disconnectedCallback();
  card.buttons = () => assert.fail("route listener remained after disconnect");
  navigate("answer");
  navigate("preview", "popstate");
});

const session = "0123456789abcdef";
const tabletLink = "?unifi_doorbell=tablet&ud_session=" + session;

test("only a Fully session promotes the existing muted panel, and navigation restores it", () => {
  const { card, context, elem, stream, services, requests, audio } = setup();
  const main = elem("main");
  let shown = 0;
  main.showPopover = () => { shown++; };
  stream();
  card.setCall({ state: "ringing" });
  card.connectedCallback();
  const navigate = search => {
    context.location.search = search;
    context.dispatchEvent(new Event("location-changed"));
  };
  for (const search of ["?unifi_doorbell=tablet", tabletLink + "0", tabletLink.slice(0, -1), tabletLink.replace("abc", "ABC"),
    tabletLink.replace("tablet", "answer"), "?ud_test=1"]) navigate(search);
  assert.equal(shown, 0);
  assert.equal(elem("#back").hidden, true);
  card.listen(true);
  card.askGate();
  navigate(tabletLink);
  navigate(tabletLink);
  assert.equal(elem("#choice").hidden, true);
  assert.equal(shown, 1);
  assert.equal(main.attributes.popover, "manual");
  assert.ok(main.classList.contains("tablet"));
  assert.equal(elem("#back").hidden, false);
  assert.equal(elem("#call").disabled, false);
  assert.equal(elem("#callState").textContent, card.t("ring"));
  assert.equal(card.video.muted, true);
  assert.equal(audio.requests, 0);
  assert.deepEqual(services, []);
  assert.deepEqual(requests, []);
  navigate("");
  assert.equal(main.attributes.popover, undefined);
  assert.equal(main.classList.contains("tablet"), false);
  assert.equal(elem("#back").hidden, true);
  navigate(tabletLink);
  card.disconnectedCallback();
  assert.equal(main.attributes.popover, undefined);
  assert.equal(main.classList.contains("tablet"), false);
});

test("tablet preview on an older WebView is labelled and blocks calls and gate commands", async () => {
  const { card, context, elem, stream, services, requests, audio } = setup();
  elem("main").showPopover = () => { throw new Error("Unsupported"); };
  context.location.search = tabletLink + "&ud_test=1";
  stream();
  card.connectedCallback();
  card.setCall({ state: "idle" });
  assert.ok(elem("main").classList.contains("tablet"));
  assert.equal(elem("main").attributes.popover, undefined);
  assert.equal(elem("#callState").textContent, "Tablet test");
  card.hass = { ...card.h, language: "pl" };
  assert.equal(elem("#callState").textContent, "Test tabletu");
  assert.equal(elem("#call").disabled, true);
  assert.equal(elem("#open").disabled, true);
  card.askGate();
  assert.equal(elem("#choice").hidden, true);
  card.hass = { ...card.h, states: { [gate]: { state: "open", attributes: { supported_features: 3 } } } };
  assert.equal(elem("#open").disabled, true);
  card.askGate();
  assert.equal(elem("#choice").hidden, true);
  await card.startMic(false);
  assert.equal(audio.requests, 0);
  assert.deepEqual(services, []);
  assert.deepEqual(requests, []);
  context.location.search = tabletLink.replace(session, "ffbbccddeeff0000");
  context.dispatchEvent(new Event("popstate"));
  card.setCall({ state: "ringing" });
  assert.equal(elem("#callState").textContent, card.t("ring"));
  assert.equal(elem("#call").disabled, false);
  assert.equal(elem("#open").disabled, false);
  card.disconnectedCallback();
});

test("trusted Back asks Fully once before stopping audio and leaves the saved URL to HA", async () => {
  const { card, context, elem, stream, requests, audio } = setup({ gate, back_path: "/dashboard/home" });
  context.location.search = tabletLink;
  const original = card.h.callWS;
  card.h.callWS = async msg => {
    if (msg.type !== "unifi_doorbell/tablet_return") return original(msg);
    requests.push(msg);
    return { returned: true };
  };
  stream();
  card.connectedCallback();
  const back = elem("#back");
  await back.onclick({ isTrusted: false });
  context.document.hidden = true;
  await back.onclick({ isTrusted: true });
  context.document.hidden = false;
  assert.deepEqual(requests, []);
  await card.startMic(false);
  assert.equal(requests[0].source, "tablet");
  const operation = back.onclick({ isTrusted: true });
  assert.equal(elem("article").inert, true);
  await back.onclick({ isTrusted: true });
  await operation;
  assert.deepEqual(requests.map(m => m.type), ["unifi_doorbell/start", "unifi_doorbell/tablet_return", "unifi_doorbell/stop"]);
  assert.equal(requests[1].session, session);
  assert.equal(audio.stops, 1);
  assert.equal(elem("article").inert, false);
  context.dispatchEvent(new Event("location-changed"));
  assert.equal(elem("main").classList.contains("tablet"), false);
  card.disconnectedCallback();
});

test("a failed tablet return only uses a local fallback while still on the same panel", async () => {
  for (const mode of ["missing", "reject", "failed", "timeout", "navigated", "detached"]) {
    const back_path = mode === "missing" ? undefined : "/dashboard/home";
    const { card, context, elem, advance } = setup({ back_path });
    const paths = [];
    context.history = { pushState(a, b, path) { paths.push(path); context.location.search = ""; } };
    context.location.search = tabletLink;
    card.connectedCallback();
    card.h.callWS = async () => {
      if (mode === "reject") throw new Error("HA disconnected");
      if (mode === "timeout") return new Promise(() => {});
      return { returned: false };
    };
    const operation = elem("#back").onclick({ isTrusted: true });
    if (mode === "timeout") advance(15000);
    if (mode === "detached") card.disconnectedCallback();
    if (mode === "navigated") {
      context.location.search = "";
      context.dispatchEvent(new Event("location-changed"));
    }
    await operation;
    assert.deepEqual(paths, ["reject", "failed", "timeout"].includes(mode) ? [back_path] : []);
    assert.equal(elem("main").classList.contains("tablet"), false);
    if (mode !== "detached") card.disconnectedCallback();
  }
});

test("a cached legacy element cannot block live status or duplicate the card picker entry", () => {
  class PreviousDoorbell {}
  const { card, context, elem } = setup({}, PreviousDoorbell);
  assert.equal(context.customElements.get(legacyTag), PreviousDoorbell);
  card.setCall({ state: "ended", name: "Alex" });
  assert.equal(elem("#callState").textContent, "No active call");
  vm.runInNewContext(source, context);
  assert.equal(context.customElements.get(liveTag), card.constructor);
  assert.equal(context.customElements.get(legacyTag), PreviousDoorbell);
  assert.deepEqual(context.customCards.map(c => c.type), [liveTag]);
});

test("both tag names work after a fresh load, including repeated module execution", () => {
  const { card, context, elem } = setup({});
  const LegacyCard = context.customElements.get(legacyTag);
  const legacy = new LegacyCard();
  assert.ok(legacy instanceof card.constructor);
  legacy.setConfig({});
  legacy.setCall({ state: "active", name: "Alex" });
  assert.equal(elem("#callState").textContent, "Talking now · Alex");
  vm.runInNewContext(source, context);
  assert.equal(context.customElements.get(legacyTag), LegacyCard);
  assert.equal(context.customElements.get(liveTag), card.constructor);
  assert.deepEqual(context.customCards.map(c => c.type), [liveTag]);
});

test("all controls are optional and config cannot substitute an arbitrary camera or URL", () => {
  const { card, services, elem } = setup({});
  for (const id of ["#gate", "#notice", "#back"]) assert.equal(elem(id).hidden, true);
  assert.equal(elem("#open").disabled, true);
  card.askGate();
  assert.equal(card.confirmUntil, 0);
  assert.equal(services.length, 0);
  for (const cfg of [
    { gate: "light.test" }, { gate: "cover.a,cover.b" }, { ring: "sensor.test" },
    { camera: "camera.other" }, { source: "override-user" }, { back_path: "https://example.invalid" },
    { back_path: "//example.invalid" }, { back_path: "/\\example.invalid" },
  ]) assert.throws(() => card.setConfig(cfg));
  card.setConfig({ gate, ring: "event.doorbell", back_path: "/dashboard/home" });
  assert.equal(elem("#gate").hidden, false);
  assert.equal(elem("#back").hidden, false);
});

test("the local ring fallback waits for a legacy status response, then expires", async () => {
  const { card, labels, elem, advance } = setup({ ring: "event.button" });
  const title = labels.find(node => node.dataset.label === "title");
  assert.equal(title.textContent, "Video doorbell");
  card.hass = { ...card.h, locale: { language: "pl-PL" }, states: { "event.button": { state: new Date(0).toISOString() } } };
  assert.equal(title.textContent, "Wideodomofon");
  assert.equal(elem("#call span").textContent, "Rozmawiaj");
  assert.equal(elem("#notice").hidden, true);
  card.isConnected = true;
  card.launch();
  await flush();
  assert.equal(elem("#notice").hidden, false);
  advance(30000);
  assert.equal(elem("#notice").hidden, true);
});

test("legacy fallback clears the ring on local audio and does not restore it after hanging up", async () => {
  const { card, stream, elem, requests } = setup({ ring: "event.button" });
  stream();
  card.run.legacyRing = true;
  card.hass = { ...card.h, states: { "event.button": { state: new Date(0).toISOString() } } };
  assert.equal(elem("#notice").hidden, false);
  await card.startMic(false);
  assert.equal(requests[0].source, undefined);
  card.mic.node.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(2880) } });
  await flush();
  assert.equal(elem("#notice").hidden, true);
  card.stopMic();
  card.hass = { ...card.h, language: "pl" };
  assert.equal(elem("#notice").hidden, true);
});

test("backend camera is resolved before WebRTC, even without an encoder, and no mic is requested", async () => {
  for (const supported of [true, false]) {
    const { card, context, requests, audio, elem } = setup({});
    if (!supported) delete context.AudioEncoder;
    card.isConnected = true;
    card.launch();
    await flush();
    assert.deepEqual(requests.map(r => r.type), ["unifi_doorbell/status", "camera/webrtc/get_client_config", "camera/get_prefs"]);
    assert.equal(requests[1].entity_id, camera);
    assert.equal(card.ready, supported);
    assert.equal(elem("#call").disabled, true);
    assert.equal(audio.requests, 0);
  }
});

test("preload diagnostics read the selected HA camera once per connection in both languages", async () => {
  for (const [value, en, pl] of [[true, "On", "Włączone"], [false, "Off", "Wyłączone"]]) {
    const { card, labels, elem, requests, services, audio } = setup({});
    card.h.user = { is_admin: false };
    card.h.callWS = async msg => {
      requests.push(msg);
      if (msg.type === "unifi_doorbell/status") return { camera, ready: true, version: "0.6.0" };
      return { preload_stream: value, orientation: 1 };
    };
    card.receive = () => { card.rx = { live: true }; };
    card.isConnected = true;
    card.launch();
    await flush();
    const label = labels.find(node => node.dataset.label === "preload");
    assert.equal(label.textContent, "Preload stream");
    assert.equal(elem("#diagPreload").textContent, en);
    card.hass = { ...card.h, language: "pl" };
    assert.equal(label.textContent, "Wstępne ładowanie strumienia");
    assert.equal(elem("#diagPreload").textContent, pl);
    assert.deepEqual(requests.map(m => m.type), ["unifi_doorbell/status", "camera/get_prefs"]);
    assert.deepEqual({ ...requests[1] }, { type: "camera/get_prefs", entity_id: camera });
    assert.equal(services.length, 0);
    assert.equal(audio.requests, 0);
  }
});

test("an unreadable or missing preload preference never disables playback or shows private errors", async () => {
  for (const result of [null, {}, { preload_stream: "false" }, { preload_stream: 1 }]) {
    const { card, elem } = setup({});
    card.h.callWS = async msg => {
      if (msg.type === "unifi_doorbell/status") return { camera, ready: true };
      if (!result) throw new Error("private details");
      return result;
    };
    card.receive = () => { card.rx = { live: true, stream: { getAudioTracks: () => [{ readyState: "live" }] } }; };
    card.isConnected = true;
    card.launch();
    await flush();
    assert.equal(elem("#diagPreload").textContent, "Unavailable");
    assert.equal(elem("#diagVideo").textContent, "Live · WebRTC");
    assert.equal(elem("#call").disabled, false);
    assert.doesNotMatch(elem("#support").textContent, /private details/);
    card.hass = { ...card.h, language: "pl" };
    assert.equal(elem("#diagPreload").textContent, "Brak danych");
  }
});

test("preload checks never block startup or overwrite a later connection", async () => {
  const { card, fetched, elem } = snapshotPanel();
  const pending = [], original = card.h.callWS;
  card.h.callWS = msg => msg.type === "camera/get_prefs"
    ? new Promise(resolve => pending.push(resolve)) : original(msg);
  card.connectedCallback();
  await flush();
  assert.equal(fetched.length, 1);
  assert.ok(card.rx && card.ready);
  card.leave();
  card.launch();
  await flush();
  pending[1]({ preload_stream: false });
  await flush();
  pending[0]({ preload_stream: true });
  await flush();
  assert.equal(elem("#diagPreload").textContent, "Off");
  card.disconnectedCallback();
  assert.equal(elem("#diagPreload").textContent, "Unavailable");
});

test("diagnostics explain unavailable HA or Protect access without leaking connection details", async () => {
  for (const [code, expected] of [
    ["unavailable", /UniFi Doorbell/], ["unauthorized", /speaker control/],
    ["protect_unavailable", /UniFi Protect/], ["invalid_pair", /Protect camera.*same device/],
    ["device_unavailable", /online/], ["api_unavailable", /API key/],
  ]) {
    const { card, audio, elem } = setup({});
    card.h.callWS = async () => { throw { code, message: "private details" }; };
    card.isConnected = true;
    card.launch();
    await flush();
    assert.match(elem("#diagProtect").textContent, expected);
    assert.match(elem("#support").textContent, expected);
    assert.doesNotMatch(elem("#info").textContent, /private details/);
    assert.equal(elem("#diagApi").textContent, "Not tested");
    assert.equal(audio.requests, 0);
  }
});

test("unavailable WebRTC, insecure connections and missing browser APIs give specific guidance", async () => {
  for (const [feature, expected] of [
    ["none", /go2rtc/], ["isSecureContext", /HTTPS/], ["AudioEncoder", /WebCodecs Opus/],
    ["AudioContext", /browser with microphone support/],
  ]) {
    const { card, audio, elem, context, requests } = setup({});
    delete context[feature];
    card.isConnected = true;
    card.launch();
    await flush();
    elem("#diagnostics").open = true;
    assert.match(elem("#support").textContent, expected);
    assert.match(elem("#diagVideo").textContent, /go2rtc/);
    assert.equal(elem("#call").disabled, true);
    assert.equal(audio.requests, 0);
    assert.deepEqual(requests.map(m => m.type), ["unifi_doorbell/status", "camera/webrtc/get_client_config", "camera/get_prefs"]);
  }
});

test("diagnostics distinguish preview, track and packets while retaining older HA modules", async () => {
  for (const api of [true, false, undefined]) {
    const { card, audio, elem, context, advance, requests } = setup({});
    const version = api === undefined ? "0.2.1" : "0.3.0";
    card.h.callWS = async msg => {
      requests.push(msg);
      return { ready: api !== false, camera, talkback_api: api, version };
    };
    const tracks = [];
    let packetsReceived = 7;
    card.receive = () => {
      card.rx = { stream: { getAudioTracks: () => tracks }, pc: {
        async getStats() { return [{ type: "inbound-rtp", kind: "audio", packetsReceived }]; },
      } };
    };
    card.isConnected = true;
    card.launch();
    await flush();
    assert.match(elem("#diagProtect").textContent, /HA access verified/);
    assert.equal(elem("#diagApi").textContent, api === true ? "Available" :
      api === false ? card.t("noTalkback") : "Not tested");
    assert.equal(elem("#backendNote").textContent.includes("0.2.1"), api === undefined);
    assert.equal(elem("#diagVideo").textContent, "Connecting…");
    card.rx.live = true;
    card.buttons();
    assert.equal(elem("#diagVideo").textContent, "Live · WebRTC");
    assert.match(elem("#diagAudio").textContent, /No audio track/);
    assert.equal(elem("#call").disabled, true);
    await card.startMic(false);
    tracks.push({ readyState: "live" });
    card.buttons();
    assert.equal(elem("#diagAudio").textContent, "Audio track present");
    assert.equal(elem("#call").disabled, api === false);
    if (api === false) {
      assert.match(elem("#support").textContent, /Talkback API missing/);
      assert.equal(elem("#listen").disabled, false);
      assert.equal(elem("#test").disabled, false);
      await card.startMic(false);
    }
    context.performance = { now: () => Date.now() };
    card.watchStream(card.rx, () => true, assert.fail);
    advance(3000);
    await flush();
    assert.equal(elem("#diagAudio").textContent, "Audio track present");
    await card.rx.stats.cb();
    assert.match(elem("#diagAudio").textContent, /no recent packets/);
    packetsReceived++;
    await card.rx.stats.cb();
    assert.equal(elem("#diagAudio").textContent, "Receiving audio packets");
    card.hass = { ...card.h, language: "pl" };
    assert.match(elem("#diagAudio").textContent, /Odbieram/);
    assert.equal(audio.requests, 0);
    assert.deepEqual(requests.map(m => m.type), ["unifi_doorbell/status", "camera/get_prefs"]);
  }
});

async function connectedPanel(capabilities, options = {}) {
  const panel = setup();
  const { card, context, requests } = panel;
  const original = card.h.callWS;
  const tracks = options.audio === false ? [] : [{ readyState: "live" }];
  const state = capabilities.ring ? "ringing" : "idle";
  context.location.search = "?unifi_doorbell=answer";
  card.h.callWS = async msg => {
    if (msg.type !== "unifi_doorbell/status") return original(msg);
    requests.push(msg);
    return { camera, call: { state }, capabilities, ready: capabilities.talkback, talkback_api: options.api !== false };
  };
  card.h.connection = { async subscribeMessage() { return async () => {}; } };
  card.receive = run => {
    assert.equal(run.camera, camera);
    card.rx = { live: true, stream: { getAudioTracks: () => tracks, getTracks: () => [] } };
  };
  card.isConnected = true;
  card.connectedCallback();
  await flush();
  return { ...panel, tracks };
}

test("ringing without a speaker or API preserves preview and gate, never offers answering", async () => {
  for (const [speaker, api, hint] of [
    [false, true, /No speaker/], [true, false, /API missing/], [true, true, /speaker access/],
  ]) {
    const { card, elem, requests, services, audio } = await connectedPanel(
      { speaker, microphone: true, talkback: false, ring: true }, { api });
    assert.equal(elem("#diagProtect").attributes["data-tone"], "ok");
    assert.equal(elem("#diagVideo").textContent, "Live · WebRTC");
    assert.equal(elem("#diagRing").textContent, "Detected");
    assert.equal(elem("#diagSpeaker").attributes["data-tone"], speaker ? "ok" : "warn");
    assert.match(elem("#diagSend").textContent, hint);
    assert.match(elem("#support").textContent, hint);
    assert.match(elem("#callState").textContent, /Ringing.*Preview only/);
    assert.doesNotMatch(elem("#info").textContent, /Talk/);
    assert.equal(elem("#answerHint").textContent, "");
    assert.equal(elem("#call").disabled, true);
    assert.equal(elem("#test").disabled, true);
    assert.equal(elem("#open").disabled, false);
    assert.equal(elem("#listen").disabled, false);
    assert.equal(card.video.muted, true);
    elem("#listen").onclick();
    assert.equal(card.video.muted, false);
    elem("#call").onclick({ isTrusted: true });
    elem("#test").onclick({ isTrusted: true });
    card.hass = { ...card.h, language: "pl" };
    assert.match(elem("#callState").textContent, /Ktoś dzwoni.*Tylko podgląd/);
    assert.equal(audio.requests, 0);
    assert.deepEqual(services, []);
    assert.deepEqual(requests.map(m => m.type), ["unifi_doorbell/status", "camera/get_prefs"]);
    card.disconnectedCallback();
  }
});

test("manual intercom requires a live audio track, even with missing or inaccurate hardware flags", async () => {
  for (const microphone of [false, null, true]) {
    const { card, elem, audio, requests, tracks } = await connectedPanel(
      { speaker: true, microphone, talkback: true, ring: false }, { audio: false });
    assert.match(elem("#diagRing").textContent, /Manual use only/);
    assert.match(elem("#diagAudio").textContent, microphone === false ? /reports no camera microphone/ : /No audio track/);
    assert.equal(elem("#call").disabled, true);
    assert.equal(elem("#listen").disabled, true);
    elem("#listen").onclick();
    await card.startMic(false);
    assert.equal(card.video.muted, true);
    assert.equal(audio.requests, 0);
    tracks.push({ readyState: "live" });
    card.hass = { ...card.h, language: "pl" };
    assert.match(elem("#diagRing").textContent, /Tylko obsługa ręczna/);
    assert.equal(elem("#diagAudio").textContent, "Jest ścieżka audio");
    assert.equal(elem("#call").disabled, false);
    assert.equal(elem("#listen").disabled, false);
    assert.equal(audio.requests, 0);
    await card.startMic(false);
    assert.equal(requests[2].type, "unifi_doorbell/start");
    card.stopMic();
    card.listen(true);
    tracks[0].readyState = "ended";
    card.buttons();
    assert.equal(card.video.muted, true);
    assert.equal(elem("#call").disabled, true);
    assert.equal(elem("#listen").disabled, true);
    card.disconnectedCallback();
  }
});

test("unsupported sessions and loss of talkback access leave listening and gate control available", async () => {
  for (const [code, reason] of [["unsupported", /Opus.*RTP/], ["api_unavailable", /speaker access/]]) {
    const { card, elem, audio } = await connectedPanel(
      { speaker: true, microphone: true, talkback: true, ring: true });
    assert.match(elem("#answerHint").textContent, /Tap Talk/);
    assert.equal(audio.requests, 0);
    card.h.callWS = async () => { throw { code, message: "private details" }; };
    await card.startMic(false);
    assert.equal(audio.stops, 1);
    assert.match(elem("#diagSend").textContent, reason);
    assert.doesNotMatch(elem("#info").textContent, /private details/);
    assert.equal(elem("#answerHint").textContent, "");
    assert.equal(elem("#call").disabled, true);
    assert.equal(elem("#listen").disabled, false);
    assert.equal(elem("#open").disabled, false);
    await card.startMic(false);
    assert.equal(audio.requests, 1);
    card.disconnectedCallback();
  }
});

test("a local microphone check can succeed or fail without opening a talkback session", async () => {
  for (const [sample, result] of [[0, /No sound detected/], [0.1, /Sound detected/], [null, /denied/]]) {
    const { card, stream, context, elem, requests, advance } = setup({});
    stream();
    assert.match(elem("#diagMic").textContent, /Test microphone/);
    if (sample == null) context.navigator.mediaDevices.getUserMedia = async () => { throw { name: "NotAllowedError" }; };
    await card.startMic(true);
    if (sample != null) {
      card.mic.node.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(2880).fill(sample) } });
      advance(5000);
    }
    assert.match(elem("#diagMic").textContent, result);
    assert.equal(elem("#diagSend").textContent, "Only tested during a call");
    assert.equal(requests.length, 0);
  }
});

test("a rejected Protect session does not claim that the microphone or speaker failed", async () => {
  const { card, stream, elem, audio } = setup({});
  stream();
  card.h.callWS = async () => { throw { code: "talkback_failed" }; };
  await card.startMic(false);
  assert.equal(card.mic, null);
  assert.equal(audio.stops, 1);
  assert.match(elem("#diagSend").textContent, /talkback access/);
  assert.match(elem("#diagMic").textContent, /Test microphone/);
});

test("outbound diagnostic waits for HA acknowledgement and never claims the visitor heard audio", async () => {
  for (const sent of [true, false]) {
    const { card, stream, elem } = setup({});
    stream();
    await card.startMic(false);
    assert.equal(elem("#diagSend").textContent, "Only tested during a call");
    const original = card.h.callWS;
    card.h.callWS = async msg => {
      if (!sent && msg.type === "unifi_doorbell/send") throw new Error("transport");
      return original(msg);
    };
    card.mic.node.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(2880).fill(0.1) } });
    await flush();
    assert.match(elem("#diagSend").textContent, sent ? /HA sent packets.*Confirm sound/ : /UDP 7004/);
    card.stopMic();
    assert.match(elem("#diagMic").textContent, /Sound detected/);
    card.leave();
    assert.equal(elem("#diagSend").textContent, "Only tested during a call");
  }
});

test("no connection or microphone access after a stale or denied status response", async () => {
  for (const canceled of [false, true]) {
    const { card, audio, elem, requests } = setup({});
    card.h.callWS = async msg => {
      requests.push(msg);
      if (!canceled) throw new Error("denied");
      return { ready: true, camera };
    };
    card.isConnected = true;
    card.launch();
    if (canceled) card.leave();
    await flush();
    assert.ok(!card.rx);
    assert.deepEqual(requests.map(m => m.type), ["unifi_doorbell/status"]);
    assert.equal(elem("#call").disabled, true);
    if (!canceled) assert.equal(elem("#retry").hidden, false);
    assert.equal(audio.requests, 0);
  }
});

test("local test never sends microphone audio, even while the preview is live", async () => {
  const { card, stream, elem, requests, audio, advance } = setup();
  stream();
  elem("#test").onclick({ isTrusted: false });
  assert.equal(audio.requests, 0);
  elem("#test").onclick({ isTrusted: true });
  await flush();
  assert.equal(audio.requests, 1);
  card.mic.node.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(2880) } });
  assert.equal(card.mic.encoded, 3);
  assert.equal(requests.length, 0);
  advance(5000);
  assert.equal(audio.stops, 1);
  assert.equal(requests.length, 0);
});

test("explicit talk targets the displayed camera, sends frames, then releases the microphone on hide", async () => {
  const { card, stream, elem, requests, audio, context } = setup();
  stream();
  elem("#call").onclick({ isTrusted: false });
  assert.equal(audio.requests, 0);
  elem("#call").onclick({ isTrusted: true });
  await flush();
  assert.equal(audio.requests, 1);
  assert.equal(requests[0].type, "unifi_doorbell/start");
  assert.equal(requests[0].camera, camera);
  assert.equal(card.video.muted, false);
  card.mic.node.onaudioprocess({ inputBuffer: { getChannelData: () => new Float32Array(2880) } });
  await flush();
  assert.equal(requests[1].type, "unifi_doorbell/send");
  assert.equal(requests[1].frames.length, 3);
  assert.equal(requests[1].session, "test");
  assert.equal(card.mic.sent, 3);
  context.document.hidden = true;
  card.visibility();
  assert.equal(audio.stops, 1);
  assert.equal(requests[2].type, "unifi_doorbell/stop");
  assert.equal(card.video.muted, true);
  assert.equal(card.mic, null);
});

test("a changed backend camera refuses talk and prompts a refresh", async () => {
  const { card, stream, elem, audio } = setup();
  stream();
  card.h.callWS = async () => { throw { code: "camera_changed" }; };
  await card.startMic(false);
  assert.match(elem("#info").textContent, /Refresh/);
  assert.equal(card.video.muted, true);
  assert.equal(audio.stops, 1);
  assert.equal(card.mic, null);
});

test("start reports only the display type, including Fully, tablets and phones", async () => {
  for (const [ua, fully, override, expected] of [
    ["Android Mobile", true, null, "tablet"],
    ["Android 14 SM-X200 Mobile", false, null, "tablet"],
    ["iPhone Mobile", false, null, "phone"],
    ["Android Mobile", false, null, "phone"],
    ["Android", false, null, "tablet"],
    ["iPad Mobile", false, null, "tablet"],
    ["Linux", false, null, "browser"],
    ["Linux", false, "tablet", "tablet"],
  ]) {
    const { card, stream, context, requests } = setup({ source: override });
    context.fully = fully;
    context.navigator.userAgent = ua;
    stream();
    card.setCall({ state: "idle" });
    assert.equal(card.el("#callState").textContent, "No active call");
    await card.startMic(false);
    assert.equal(requests[0].source, expected);
    assert.deepEqual(Object.keys(requests[0]).sort(), ["camera", "source", "type"]);
    card.stopMic();
  }
});

test("only the current speaker is named, even on a tablet and with legacy snapshots", () => {
  const { card, elem, context } = setup({});
  context.fully = true;
  card.hass = { ...card.h, user: { name: "  Alex Example " } };
  assert.doesNotMatch(source, /id="(callTime|history|recent)"/);
  const call = { state: "active", name: "Sam Example", source: "tablet" };
  card.setCall(call);
  assert.equal(elem("#callState").textContent, "Talking now · Sam");
  card.setCall({ ...call, name: "private@example.invalid" });
  assert.equal(elem("#callState").textContent, "Call in progress on the tablet");
  for (const state of ["idle", "ended", "missed", "ringing", "connecting"]) {
    card.setCall({ ...call, state, history: [call] });
    assert.deepEqual(Object.keys(card.call), ["state"]);
    assert.doesNotMatch(elem("#callState").textContent, /Alex|Sam|Tablet/i);
    if (!["ringing", "connecting"].includes(state)) {
      assert.equal(elem("#callState").textContent, "No active call");
    }
  }
});

test("a short conversation returns to idle immediately, even with a fresh local ring and delayed event", async () => {
  const { card, elem, requests, services, audio, stream, advance } = setup({ gate, ring: "event.button" });
  let update, unsubscribed = 0;
  const original = card.h.callWS;
  card.h.callWS = async msg => msg.type === "unifi_doorbell/status"
    ? { ready: true, camera, call: { state: "ringing", ring_at: 4 } } : original(msg);
  card.h.connection = { async subscribeMessage(cb, msg) {
    assert.equal(msg.type, "unifi_doorbell/subscribe");
    update = cb;
    return () => { unsubscribed++; };
  } };
  card.isConnected = true;
  card.launch();
  await flush();
  assert.equal(elem("#callState").textContent, "Ringing · No one has answered yet");
  assert.ok(update);
  const run = card.run;
  stream();
  card.run = run;
  advance(6000);
  card.hass = { ...card.h, language: "pl",
    states: { ...card.h.states, "event.button": { state: new Date(4000).toISOString() } } };
  assert.equal(elem("#callState").textContent, "Ktoś dzwoni · Jeszcze nikt nie odebrał");
  update({ state: "connecting", source: "phone", name: "Alex" });
  assert.equal(elem("#callState").textContent, "Łączenie…");
  assert.equal(elem("#call").disabled, true);
  const session = { name: "Alex", source: "phone", ring_at: 4, answered_at: 5 };
  update({ state: "active", ...session, name: null });
  assert.equal(elem("#callState").textContent, "Rozmowa w toku · Telefon");
  update({ state: "active", ...session });
  assert.equal(elem("#callState").textContent, "Teraz rozmawia · Alex");
  assert.equal(elem("#call").disabled, true);
  await card.startMic(false);
  assert.equal(audio.requests, 0);
  assert.equal(elem("#listen").disabled, false);
  elem("#listen").onclick();
  assert.equal(card.video.muted, false);
  card.askGate();
  assert.equal(elem("#choice").hidden, false);
  assert.equal(services.length, 0);
  update({ state: "idle" });
  assert.equal(elem("#callState").textContent, "Brak aktywnej rozmowy");
  assert.equal(elem("#call").disabled, false);
  card.hass = { ...card.h, states: { ...card.h.states, "event.button": { state: new Date(6000).toISOString() } } };
  assert.equal(elem("#callState").textContent, "Brak aktywnej rozmowy");
  update({ state: "ended", ...session, ended_at: 6 });
  assert.equal(elem("#callState").textContent, "Brak aktywnej rozmowy");
  card.leave();
  update({ state: "active", ...session });
  assert.equal(unsubscribed, 1);
  assert.doesNotMatch(elem("#callState").textContent, /Alex/);
  assert.equal(elem("#notice").hidden, true);
  assert.equal(requests.some(r => r.type === "unifi_doorbell/start"), false);
});

test("a remote answer during microphone permission cancels the local start and releases late input", async () => {
  const { card, stream, audio, requests } = setup({});
  stream();
  const start = card.startMic(false);
  assert.equal(audio.requests, 1);
  card.setCall({ state: "active", name: "Alex", source: "phone" });
  await start;
  assert.equal(audio.stops, 1);
  assert.equal(card.mic, null);
  assert.equal(requests.length, 0);
});

test("own reservation arriving before start response leaves the hang-up control enabled", async () => {
  const { card, stream, elem, requests } = setup({});
  stream();
  const original = card.h.callWS;
  card.h.callWS = msg => {
    if (msg.type === "unifi_doorbell/start") card.setCall({ state: "connecting" });
    return original(msg);
  };
  await card.startMic(false);
  card.setCall({ state: "active", source: "tablet" });
  assert.equal(elem("#callState").textContent, "Call in progress on the tablet");
  assert.equal(elem("#call").disabled, false);
  elem("#call").onclick({ isTrusted: true });
  assert.equal(requests.at(-1).type, "unifi_doorbell/stop");
});

test("subscription fallback checks status only while visible, stale subscriptions unsubscribe", async () => {
  const { card, stream, advance, elem } = setup({});
  stream();
  let reads = 0, unsubs = 0;
  card.h.callWS = async () => {
    reads++;
    return { camera, call: { state: "missed", ring_at: 2 } };
  };
  await card.watchCalls(card.run);
  advance(3000);
  await flush();
  assert.equal(elem("#callState").textContent, "No active call");
  card.leave();
  advance(3000);
  assert.equal(reads, 1);
  stream();
  card.h.connection = { async subscribeMessage() { return () => { unsubs++; }; } };
  const pending = card.watchCalls(card.run);
  card.leave();
  await pending;
  assert.equal(unsubs, 1);
});

test("gate confirmation and cancel preserve an active conversation", async () => {
  const { card, stream, services, elem } = setup();
  stream();
  await card.startMic(false);
  const { mic, rx } = card;
  elem("#open").onclick();
  assert.equal(elem("#choice").hidden, false);
  elem("#cancel").onclick();
  assert.equal(elem("#choice").hidden, true);
  assert.equal(card.rx, rx);
  assert.equal(card.mic, mic);
  assert.ok(!card.video.muted);
  assert.equal(services.length, 0);
});

test("open gate offers closing in both languages and a state change cancels a pending confirmation", async () => {
  const { card, elem, advance, services } = setup();
  const show = (language, state) => {
    card.hass = { ...card.h, language, states: { [gate]: { state, attributes: { supported_features: 3 } } } };
  };
  for (const [language, action, question, confirm] of [
    ["pl", "Zamknij bramę", "Zamknąć tę bramę?", "Zamknij teraz"],
    ["en", "Close gate", "Close this gate?", "Close now"],
  ]) {
    show(language, "closed");
    elem("#open").onclick({ isTrusted: true });
    show(language, "open");
    assert.equal(elem("#choice").hidden, true);
    assert.equal(elem("#open span").textContent, action);
    elem("#open").onclick({ isTrusted: true });
    assert.equal(elem("#choice p").textContent, question);
    assert.equal(elem("#confirm span").textContent, confirm);
    advance(1100);
    show(language, "closed");
    assert.equal(elem("#choice").hidden, true);
    await elem("#confirm").onclick({ isTrusted: true });
    assert.deepEqual(services, []);
  }
});

test("moving, unknown, unavailable and unsupported gates cannot start a confirmation", () => {
  const { card, elem, services } = setup();
  for (const [state, supported_features] of [
    ["opening", 3], ["closing", 3], ["unavailable", 3], ["unknown", 3], ["open", 1], ["closed", 2], ["open", 0],
  ]) {
    card.hass = { ...card.h, states: { [gate]: { state, attributes: { supported_features } } } };
    assert.equal(elem("#open").disabled, true, state);
    card.askGate();
    assert.equal(elem("#choice").hidden, true, state);
  }
  assert.deepEqual(services, []);
});

test("a gate reporting open during travel only offers closing at the end stop", async () => {
  const { card, elem, advance, services } = setup();
  const show = (state, position) => {
    const cover = { state, attributes: { current_position: position, supported_features: 3 } };
    card.hass = { ...card.h, language: "pl", states: { [gate]: cover } };
  };
  show("closed", 0);
  assert.equal(elem("#open span").textContent, "Otwórz bramę");
  assert.equal(elem("#open ha-icon").attributes.icon, "mdi:gate-open");
  show("open", 50);
  assert.equal(elem("#state").textContent, "Pozycja pośrednia");
  assert.equal(elem("#open").disabled, true);
  show("open", 100);
  assert.equal(elem("#open span").textContent, "Zamknij bramę");
  assert.equal(elem("#open ha-icon").attributes.icon, "mdi:gate");
  card.askGate();
  advance(1100);
  show("open", 50);
  assert.equal(elem("#choice").hidden, true);
  show("open", 100);
  await elem("#confirm").onclick({ isTrusted: true });
  for (const [state, position] of [["closed", 100], ["open", 0], ["open", -1], ["open", 101]]) {
    show(state, position);
    assert.equal(elem("#open").disabled, true);
  }
  assert.deepEqual(services, []);
});

test("one impulse cannot turn into a second command after a position update or failure", async () => {
  const { card, elem, advance, services } = setup();
  card.h.callService = async (...args) => {
    services.push(args);
    throw new Error("Missing acknowledgement");
  };
  card.askGate();
  advance(1100);
  await elem("#confirm").onclick({ isTrusted: true });
  card.hass = { ...card.h, states: { [gate]: { state: "open", attributes: { supported_features: 3 } } } };
  assert.equal(elem("#open").disabled, true);
  card.askGate();
  advance(5000);
  await elem("#confirm").onclick({ isTrusted: true });
  assert.equal(services.length, 1);
  assert.equal(elem("#open").disabled, false);
  assert.equal(elem("#open span").textContent, "Close gate");
});

for (const [state, feature, service] of [["closed", 1, "open_cover"], ["open", 2, "close_cover"]]) {
  test(`${service} rejects early, synthetic, expired and stale confirmations`, async () => {
    for (const condition of ["double", "synthetic", "expired", "disconnected", "hidden", "state", "feature", "config"]) {
      const { card, services, elem, advance, context } = setup();
      const cover = card.h.states[gate];
      cover.state = state;
      card.updateGate();
      elem("#open").onclick({ isTrusted: true });
      assert.equal(elem("#choice").hidden, false);
      if (condition !== "double") advance(1100);
      if (condition === "expired") advance(10000);
      if (condition === "disconnected") card.h.connected = false;
      if (condition === "hidden") context.document.hidden = true;
      // Mutate without a render to simulate an update arriving just before the tap.
      if (condition === "state") cover.state = state === "closed" ? "open" : "closed";
      if (condition === "feature") cover.attributes.supported_features &= ~feature;
      if (condition === "config") card.setConfig({ gate: "cover.other" });
      await elem("#confirm").onclick({ isTrusted: condition !== "synthetic" });
      if (condition === "state" || condition === "feature") {
        cover.state = state;
        cover.attributes.supported_features = 3;
        await elem("#confirm").onclick({ isTrusted: true });
      }
      assert.equal(services.length, 0, condition);
    }
  });

  test(`confirmed ${service} targets only the configured gate once and keeps both streams`, async () => {
    const { card, stream, services, elem, advance } = setup();
    card.hass = { ...card.h, states: { [gate]: { state, attributes: { supported_features: feature } } } };
    stream();
    await card.startMic(false);
    const { mic, rx } = card;
    elem("#open").onclick({ isTrusted: true });
    assert.equal(elem("#choice").hidden, false);
    advance(1100);
    assert.equal(services.length, 0);
    await elem("#confirm").onclick({ isTrusted: true });
    await elem("#confirm").onclick({ isTrusted: true });
    assert.equal(services.length, 1);
    assert.equal(services[0][0], "cover");
    assert.equal(services[0][1], service);
    assert.equal(services[0][2].entity_id, gate);
    assert.equal(card.rx, rx);
    assert.equal(card.mic, mic);
    assert.ok(!card.video.muted);
  });
}

function snapshotPanel() {
  const panel = setup();
  const { card, context, elem } = panel;
  const still = elem("#still"), image = elem("#still img");
  still.hidden = true;
  const fetched = [], revoked = [];
  context.AbortController = AbortController;
  context.URL = {
    createObjectURL: blob => "blob:" + blob.id,
    revokeObjectURL: url => revoked.push(url),
  };
  card.h.fetchWithAuth = (path, options) => new Promise(resolve => {
    fetched.push({ path, options, resolve });
  });
  const respond = (id = 0, type = "image/jpeg") => {
    fetched[id].resolve({ ok: true, blob: async () => ({ type, id }) });
    return flush();
  };
  // Hold WebRTC open to verify it runs independently of the still.
  const ws = card.h.callWS;
  card.h.callWS = msg => {
    if (msg.type !== "camera/webrtc/get_client_config") return ws(msg);
    panel.requests.push(msg);
    return new Promise(() => {});
  };
  card.isConnected = true;
  return { ...panel, fetched, revoked, respond, image, still };
}

test("manual and tablet views request a single labelled still alongside WebRTC", async () => {
  for (const search of ["", tabletLink]) {
    const { card, context, fetched, respond, image, still, requests, services, audio, revoked } = snapshotPanel();
    context.location.search = search;
    card.connectedCallback();
    await flush();
    card.hass = { ...card.h };
    assert.ok(requests.some(r => r.type === "camera/webrtc/get_client_config"));
    assert.equal(fetched.length, 1);
    assert.equal(fetched[0].path, "/api/camera_proxy/" + camera);
    assert.equal(fetched[0].options.cache, "no-store");
    await respond();
    assert.equal(still.hidden, true);
    assert.equal(image.src, "blob:0");
    image.onload();
    assert.equal(still.hidden, false);
    assert.match(card.t("still"), /Snapshot/);
    card.hass = { ...card.h, language: "pl" };
    assert.match(card.t("still"), /Zdjęcie/);
    assert.equal(audio.requests, 0);
    assert.deepEqual(services, []);
    const loaded = image.onload;
    card.clearSnapshot();
    loaded();
    card.disconnectedCallback();
    assert.equal(still.hidden, true);
    assert.deepEqual(revoked, ["blob:0"]);
  }
});

test("snapshot requires a validated camera and cannot replace video after a late response", async () => {
  for (const status of [null, { camera: "../private" }]) {
    const { card, fetched } = snapshotPanel();
    card.h.callWS = async () => {
      if (!status) throw { code: "unauthorized" };
      return status;
    };
    card.connectedCallback();
    await flush();
    assert.equal(fetched.length, 0);
    card.disconnectedCallback();
  }
  const { card, respond, fetched, image, still, revoked } = snapshotPanel();
  card.connectedCallback();
  await flush();
  card.leave();
  assert.ok(fetched[0].options.signal.aborted);
  card.launch();
  await flush();
  await respond(1);
  image.onload();
  await respond(0);
  assert.equal(image.src, "blob:1");
  assert.equal(still.hidden, false);
  card.disconnectedCallback();
  assert.deepEqual(revoked, ["blob:1"]);
});

test("snapshot is dropped on timeout, hide, session switch or WebRTC failure", async () => {
  for (const reason of ["timeout", "hide", "switch", "failed"]) {
    const { card, context, image, still, advance, respond, revoked } = snapshotPanel();
    card.connectedCallback();
    await flush();
    await respond();
    image.onload();
    if (reason === "timeout") advance(6000);
    if (reason === "hide") {
      context.document.hidden = true;
      context.document.dispatchEvent(new Event("visibilitychange"));
    }
    if (reason === "switch") card.setTablet(session);
    if (reason === "failed") await card.failed(card.run);
    assert.ok(still.hidden, reason);
    assert.deepEqual(revoked, ["blob:0"]);
    card.disconnectedCallback();
  }
});

test("failed, rejected or non-image still responses leave WebRTC running", async () => {
  for (const failure of ["error", "denied", "unexpected"]) {
    const { card, fetched, respond, image, still, revoked } = snapshotPanel();
    if (failure === "error") card.h.fetchWithAuth = async () => { throw Error("offline"); };
    card.connectedCallback();
    await flush();
    if (failure === "denied") fetched[0].resolve({ ok: false });
    if (failure === "unexpected") await respond(0, "text/html");
    await flush();
    assert.ok(card.rx);
    assert.ok(still.hidden);
    assert.equal(image.src, undefined);
    assert.deepEqual(revoked, []);
    card.disconnectedCallback();
  }
});

async function negotiatingPanel(legacy = false) {
  const panel = snapshotPanel();
  const { card, context, advance } = panel;
  const original = card.h.callWS;
  card.h.callWS = async msg => msg.type === "camera/webrtc/get_client_config"
    ? { configuration: {} } : original(msg);
  context.MediaStream = class {
    getTracks() { return []; }
    getAudioTracks() { return []; }
  };
  context.RTCPeerConnection = class {
    addTransceiver() {}
    async createOffer() { return { sdp: "test" }; }
    async setLocalDescription() {}
    async setRemoteDescription() {}
    close() {}
  };
  card.h.connection = {
    async subscribeMessage(handler, message) {
      assert.equal(message.type, "camera/webrtc/offer");
      panel.message = handler;
      return async () => {};
    }
  };
  if (!legacy) {
    card.video.requestVideoFrameCallback = handler => { panel.frame = handler; return 0; };
    card.video.cancelVideoFrameCallback = id => { panel.canceled = id; };
  }
  card.connectedCallback();
  advance(100);
  await flush();
  assert.ok(panel.message);
  return panel;
}

test("startup metrics distinguish signaling, a still image and the first rendered video frame", async () => {
  const { card, message, frame, respond, image, still, revoked, advance, elem, audio, services } = await negotiatingPanel();
  advance(300);
  await message({ type: "answer", answer: "remote" });
  assert.equal(elem("#diagAnswer").textContent, "300 ms");
  await respond();
  image.onload();
  assert.equal(elem("#diagFrame").textContent, "—");
  assert.equal(still.hidden, false);
  advance(1600);
  frame();
  assert.ok(card.rx.live);
  assert.equal(elem("#diagFrame").textContent, "2000 ms");
  assert.equal(still.hidden, true);
  assert.deepEqual(revoked, ["blob:0"]);
  assert.equal(audio.requests, 0);
  assert.deepEqual(services, []);
  card.disconnectedCallback();
  assert.equal(elem("#diagFrame").textContent, "—");
});

test("a stale frame cannot hide a new still, and video wins over a pending image", async () => {
  const panel = await negotiatingPanel();
  const { card, frame: stale, fetched, respond, still, image } = panel;
  card.leave();
  assert.equal(panel.canceled, 0);
  card.launch();
  await flush();
  await respond(1);
  image.onload();
  stale();
  assert.equal(still.hidden, false);
  card.leave();
  card.launch();
  await flush();
  panel.frame();
  assert.ok(fetched[2].options.signal.aborted);
  await respond(2);
  assert.ok(still.hidden);
  assert.ok(card.rx.live);
  card.disconnectedCallback();
});

test("older WebViews wait for playing video with data before removing the still", async () => {
  const { card, advance, elem, still, respond, image } = await negotiatingPanel(true);
  await respond();
  image.onload();
  Object.assign(card.video, { videoWidth: 640, readyState: 1, paused: false });
  card.video.onresize();
  assert.equal(still.hidden, false);
  advance(900);
  card.video.readyState = 2;
  card.video.onplaying();
  assert.ok(still.hidden);
  assert.equal(elem("#diagFrame").textContent, "1000 ms");
  card.disconnectedCallback();
});
