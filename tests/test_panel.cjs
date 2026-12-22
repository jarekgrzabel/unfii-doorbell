/* Offline checks. All media and Home Assistant calls are simulated. */
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const source = fs.readFileSync(require.resolve("../custom_components/unifi_doorbell/frontend/unifi-doorbell.js"), "utf8");
const gate = "cover.example_gate";
const camera = "camera.test_doorbell";
const flush = () => new Promise(resolve => setImmediate(resolve));

function setup(config = { gate }) {
  let Card, now = 0;
  const services = [], requests = [], nodes = {}, timers = [];
  const elem = selector => nodes[selector] ??= {
    disabled: false, hidden: ["#notice", "#gate", "#back"].includes(selector), muted: true,
    textContent: "", style: {}, classList: { toggle() {}, add() {}, remove() {} },
    querySelector: child => elem(selector + " " + child), setAttribute() {}, replaceChildren() {},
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
  const context = {
    customElements: { get() {}, define(tag, k) { assert.equal(tag, "unifi-doorbell"); Card = k; } },
    HTMLElement: class {
      attachShadow() { return this.shadowRoot = { querySelector: elem, querySelectorAll: () => labels }; }
    },
    document: { hidden: false }, Date: { now: () => now, parse: Date.parse },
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

test("all controls are optional and config cannot substitute an arbitrary camera or URL", () => {
  const { card, services, elem } = setup({});
  for (const id of ["#gate", "#notice", "#back"]) assert.equal(elem(id).hidden, true);
  assert.equal(elem("#open").disabled, true);
  card.askGate();
  assert.equal(card.confirmUntil, 0);
  assert.equal(services.length, 0);
  for (const cfg of [
    { gate: "light.test" }, { gate: "cover.a,cover.b" }, { ring: "sensor.test" },
    { camera: "camera.other" }, { back_path: "https://example.invalid" },
    { back_path: "//example.invalid" }, { back_path: "/\\example.invalid" },
  ]) assert.throws(() => card.setConfig(cfg));
  card.setConfig({ gate, ring: "event.doorbell", back_path: "/dashboard/home" });
  assert.equal(elem("#gate").hidden, false);
  assert.equal(elem("#back").hidden, false);
});

test("language falls back to English, switches to Polish and ring banner expires", () => {
  const { card, labels, elem, advance } = setup({ ring: "event.button" });
  const title = labels.find(node => node.dataset.label === "title");
  assert.equal(title.textContent, "Video doorbell");
  card.hass = { ...card.h, locale: { language: "pl-PL" }, states: { "event.button": { state: new Date(0).toISOString() } } };
  assert.equal(title.textContent, "Wideodomofon");
  assert.equal(elem("#call span").textContent, "Rozmawiaj");
  assert.equal(elem("#notice").hidden, false);
  advance(30000);
  assert.equal(elem("#notice").hidden, true);
});

test("backend camera is resolved before WebRTC, even without an encoder, and no mic is requested", async () => {
  for (const supported of [true, false]) {
    const { card, context, requests, audio, elem } = setup({});
    if (!supported) delete context.AudioEncoder;
    card.isConnected = true;
    card.launch();
    await flush();
    assert.deepEqual(requests.map(r => r.type), ["unifi_doorbell/status", "camera/webrtc/get_client_config"]);
    assert.equal(requests[1].entity_id, camera);
    assert.equal(card.ready, supported);
    assert.equal(elem("#call").disabled, true);
    assert.equal(audio.requests, 0);
  }
});

test("no connection or microphone access after a stale or denied status response", async () => {
  for (const canceled of [false, true]) {
    const { card, audio, elem } = setup({});
    card.h.callWS = async () => {
      if (!canceled) throw new Error("denied");
      return { ready: true, camera };
    };
    card.isConnected = true;
    card.launch();
    if (canceled) card.leave();
    await flush();
    assert.ok(!card.rx);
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

test("double tap, synthetic confirmation, timeout, lost link, hidden panel or changed state never trigger movement", async () => {
  for (const condition of ["double", "synthetic", "expired", "disconnected", "hidden", "opened", "config"]) {
    const { card, services, advance, context } = setup();
    card.askGate();
    if (condition !== "double") advance(1100);
    if (condition === "expired") advance(10000);
    if (condition === "disconnected") card.h.connected = false;
    if (condition === "hidden") context.document.hidden = true;
    if (condition === "opened") card.h.states[gate].state = "open";
    if (condition === "config") card.setConfig({ gate: "cover.other" });
    await card.openGate({ isTrusted: condition !== "synthetic" });
    assert.equal(services.length, 0, condition);
  }
});

test("confirmed simulated opening targets only the configured cover and keeps both streams", async () => {
  const { card, stream, services, advance } = setup();
  stream();
  await card.startMic(false);
  const { mic, rx } = card;
  card.askGate();
  advance(1100);
  await card.openGate({ isTrusted: true });
  await card.openGate({ isTrusted: true });
  assert.equal(services.length, 1);
  assert.equal(services[0][0], "cover");
  assert.equal(services[0][1], "open_cover");
  assert.equal(services[0][2].entity_id, gate);
  assert.equal(card.rx, rx);
  assert.equal(card.mic, mic);
  assert.ok(!card.video.muted);
});
