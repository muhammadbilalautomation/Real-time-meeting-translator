import { copy } from "./strings.js";
const by = (id) => document.getElementById(id);
const base = "http://127.0.0.1:18746";
const roles = ["mic", "client", "meeting", "phones"];
const platforms = {
  meet: "Google Meet",
  web: "Zoom Web",
  zoom: "Zoom Desktop",
};
let language = localStorage.language === "ur" ? "ur" : "en";
let spoken = localStorage.spoken === "hi" ? "hi" : "ur";
let platform = Object.hasOwn(platforms, localStorage.platform)
  ? localStorage.platform
  : "meet";
let status = "idle",
  session = null,
  muted = false,
  started = 0,
  service = "checking",
  liveReady = false;
let inventory = [],
  scanned = false,
  detecting = false,
  testing = false;
const t = (key) => copy[language][key];
const value = (role) =>
  role === "meeting" && platform !== "zoom"
    ? "tab-audio"
    : localStorage.getItem(role) || "";
const kind = {
  mic: "audioinput",
  client: "audiooutput",
  meeting: "audioinput",
  phones: "audiooutput",
};
const virtual = /\bcable\b|vb.audio virtual|voicemeeter|virtual audio/i;
function cableName(label) {
  return label
    .split("(")[0]
    .toLowerCase()
    .replace(/\b(input|output|in|out|\d+\s*ch)\b/g, "")
    .replace(/[^a-z0-9]/g, "");
}
function choices(role) {
  const outgoing = inventory.find((d) => d.deviceId === value("client"));
  return inventory.filter((d) => {
    if (d.kind !== kind[role]) return false;
    if (role === "mic" || role === "phones") return !virtual.test(d.label);
    if (!virtual.test(d.label)) return false;
    return (
      role !== "meeting" ||
      !outgoing ||
      cableName(d.label) !== cableName(outgoing.label)
    );
  });
}
function normalize() {
  if (!scanned) return;
  for (const role of roles) {
    if (role === "meeting" && platform !== "zoom") continue;
    const list = choices(role);
    if (list.some((d) => d.deviceId === value(role))) continue;
    const preferred = list.filter((d) =>
      role === "client"
        ? /\bcable(?:[- ]a)? input\b/i.test(d.label)
        : role === "phones"
          ? /headphones|headset/i.test(d.label)
          : role === "meeting"
            ? /cable[- ]b output/i.test(d.label)
            : /microphone/i.test(d.label),
    );
    const device =
      preferred.length === 1
        ? preferred[0]
        : list.length === 1
          ? list[0]
          : null;
    if (device) localStorage.setItem(role, device.deviceId);
    else localStorage.removeItem(role);
  }
}
function issue() {
  if (!scanned) return "before";
  if (platform !== "zoom" && !navigator.mediaDevices?.getDisplayMedia)
    return "noTab";
  for (const role of roles) {
    if (role === "meeting" && platform !== "zoom") continue;
    if (!choices(role).some((d) => d.deviceId === value(role)))
      return {
        mic: "noMic",
        client: "noClient",
        meeting: "noMeeting",
        phones: "noPhones",
      }[role];
  }
  return "";
}
function selectors() {
  const target = by("selectors");
  target.replaceChildren();
  if (!scanned) return;
  for (const role of roles) {
    const label = document.createElement("label"),
      select = document.createElement("select");
    label.textContent = t(role);
    select.id = role;
    if (role === "meeting" && platform !== "zoom") {
      select.add(new Option(t("tabAudio"), "tab-audio"));
      select.disabled = true;
    } else {
      const list = choices(role);
      select.add(
        new Option(
          t(
            list.length
              ? {
                  mic: "chooseMic",
                  client: "chooseClient",
                  meeting: "chooseMeeting",
                  phones: "choosePhones",
                }[role]
              : "noOptions",
          ),
          "",
        ),
      );
      for (const device of list)
        select.add(new Option(device.label, device.deviceId));
      select.value = value(role);
      select.disabled = !!session || testing || !list.length;
      select.onchange = () => {
        localStorage.setItem(role, select.value);
        if (role === "client") {
          normalize();
          selectors();
        }
        paintSetup();
      };
    }
    label.append(select);
    target.append(label);
  }
}
function state(key) {
  status = key;
  by("status").textContent = t(key);
}
function paintConnection() {
  const key = session
    ? started
      ? session.received
        ? "received"
        : "waiting"
      : "loading"
    : !issue() && service === "online"
      ? "armed"
      : "off";
  for (const direction of ["out", "in"]) {
    const channel = session?.channels.find(
      (item) => item.direction === direction,
    );
    by(direction + "Stage").textContent = channel ? t(channel.stage) : "";
  }
  const states = [key];
  if (session?.originalAudioMuted === false) states.push("originalAudioWarning");
  if (session?.playedOut) states.push("sent");
  if (session?.playedIn) states.push("translated");
  by("connection").textContent = states.map(t).join(" · ");
}
function otherEnd(role, from, to, fallback) {
  const device = inventory.find((d) => d.deviceId === value(role));
  return device
    ? device.label.split("(")[0].trim().replace(from, to)
    : t(fallback);
}
function paintSetup() {
  const problem = issue();
  by("spoken").value = spoken;
  for (const name of Object.keys(platforms)) {
    const b = by(name + "Btn");
    b.setAttribute("aria-pressed", String(platform === name));
    b.disabled = !!session || detecting || testing;
  }
  for (const id of ["spoken", "clientLang", "devices"])
    by(id).disabled = !!session || detecting || testing;
  by("devices").textContent = t(
    detecting ? "work" : scanned ? "refresh" : "detect",
  );
  by("routeHint").textContent = t(
    detecting
      ? "work"
      : status === "permission"
        ? "permission"
        : problem || "detected",
  );
  by("start").disabled =
    !session && (!!problem || service !== "online" || !liveReady || detecting || testing);
  by("mute").hidden = !session;
  by("soundCheck").hidden = !!session;
  by("soundCheck").disabled =
    !!session ||
    testing ||
    !scanned ||
    !choices("client").some((d) => d.deviceId === value("client")) ||
    service !== "online";
  by("start").textContent = t(session ? "stop" : "start");
  by("platformTitle").textContent =
    platforms[platform] + " · " + t("platformAudio");
  const callMic = otherEnd(
    "client",
    /\b(input|in(?: \d+ch)?)\b/i,
    "Output",
    "selectCable",
  );
  const callSpeaker =
    platform === "zoom"
      ? otherEnd("meeting", /\boutput\b/i, "Input", "returnCable")
      : t("physical");
  by("instructions").textContent =
    t("useMic") +
    " → " +
    callMic +
    "  ·  " +
    t("speaker") +
    " → " +
    callSpeaker +
    ". " +
    t(platform === "zoom" ? "desktop" : "share");
  by("service").textContent = t(service);
  by("service").dataset.online = String(service === "online");
  if (!session && (status === "idle" || status === "finished"))
    by("status").textContent = t(
      service === "offlineChip" ? "bridgeOff" : !liveReady ? "keyMissing" : status,
    );
  paintConnection();
}
function render() {
  document.documentElement.lang = language;
  document.documentElement.dir = language === "ur" ? "rtl" : "ltr";
  document
    .querySelectorAll("[data-t]")
    .forEach((el) => (el.textContent = t(el.dataset.t)));
  by("close").setAttribute("aria-label", t("close"));
  by("language").value = language;
  by("mute").textContent = t(muted ? "unmute" : "mute");
  state(status);
  selectors();
  paintSetup();
}
by("soundCheck").onclick = async () => {
  if (testing || session) return;
  testing = true;
  state("testPlaying");
  selectors();
  paintSetup();
  const player = new Audio();
  try {
    await player.setSinkId(value("client"));
    player.src = base + "/sound-check.wav";
    await new Promise((resolve, reject) => {
      player.onended = resolve;
      player.onerror = reject;
      player.play().catch(reject);
    });
    state("testSent");
  } catch {
    state("testFailed");
  } finally {
    player.pause();
    player.removeAttribute("src");
    player.load();
    testing = false;
    selectors();
    paintSetup();
  }
};
by("settings").onclick = () => document.querySelector("dialog").showModal();
by("saveGeminiKey").onclick = async () => {
  const input = by("geminiKey"), button = by("saveGeminiKey");
  const key = input.value.trim();
  if (!key) return;
  button.disabled = true;
  try {
    const response = await fetch(base + "/gemini-key", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ key }),
    });
    if (!response.ok) throw Error();
    input.value = "";
    by("keyStatus").textContent = t("keySaved");
    await checkService();
  } catch {
    by("keyStatus").textContent = t("keyFailed");
  } finally {
    button.disabled = false;
  }
};
by("language").onchange = (e) => {
  language = e.target.value;
  localStorage.language = language;
  render();
};
by("spoken").onchange = (e) => {
  spoken = e.target.value;
  localStorage.spoken = spoken;
};
for (const name of Object.keys(platforms))
  by(name + "Btn").onclick = () => {
    platform = name;
    localStorage.platform = name;
    normalize();
    selectors();
    paintSetup();
  };
async function checkService() {
  try {
    const r = await fetch(base + "/health", {
      signal: AbortSignal.timeout(4000),
    });
    const health = r.ok ? await r.json() : {};
    service = health.ready ? "online" : "offlineChip";
    liveReady = !!health.liveReady;
  } catch {
    service = "offlineChip";
    liveReady = false;
  }
  paintSetup();
}
function applyInventory(devices) {
  inventory = devices.filter(
    (d) =>
      d.label &&
      d.deviceId &&
      !["communications", "default"].includes(d.deviceId),
  );
  scanned = true;
  normalize();
  selectors();
  paintSetup();
}
async function refresh() {
  if (detecting || session) return;
  detecting = true;
  paintSetup();
  let probe;
  try {
    probe = await navigator.mediaDevices.getUserMedia({ audio: true });
    state("idle");
    applyInventory(await navigator.mediaDevices.enumerateDevices());
  } catch {
    scanned = false;
    inventory = [];
    selectors();
    state("permission");
  } finally {
    probe?.getTracks().forEach((track) => track.stop());
    detecting = false;
    paintSetup();
  }
}
async function restore() {
  try {
    const devices = await navigator.mediaDevices.enumerateDevices();
    if (
      !detecting &&
      !session &&
      devices.some((d) => d.kind === "audioinput" && d.label)
    )
      applyInventory(devices);
  } catch {
    /* The detect button requests microphone access. */
  }
}
by("devices").onclick = refresh;
navigator.mediaDevices?.addEventListener("devicechange", () => {
  if (!session && !detecting) restore();
});
checkService();
setInterval(checkService, 15000);
restore();
function finish(key = "finished") {
  const old = session;
  session = null;
  old?.abort.abort();
  old?.tab?.getTracks().forEach((track) => track.stop());
  for (const c of old?.channels || []) {
    c.pending?.splice(0);
    c.done?.();
    if (c.socket) {
      c.socket.onclose = null;
      c.socket.close();
    }
    c.stream?.getTracks().forEach((t) => t.stop());
    c.ctx?.close().catch(() => {});
    c.outputCtx?.close().catch(() => {});
    for (const source of c.sources || []) source.stop();
    c.player?.pause();
    if (c.player) {
      c.player.srcObject = null;
      c.player.removeAttribute("src");
      c.player.load();
    }
    if (c.url) URL.revokeObjectURL(c.url);
  }
  by("inMeter").value = by("outMeter").value = 0;
  started = 0;
  muted = false;
  by("mute").disabled = true;
  state(key);
  render();
}
async function liveChannel(s, direction, input, output) {
  const outgoing = direction === "out";
  const c = {
    direction, stage: "liveConnecting", socket: null, player: new Audio(),
    sources: new Set(), nextPlay: 0,
  };
  s.channels.push(c);
  const socket = new WebSocket(
    `ws://127.0.0.1:18747/live?direction=${direction}&language=${spoken}`,
  );
  socket.binaryType = "arraybuffer";
  c.socket = socket;
  await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(Error("Live connection timed out")), 20000);
    const fail = () => { clearTimeout(timeout); reject(Error("Live connection failed")); };
    socket.onerror = fail;
    socket.onclose = fail;
    socket.onmessage = (event) => {
      if (typeof event.data !== "string") return;
      try {
        const packet = JSON.parse(event.data);
        if (packet.type === "ready") {
          clearTimeout(timeout);
          resolve();
        } else if (packet.type === "error") fail();
      } catch { fail(); }
    };
  });
  if (session !== s) return;
  c.outputCtx = new AudioContext({ sampleRate: 24000 });
  c.outputNode = c.outputCtx.createMediaStreamDestination();
  c.player.srcObject = c.outputNode.stream;
  await c.player.setSinkId(output);
  await c.player.play();
  await c.outputCtx.resume();
  socket.onmessage = (event) => {
    if (session !== s) return;
    if (typeof event.data === "string") {
      let packet;
      try { packet = JSON.parse(event.data); } catch { return; }
      if (packet.type === "error") {
        finish("liveUnavailable");
      } else if ((packet.type === "transcript" || packet.type === "source_transcript") && packet.text?.trim()) {
        const sourceText = packet.type === "source_transcript";
        const lineKey = sourceText ? "sourceLine" : "line";
        if (!c[lineKey] || c[lineKey].textContent.length > 250) {
          c[lineKey] = document.createElement("li");
          const label = document.createElement("small");
          label.textContent = sourceText
            ? t("modelHeard") + " · " + (outgoing ? by("spoken").selectedOptions[0].text : "English")
            : outgoing
              ? by("spoken").selectedOptions[0].text + " → English"
              : "English → " + by("spoken").selectedOptions[0].text;
          c[lineKey].append(label);
          by("lines").append(c[lineKey]);
          by("empty").hidden = true;
        }
        c[lineKey].append(document.createTextNode(packet.text + " "));
        by("lines").scrollTop = by("lines").scrollHeight;
      }
      return;
    }
    if (!(event.data instanceof ArrayBuffer) || event.data.byteLength % 2) return;
    const pcm = new DataView(event.data);
    const buffer = c.outputCtx.createBuffer(1, pcm.byteLength / 2, 24000);
    const samples = buffer.getChannelData(0);
    let hasSound = false;
    for (let i = 0; i < samples.length; i++) {
      samples[i] = pcm.getInt16(i * 2, true) / 32768;
      if (samples[i] !== 0) hasSound = true;
    }
    if (!hasSound) return;
    if (c.nextPlay > c.outputCtx.currentTime + 2) {
      for (const source of c.sources) source.stop();
      c.sources.clear();
      c.nextPlay = 0;
      state("skipped");
    }
    const source = c.outputCtx.createBufferSource();
    source.buffer = buffer;
    source.connect(c.outputNode);
    c.sources.add(source);
    source.onended = () => c.sources.delete(source);
    const at = Math.max(c.outputCtx.currentTime + 0.03, c.nextPlay);
    source.start(at);
    c.nextPlay = at + buffer.duration;
    c.stage = outgoing ? "playingCable" : "playingPhones";
    if (outgoing) s.playedOut = true;
    else {
      s.received = true;
      s.playedIn = true;
    }
    paintConnection();
  };
  socket.onclose = () => { if (session === s) finish("liveUnavailable"); };
  socket.onerror = () => { if (session === s) finish("liveUnavailable"); };
  const stream = input === "tab-audio"
    ? s.tab
    : await navigator.mediaDevices.getUserMedia({
        audio: { deviceId: { exact: input }, echoCancellation: outgoing },
      });
  if (session !== s) {
    if (stream !== s.tab) stream.getTracks().forEach((track) => track.stop());
    return;
  }
  c.stream = stream;
  stream.getAudioTracks()[0].onended = () => {
    if (session === s) finish("changed");
  };
  c.ctx = new AudioContext({ sampleRate: 16000 });
  await c.ctx.resume();
  const source = c.ctx.createMediaStreamSource(stream);
  const processor = c.ctx.createScriptProcessor(2048, 1, 1);
  processor.onaudioprocess = (event) => {
    if (session !== s || socket.readyState !== WebSocket.OPEN) return;
    const data = event.inputBuffer.getChannelData(0);
    let energy = 0;
    const pcm = new Int16Array(data.length);
    for (let i = 0; i < data.length; i++) {
      energy += data[i] * data[i];
      pcm[i] = outgoing && muted ? 0 : Math.max(-32768, Math.min(32767, data[i] * 32768));
    }
    const rms = outgoing && muted ? 0 : Math.sqrt(energy / data.length);
    by(outgoing ? "outMeter" : "inMeter").value = rms;
    if (!outgoing && rms >= 0.006 && !s.received) {
      s.received = true;
      paintConnection();
    }
    if (socket.bufferedAmount < 128000) socket.send(pcm.buffer);
    else state("skipped");
  };
  source.connect(processor);
  processor.connect(c.ctx.destination);
  c.stage = "liveListening";
  paintConnection();
}
async function channel(s, direction, input, output) {
  const outgoing = direction === "out";
  const c = {
    direction,
    stage: outgoing ? "listenMic" : "listenTab",
    player: new Audio(),
    generation: 0,
    frames: [],
    size: 0,
    quiet: 0,
    pending: [],
  };
  s.channels.push(c);
  let processing = false;
  await c.player.setSinkId(output);
  if (session !== s) return;
  const stream =
    input === "tab-audio"
      ? s.tab
      : await navigator.mediaDevices.getUserMedia({
          audio: { deviceId: { exact: input }, echoCancellation: outgoing },
        });
  if (session !== s) {
    stream.getTracks().forEach((t) => t.stop());
    return;
  }
  c.stream = stream;
  stream.getAudioTracks()[0].onended = () => {
    if (session === s) finish("changed");
  };
  c.ctx = new AudioContext({ sampleRate: 16000 });
  await c.ctx.resume();
  const source = c.ctx.createMediaStreamSource(stream),
    processor = c.ctx.createScriptProcessor(512, 1, 1);
  function send() {
    const pcm = new Int16Array(c.size);
    let i = 0;
    for (const frame of c.frames)
      for (const x of frame)
        pcm[i++] = Math.max(-32768, Math.min(32767, x * 32768));
    c.frames = [];
    c.size = c.quiet = 0;
    c.pending.push(pcm);
    // Limit retained audio by duration, independently in each direction.
    let samples = c.pending.reduce((total, part) => total + part.length, 0);
    while (samples > 16000 * 30) {
      samples -= c.pending.shift().length;
      state("skipped");
    }
    if (!processing) void drain();
  }

  async function drain() {
    processing = true;
    try {
      while (session === s && c.pending.length) {
        const gen = c.generation;
        const valid = () => session === s && c.generation === gen;
        // Combine adjacent waiting phrases up to the bridge's 8-second limit.
        const parts = [c.pending.shift()];
        let size = parts[0].length;
        while (c.pending.length && size + c.pending[0].length <= 128000) {
          const part = c.pending.shift();
          parts.push(part);
          size += part.length;
        }
        const pcm = new Int16Array(size);
        let offset = 0;
        for (const part of parts) {
          pcm.set(part, offset);
          offset += part.length;
        }
        try {
          c.stage = "converting";
          paintConnection();
          const response = await fetch(
            base + "/phrase/" + direction + "?language=" + spoken,
            { method: "POST", body: pcm, signal: s.abort.signal },
          );
          if (!response.ok) {
            if (valid()) {
              c.stage = "phraseFailed";
              paintConnection();
            }
            continue;
          }
          const result = await response.json();
          if (!valid()) continue;
          if (!result.text) {
            c.stage = "unclear";
            paintConnection();
            continue;
          }
          const row = document.createElement("li"),
            name = document.createElement("small");
          name.textContent = outgoing
            ? by("spoken").selectedOptions[0].text + " → English"
            : "English → " + by("spoken").selectedOptions[0].text;
          row.append(name, document.createTextNode(result.text));
          by("lines").append(row);
          by("empty").hidden = true;
          if (c.url) URL.revokeObjectURL(c.url);
          const bytes = Uint8Array.from(atob(result.audio), (ch) =>
            ch.charCodeAt(0),
          );
          c.url = URL.createObjectURL(new Blob([bytes], { type: result.mime }));
          c.stage = outgoing ? "playingCable" : "playingPhones";
          paintConnection();
          c.player.src = c.url;
          await new Promise((resolve, reject) => {
            c.done = resolve;
            c.player.onended = resolve;
            c.player.onerror = reject;
            c.player.play().catch(reject);
          });
          if (valid()) {
            c.stage = outgoing ? "sent" : "translated";
            if (outgoing) s.playedOut = true;
            else s.playedIn = true;
            paintConnection();
          }
        } catch {
          if (valid()) finish("failure");
        }
      }
    } finally {
      processing = false;
    }
  }
  processor.onaudioprocess = (e) => {
    if (session !== s || (outgoing && muted)) return;
    const data = e.inputBuffer.getChannelData(0);
    let sum = 0;
    for (const x of data) sum += x * x;
    const rms = Math.sqrt(sum / data.length);
    by(outgoing ? "outMeter" : "inMeter").value = rms;
    if (!outgoing && !s.received) {
      c.signalFrames = rms >= 0.006 ? (c.signalFrames || 0) + 1 : 0;
      if (c.signalFrames >= 3) {
        s.received = true;
        paintConnection();
      }
    }
    if (!c.size && rms < 0.006) return;
    c.frames.push(data.slice());
    c.size += data.length;
    c.quiet = rms < 0.006 ? c.quiet + data.length : 0;
    if (c.size >= 64000 || (c.size >= 9600 && c.quiet >= 4096)) send();
  };
  source.connect(processor);
  processor.connect(c.ctx.destination);
}
by("mute").onclick = () => {
  const c = session?.channels[0];
  if (!c) return;
  muted = !muted;
  if (c.socket) {
    c.stage = muted ? "micMuted" : "liveListening";
    by("outMeter").value = 0;
    by("mute").textContent = t(muted ? "unmute" : "mute");
    paintConnection();
    return;
  }
  if (muted) {
    c.generation++;
    c.stage = "micMuted";
    paintConnection();
    c.pending.length = 0;
    c.frames = [];
    c.size = c.quiet = 0;
    c.player.pause();
    c.done?.();
    by("outMeter").value = 0;
  }
  if (!muted) {
    c.stage = "listenMic";
    paintConnection();
  }
  by("mute").textContent = t(muted ? "unmute" : "mute");
};
by("start").onclick = async () => {
  if (session) {
    finish();
    return;
  }
  if (!("setSinkId" in HTMLMediaElement.prototype)) {
    state("unsupported");
    return;
  }
  const [mic, client, meeting, phones] = roles.map(value);
  if (issue()) {
    paintSetup();
    return;
  }
  const s = {
    channels: [],
    abort: new AbortController(),
    received: false,
    playedIn: false,
    playedOut: false,
  };
  session = s;
  render();
  state("loading");
  try {
    if (meeting === "tab-audio") {
      const shared = await navigator.mediaDevices.getDisplayMedia({
        video: { displaySurface: "browser" },
        audio: { suppressLocalAudioPlayback: true },
        selfBrowserSurface: "exclude",
        systemAudio: "exclude",
      });
      const valid =
        shared.getVideoTracks()[0]?.getSettings().displaySurface ===
          "browser" && shared.getAudioTracks().length > 0;
      if (!valid || session !== s) {
        shared.getTracks().forEach((track) => track.stop());
        if (session === s) finish("tabRequired");
        return;
      }
      s.tab = shared;
      s.originalAudioMuted =
        shared.getAudioTracks()[0]?.getSettings().suppressLocalAudioPlayback === true;
    }
  } catch {
    if (session === s) finish("tabRequired");
    return;
  }
  try {
    const r = await fetch(base + "/health", {
      signal: AbortSignal.any([s.abort.signal, AbortSignal.timeout(4000)]),
    });
    if (!r.ok || !(await r.json()).ready) throw Error();
  } catch {
    if (session === s) finish("offline");
    return;
  }
  try {
    await liveChannel(s, "out", mic, client);
    if (session !== s) return;
    await liveChannel(s, "in", meeting, phones);
    if (session !== s) return;
    started = Date.now();
    by("empty").hidden = false;
    by("lines").replaceChildren();
    by("mute").disabled = false;
    state("live");
    paintConnection();
  } catch {
    if (session === s) finish("failure");
  }
};
window.addEventListener("pagehide", () => finish());
render();

const canvas = by("wave"),
  ctx = canvas.getContext("2d");
const history = [new Array(72).fill(0), new Array(72).fill(0)];
setInterval(() => {
  const width = canvas.clientWidth,
    height = canvas.clientHeight;
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
  ctx.clearRect(0, 0, width, height);
  for (const [i, meter] of ["outMeter", "inMeter"].entries()) {
    const values = history[i];
    values.shift();
    values.push(Math.min(1, by(meter).value / 0.12));
    ctx.fillStyle = i ? "#77d5d4" : "#c3a0ff";
    values.forEach((v, j) => {
      const h = 2 + v * (height - 4);
      ctx.fillRect(
        ((i * 72 + j) * width) / 144,
        (height - h) / 2,
        Math.max(1, width / 180),
        h,
      );
    });
  }
  const sec = started ? Math.floor((Date.now() - started) / 1000) : 0;
  by("clock").textContent = [Math.floor(sec / 60), sec % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}, 120);
