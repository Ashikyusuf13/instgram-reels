const PIN_KEY = "reels_dashboard_pin";

const els = {
  brandName: document.getElementById("brand-name"),
  peakPill: document.getElementById("peak-pill"),
  cloudPill: document.getElementById("cloud-pill"),
  actionsLink: document.getElementById("actions-link"),
  pinInput: document.getElementById("pin-input"),
  savePinBtn: document.getElementById("save-pin-btn"),
  refreshBtn: document.getElementById("refresh-btn"),
  openNewBtn: document.getElementById("open-new-btn"),
  postsContainer: document.getElementById("posts-container"),
  toast: document.getElementById("toast"),
  editModal: document.getElementById("edit-modal"),
  editModalTitle: document.getElementById("edit-modal-title"),
  closeEditBtn: document.getElementById("close-edit-btn"),
  editForm: document.getElementById("edit-form"),
  editDate: document.getElementById("edit-date"),
  editInstruction: document.getElementById("edit-instruction"),
  editStage: document.getElementById("edit-stage"),
  editVoice: document.getElementById("edit-voice"),
  newModal: document.getElementById("new-modal"),
  closeNewBtn: document.getElementById("close-new-btn"),
  newForm: document.getElementById("new-form"),
  newTopic: document.getElementById("new-topic"),
  newDate: document.getElementById("new-date"),
  newVoice: document.getElementById("new-voice"),
};

function showToast(message, isError = false) {
  els.toast.textContent = message;
  els.toast.classList.remove("hidden", "error");
  if (isError) els.toast.classList.add("error");
}

function getPin() {
  return (els.pinInput.value || localStorage.getItem(PIN_KEY) || "").trim();
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function triggerAction(payload) {
  const pin = getPin();
  if (!pin) {
    showToast("Enter and save your Dashboard PIN first.", true);
    els.pinInput.focus();
    return null;
  }
  showToast("Sending job to GitHub Actions cloud…");
  const resp = await fetch("/api/trigger", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Dashboard-Pin": pin,
    },
    body: JSON.stringify(payload),
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    showToast(data.error || `Request failed (${resp.status})`, true);
    return null;
  }
  showToast(data.message || "Cloud workflow started.");
  return data;
}

function renderPosts(data) {
  els.brandName.textContent = data.brand_name || "Instagram Reels Studio";
  const peak = data.peak_times || {};
  const topSlots = Array.isArray(peak.top_slots) ? peak.top_slots.join(", ") : peak.recommended_slot || "12:30";
  els.peakPill.textContent = `Peak: ${peak.recommended_slot || "12:30"} IST (${topSlots})`;

  const posts = Array.isArray(data.posts) ? data.posts : [];
  if (!posts.length) {
    els.postsContainer.innerHTML = `<div class="empty-state">No drafts yet. Tap <strong>+ New Reel</strong> to generate your first post in the cloud!</div>`;
    return;
  }

  els.postsContainer.innerHTML = posts
    .map((p) => {
      const isPublished = p.status === "published";
      const badgeClass = isPublished ? "status-published" : "status-draft";
      const v = p.validation || {};
      const mediaHtml = p.video_url
        ? `<video controls playsinline preload="metadata" poster="${escapeHtml(p.cover_url || "")}" src="${escapeHtml(p.video_url)}"></video>`
        : p.cover_url
          ? `<img src="${escapeHtml(p.cover_url)}" alt="${escapeHtml(p.topic)}" />`
          : `<div class="media-placeholder">Video stored locally or in GitHub Actions Artifacts.<br/>Add <strong>BLOB_READ_WRITE_TOKEN</strong> (Vercel Blob) or <strong>R2_*</strong> to stream previews directly on mobile.</div>`;

      const actionHtml = isPublished
        ? p.permalink
          ? `<a class="btn btn-primary" href="${escapeHtml(p.permalink)}" target="_blank" rel="noreferrer">Open Live Reel ↗</a>`
          : `<button class="btn btn-ghost" disabled>Published</button>`
        : `<button class="btn btn-success" data-approve="${escapeHtml(p.date)}">Approve &amp; Post</button>
           <button class="btn btn-ghost" data-edit="${escapeHtml(p.date)}" data-topic="${escapeHtml(p.topic)}">Edit / Rebuild</button>`;

      return `
        <article class="post-card">
          <div class="media-wrap">
            ${mediaHtml}
            <span class="status-badge ${badgeClass}">${escapeHtml(p.status || "draft")}</span>
          </div>
          <div class="card-body">
            <div class="card-meta">
              <span>${escapeHtml(p.date)}</span>
              <span>Best: ${escapeHtml(p.recommended_post_time || "12:30")} IST</span>
            </div>
            <h3 class="topic">${escapeHtml(p.topic)}</h3>
            <div class="caption-box">${escapeHtml(p.caption || "")}</div>
            <div class="card-specs">
              ${v.resolution ? `<span class="spec-chip">${escapeHtml(v.resolution)}</span>` : ""}
              ${v.duration_sec ? `<span class="spec-chip">${escapeHtml(v.duration_sec)}s</span>` : ""}
              ${v.size_mb ? `<span class="spec-chip">${escapeHtml(v.size_mb)} MB</span>` : ""}
              ${v.ok ? `<span class="spec-chip">IG Valid ✓</span>` : ""}
            </div>
            <div class="card-actions">${actionHtml}</div>
          </div>
        </article>
      `;
    })
    .join("");

  els.postsContainer.querySelectorAll("[data-approve]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const date = btn.getAttribute("data-approve");
      if (!window.confirm(`Publish Reel ${date} LIVE to Instagram now?`)) return;
      btn.disabled = true;
      await triggerAction({ action: "approve", date });
      btn.disabled = false;
    });
  });

  els.postsContainer.querySelectorAll("[data-edit]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const date = btn.getAttribute("data-edit");
      const topic = btn.getAttribute("data-topic") || date;
      els.editDate.value = date;
      els.editModalTitle.textContent = `Edit ${date} — ${topic}`;
      els.editInstruction.value = "";
      els.editStage.value = "";
      els.editVoice.value = "";
      els.editModal.classList.remove("hidden");
    });
  });
}

async function loadHealth() {
  try {
    const resp = await fetch("/api/health");
    if (!resp.ok) throw new Error("offline");
    const data = await resp.json();
    const cfg = data.configured || {};
    if (data.actions_url) els.actionsLink.href = data.actions_url;
    els.cloudPill.textContent =
      cfg.github_token && cfg.dashboard_pin
        ? "Cloud: Ready ✓"
        : "Cloud: Set Vercel env vars";
  } catch {
    els.cloudPill.textContent = "Cloud: Static mode";
  }
}

async function loadPosts() {
  try {
    const resp = await fetch("/api/posts");
    if (resp.ok) {
      renderPosts(await resp.json());
      return;
    }
  } catch {
    // Fall back to static file below
  }
  try {
    const fallback = await fetch("/data/posts.json");
    renderPosts(await fallback.json());
  } catch {
    els.postsContainer.innerHTML = `<div class="empty-state">Could not load drafts manifest.</div>`;
  }
}

els.pinInput.value = localStorage.getItem(PIN_KEY) || "";
els.savePinBtn.addEventListener("click", () => {
  const val = els.pinInput.value.trim();
  localStorage.setItem(PIN_KEY, val);
  showToast(val ? "PIN saved on this device." : "PIN cleared.");
});
els.refreshBtn.addEventListener("click", () => {
  loadHealth();
  loadPosts();
});
els.openNewBtn.addEventListener("click", () => els.newModal.classList.remove("hidden"));
els.closeEditBtn.addEventListener("click", () => els.editModal.classList.add("hidden"));
els.closeNewBtn.addEventListener("click", () => els.newModal.classList.add("hidden"));

els.editForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.editModal.classList.add("hidden");
  await triggerAction({
    action: "edit",
    date: els.editDate.value,
    instruction: els.editInstruction.value.trim(),
    only_stage: els.editStage.value,
    voice: els.editVoice.value,
  });
});

els.newForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  els.newModal.classList.add("hidden");
  await triggerAction({
    action: "generate",
    topic: els.newTopic.value.trim(),
    date: els.newDate.value,
    voice: els.newVoice.value,
  });
});

loadHealth();
loadPosts();
