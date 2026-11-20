import { attach, icon } from "./icons.js";
import { filmArt } from "./film.js";
import { renderClip } from "./local-media.js";
import { musicLibrary, bindMusicLibrary } from "./soundtracks.js";
import { ViraloVFX } from "./vfx.js";

const $ = (s) => document.querySelector(s);
let vfxInstance = null;
function getVFX() {
  const container = $("#job");
  if (!container) return null;
  if (!vfxInstance || vfxInstance.container !== container) {
    vfxInstance = new ViraloVFX(container);
  }
  return vfxInstance;
}
const hosted = !["127.0.0.1", "localhost", "[::1]"].includes(location.hostname);
let engineOrigin = hosted ? "" : location.origin;
let connecting, legacyOrigin, recoveryOrigin, editorOrigin, groqOrigin, connectedAt = 0;
const workspaceStorage = "viralo.cloud.workspace";
async function connectEngine() {
  if (engineOrigin) return;
  if (!connecting) connecting = (async () => {
    let key = localStorage.getItem(workspaceStorage);
    if (!key) {
      key = Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, "0")).join("");
      localStorage.setItem(workspaceStorage, key);
    }
    const response = await fetch("/api/session", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ workspace: key }), cache: "no-store"
    });
    const session = await response.json().catch(() => ({}));
    if (!response.ok || !session.endpoint) throw Error(session.error || "Cloud processing is temporarily unavailable. Try again shortly.");
    engineOrigin = session.endpoint;
    legacyOrigin = session.legacyEndpoint || "";
    recoveryOrigin = session.recoveryEndpoint || legacyOrigin;
    editorOrigin = session.editorEndpoint || "";
    groqOrigin = session.groqEndpoint || "";
    connectedAt = Date.now();
  })().finally(() => { connecting = null; });
  await connecting;
}
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const safeUrl = (s) => {
  try {
    const u = new URL(String(s).startsWith("/output/") ? engineOrigin + s : s, location.href);
    return /^https?:$/.test(u.protocol) ? u.href : "";
  } catch {
    return "";
  }
};
const clock = (s) => {
  const n = Math.max(0, Math.floor(Number(s) || 0));
  if (n >= 3600) return [Math.floor(n/3600), String(Math.floor(n/60)%60).padStart(2,"0"), String(n%60).padStart(2,"0")].join(":");
  return Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
};
function read(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
}
function save(key, v) {
  localStorage.setItem(key, JSON.stringify(v));
}
const defaults = {
  aspectRatio: "9:16",
  quality: "720",
  style: "auto",
  framing: "auto",
  editPace: "auto",
  duration: "auto",
  maxClips: 4,
  language: "auto",
  captions: true,
  music: true,
  headlines: true,
  reactions: true,
  soundtrack: "auto",
  keywords: "",
  importMode: "fast",
};
const PRESETS_DATA = [
  {
    id: "auto",
    name: "Director’s Choice",
    tag: "Intelligent Auto",
    tagClass: "tag-auto",
    desc: "AI intelligently balances speech pace, dynamic hook zoom, and subtitle highlights for maximum viral retention.",
    swatch: "linear-gradient(135deg, #a855f7, #6366f1)",
    badge: "AI Powered"
  },
  {
    id: "hyper_viral",
    name: "Hyper Viral",
    tag: "High Retention",
    tagClass: "tag-viral",
    desc: "High-energy punch with 18% snap zooms, uppercase yellow/cyan words, tight 0.28s pause removal, and bouncy kinetic captions.",
    swatch: "linear-gradient(135deg, #facc15, #06b6d4)",
    badge: "Trending"
  },
  {
    id: "gaming_montage",
    name: "Gaming Montage",
    tag: "Action Clutch",
    tagClass: "tag-gaming",
    desc: "Action clutch zooms, electric green accents, high-contrast saturation, and rapid 0.35s jump cuts for gameplay highlights.",
    swatch: "linear-gradient(135deg, #22c55e, #10b981)",
    badge: "Esports"
  },
  {
    id: "podcast_pro",
    name: "Podcast Pro",
    tag: "Studio Pill",
    tagClass: "tag-podcast",
    desc: "Translucent studio pill subtitles, smooth cinematic push-in framing, natural conversational pacing with 0.65s breath room.",
    swatch: "linear-gradient(135deg, #38bdf8, #818cf8)",
    badge: "Interview"
  },
  {
    id: "cinematic_trailer",
    name: "Cinematic Trailer",
    tag: "Dramatic Film",
    tagClass: "tag-cinematic",
    desc: "Slow continuous push-in zoom, warm gold accents, wide atmospheric pacing, and letterbox-inspired subtitle typography.",
    swatch: "linear-gradient(135deg, #f59e0b, #b45309)",
    badge: "4K Film"
  },
  {
    id: "documentary_story",
    name: "Documentary Story",
    tag: "Clean Lower-Third",
    tagClass: "tag-doc",
    desc: "Lower-third layout, clean white sans subtitles with soft drop-shadow, documentary pacing preserving dramatic pauses.",
    swatch: "linear-gradient(135deg, #94a3b8, #475569)",
    badge: "Editorial"
  },
  {
    id: "tech_futuristic",
    name: "Tech Futuristic",
    tag: "Cyber HUD",
    tagClass: "tag-tech",
    desc: "Cyan glow captions with bracket framing [ TECH ], cool blue grade, cyber step zooms, and precise snappy cadence.",
    swatch: "linear-gradient(135deg, #00f0ff, #7000ff)",
    badge: "Cyberpunk"
  },
  {
    id: "meme_pop",
    name: "Meme Pop",
    tag: "Comedic Spring",
    tagClass: "tag-meme",
    desc: "Playful spring bounce animations, hot pink/yellow pop accents, meme sound reaction hooks, and rapid 0.3s comedic cuts.",
    swatch: "linear-gradient(135deg, #ec4899, #f43f5e)",
    badge: "Viral Humor"
  },
  {
    id: "minimal_luxury",
    name: "Minimal Luxury",
    tag: "Editorial Gold",
    tagClass: "tag-luxury",
    desc: "Subtle champagne gold accents, serene slow pacing, refined typography with generous line height and warm contrast.",
    swatch: "linear-gradient(135deg, #fef08a, #ca8a04)",
    badge: "Aesthetic"
  },
  {
    id: "travel_sync",
    name: "Travel Beat Sync",
    tag: "Sunset Glow",
    tagClass: "tag-travel",
    desc: "Vibrant warm saturation, sunset coral captions with gentle fade-up animations, rhythmic cuts synchronized to scene momentum.",
    swatch: "linear-gradient(135deg, #f97316, #ec4899)",
    badge: "Vibrant"
  },
  {
    id: "punch",
    name: "Punch",
    tag: "Bright Accents",
    tagClass: "tag-punch",
    desc: "Bright yellow/cyan highlighted words that pop on key vocal emphasis, ideal for educational & speaking reels.",
    swatch: "linear-gradient(135deg, #eab308, #ca8a04)",
    badge: "Classic"
  },
  {
    id: "cinema",
    name: "Cinema",
    tag: "Soft Accents",
    tagClass: "tag-cinema",
    desc: "Gentle soft-white with warm gold word accents, maintaining a refined movie aesthetic without visual distraction.",
    swatch: "linear-gradient(135deg, #d8b4fe, #818cf8)",
    badge: "Classic"
  },
  {
    id: "clean",
    name: "Clean",
    tag: "Standard Subs",
    tagClass: "tag-clean",
    desc: "Standard clean white subtitles with dark outlines for maximum readability across all platforms and video resolutions.",
    swatch: "linear-gradient(135deg, #ffffff, #94a3b8)",
    badge: "Classic"
  }
];

function presetsGalleryUI(selectedStyle = "auto") {
  return '<div class="preset-gallery">' +
    PRESETS_DATA.map(p => {
      const isSelected = p.id === selectedStyle;
      return '<div class="preset-card ' + (isSelected ? 'is-selected' : '') + '" data-preset-id="' + p.id + '" role="button" tabindex="0">' +
        '<div class="preset-card-header">' +
          '<span class="preset-tag ' + p.tagClass + '">' + esc(p.tag) + '</span>' +
          '<span class="preset-badge">' + esc(p.badge) + '</span>' +
        '</div>' +
        '<div class="preset-card-body">' +
          '<h4 class="preset-name">' + esc(p.name) + '</h4>' +
          '<p class="preset-desc">' + esc(p.desc) + '</p>' +
        '</div>' +
        '<div class="preset-card-footer">' +
          '<div class="preset-swatch" style="background: ' + p.swatch + '"></div>' +
          '<button type="button" class="preset-select-btn ' + (isSelected ? 'is-active' : '') + '">' +
            (isSelected ? 'Active Style' : 'Use Style') +
          '</button>' +
        '</div>' +
      '</div>';
    }).join("") +
    '</div>';
}
let prefs = { ...defaults, ...read("viralo.prefs", {}) },
  projects = [],
  pending = false,
  cap = {},
  notice = "",
  pasteTimer;
let edits = read("viralo.edits", {}),
  currentClip,
  activeRender,
  interval,
  toastTimer;
const samples = [
  [
    "gaming",
    "Gaming",
    "Midnight street run",
    "A neon-lit night drive through the city.",
    ["gaming", "nightdrive", "shorts"],
  ],
  [
    "podcast",
    "Podcast",
    "Inside the podcast studio",
    "A close-up from a warm recording studio.",
    ["podcast", "creator", "studio"],
  ],
  [
    "travel",
    "Travel",
    "Above the clouds",
    "An alpine trail opens up to a mountain panorama.",
    ["travel", "mountains", "outdoors"],
  ],
].map(([key, genre, title, description, tags]) => ({
  id: "sample-" + key,
  title,
  genre,
  source: "Sample project",
  sample: true,
  status: "completed",
  thumbnail: "/media/" + key + ".webp",
  clips: [
    {
      id: "scene",
      title,
      description,
      tags,
      url: "/media/" + key + ".mp4",
      duration: 6,
      start: 0,
      end: 6,
    },
  ],
  duration: 6,
}));
function isExpired(p) {
  return p?.expiresAt && Date.parse(p.expiresAt) <= Date.now();
}
const all = () => [...projects.filter(p => !isExpired(p)), ...samples];
const byId = (id) => all().find((p) => p.id === id);
const clipData = (p, c) => ({ ...c, ...(edits[p.id + "|" + c.id] || {}) });
const phrase = {
  overview: "Overview",
  projects: "My projects",
  clips: "Clip library",
  presets: "Editing presets",
  settings: "Settings",
};
const genus = (p) => p.genre || (p.source === "upload" ? "Upload" : "Video");
function toast(t) {
  $("#toast").textContent = t;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").textContent = ""), 4500);
}
function dialog(title, html, wide = false, projectId = "") {
  const d = $("#modal");
  d.dataset.projectId = projectId;
  d.classList.toggle("wide", wide);
  $("#dialogtitle").textContent = title;
  $("#dialogbody").innerHTML = html;
  attach($("#dialogbody"));
  if (!d.open) d.showModal();
}
function closeDialog() {
  if (activeRender) activeRender.abort();
  $("#modal").close();
}
$("#close").onclick = closeDialog;
$("#modal").onclose = () => {
  $("#dialogbody").innerHTML = "";
  activeRender?.abort();
  activeRender = null;
  currentClip = null;
  delete $("#modal").dataset.projectId;
};
$("#modal").addEventListener("click", (e) => {
  if (e.target === $("#modal")) {
    const r = e.target.getBoundingClientRect();
    if (
      e.clientX < r.left ||
      e.clientX > r.right ||
      e.clientY < r.top ||
      e.clientY > r.bottom
    )
      closeDialog();
  }
});
function guide() {
  dialog(
    "Studio guide",
    '<div class="stack"><p><b>1. Import a video</b><br>Paste a public video link or choose a file from your phone or computer. Keep this tab open until the upload finishes.</p><p><b>2. Find highlights</b><br>The engine uses speech and activity peaks to select distinct moments and render them with your presets.</p><p><b>3. Review and export</b><br>Open a project to watch your clips, edit their post copy and download them.</p>' +
    (hosted ? '<p class="helptext">New cloud projects expire one hour after import or upload starts. Each project shows its download deadline in your local time. Reopening it keeps the same deadline.</p>' : '') +
    '<p class="helptext">If the video platform restricts a link, upload the original file.</p></div>',
  );
}
const localDeadline = new Intl.DateTimeFormat(undefined, {
  month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short",
});
function deadlineLabel(end) {
  const minutes = Math.ceil((end - Date.now()) / 60000);
  return "Download by " + localDeadline.format(end) + " · " + (minutes > 1 ? minutes + " min left" : "less than 1 min left");
}
function deadlineMarkup(p) {
  const end = Date.parse(p?.expiresAt);
  return Number.isFinite(end) ? '<small class="download-deadline" data-deadline="'+end+'">'+esc(deadlineLabel(end))+'</small>' : "";
}
function card(p) {
  const cover = p.thumbnail || p.thumbnailUrl;
  const thumb =
    cover && (cover.startsWith("data:image/") ? cover : safeUrl(cover));
  const n = p.clips?.length || 0;
  return (
    '<button class="card" data-project="' +
    esc(p.id) +
    '"><div class="cover">' +
    (thumb
      ? '<img alt="" src="' + esc(thumb) + '">'
      : '<div class="blankcover">' + icon("film") + "</div>") +
    '<span class="genre">' +
    esc(genus(p)) +
    "</span>" +
    (p.duration
      ? '<span class="timestamp">' + clock(p.duration) + "</span>"
      : "") +
    '</div><div class="cardinfo"><h3>' +
    esc(p.title || "Video project") +
    '</h3><div class="cardbottom"><span>' +
    icon(p.sample ? "folder" : "clock") +
    esc(
      p.sample
        ? "Sample project"
        : p.status === "completed"
          ? (hosted ? "Cloud project" : "Local project")
          : p.stage || p.status,
    ) +
    '</span><span class="clipsnum">' +
    icon("scissors") +
    n +
    " clip" +
    (n === 1 ? "" : "s") +
    "</span></div>" + deadlineMarkup(p) + "</div></button>"
  );
}
const cards = (ps, manage=false) =>
  ps.map(p => {
    if (!manage || p.sample) return card(p);
    const deletable = ["completed","failed","cancelled","needs_source"].includes(p.status);
    return '<div class="managed-project">'+card(p)+'<button class="delete-project" data-delete="'+esc(p.id)+'" aria-label="Delete '+esc(p.title)+'" '+(deletable?'':'disabled title="Finish or cancel this project first"')+'>Delete</button></div>';
  }).join("") || '<p class="empty">No matching projects.</p>';
function render() {
  const route = location.hash.slice(1) || "overview";
  const page = phrase[route] ? route : "overview";
  const secondary = $("#secondary");
  $("#home").hidden = page !== "overview";
  secondary.hidden = page === "overview";
  $("#crumb").textContent = phrase[page];
  document
    .querySelectorAll("nav a")
    .forEach((a) => a.classList.toggle("active", a.hash === "#" + page));
  document.body.classList.remove("menu");
  $("#recent").innerHTML = cards(all().slice(0, 3));
  if (page === "projects") {
    secondary.innerHTML =
      '<h1>My projects</h1><p class="secondary-sub">Your processed videos and studio samples.</p><div class="toolbar row"><input class="box" type="search" id="search" aria-label="Search projects" placeholder="Search projects"><button class="quiet" data-upload>Upload video</button></div><div class="cards" id="results"></div>';
    const show = () =>
      ($("#results").innerHTML = cards(
        all().filter((p) =>
          (p.title || "")
            .toLowerCase()
            .includes($("#search").value.toLowerCase()),
        ), true,
      ));
    $("#search").oninput = show;
    show();
  }
  if (page === "clips") {
    secondary.innerHTML =
      '<h1>Clip library</h1><p class="secondary-sub">Preview highlights and export your edits.</p><div class="toolbar">' +
      all()
        .flatMap((p) => (p.clips || []).map((c) => clipRow(p, c)))
        .join("") +
      "</div>";
  }
  if (page === "presets" || page === "settings") {
    secondary.innerHTML =
      "<h1>" +
      phrase[page] +
      '</h1><p class="secondary-sub">' +
      (page === "presets"
        ? "Choose how the studio edits your next project."
        : "Manage your processing preferences.") +
      '</p><div class="panel pad">' +
      (page === "settings"
        ? '<p class="mb"><b>Processing engine</b> · ' +
          (hosted ? (cap.configured ? "Cloud engine connected" : "Starts on first use") : (cap.configured ? "Local FFmpeg" : "Engine offline")) +
          '</p><p class="helptext">Speech recognition model · ' +
          (cap.modelReady
            ? (hosted ? "Ready in your cloud workspace" : "Installed on this computer")
            : (hosted ? "Checked when the engine starts" : "Model files unavailable")) +
          "</p>"
        : "") +
      settingsUI() +
      "</div>";
    bindSettings(secondary);
  }
}
function settingsUI() {
  const select = (key, title, choices) =>
    '<label class="field">' +
    title +
    '<select name="' +
    key +
    '">' +
    choices
      .map(
        ([v, label]) =>
          '<option value="' +
          v +
          '" ' +
          (String(prefs[key]) === v ? "selected" : "") +
          ">" +
          label +
          "</option>",
      )
      .join("") +
    "</select></label>";
  return (
    '<form class="presetform stack">' +
    '<div class="preset-gallery-wrapper mb"><label class="field"><strong>Visual AI Style Gallery · Click to Choose</strong></label>' +
    presetsGalleryUI(prefs.style) +
    '</div>' +
    '<div class="formgrid">' +
    select("quality", "Maximum video quality", [
      ["480","480p"],["720","720p · Fast"],["1080","1080p · Full HD"],["1440","1440p"],["2160","4K · 2160p"]
    ]) +
    select("style", "Reel editing style", [
      ["auto","Director’s choice · AI auto style"],
      ["hyper_viral","Hyper Viral · dynamic snap zooms & neon"],
      ["gaming_montage","Gaming Montage · clutch zooms & contrast"],
      ["podcast_pro","Podcast Pro · studio pill & smooth push"],
      ["cinematic_trailer","Cinematic Trailer · dramatic push & gold"],
      ["documentary_story","Documentary Story · clean lower-third"],
      ["tech_futuristic","Tech Futuristic · cyber HUD neon & brackets"],
      ["meme_pop","Meme Pop · comedic spring bounce & cuts"],
      ["minimal_luxury","Minimal Luxury · editorial gold & calm"],
      ["travel_sync","Travel Beat Sync · vibrant sunset & rhythm"],
      ["punch","Punch · bright word accents"],
      ["cinema","Cinema · soft word accents"],
      ["clean","Clean · standard subtitles"]
    ]) +
    select("framing", "Framing", [
      ["auto","Auto · follow subject or split facecam"],["gameplay","Gameplay · facecam above full game"],["fit","Keep the whole frame"],["fill","Fill with a center crop"]
    ]) +
    select("editPace", "Reel pacing", [
      ["auto","Directed edit · tighten gaps and emphasize moments"],["original","Keep original timing"]
    ]) +
    select("soundtrack", "Soundtrack", [
      ["auto","Original score · match clip mood"],["popular","Licensed instrumentals · online catalogue"],
      ["pulse","Original · Upbeat"],["lofi","Original · Lo-fi"],["cinematic","Original · Cinematic"],
      ["chart","Apple Music India · match my library"]
    ]) +
    select("aspectRatio", "Aspect ratio", [
      ["9:16", "Vertical · 9:16"],
      ["1:1", "Square · 1:1"],
      ["16:9", "Landscape · 16:9"],
      ["4:5", "Portrait · 4:5"],
    ]) +
    select("importMode", "Highlight search", [
      ["fast", "Fast · scan for highlights"],
      ["full", "Full video · analyze every minute"],
    ]) +
    select("duration", "Clip length", [
      ["auto", "Automatic"],
      ["short", "Short"],
      ["medium", "Medium"],
      ["long", "Long"],
    ]) +
    select(
      "maxClips",
      "Maximum highlights",
      [1, 2, 3, 4, 5, 6, 8].map((n) => [String(n), String(n)]),
    ) +
    select("language", "Spoken language", [
      ["auto", "Detect automatically"],
      ["hi", "Hindi"],
      ["en", "English"],
    ]) +
    '</div><small>Export uses the lower of your quality limit and the source resolution.</small><label class="field">Topics to look for<input class="box" name="keywords" maxlength="200" placeholder="e.g. final lap, clutch win" value="' +
    esc(prefs.keywords) +
    '"></label><div><label class="check"><input type="checkbox" name="captions" ' +
    (prefs.captions ? "checked" : "") +
    '> Burn in speech captions</label><label class="check"><input type="checkbox" name="music" ' +
    (prefs.music ? "checked" : "") +
    '> Add background music</label><label class="check"><input type="checkbox" name="headlines" ' +
    (prefs.headlines ? "checked" : "") +
    '> Show an opening hook</label><label class="check"><input type="checkbox" name="reactions" ' +
    (prefs.reactions ? "checked" : "") +
    '> Add reaction stickers to spoken interjections in Punch edits</label></div>' +
    (hosted ? "" : musicLibrary) + '<button class="primary">Save preferences</button></form>'
  );
}
function bindSettings(root) {
  const f = root.querySelector(".presetform");
  if (!f) return;
  if (!hosted) bindMusicLibrary(f, prefs.soundtrack);

  const styleSelect = f.querySelector('select[name="style"]');
  const cards = root.querySelectorAll(".preset-card");
  cards.forEach(c => {
    c.onclick = () => {
      const id = c.dataset.presetId;
      if (styleSelect) styleSelect.value = id;
      cards.forEach(other => {
        const sel = other.dataset.presetId === id;
        other.classList.toggle("is-selected", sel);
        const btn = other.querySelector(".preset-select-btn");
        if (btn) {
          btn.classList.toggle("is-active", sel);
          btn.textContent = sel ? "Active Style" : "Use Style";
        }
      });
    };
  });
  if (styleSelect) {
    styleSelect.onchange = () => {
      const id = styleSelect.value;
      cards.forEach(c => {
        const sel = c.dataset.presetId === id;
        c.classList.toggle("is-selected", sel);
        const btn = c.querySelector(".preset-select-btn");
        if (btn) {
          btn.classList.toggle("is-active", sel);
          btn.textContent = sel ? "Active Style" : "Use Style";
        }
      });
    };
  }

  f.onsubmit = (e) => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(f));
    prefs = {
      ...prefs,
      ...d,
      maxClips: Number(d.maxClips),
      music: f.elements.music.checked,
      captions: f.elements.captions.checked,
      headlines: f.elements.headlines.checked,
      reactions: f.elements.reactions.checked,
    };
    save("viralo.prefs", prefs);
    if ($("#modal").open) closeDialog();
    toast("Preferences saved for your next project.");
  };
}
function clipRow(p, c) {
  const d = clipData(p, c);
  return (
    '<div class="cliprow"><i class="tile lilac">' +
    icon("film") +
    "</i><div><strong>" +
    esc(d.title || "Highlight") +
    "</strong><small>" +
    esc(p.title) +
    " · " +
    clock(d.duration) +
    (Number.isFinite(c.score)
      ? " · Highlight score " + Math.round(c.score) + "/100"
      : "") +
    '</small></div><button class="quiet" data-p="' +
    esc(p.id) +
    '" data-c="' +
    esc(c.id) +
    '">Review clip</button></div>'
  );
}
function needsSource(p) {
  return p && (p.status === "needs_source" || (p.status === "failed" && p.stage === "Import failed" && /^https?:/.test(p.source)));
}
function sourceHelp(p) {
  if (/^YouTube requires sign-in for this cloud download\./i.test(p.error || "")) {
    return "YouTube blocked the cloud download. Choose your video file or paste a downloadable file link to make clips here.";
  }
  return p.error || "Add the source video to continue.";
}
function sourceActions(p) {
  const id = esc(p.id);
  return '<div class="row toolbar"><button class="quiet" data-source-file="'+id+'">Choose original video</button>' +
    '<button class="quiet" data-source-link="'+id+'">Use a file link</button></div>';
}
function openProject(p) {
  if (!p || isExpired(p)) return;
  const bundle =
    !p.sample && p.status === "completed"
      ? '<p class="mb"><a class="primary" download href="' + engineOrigin + '/api/projects/' +
        encodeURIComponent(p.id) +
        '/bundle">Download project ZIP</a></p>'
      : "";
  dialog(
    p.title || "Project",
    '<p class="helptext">' +
      (p.sample
        ? "Sample project · Original animated studio scene"
        : esc(p.stage || p.status)) +
      "</p>" +
      deadlineMarkup(p) + bundle + controls(p) +
      (p.analysisCoverage ? '<p class="helptext">' +
        (p.analysisCoverage.mode === "timeline" ? "Timeline scanned" : "Replay sections reviewed") +
        " · " + clock(p.analysisCoverage.seconds) + " · " + esc(p.analysisCoverage.candidates) +
        " candidates · " + esc(p.analysisCoverage.ranking) + "</p>" : "") +
      (p.warnings || [])
        .map((note) => '<p class="helptext">' + esc(note) + "</p>")
        .join("") +
      (needsSource(p) ? "<p>" + esc(sourceHelp(p)) + "</p>" + sourceActions(p) : p.error ? "<p>" + esc(p.error) + "</p>" : "") +
      ((p.clips || []).map((c) => clipRow(p, c)).join("") ||
        '<p class="empty">Your clips will appear here when processing finishes.</p>'),
    true, p.id,
  );
}
function download(url, name) {
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
}
function downloadUrl(url, title) {
  const target = new URL(url, location.href);
  target.searchParams.set("download", title || "Highlight");
  return target.href;
}
function dlBlob(blob, name) {
  const u = URL.createObjectURL(blob);
  download(u, name);
  setTimeout(() => URL.revokeObjectURL(u), 30000);
}
function openClip(p, c) {
  if (isExpired(p)) return;
  const d = clipData(p, c);
  currentClip = { p, c };
  const src = safeUrl(c.url || p.sourceUrl);
  const cutTimes = [];
  let retained = 0;
  for (const [a,b] of c.editSegments || []) {
    if (retained > 0) cutTimes.push(retained);
    retained += b-a;
  }
  const layouts = {facecam:"Facecam above full game", follow:"Subject tracking", fit:"Full picture", fill:"Center crop", original:"Source framing"};
  const editPoints = [
    ...cutTimes.map((time,i) => ({ time, label:"Cut "+(i+1) })),
    ...(c.accentTimes || []).map(time => ({ time, label:"Framing accent" })),
  ].sort((a,b) => a.time-b.time);
  const shortcuts = editPoints.map(({time,label}) => '<button type="button" class="quiet" data-preview-edit="'+Number(time)+'">'+label+' · '+clock(time)+'</button>').join("");
  dialog(
    d.title || "Clip editor",
    '<div class="stack"><video class="detailvideo" controls playsinline preload="metadata" src="' +
      esc(src) +
      '"></video>' + deadlineMarkup(p) +
      (c.width && c.height ? '<p class="helptext">'+esc(c.width)+' × '+esc(c.height)+' · '+esc(c.editStyle)+' captions'+
        (layouts[c.appliedFraming] ? ' · '+layouts[c.appliedFraming] : '')+
        (c.musicTrack ? ' · '+esc(c.musicTrack) : c.musicMood ? ' · '+esc(c.musicMood)+' music' : '')+
        (c.reactionText ? ' · Reaction “'+esc(c.reactionText)+'”' : '')+
        (c.editProvider || c.copySource ? ' · '+esc(c.editProvider ? c.editProvider+' AI' : c.copySource)+' post copy' : '')+'</p>' : '') +
      (c.trend ? '<small>Related Google Trends search in India · '+esc(c.trend)+'</small>' : '') +
      (shortcuts ? '<details><summary>Preview edit points</summary><div class="row toolbar">'+shortcuts+'</div></details>' : '') +
      (c.reason ? '<p class="helptext">' + esc(c.reason) + "</p>" : "") +
      '<label class="field">Title<input class="box" id="clipname" value="' +
      esc(d.title) +
      '"></label><label class="field">Description<textarea id="desc">' +
      esc(d.description) +
      '</textarea></label><label class="field">Tags<input class="box" id="tags" value="' +
      esc((d.tags || []).join(", ")) +
      '"></label><div class="row"><button class="primary" id="export">Download video</button><button class="quiet" id="copy">Copy post</button><button class="quiet" id="textdl">Save post text</button>' +
      (c.subtitleUrl
        ? '<a class="quiet" download href="' +
          esc(cap.nativeDownload && !p.sample ? downloadUrl(safeUrl(c.subtitleUrl), d.title) : safeUrl(c.subtitleUrl)) +
          '">Subtitles</a>'
        : "") +
      '</div><details><summary>Trim and reframe</summary><div class="formgrid mb"><label class="field">Start (seconds)<input id="trimstart" class="box" type="number" min="0" step=".1" value="0"></label><label class="field">End (seconds)<input id="trimend" class="box" type="number" min=".1" step=".1" value="' +
      esc(c.duration || 6) +
      '"></label><label class="field">Aspect ratio<select id="aspect"><option>9:16</option><option>16:9</option><option>1:1</option><option>4:5</option></select></label><label class="check"><input type="checkbox" id="mix"> Add music</label></div><button id="rerender" class="quiet">Export new edit</button> <span class="small" id="pct"></span></details></div>',
    true, p.id,
  );
  if (p.options?.aspectRatio) $("#aspect").value = p.options.aspectRatio;
  const persist = () => {
    const v = {
      title: $("#clipname").value,
      description: $("#desc").value,
      tags: $("#tags")
        .value.split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    };
    if (p.expiresAt) v.expiresAt = p.expiresAt;
    edits[p.id + "|" + c.id] = v;
    save("viralo.edits", edits);
    return v;
  };
  for (const id of ["#clipname", "#desc", "#tags"]) $(id).oninput = persist;
  const post = () => {
    const v = persist();
    return [
      v.title,
      v.description,
      v.tags.map((t) => "#" + t.replace(/[^\p{L}\p{M}\p{N}_]/gu, "")).join(" "),
    ].join("\n\n");
  };
  $("#copy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(post());
      toast("Post copied.");
    } catch {
      toast("Use Save post text to export your copy.");
    }
  };
  $("#textdl").onclick = () =>
    dlBlob(
      new Blob([post()], { type: "text/plain;charset=utf-8" }),
      "post.txt",
    );
  $("#export").onclick = async () => {
    const name = (persist().title || "highlight") + ".mp4";
    if (cap.nativeDownload && !p.sample) return download(downloadUrl(src, name.slice(0, -4)), name);
    if (new URL(src).origin === location.origin) return download(src, name);
    try {
      const response = await fetch(src);
      if (!response.ok) throw Error("Clip download failed.");
      const blob = await response.blob();
      if (!isExpired(p)) dlBlob(blob, name);
    } catch (error) { toast(error.message); }
  };
  const v = $(".detailvideo");
  document.querySelectorAll("[data-preview-edit]").forEach(button => {
    button.onclick = () => {
      v.currentTime = Math.max(0, Number(button.dataset.previewEdit)-.55);
      v.play().catch(() => {});
    };
  });
  v.onloadedmetadata = () => {
    if (Number.isFinite(v.duration))
      $("#trimend").value = Number(v.duration.toFixed(2));
  };
  $("#rerender").onclick = async () => {
    const start = Number($("#trimstart").value),
      end = Number($("#trimend").value);
    if (!(start >= 0 && end > start && end <= v.duration + 0.05))
      return toast("Enter a valid range within the clip.");
    const b = $("#rerender");
    b.disabled = true;
    v.pause();
    activeRender = new AbortController();
    try {
      if (!hosted && !p.sample) {
        const label = $("#aspect").value;
        $("#pct").textContent = "Exporting MP4…";
        const response = await fetch("/api/projects/"+p.id+"/"+c.id+"/export", {
          method:"POST", headers:{"Content-Type":"application/json"}, signal:activeRender.signal,
          body:JSON.stringify({start,end,aspectRatio:label,music:$("#mix").checked})
        });
        if (!response.ok) throw Error((await response.json()).error || "Could not export the edit.");
        const result = await response.blob();
        if (!isExpired(p)) dlBlob(result, (persist().title || "clip") + ".mp4");
        if ($("#pct")) $("#pct").textContent = "Ready";
        return;
      }
      const blob = await renderClip(
        src,
        { start, end, duration: end - start },
        {
          aspect: $("#aspect").value,
          music: $("#mix").checked,
          signal: activeRender.signal,
          onProgress: (n) => {
            if ($("#pct")) $("#pct").textContent = Math.round(n * 100) + "%";
          },
        },
      );
      if (isExpired(p)) return;
      dlBlob(
        blob,
        (persist().title || "clip") +
          (blob.type.includes("mp4") ? ".mp4" : ".webm"),
      );
      toast("New edit exported.");
    } catch (e) {
      if (e.name !== "AbortError") toast(e.message);
    } finally {
      b.disabled = false;
      activeRender = null;
    }
  };
}
async function api(url, opts) {
  for (let attempt = 0; attempt < 2; attempt++) {
    await connectEngine();
    const action = /^\/api\/(?:projects|uploads)\/([a-f0-9]{32})\/(?:pause|resume|cancel|chunk)(?:\?|$)/.exec(url);
    const job = action && projects.find(p => p.id === action[1]);
    let endpoint = engineOrigin;
    if (job && !job.reelEditor && legacyOrigin) endpoint = job.sourceRecovery ? recoveryOrigin : legacyOrigin;
    if (job?.reelEditor && !job.groqRelay && editorOrigin) endpoint = editorOrigin;
    if (job?.groqRelay && !job.expiresAt && groqOrigin) endpoint = groqOrigin;
    let res, value;
    try {
      res = await fetch(endpoint + url, opts);
      value = await res.json();
    } catch {
      // A sleeping workspace gets a fresh port URL when resumed.
    }
    if (res?.ok && value) return value;
    if (value?.error && res.status < 500) throw Error(value.error);
    if (hosted) engineOrigin = "";
    if (!hosted || opts?.method === "POST" || attempt)
      throw Error(hosted ? "Connection interrupted. Reopen the project or retry the transfer." : "Start the local engine to process videos.");
  }
}
const uploadFiles = new Map();
const sending = new Set();
let reselectId = null, focusedJobId = null;
let syncSequence = 0, lastAppliedSync = 0;
let deadlineTimer;

function forgetProjects(ids) {
  if (!ids.size) return;
  if (ids.has(focusedJobId)) {
    focusedJobId = null;
    setJob("");
    $("#job").innerHTML = projects.filter(p => !ids.has(p.id) && ["processing","queued","paused","uploading"].includes(p.status)).map(activeJobCard).join("");
  }
  document.querySelectorAll("[data-active-job]").forEach(el => {
    if (ids.has(el.dataset.activeJob)) el.remove();
  });
  if (ids.has($("#modal").dataset.projectId) && $("#modal").open) {
    closeDialog();
    toast("This project is no longer available.");
  }
  for (const id of ids) uploadFiles.delete(id);
  if (ids.has(reselectId)) reselectId = null;
  const stale = Object.keys(edits).filter(key => ids.has(key.split("|")[0]));
  if (stale.length) {
    for (const key of stale) delete edits[key];
    save("viralo.edits", edits);
  }
}
function refreshDeadlines() {
  clearTimeout(deadlineTimer);
  const expired = new Set(projects.filter(isExpired).map(p => p.id));
  for (const [key, edit] of Object.entries(edits)) {
    if (isExpired(edit)) expired.add(key.split("|")[0]);
  }
  if (expired.size) {
    forgetProjects(expired);
    projects = projects.filter(p => !expired.has(p.id));
    render();
  }
  document.querySelectorAll("[data-deadline]").forEach(el => {
    const label = deadlineLabel(Number(el.dataset.deadline));
    if (el.textContent !== label) el.textContent = label;
  });
  const deadlines = projects.map(p => Date.parse(p.expiresAt)).filter(Number.isFinite);
  if (deadlines.length) {
    const nearest = Math.min(...deadlines);
    deadlineTimer = setTimeout(refreshDeadlines, Math.max(1, Math.min(30000, nearest - Date.now())));
  }
}

function canControl(p) {
  return ["paused", "uploading"].includes(p.status) ||
    (p.status === "processing" && ["Queued", "Importing video"].includes(p.stage) && /^https?:/.test(p.source));
}
function controls(p) {
  if (!canControl(p)) return "";
  const paused = p.status === "paused";
  const reconnect = p.status === "uploading" && !sending.has(p.id);
  return '<div class="row"><button class="quiet" data-transfer="' +
    ((paused || reconnect) ? 'resume' : 'pause') + '" data-job="' + esc(p.id) + '">' +
    ((paused || reconnect) ? 'Resume' : 'Pause') +
    '</button><button class="quiet" data-transfer="cancel" data-job="' + esc(p.id) + '">Cancel</button></div>';
}
async function sendChunks(project, file) {
  if (sending.has(project.id)) return;
  sending.add(project.id);
  uploadFiles.set(project.id, file);
  let p = project;
  try {
    while (p.status === "uploading") {
      const offset = p.received;
      p = await api("/api/uploads/"+p.id+"/chunk?offset="+offset, {
        method:"POST",headers:{"Content-Type":"application/octet-stream"},
        body:file.slice(offset,offset+2*1024*1024)
      });
    }
    if (p.status === "processing") uploadFiles.delete(p.id);
  } catch (e) {
    const latest = await api("/api/projects/"+p.id);
    if (latest.status === "uploading") {
      await api("/api/projects/"+p.id+"/pause",{method:"POST"});
      toast("Upload interrupted. Resume to continue from the last saved chunk.");
    }
  } finally {
    sending.delete(p.id);
    await sync();
  }
}
async function resumeFile(p, file) {
  if (file.name !== p.source || file.size !== p.uploadSize || file.lastModified !== p.modified)
    throw Error("Select the same original video to resume this upload.");
  const state = await api("/api/projects/"+p.id+"/resume",{method:"POST"});
  await sendChunks(state,file);
}
document.addEventListener("click", async event => {
  const b=event.target.closest("[data-transfer]");
  if (!b) return;
  b.disabled=true;
  try {
    const p=await api("/api/projects/"+b.dataset.job);
    focusedJobId=p.id;
    if (b.dataset.transfer==="resume" && p.uploadSize) {
      if (sending.has(p.id)) {toast("Finishing the current chunk. Try Resume in a moment.");return;}
      if (!uploadFiles.has(p.id)) {
        reselectId=p.id;
        $("#resume-file").click();
      } else await resumeFile(p,uploadFiles.get(p.id));
    } else {
      await api("/api/projects/"+p.id+"/"+b.dataset.transfer,{method:"POST"});
      if (b.dataset.transfer==="cancel") uploadFiles.delete(p.id);
    }
    await sync();
    if ($("#modal").open && !currentClip) openProject(projects.find(x=>x.id===p.id));
  } catch(e){toast(e.message)} finally {b.disabled=false;}
});
function setJob(msg, progress, actions="") {
  notice = msg;
  const container = $("#job");
  if (!container) return;
  if (!msg) {
    if (vfxInstance) {
      vfxInstance.destroy();
      vfxInstance = null;
    }
    container.innerHTML = "";
    return;
  }
  const vfx = getVFX();
  if (vfx) {
    vfx.update({
      id: "live-job",
      title: msg,
      stage: msg,
      progress: progress,
      actions: actions
    });
  }
}
function activeJobCard(p) {
  const transfer = p.stage === "Importing video" ? p.transfer : null;
  const details = [];
  let percent = p.progress || 0;
  if (p.stage === "Importing video" && !transfer?.total && !transfer?.count) percent = null;
  if (transfer) {
    const mb = bytes => (bytes / 1048576).toFixed(1) + " MB";
    if (transfer.count) {
      details.push(transfer.sections + "/" + transfer.count + " sections");
      percent = 100 * transfer.sections / transfer.count;
    }
    if (transfer.received > 0) details.push(mb(transfer.received) + (transfer.total ? " / " + (transfer.estimated ? "~" : "") + mb(transfer.total) : ""));
    if (transfer.total) percent = Math.min(99, 100 * (transfer.received || 0) / transfer.total);
    if (transfer.speed > 0) details.push(mb(transfer.speed) + "/s");
    if (Number.isFinite(transfer.eta) && transfer.eta > 0) details.push("~" + clock(Math.ceil(transfer.eta)) + " left in download");
  }
  if (p.uploadSize && ["uploading","paused"].includes(p.status)) details.push(Math.round(100*p.received/p.uploadSize)+"%");
  const review = p.clips?.length
    ? '<button class="quiet" data-project="'+esc(p.id)+'">Review ready clips ('+Number(p.clips.length)+')</button>' : "";
  const bar = '<progress max="100"' + (percent === null ? "" : ' value="'+Number(percent)+'"') + '></progress>';
  return '<div class="progress" data-active-job="'+esc(p.id)+'"><strong>'+esc(p.title||"Video")+'</strong> · '+esc(transfer?.label || p.stage)+
    (details.length ? '<p class="small">'+esc(details.join(" · "))+'</p>' : "")+bar+controls(p)+review+deadlineMarkup(p)+'</div>';
}
async function sync() {
  const sequence = ++syncSequence;
  try {
    const capabilities = await api("/api/capabilities");
    const data = await api("/api/projects");
    if (sequence < lastAppliedSync) return;
    lastAppliedSync = sequence;
    cap = capabilities;
    const listed = data.projects || [];
    let removedProjects = false;
    if (hosted) {
      const retained = new Set(listed.filter(p => !isExpired(p)).map(p => p.id));
      const removed = new Set(projects.filter(p => !retained.has(p.id)).map(p => p.id));
      if (focusedJobId && !retained.has(focusedJobId)) removed.add(focusedJobId);
      removedProjects = removed.size > 0;
      forgetProjects(removed);
    }
    projects = listed.filter(p => !isExpired(p));
    const active = projects.filter(p => ["processing","queued","paused","uploading"].includes(p.status));
    if (!focusedJobId && !pending && active.length) focusedJobId = active[0].id;
    const focused = projects.find(p => p.id === focusedJobId);
    const finished = focused && !active.includes(focused);
    if (finished) {
      const p = focused;
      const vfx = getVFX();
      if (vfx) {
        if (needsSource(p)) {
          vfx.update({ ...p, stage: sourceHelp(p), error: sourceHelp(p), actions: sourceActions(p) + deadlineMarkup(p) });
        } else {
          vfx.update({ ...p, actions: deadlineMarkup(p) });
        }
      }
    }
    if (active.length) {
      const primary = active[0];
      const vfx = getVFX();
      if (vfx) {
        vfx.update(primary);
      }
      let secContainer = $("#job-secondary-list");
      if (active.length > 1) {
        if (!secContainer) {
          $("#job").insertAdjacentHTML("beforeend", '<div id="job-secondary-list" class="stack" style="margin-top:12px;"></div>');
          secContainer = $("#job-secondary-list");
        }
        secContainer.innerHTML = active.slice(1).map(activeJobCard).join("");
      } else if (secContainer) {
        secContainer.remove();
      }
      if (!interval) interval = setInterval(sync, 2500);
    } else {
      if (interval && !finished && !pending) setJob("");
      clearInterval(interval);
      interval = null;
    }
    if (
      !["settings", "presets"].includes(location.hash.slice(1)) ||
      !document.querySelector(".presetform")
    ) {
      if (removedProjects || document.activeElement?.id !== "search") render();
    }
    refreshDeadlines();
  } catch (e) {
    if (sequence < lastAppliedSync) return;
    lastAppliedSync = sequence;
    if (interval || hosted) setJob(e.message);
    clearInterval(interval);
    interval = null;
    render();
  }
}
async function submit(file, replaceId, replacementUrl, openOnPC = false) {
  if (hosted) {
    location.assign("/");
    return;
  }
  if (pending) return;
  const input = $("#url"),
    value = replacementUrl || input.value.trim();
  if (!openOnPC && !file && !replaceId && !input.reportValidity()) return;
  clearTimeout(pasteTimer);
  pending = true;
  const button = $("#generate button");
  button.disabled = true;
  try {
    if (!replaceId) {
      const consent = $("#retention");
      consent.returnValue = "";
      const confirmed = new Promise(resolve => consent.addEventListener("close", () => resolve(consent.returnValue === "start"), {once:true}));
      consent.showModal();
      if (!await confirmed) return;
    }
    focusedJobId = null;
    lastAppliedSync = ++syncSequence;
    location.hash = "overview";
    if (openOnPC) {
      setJob("Choose a video in the Windows file picker…");
      const job = await api("/api/desktop/open",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(prefs)});
      if (job.cancelled) { setJob(""); return; }
      focusedJobId = job.id;
      await sync();
      return;
    }
    setJob(file ? "Importing " + file.name + "…" : "Opening your video link…");
    if (hosted && Date.now() - connectedAt > 10 * 60_000) engineOrigin = "";
    if (hosted && !engineOrigin) {
      setJob("Starting your private cloud studio…");
      await connectEngine();
    }
    let project;
    if (file) {
      project = await api(replaceId ? "/api/projects/"+replaceId+"/source" : "/api/uploads/start",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({name:file.name,size:file.size,modified:file.lastModified,options:prefs})});
      focusedJobId = project.id;
      if (project.reused === true) {
        await showReusedProject(project);
        return;
      }
      if (replaceId) projects = projects.map(p => p.id === replaceId ? project : p);
      const transfer = sendChunks(project,file);
      await sync();
      await transfer;
      return;
    } else {
      project = await api(replaceId ? "/api/projects/"+replaceId+"/source" : "/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(replaceId ? {url:value} : { ...prefs, url: value }),
      });
    }
    focusedJobId = project.id;
    input.value = "";
    if (project.reused === true) {
      await showReusedProject(project);
      return;
    }
    setJob(project.stage || "Queued for processing", 0);
    await sync();
  } catch (e) {
    const original = replaceId && byId(replaceId);
    setJob(e.message, null, needsSource(original) ? sourceActions(original) : "");
  } finally {
    pending = false;
    button.disabled = false;
    $("#file").value = "";
  }
}
async function showReusedProject(project) {
  await sync();
  const existing = byId(project.id);
  if (existing) {
    openProject(existing);
    toast(existing.expiresAt ? "Opened your existing project. Its download deadline stays the same." : "Opened your existing project.");
  }
}
$("#generate").onsubmit = (e) => {
  e.preventDefault();
  submit();
};
$("#url").addEventListener("paste", () => {
  clearTimeout(pasteTimer);
  pasteTimer = setTimeout(() => {
    if ($("#url").validity.valid && /^https?:\/\//i.test($("#url").value))
      submit();
  }, 550);
});
$("#url").addEventListener("keydown", () => clearTimeout(pasteTimer));
$("#file").onchange = (e) => {
  if (e.target.files[0]) submit(e.target.files[0]);
};
const resumeInput=document.createElement("input");
resumeInput.type="file";resumeInput.hidden=true;resumeInput.id="resume-file";
document.body.append(resumeInput);
resumeInput.onchange=async()=>{
  const file=resumeInput.files[0];
  try{if(file && reselectId) await resumeFile(await api("/api/projects/"+reselectId),file)}
  catch(e){toast(e.message)}finally{resumeInput.value="";reselectId=null;}
};
document.addEventListener("click", (e) => {
  const b = e.target.closest("button,a");
  if (!b) return;
  if (b.dataset.sourceFile) {
    if (pending) return toast("A transfer is already running.");
    const picker = document.createElement("input");
    picker.type = "file";
    picker.accept = $("#file").accept;
    picker.onchange = () => {
      if (!picker.files.length) return;
      if ($("#modal").open) closeDialog();
      submit(picker.files[0], b.dataset.sourceFile);
    };
    picker.click();
    return;
  }
  if (b.dataset.sourceLink) {
    const p = byId(b.dataset.sourceLink);
    if (!p) return;
    dialog("Add a source to this project", '<p class="helptext">'+esc(p.title)+'</p><form class="stack" id="replace-source"><label class="field">Video file link<input class="box" type="url" required placeholder="Paste a downloadable HTTPS link"></label><small>Use a direct video file or a Google Drive or Dropbox link with downloads enabled.</small><button class="primary">Continue processing</button></form>');
    $("#modal").dataset.projectId = p.id;
    const form = $("#replace-source");
    form.onsubmit = event => {
      event.preventDefault();
      const url = form.querySelector("input").value.trim();
      closeDialog();
      submit(null, p.id, url);
    };
    form.querySelector("input").focus();
    return;
  }
  if (b.dataset.delete) {
    const p=byId(b.dataset.delete);
    if (!p) return;
    dialog("Delete project permanently?",'<p><strong>'+esc(p.title)+'</strong> and all its generated clips, subtitles and post copy will be removed from this studio.</p><div class="row toolbar"><button class="quiet" id="keep-project">Keep project</button><button class="delete-confirm" id="confirm-delete">Delete permanently</button></div>');
    $("#modal").dataset.projectId = p.id;
    $("#keep-project").focus();
    $("#keep-project").onclick=closeDialog;
    $("#confirm-delete").onclick=async event=>{
      const button=event.currentTarget;
      button.disabled=true;
      try {
        await api("/api/projects/"+p.id+"/delete",{method:"POST"});
        projects=projects.filter(x=>x.id!==p.id);
        lastAppliedSync = ++syncSequence;
        if (focusedJobId === p.id) {
          focusedJobId = null;
          setJob("");
          await sync();
        }
        for(const key of Object.keys(edits)) if(key.startsWith(p.id+"|")) delete edits[key];
        save("viralo.edits",edits);
        closeDialog(); render(); toast("Project permanently deleted.");
      } catch(e){button.disabled=false;toast(e.message);}
    };
    return;
  }
  if (b.hasAttribute("data-guide")) guide();
  if (b.hasAttribute("data-upload")) {
    if ($("#modal").open) closeDialog();
    $("#file").click();
  }
  if (b.dataset.project) openProject(byId(b.dataset.project));
  if (b.dataset.c) {
    const p = byId(b.dataset.p);
    const c = p?.clips.find((x) => String(x.id) === b.dataset.c);
    if (c) openClip(p, c);
  }
  if (b.dataset.tool) {
    dialog(
      {
        music: "Background music",
        captions: "Auto captions",
        reframe: "Smart reframe",
      }[b.dataset.tool],
      settingsUI(),
    );
    bindSettings($("#dialogbody"));
    const name = {
      music: "music",
      captions: "captions",
      reframe: "aspectRatio",
    }[b.dataset.tool];
    $("#dialogbody")
      .querySelector('[name="' + name + '"]')
      .focus();
  }
});
$("#menubtn").onclick = () => document.body.classList.toggle("menu");
$("#shade").onclick = () => document.body.classList.remove("menu");
window.addEventListener("hashchange", render);
attach();
$("#art").innerHTML = filmArt();
render();
if (hosted) {
  $(".device").innerHTML = "<i></i> Previous cloud projects";
  $("#import-help").textContent = "Review existing exports here. New clips are made in the Windows studio.";
  $("#generate").hidden = true;
  document.querySelector(".hero .support").innerHTML = '<a class="primary" href="/">Get the Windows studio</a>';
} else {
  $(".device").innerHTML = "<i></i> Local studio";
  const openLocal = $("#open-pc");
  openLocal.hidden = false;
  openLocal.title = "Read the original file directly. Recommended for multi-hour recordings.";
  openLocal.onclick = () => submit(null, null, null, true);
  $("#import-help").textContent = "Paste a video link to make clips on this PC. If Groq is configured, it can transcribe audio and help edit the reels.";
  $("#retention-description").textContent = "The hour starts when your import begins, including editing time. Save your finished clips before the deadline. Viralo removes expired project files while the engine runs, or the next time you start it. Any videos you downloaded and your original files stay on your PC.";
}
{
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshDeadlines(); });
  window.addEventListener("focus", refreshDeadlines);
  document.addEventListener("click", event => {
    const projectId = event.target.closest("[data-project-id]")?.dataset.projectId;
    if (projectId && isExpired(projects.find(p => p.id === projectId))) {
      event.preventDefault();
      event.stopImmediatePropagation();
      refreshDeadlines();
    }
  }, true);
  refreshDeadlines();
}
if (!hosted || readWorkspace()) sync();

function readWorkspace() {
  try { return localStorage.getItem(workspaceStorage); } catch { return null; }
}

