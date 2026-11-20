// This module processes browser-decodable media on the visitor's device.
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const seconds = (value) => Math.round(value * 1000) / 1000;
const abortError = () =>
  new DOMException("Video processing was cancelled.", "AbortError");

function guard(signal) {
  if (signal?.aborted) throw abortError();
}

function waitForMedia(video, event, action, signal, timeout = 45000) {
  guard(signal);
  return new Promise((resolve, reject) => {
    const finish = (error) => {
      clearTimeout(timer);
      video.removeEventListener(event, ready);
      video.removeEventListener("error", failed);
      signal?.removeEventListener("abort", cancelled);
      if (error) reject(error);
      else resolve();
    };
    const ready = () => finish();
    const failed = () =>
      finish(
        new Error(
          "This video could not be decoded. Try an MP4 or WebM file. Direct links must allow cross-origin media access.",
        ),
      );
    const cancelled = () => finish(abortError());
    const timer = setTimeout(
      () =>
        finish(
          new Error(
            "The video took too long to load. Try uploading the original file.",
          ),
        ),
      timeout,
    );
    video.addEventListener(event, ready, { once: true });
    video.addEventListener("error", failed, { once: true });
    signal?.addEventListener("abort", cancelled, { once: true });
    try {
      action();
    } catch (error) {
      finish(error);
    }
  });
}

async function openVideo(source, signal) {
  guard(signal);
  const video = document.createElement("video");
  video.playsInline = true;
  video.preload = "auto";
  video.muted = true;
  video.crossOrigin = "anonymous";
  let url;
  const local = source instanceof Blob;
  if (local) url = URL.createObjectURL(source);
  else {
    try {
      url = new URL(source, location.href);
    } catch {
      throw new Error("Choose a video file or a direct media link.");
    }
    if (!["http:", "https:", "blob:"].includes(url.protocol))
      throw new Error("Choose an HTTP video link or a local file.");
    url = url.href;
  }
  const release = () => {
    video.pause();
    video.removeAttribute("src");
    video.load();
    if (local) URL.revokeObjectURL(url);
  };
  try {
    await waitForMedia(
      video,
      "loadeddata",
      () => {
        video.src = url;
        video.load();
      },
      signal,
    );
    if (!Number.isFinite(video.duration)) {
      // Some MediaRecorder WebM files omit their duration. Seeking discovers the end.
      await waitForMedia(
        video,
        "seeked",
        () => {
          video.currentTime = 1e10;
        },
        signal,
      );
    }
    if (
      !Number.isFinite(video.duration) ||
      video.duration <= 0 ||
      !video.videoWidth
    ) {
      throw new Error(
        "The video needs a decodable video track and a finite duration.",
      );
    }
    return { video, release };
  } catch (error) {
    release();
    throw error;
  }
}

async function seek(video, time, signal) {
  guard(signal);
  const target = clamp(time, 0, Math.max(0, video.duration - 0.015));
  if (
    Math.abs(video.currentTime - target) < 0.001 &&
    !video.seeking &&
    video.readyState >= 2
  )
    return;
  await waitForMedia(
    video,
    "seeked",
    () => {
      video.currentTime = target;
    },
    signal,
  );
}

function canvas2d(width, height, read = false) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", {
    alpha: false,
    willReadFrequently: read,
  });
  if (!ctx) throw new Error("This browser could not create a video canvas.");
  return { canvas, ctx };
}

function readLuma(video, ctx) {
  const { width, height } = ctx.canvas;
  ctx.drawImage(video, 0, 0, width, height);
  let pixels;
  try {
    pixels = ctx.getImageData(0, 0, width, height).data;
  } catch {
    throw new Error(
      "The source blocks frame analysis. Upload the original video file to continue.",
    );
  }
  const luma = new Uint8Array(width * height);
  for (let i = 0; i < luma.length; i++) {
    const offset = i * 4;
    luma[i] =
      (pixels[offset] * 54 +
        pixels[offset + 1] * 183 +
        pixels[offset + 2] * 19) >>
      8;
  }
  return luma;
}

function motion(previous, next) {
  let sum = 0;
  let changed = 0;
  for (let i = 0; i < next.length; i++) {
    const delta = Math.abs(next[i] - previous[i]);
    sum += delta;
    if (delta > 18) changed++;
  }
  return sum / (255 * next.length) + (changed / next.length) * 0.3;
}

function captionTime(value) {
  return String(value)
    .replace(",", ".")
    .split(":")
    .reduce((total, part) => total * 60 + Number(part), 0);
}

export function parseCaptions(input) {
  if (!input) return [];
  const rows = Array.isArray(input)
    ? input
    : String(input)
        .replace(/\r/g, "")
        .trim()
        .split(/\n\s*\n/)
        .flatMap((block) => {
          const lines = block.split("\n");
          const index = lines.findIndex((line) => line.includes("-->"));
          if (index < 0) return [];
          const match = lines[index].match(/^\s*([\d:.,]+)\s*-->\s*([\d:.,]+)/);
          if (!match) return [];
          return [
            {
              start: captionTime(match[1]),
              end: captionTime(match[2]),
              text: lines.slice(index + 1).join(" "),
            },
          ];
        });
  return rows
    .map((cue) => ({
      start: Number(cue.start),
      end: Number(cue.end),
      text: String(cue.text ?? "")
        .replace(/<[^>]*>/g, "")
        .replace(/\s+/g, " ")
        .trim(),
    }))
    .filter(
      (cue) =>
        Number.isFinite(cue.start) &&
        Number.isFinite(cue.end) &&
        cue.end > cue.start &&
        cue.text,
    )
    .sort((a, b) => a.start - b.start);
}

function windowsFor(samples, total, target, count) {
  const length = Math.min(target, total);
  const starts = new Set([0, Math.max(0, total - length)]);
  for (const frame of samples)
    starts.add(clamp(frame.time - length * 0.5, 0, total - length));
  const slots = Math.min(count, Math.floor(total / length + 1e-7));
  // Keep a full-length tiling available when strong midpoints would crowd other clips out.
  for (let i = 0; i < slots; i++) {
    starts.add(i * length);
    starts.add(Math.max(0, total - (i + 1) * length));
  }
  const candidates = Array.from(starts, (start) => {
    const end = start + length;
    const region = samples.filter(
      (frame) => frame.time >= start && frame.time <= end,
    );
    const peak = region.reduce(
      (best, frame) => (frame.motion > best.motion ? frame : best),
      { time: start + length / 2, motion: 0 },
    );
    const average =
      region.reduce((sum, frame) => sum + frame.motion, 0) /
      Math.max(1, region.length);
    return {
      start,
      end,
      peak: peak.time,
      weight: 0.65 * average + 0.35 * peak.motion,
    };
  }).sort((a, b) => a.end - b.end);
  // Weighted interval selection finds the strongest non-overlapping set for the requested count.
  const before = candidates.map((candidate, i) => {
    let j = i - 1;
    while (j >= 0 && candidates[j].end > candidate.start + 0.00001) j--;
    return j + 1;
  });
  const scores = Array.from({ length: candidates.length + 1 }, () =>
    Array(slots + 1).fill(-Infinity),
  );
  for (const row of scores) row[0] = 0;
  for (let i = 1; i <= candidates.length; i++) {
    for (let n = 1; n <= slots; n++) {
      scores[i][n] = Math.max(
        scores[i - 1][n],
        scores[before[i - 1]][n - 1] + candidates[i - 1].weight,
      );
    }
  }
  const selected = [];
  let i = candidates.length;
  let n = slots;
  while (i > 0 && n > 0) {
    if (scores[i][n] === scores[i - 1][n]) i--;
    else {
      selected.push(candidates[i - 1]);
      i = before[i - 1];
      n--;
    }
  }
  return selected.sort((a, b) => b.weight - a.weight || a.start - b.start);
}

function titleFor(source, customTitle) {
  if (customTitle) return customTitle;
  let name = source?.name;
  if (!name && typeof source === "string") {
    try {
      name = decodeURIComponent(
        new URL(source, location.href).pathname.split("/").pop(),
      );
    } catch {}
  }
  return (
    (name || "Video")
      .replace(/\.[a-z\d]{2,5}$/i, "")
      .replace(/[_-]+/g, " ")
      .trim() || "Video"
  );
}

export async function analyzeVideo(source, options = {}) {
  const { signal, onProgress = () => {} } = options;
  const count = clamp(Math.round(Number(options.count) || 4), 1, 20);
  const length = clamp(Number(options.duration) || 30, 1, 300);
  const captions = parseCaptions(options.captions);
  const title = titleFor(source, options.title);
  const { video, release } = await openVideo(source, signal);
  try {
    const total = video.duration;
    const { ctx } = canvas2d(64, 36, true);
    const pairs = clamp(Math.ceil(total / 2), 3, 96);
    const samples = [];
    for (let i = 0; i < pairs; i++) {
      const time = ((i + 0.5) * total) / pairs;
      const half = Math.min(0.19, total / (pairs * 3));
      await seek(video, time - half, signal);
      const first = readLuma(video, ctx);
      await seek(video, time + half, signal);
      samples.push({ time, motion: motion(first, readLuma(video, ctx)) });
      onProgress(((i + 1) / pairs) * 0.88);
    }
    const regions = windowsFor(samples, total, length, count);
    const scale = Math.min(
      1,
      480 / Math.max(video.videoWidth, video.videoHeight),
    );
    const poster = canvas2d(
      Math.max(1, Math.round(video.videoWidth * scale)),
      Math.max(1, Math.round(video.videoHeight * scale)),
    );
    const clips = [];
    for (const [index, region] of regions.entries()) {
      await seek(video, region.peak, signal);
      poster.ctx.drawImage(
        video,
        0,
        0,
        poster.canvas.width,
        poster.canvas.height,
      );
      const cues = captions.filter(
        (cue) => cue.end > region.start && cue.start < region.end,
      );
      const headline = cues.length
        ? cues[0].text.split(/\s+/).slice(0, 10).join(" ")
        : title + " · Highlight " + (index + 1);
      const terms =
        (title + " " + headline).toLowerCase().match(/[\p{L}\p{M}\d]{3,}/gu) ||
        [];
      clips.push({
        id: "local-" + index,
        title: headline,
        start: seconds(region.start),
        end: seconds(region.end),
        duration: seconds(region.end - region.start),
        score: clamp(Math.round((region.weight * 100) / 1.3), 0, 100),
        thumbnail: poster.canvas.toDataURL("image/jpeg", 0.79),
        description: cues.length
          ? cues
              .map((cue) => cue.text)
              .join(" ")
              .slice(0, 650)
          : "A highlight from " + title + ".",
        tags: [...new Set([...terms, "shorts"])].slice(0, 8),
        captions: cues,
      });
      onProgress(0.88 + (0.12 * (index + 1)) / regions.length);
    }
    return {
      title,
      duration: total,
      width: video.videoWidth,
      height: video.videoHeight,
      thumbnail: clips[0]?.thumbnail,
      clips,
    };
  } finally {
    release();
  }
}

function dimensions(video, aspect) {
  const ratios = {
    "9:16": 9 / 16,
    "16:9": 16 / 9,
    "1:1": 1,
    "4:5": 4 / 5,
    original: video.videoWidth / video.videoHeight,
  };
  const ratio = ratios[aspect] || ratios["9:16"];
  const even = (value) => Math.max(2, Math.round(value / 2) * 2);
  const edge = even(Math.min(video.videoWidth, video.videoHeight, 2160));
  if (ratio > 1) return [even(edge * ratio), edge];
  return [edge, even(edge / ratio)];
}

function drawCaptions(ctx, text, width, height) {
  if (!text) return;
  const size = Math.round(Math.min(width * 0.068, height * 0.081));
  ctx.font = "bold " + size + "px system-ui, sans-serif";
  const lines = [];
  let line = "";
  for (const word of text.split(/\s+/)) {
    const trial = line ? line + " " + word : word;
    if (line && ctx.measureText(trial).width > width * 0.86) {
      lines.push(line);
      line = word;
    } else line = trial;
  }
  if (line) lines.push(line);
  const shown = lines.slice(0, 5);
  const spacing = size * 1.24;
  const top = height * 0.81 - (shown.length - 1) * spacing;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  ctx.lineWidth = Math.max(3, size * 0.13);
  ctx.strokeStyle = "rgba(0,0,0,.92)";
  ctx.fillStyle = "#fff";
  shown.forEach((row, i) => {
    ctx.strokeText(row, width / 2, top + i * spacing, width * 0.92);
    ctx.fillText(row, width / 2, top + i * spacing, width * 0.92);
  });
}

function paintFrame(ctx, video, cues) {
  const { width, height } = ctx.canvas;
  const sw = video.videoWidth,
    sh = video.videoHeight;
  const fit = Math.min(width / sw, height / sh);
  const cover = Math.max(width / sw, height / sh);
  if (Math.abs(fit - cover) > 0.001) {
    ctx.fillStyle = "#16131f";
    ctx.fillRect(0, 0, width, height);
    ctx.save();
    ctx.filter = "blur(18px) brightness(.39)";
    ctx.drawImage(
      video,
      (width - sw * cover * 1.08) / 2,
      (height - sh * cover * 1.08) / 2,
      sw * cover * 1.08,
      sh * cover * 1.08,
    );
    ctx.restore();
  }
  ctx.drawImage(
    video,
    (width - sw * fit) / 2,
    (height - sh * fit) / 2,
    sw * fit,
    sh * fit,
  );
  const cue = cues.find(
    (row) => row.start <= video.currentTime && row.end > video.currentTime,
  );
  if (cue) drawCaptions(ctx, cue.text, width, height);
}

function musicBed(audio, destination, duration) {
  const output = audio.createGain();
  output.gain.value = 0.105;
  output.connect(destination);
  const start = audio.currentTime;
  const notes = [130.81, 164.81, 196, 246.94, 110, 164.81, 220, 196];
  for (let beat = 0; beat * 0.38 < duration; beat++) {
    const at = start + beat * 0.38;
    const tone = audio.createOscillator();
    const envelope = audio.createGain();
    tone.type = "sine";
    tone.frequency.value = notes[beat % notes.length];
    envelope.gain.setValueAtTime(0.001, at);
    envelope.gain.exponentialRampToValueAtTime(0.5, at + 0.02);
    envelope.gain.exponentialRampToValueAtTime(0.001, at + 0.36);
    tone.connect(envelope).connect(output);
    tone.start(at);
    tone.stop(at + 0.37);
    tone.onended = () => {
      tone.disconnect();
      envelope.disconnect();
    };
  }
}

export async function renderClip(source, clip, options = {}) {
  const {
    signal,
    onProgress = () => {},
    aspect = "9:16",
    music = false,
  } = options;
  guard(signal);
  const Audio = globalThis.AudioContext || globalThis.webkitAudioContext;
  if (
    !globalThis.MediaRecorder ||
    !Audio ||
    !HTMLCanvasElement.prototype.captureStream
  ) {
    throw new Error(
      "Video export requires a browser with canvas recording and Web Audio support.",
    );
  }
  // Activate audio inside the initiating user gesture, before media loading awaits.
  const audio = new Audio();
  const resume = audio.resume();
  resume.catch(() => {});
  let media, stream, recorder, frame, interval;
  try {
    media = await openVideo(source, signal);
    const { video } = media;
    const start = clamp(Number(clip.start), 0, video.duration);
    const end = clamp(Number(clip.end), 0, video.duration);
    if (!Number.isFinite(start + end) || end <= start)
      throw new Error("Choose an end time after the start time.");
    await seek(video, start, signal);
    if (audio.state !== "running") {
      await Promise.race([
        resume,
        new Promise((_, reject) =>
          setTimeout(
            () =>
              reject(new Error("Press Export again to enable browser audio.")),
            2500,
          ),
        ),
      ]);
    }
    guard(signal);
    const destination = audio.createMediaStreamDestination();
    const input = audio.createMediaElementSource(video);
    input.connect(destination);
    video.muted = false;
    const [width, height] = dimensions(video, aspect);
    const { canvas, ctx } = canvas2d(width, height);
    const cues = parseCaptions(
      options.captions === undefined ? clip.captions : options.captions,
    );
    paintFrame(ctx, video, cues);
    stream = canvas.captureStream(30);
    destination.stream
      .getAudioTracks()
      .forEach((track) => stream.addTrack(track));
    const mimeType = [
      "video/mp4;codecs=avc1.42E01E,mp4a.40.2",
      "video/webm;codecs=vp9,opus",
      "video/webm;codecs=vp8,opus",
      "video/mp4",
      "video/webm",
    ].find((type) => MediaRecorder.isTypeSupported(type));
    recorder = new MediaRecorder(stream, {
      ...(mimeType ? { mimeType } : {}),
      videoBitsPerSecond: Math.round(Math.min(48000000, Math.max(1500000, width * height * 5))),
    });
    const chunks = [];
    recorder.ondataavailable = (event) => {
      if (event.data.size) chunks.push(event.data);
    };
    const blob = await new Promise((resolve, reject) => {
      let finished = false;
      let lastTime = start;
      let lastChange = performance.now();
      const stop = () => {
        if (finished) return;
        finished = true;
        video.pause();
        if (recorder.state !== "inactive") recorder.stop();
      };
      const fail = (error) => {
        reject(error);
        stop();
      };
      const cancelled = () => fail(abortError());
      const mediaFailed = () =>
        fail(new Error("The video stopped loading during export."));
      const cleanup = () => {
        signal?.removeEventListener("abort", cancelled);
        video.removeEventListener("error", mediaFailed);
        video.removeEventListener("ended", stop);
      };
      recorder.onerror = (event) => {
        cleanup();
        fail(event.error || new Error("Video export failed."));
      };
      recorder.onstop = () => {
        cleanup();
        if (!finished || !chunks.length)
          reject(new Error("The recorder did not finish the clip."));
        else
          resolve(
            new Blob(chunks, { type: recorder.mimeType || chunks[0].type }),
          );
      };
      const check = () => {
        if (finished) return;
        if (video.currentTime >= end - 0.012 || video.ended) return stop();
        if (Math.abs(video.currentTime - lastTime) > 0.002) {
          lastTime = video.currentTime;
          lastChange = performance.now();
        } else if (performance.now() - lastChange > 20000)
          return fail(
            new Error(
              "Playback stalled during export. Keep the tab open and retry.",
            ),
          );
        onProgress(clamp((video.currentTime - start) / (end - start), 0, 1));
      };
      const draw = () => {
        if (finished) return;
        try {
          paintFrame(ctx, video, cues);
          check();
          if (!finished) frame = requestAnimationFrame(draw);
        } catch (error) {
          fail(error);
        }
      };
      signal?.addEventListener("abort", cancelled, { once: true });
      video.addEventListener("ended", stop, { once: true });
      video.addEventListener("error", mediaFailed, { once: true });
      try {
        recorder.start(500);
        if (music) musicBed(audio, destination, end - start);
        frame = requestAnimationFrame(draw);
        interval = setInterval(check, 180);
        video.play().catch(fail);
      } catch (error) {
        cleanup();
        fail(error);
      }
    });
    onProgress(1);
    return blob;
  } finally {
    clearInterval(interval);
    cancelAnimationFrame(frame);
    if (recorder && recorder.state !== "inactive") recorder.stop();
    stream?.getTracks().forEach((track) => track.stop());
    media?.release();
    await audio.close().catch(() => {});
  }
}
