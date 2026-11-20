// VIRALO STUDIO — ULTRA-PREMIUM CINEMATIC VFX LOADING & PROCESSING ENGINE
// 60 FPS GPU-composited transforms, stage-aware VFX, persistent state across polling.

const STAGES = {
  CONNECTING: "connecting",
  TRANSFERRING: "transferring",
  ANALYZING: "analyzing",
  HIGHLIGHTS: "highlights",
  RENDERING: "rendering",
  COMPLETED: "completed",
  PAUSED: "paused",
  FAILED: "failed"
};

export class ViraloVFX {
  constructor(container) {
    this.container = container;
    this.currentJobId = null;
    this.currentStage = null;
    this.interpolatedProgress = 0;
    this.targetProgress = 0;
    this.rafId = null;
    this.isPaused = false;
    this.isReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.mounted = false;
    this.initVisibilityListener();
  }

  initVisibilityListener() {
    document.addEventListener("visibilitychange", () => {
      const card = this.container.querySelector(".vfx-card");
      if (!card) return;
      if (document.hidden) {
        card.classList.add("vfx-tab-hidden");
      } else {
        card.classList.remove("vfx-tab-hidden");
      }
    });
  }

  detectStage(job) {
    if (!job) return STAGES.CONNECTING;
    if (job.status === "paused") return STAGES.PAUSED;
    if (job.status === "failed") return STAGES.FAILED;
    if (job.status === "completed") return STAGES.COMPLETED;

    const stage = String(job.stage || job.status || "").toLowerCase();
    const label = String(job.transfer?.label || "").toLowerCase();

    if (label.includes("connect") || stage.includes("queued") || stage.includes("opening") || stage.includes("starting")) {
      return STAGES.CONNECTING;
    }
    if (job.uploadSize || stage.includes("upload") || stage.includes("import") || label.includes("download") || label.includes("stream")) {
      return STAGES.TRANSFERRING;
    }
    if (stage.includes("analyz") || stage.includes("speech") || stage.includes("transcrib") || stage.includes("scanning")) {
      return STAGES.ANALYZING;
    }
    if (stage.includes("highlight") || stage.includes("selecting") || stage.includes("finding") || stage.includes("moment")) {
      return STAGES.HIGHLIGHTS;
    }
    if (stage.includes("render") || stage.includes("edit") || stage.includes("timeline") || stage.includes("mixing") || stage.includes("export")) {
      return STAGES.RENDERING;
    }
    return STAGES.ANALYZING;
  }

  getStageMeta(stageKey, job) {
    const transfer = job?.transfer;
    switch (stageKey) {
      case STAGES.CONNECTING:
        return {
          title: "INITIALIZING NEURAL LINK",
          subtitle: job?.stage || "Handshaking with media stream & allocating sandbox...",
          icon: "radar",
          badge: "NEURAL HANDSHAKE",
          stepIndex: 0
        };
      case STAGES.TRANSFERRING:
        return {
          title: job?.uploadSize ? "INGESTING LOCAL MEDIA" : "STREAMING SOURCE MEDIA",
          subtitle: transfer?.label || job?.stage || "Transferring video frames into high-speed buffer...",
          icon: "upload",
          badge: job?.uploadSize ? "UPLOAD ACTIVE" : "STREAM INGEST",
          stepIndex: 1
        };
      case STAGES.ANALYZING:
        return {
          title: "AI NEURAL VIDEO SCAN",
          subtitle: job?.stage || "Scanning audio transients, speech boundaries & scene kinetics...",
          icon: "activity",
          badge: "ANALYSIS V3",
          stepIndex: 2
        };
      case STAGES.HIGHLIGHTS:
        return {
          title: "EXTRACTING VIRAL HIGHLIGHTS",
          subtitle: job?.stage || "Scoring dramatic retention, dialogue punches & hook segments...",
          icon: "sparkle",
          badge: "SELECTION MATRIX",
          stepIndex: 3
        };
      case STAGES.RENDERING:
        return {
          title: "CINEMATIC MASTER RENDER",
          subtitle: job?.stage || "Synthesizing dynamic captions, audio ducking & camera zooms...",
          icon: "film",
          badge: "GPU SYNTHESIS",
          stepIndex: 4
        };
      case STAGES.COMPLETED:
        return {
          title: "REELS READY FOR EXPORT",
          subtitle: "All cinematic clips synthesized and rendered in master resolution.",
          icon: "check",
          badge: "COMPLETE",
          stepIndex: 4
        };
      case STAGES.PAUSED:
        return {
          title: "PROCESSING PAUSED",
          subtitle: "State preserved. Click Resume to continue from current chunk.",
          icon: "pause",
          badge: "PAUSED",
          stepIndex: 1
        };
      case STAGES.FAILED:
        return {
          title: "PROCESSING INTERRUPTED",
          subtitle: job?.error || "An issue occurred during video processing.",
          icon: "alert",
          badge: "ERROR",
          stepIndex: 0
        };
      default:
        return {
          title: "PROCESSING VIDEO",
          subtitle: job?.stage || "Working...",
          icon: "sparkle",
          badge: "PROCESSING",
          stepIndex: 2
        };
    }
  }

  formatBytes(bytes) {
    if (!bytes || !Number.isFinite(bytes) || bytes <= 0) return "0 MB";
    const mb = bytes / (1024 * 1024);
    if (mb < 1000) return mb.toFixed(1) + " MB";
    return (mb / 1024).toFixed(2) + " GB";
  }

  formatSpeed(bytesPerSec) {
    if (!bytesPerSec || bytesPerSec <= 0) return null;
    return this.formatBytes(bytesPerSec) + "/s";
  }

  formatETA(seconds) {
    if (!seconds || !Number.isFinite(seconds) || seconds <= 0) return null;
    const s = Math.ceil(seconds);
    if (s < 60) return `~${s}s left`;
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `~${m}m ${rem}s left`;
  }

  renderTemplate(job) {
    const stage = this.detectStage(job);
    const meta = this.getStageMeta(stage, job);
    const title = job.title || "Cinematic Project";
    const jobId = job.id || "current";

    return `
      <div class="vfx-card stage-${stage}" data-vfx-job="${this.escapeHtml(jobId)}" role="region" aria-label="Processing video">
        <div class="vfx-backdrop-glow"></div>
        <div class="vfx-cyber-grid"></div>
        <div class="vfx-scanline"></div>

        <!-- Header Bar -->
        <div class="vfx-header">
          <div class="vfx-title-group">
            <span class="vfx-badge">
              <span class="vfx-badge-dot"></span>
              <span class="vfx-badge-text">${meta.badge}</span>
            </span>
            <h3 class="vfx-project-name" title="${this.escapeHtml(title)}">${this.escapeHtml(title)}</h3>
          </div>
          <div class="vfx-actions-slot">
            ${this.renderControls(job)}
          </div>
        </div>

        <!-- Central Cinematic Composition -->
        <div class="vfx-stage-viewport">
          <!-- 3D Holographic Film Reel & Orbital Particles -->
          <div class="vfx-reel-module">
            <div class="vfx-hologram-cone"></div>
            <div class="vfx-reel-rig">
              <svg class="vfx-reel-svg" viewBox="0 0 200 200" aria-hidden="true">
                <defs>
                  <radialGradient id="vfxCoreGlow" cx="50%" cy="50%" r="50%">
                    <stop offset="0%" stop-color="#e9d5ff" stop-opacity="1" />
                    <stop offset="45%" stop-color="#a855f7" stop-opacity="0.8" />
                    <stop offset="75%" stop-color="#6366f1" stop-opacity="0.3" />
                    <stop offset="100%" stop-color="#000000" stop-opacity="0" />
                  </radialGradient>
                  <linearGradient id="vfxRimGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stop-color="#c084fc" />
                    <stop offset="50%" stop-color="#ec4899" />
                    <stop offset="100%" stop-color="#60a5fa" />
                  </linearGradient>
                </defs>

                <!-- Outer Luminous Tech Ring -->
                <circle class="vfx-ring-outer" cx="100" cy="100" r="92" stroke="url(#vfxRimGrad)" stroke-width="1.8" fill="none" stroke-dasharray="14 8 2 8" />
                <circle class="vfx-ring-counter" cx="100" cy="100" r="82" stroke="rgba(192, 132, 252, 0.35)" stroke-width="1.2" fill="none" stroke-dasharray="6 18" />

                <!-- Sprocket Film Holes Wheel -->
                <g class="vfx-sprocket-wheel">
                  ${this.renderSprockets()}
                </g>

                <!-- Inner Spokes & Optical Blades -->
                <g class="vfx-spokes">
                  <line x1="100" y1="36" x2="100" y2="70" stroke="rgba(216, 180, 254, 0.7)" stroke-width="2.5" stroke-linecap="round" />
                  <line x1="100" y1="130" x2="100" y2="164" stroke="rgba(216, 180, 254, 0.7)" stroke-width="2.5" stroke-linecap="round" />
                  <line x1="36" y1="100" x2="70" y2="100" stroke="rgba(216, 180, 254, 0.7)" stroke-width="2.5" stroke-linecap="round" />
                  <line x1="130" y1="100" x2="164" y2="100" stroke="rgba(216, 180, 254, 0.7)" stroke-width="2.5" stroke-linecap="round" />
                  <line x1="55" y1="55" x2="79" y2="79" stroke="rgba(236, 72, 153, 0.5)" stroke-width="1.8" />
                  <line x1="145" y1="55" x2="121" y2="79" stroke="rgba(236, 72, 153, 0.5)" stroke-width="1.8" />
                  <line x1="55" y1="145" x2="79" y2="121" stroke="rgba(236, 72, 153, 0.5)" stroke-width="1.8" />
                  <line x1="145" y1="145" x2="121" y2="121" stroke="rgba(236, 72, 153, 0.5)" stroke-width="1.8" />
                </g>

                <!-- Core Reactor Glow -->
                <circle class="vfx-core-aura" cx="100" cy="100" r="32" fill="url(#vfxCoreGlow)" />
                <circle class="vfx-core-center" cx="100" cy="100" r="14" fill="#130c24" stroke="#c084fc" stroke-width="2.5" />
                <circle class="vfx-core-spark" cx="100" cy="100" r="5" fill="#f5f3ff" />
              </svg>

              <!-- Orbiting Light Pulses -->
              <div class="vfx-orbiter orb-1"></div>
              <div class="vfx-orbiter orb-2"></div>
              <div class="vfx-orbiter orb-3"></div>
            </div>

            <!-- Stage-Specific Overlays in Center -->
            <div class="vfx-stage-layer">
              ${this.renderStageVisual(stage)}
            </div>
          </div>

          <!-- Stage Info & Real-Time Waveform -->
          <div class="vfx-info-module">
            <div class="vfx-status-row">
              <span class="vfx-stage-heading">${meta.title}</span>
              <span class="vfx-percent-display" id="vfxPercent">0%</span>
            </div>
            <p class="vfx-stage-desc" id="vfxDesc">${this.escapeHtml(meta.subtitle)}</p>

            <!-- Dynamic Audio Spectrum Visualizer -->
            <div class="vfx-waveform-hud" aria-hidden="true">
              <div class="vfx-wave-bars">
                ${Array.from({ length: 24 }).map((_, i) => `<span class="vfx-wave-bar bar-${i % 8}" style="--i: ${i};"></span>`).join("")}
              </div>
              <span class="vfx-wave-label">NEURAL AUDIO SPECTRUM</span>
            </div>

            <!-- Progress Track -->
            <div class="vfx-progress-container">
              <div class="vfx-progress-track">
                <div class="vfx-progress-fill" id="vfxFill" style="width: 0%;">
                  <span class="vfx-progress-head"></span>
                </div>
                <div class="vfx-progress-sheen"></div>
              </div>
            </div>

            <!-- Real-Time Metrics HUD -->
            <div class="vfx-metrics-hud" id="vfxMetrics">
              ${this.renderMetricsHtml(job)}
            </div>
          </div>
        </div>

        <!-- 5-Step Cinematic Pipeline Conveyor -->
        <div class="vfx-pipeline" aria-hidden="true">
          ${this.renderPipelineSteps(meta.stepIndex)}
        </div>

        <!-- Completion Celebration Burst Overlay -->
        <div class="vfx-complete-overlay" id="vfxCompleteOverlay">
          <div class="vfx-burst-ring"></div>
          <div class="vfx-burst-flash"></div>
          <div class="vfx-success-badge">
            <svg class="vfx-check-svg" viewBox="0 0 48 48">
              <circle cx="24" cy="24" r="22" fill="none" stroke="#a855f7" stroke-width="2.5" />
              <path d="M14 24l7 7 14-14" fill="none" stroke="#22c55e" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <span class="vfx-success-text">SYNTHESIS COMPLETE</span>
          </div>
        </div>
      </div>
    `;
  }

  renderSprockets() {
    const sprockets = [];
    const count = 16;
    for (let i = 0; i < count; i++) {
      const angle = (i / count) * 360;
      sprockets.push(
        `<rect x="96" y="16" width="8" height="10" rx="1.5" fill="rgba(192, 132, 252, 0.45)" transform="rotate(${angle} 100 100)" />`
      );
    }
    return sprockets.join("");
  }

  renderStageVisual(stage) {
    switch (stage) {
      case STAGES.CONNECTING:
        return `
          <div class="vfx-radar-scan">
            <div class="vfx-radar-ring ring-1"></div>
            <div class="vfx-radar-ring ring-2"></div>
            <div class="vfx-radar-sweep"></div>
          </div>
        `;
      case STAGES.TRANSFERRING:
        return `
          <div class="vfx-stream-particles">
            <span class="vfx-particle p-1"></span>
            <span class="vfx-particle p-2"></span>
            <span class="vfx-particle p-3"></span>
            <span class="vfx-particle p-4"></span>
          </div>
        `;
      case STAGES.ANALYZING:
        return `
          <div class="vfx-laser-scanner">
            <div class="vfx-laser-line"></div>
            <div class="vfx-laser-glow"></div>
          </div>
        `;
      case STAGES.HIGHLIGHTS:
        return `
          <div class="vfx-frame-targets">
            <div class="vfx-target-box box-1"></div>
            <div class="vfx-target-box box-2"></div>
          </div>
        `;
      case STAGES.RENDERING:
        return `
          <div class="vfx-render-vortex">
            <div class="vfx-vortex-ring ring-a"></div>
            <div class="vfx-vortex-ring ring-b"></div>
          </div>
        `;
      default:
        return "";
    }
  }

  renderPipelineSteps(activeStepIndex) {
    const steps = [
      { key: "source", label: "Media Ingest", icon: "link" },
      { key: "stream", label: "Buffer Transfer", icon: "upload" },
      { key: "neural", label: "Scene Scan", icon: "spark" },
      { key: "director", label: "Clip Editor", icon: "sliders" },
      { key: "master", label: "Master Export", icon: "film" }
    ];

    return steps.map((step, idx) => {
      let statusClass = "step-upcoming";
      if (idx < activeStepIndex) statusClass = "step-done";
      else if (idx === activeStepIndex) statusClass = "step-active";

      return `
        <div class="vfx-pipe-step ${statusClass}">
          <div class="vfx-pipe-node">
            <span class="vfx-node-inner">
              ${idx < activeStepIndex ? "✓" : (idx + 1)}
            </span>
          </div>
          <span class="vfx-pipe-name">${step.label}</span>
          ${idx < steps.length - 1 ? '<span class="vfx-pipe-connector"></span>' : ""}
        </div>
      `;
    }).join("");
  }

  renderMetricsHtml(job) {
    const transfer = job?.transfer;
    const items = [];

    // Transfer Speed
    if (transfer?.speed > 0) {
      items.push({
        label: "RATE",
        val: this.formatSpeed(transfer.speed)
      });
    }

    // Bytes Transferred
    if (transfer?.received > 0) {
      const rec = this.formatBytes(transfer.received);
      const tot = transfer.total ? this.formatBytes(transfer.total) : null;
      items.push({
        label: "INGEST",
        val: tot ? `${rec} / ${transfer.estimated ? "~" : ""}${tot}` : rec
      });
    } else if (job.uploadSize) {
      const rec = this.formatBytes(job.received || 0);
      const tot = this.formatBytes(job.uploadSize);
      items.push({
        label: "UPLOAD",
        val: `${rec} / ${tot}`
      });
    }

    // Sections
    if (transfer?.count > 0) {
      items.push({
        label: "SECTIONS",
        val: `${transfer.sections || 0}/${transfer.count} analyzed`
      });
    }

    // ETA
    if (transfer?.eta > 0) {
      items.push({
        label: "ETA",
        val: this.formatETA(transfer.eta)
      });
    }

    // Clips ready
    if (job?.clips?.length > 0) {
      items.push({
        label: "CLIPS READY",
        val: `${job.clips.length} processed`
      });
    }

    if (!items.length) {
      items.push({ label: "PIPELINE", val: "GPU Accelerated" });
      items.push({ label: "STREAM", val: "Active" });
    }

    return items.map(item => `
      <div class="vfx-metric-item">
        <span class="vfx-metric-key">${item.label}</span>
        <strong class="vfx-metric-val">${this.escapeHtml(item.val)}</strong>
      </div>
    `).join("");
  }

  renderControls(job) {
    if (!job || !job.id) return "";
    const isPaused = job.status === "paused";
    const canControl = ["paused", "uploading"].includes(job.status) ||
      (job.status === "processing" && ["Queued", "Importing video"].includes(job.stage) && /^https?:/.test(job.source));

    let html = "";
    if (job.clips?.length) {
      html += `<button class="vfx-btn vfx-btn-review" data-project="${this.escapeHtml(job.id)}">Review Ready Clips (${job.clips.length})</button>`;
    }
    if (canControl) {
      html += `
        <button class="vfx-btn vfx-btn-action" data-transfer="${isPaused ? 'resume' : 'pause'}" data-job="${this.escapeHtml(job.id)}">
          ${isPaused ? "▶ Resume" : "⏸ Pause"}
        </button>
        <button class="vfx-btn vfx-btn-cancel" data-transfer="cancel" data-job="${this.escapeHtml(job.id)}">
          ✕ Cancel
        </button>
      `;
    }
    if (job.actions) {
      html += `<div class="vfx-extra-actions">${job.actions}</div>`;
    }
    return html;
  }

  calculatePercent(job) {
    if (!job) return 0;
    if (job.status === "completed") return 100;
    if (job.status === "failed") return 0;

    const transfer = job.stage === "Importing video" ? job.transfer : null;
    let p = job.progress != null ? Number(job.progress) : null;

    if (transfer) {
      if (transfer.count) {
        p = Math.min(99, Math.round((100 * (transfer.sections || 0)) / transfer.count));
      } else if (transfer.total && transfer.received) {
        p = Math.min(99, Math.round((100 * transfer.received) / transfer.total));
      }
    } else if (job.uploadSize && job.received) {
      p = Math.min(99, Math.round((100 * job.received) / job.uploadSize));
    }

    return p;
  }

  mount(job) {
    this.currentJobId = job.id || "current";
    this.currentStage = this.detectStage(job);
    this.targetProgress = this.calculatePercent(job) || 0;
    this.interpolatedProgress = this.targetProgress;

    this.container.innerHTML = this.renderTemplate(job);
    this.mounted = true;
    this.updateProgressDom(this.targetProgress, job);
  }

  update(job) {
    if (!this.mounted || !this.container.querySelector(`[data-vfx-job="${job.id || 'current'}"]`)) {
      this.mount(job);
      return;
    }

    const card = this.container.querySelector(".vfx-card");
    if (!card) {
      this.mount(job);
      return;
    }

    const stage = this.detectStage(job);
    const meta = this.getStageMeta(stage, job);
    const percent = this.calculatePercent(job);

    // Update Stage Classes without destroying DOM
    if (this.currentStage !== stage) {
      card.className = `vfx-card stage-${stage} ${job.status === 'paused' ? 'vfx-paused' : ''}`;
      this.currentStage = stage;

      // Update stage overlay
      const stageLayer = card.querySelector(".vfx-stage-layer");
      if (stageLayer) stageLayer.innerHTML = this.renderStageVisual(stage);

      // Update badge
      const badgeText = card.querySelector(".vfx-badge-text");
      if (badgeText) badgeText.textContent = meta.badge;

      // Update pipeline
      const pipeline = card.querySelector(".vfx-pipeline");
      if (pipeline) pipeline.innerHTML = this.renderPipelineSteps(meta.stepIndex);
    }

    if (job.status === "paused") {
      card.classList.add("vfx-paused");
    } else {
      card.classList.remove("vfx-paused");
    }

    // Update Titles and Status
    const heading = card.querySelector(".vfx-stage-heading");
    if (heading && heading.textContent !== meta.title) heading.textContent = meta.title;

    const desc = card.querySelector("#vfxDesc");
    if (desc) desc.textContent = meta.subtitle;

    // Update Controls Slot
    const actionsSlot = card.querySelector(".vfx-actions-slot");
    if (actionsSlot) {
      const controlsHtml = this.renderControls(job);
      if (actionsSlot.innerHTML !== controlsHtml) actionsSlot.innerHTML = controlsHtml;
    }

    // Update Metrics
    const metricsHud = card.querySelector("#vfxMetrics");
    if (metricsHud) {
      metricsHud.innerHTML = this.renderMetricsHtml(job);
    }

    // Update Progress Bar
    this.targetProgress = percent;
    this.updateProgressDom(percent, job);

    // Completion Trigger
    if (stage === STAGES.COMPLETED) {
      this.triggerCompleteAnimation();
    }
  }

  updateProgressDom(percent, job) {
    const card = this.container.querySelector(".vfx-card");
    if (!card) return;

    const percentEl = card.querySelector("#vfxPercent");
    const fillEl = card.querySelector("#vfxFill");

    if (percent === null || percent === undefined) {
      card.classList.add("is-indeterminate");
      if (percentEl) percentEl.textContent = "AI WORKING";
      if (fillEl) fillEl.style.width = "40%";
    } else {
      card.classList.remove("is-indeterminate");
      const val = Math.min(100, Math.max(0, Math.round(percent)));
      if (percentEl) percentEl.textContent = `${val}%`;
      if (fillEl) fillEl.style.width = `${val}%`;
    }
  }

  triggerCompleteAnimation() {
    const overlay = this.container.querySelector("#vfxCompleteOverlay");
    if (!overlay || overlay.classList.contains("is-shown")) return;
    overlay.classList.add("is-shown");
  }

  destroy() {
    if (this.rafId) cancelAnimationFrame(this.rafId);
    this.mounted = false;
    this.container.innerHTML = "";
  }

  escapeHtml(str) {
    if (str == null) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }
}
