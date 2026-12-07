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
  service = "checking";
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
    !session && (!!problem || service !== "online" || detecting || testing);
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
      service === "offlineChip" ? "bridgeOff" : status,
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
    service = r.ok && (await r.json()).ready ? "online" : "offlineChip";
  } catch {
    service = "offlineChip";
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
    c.pending.length = 0;
    c.done?.();
    c.stream?.getTracks().forEach((t) => t.stop());
    c.ctx?.close().catch(() => {});
    c.player.pause();
    c.player.removeAttribute("src");
    c.player.load();
    if (c.url) URL.revokeObjectURL(c.url);
  }
  by("inMeter").value = by("outMeter").value = 0;
  started = 0;
  muted = false;
  by("mute").disabled = true;
  state(key);
  render();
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
    await channel(s, "out", mic, client);
    if (session !== s) return;
    await channel(s, "in", meeting, phones);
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
