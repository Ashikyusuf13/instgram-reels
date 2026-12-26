/**
 * PIN-protected endpoint that triggers GitHub Actions workflows from mobile:
 * - action="approve"  -> dispatches publish_reel.yml
 * - action="edit"     -> dispatches daily_draft.yml with edit_instruction / only_stage
 * - action="generate" -> dispatches daily_draft.yml with optional custom topic
 */
export default async function handler(req, res) {
  if (req.method !== "POST") {
    return res.status(405).json({ error: "Method not allowed" });
  }

  const requiredPin = (process.env.DASHBOARD_PIN || "").trim();
  if (!requiredPin) {
    return res.status(500).json({
      error: "DASHBOARD_PIN is not set in Vercel Environment Variables. Set it before triggering actions.",
    });
  }

  const providedPin = String(req.headers["x-dashboard-pin"] || "").trim();
  if (providedPin !== requiredPin) {
    return res.status(401).json({ error: "Invalid dashboard PIN." });
  }

  const token = (process.env.GITHUB_TOKEN || "").trim();
  const repo = (process.env.GITHUB_REPO || "Ashikyusuf13/instgram-reels").trim();
  const ref = (process.env.GITHUB_REF || "master").trim();
  if (!token) {
    return res.status(500).json({
      error: "GITHUB_TOKEN is not set in Vercel Environment Variables.",
    });
  }

  const body = typeof req.body === "string" ? JSON.parse(req.body || "{}") : req.body || {};
  const action = String(body.action || "").trim();
  const date = String(body.date || "").trim();

  let workflowFile = "";
  let inputs = {};

  if (action === "approve") {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      return res.status(400).json({ error: "Valid date (YYYY-MM-DD) is required to approve." });
    }
    workflowFile = "publish_reel.yml";
    inputs = { date, approve: "true" };
  } else if (action === "edit") {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      return res.status(400).json({ error: "Valid date (YYYY-MM-DD) is required to edit." });
    }
    workflowFile = "daily_draft.yml";
    inputs = {
      date,
      edit_instruction: String(body.instruction || "").slice(0, 500),
      only_stage: String(body.only_stage || ""),
      voice: String(body.voice || ""),
    };
  } else if (action === "generate") {
    workflowFile = "daily_draft.yml";
    inputs = {
      topic: String(body.topic || "").slice(0, 240),
      voice: String(body.voice || ""),
    };
    if (/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      inputs.date = date;
    }
  } else {
    return res.status(400).json({ error: `Unsupported action: ${action}` });
  }

  const dispatchUrl = `https://api.github.com/repos/${repo}/actions/workflows/${workflowFile}/dispatches`;
  const ghRes = await fetch(dispatchUrl, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
      "Content-Type": "application/json",
      "User-Agent": "instagram-reels-dashboard",
    },
    body: JSON.stringify({ ref, inputs }),
  });

  if (!ghRes.ok) {
    const errText = await ghRes.text();
    return res.status(ghRes.status).json({
      error: "GitHub Actions dispatch failed",
      details: errText,
    });
  }

  return res.status(200).json({
    ok: true,
    action,
    workflow: workflowFile,
    actions_url: `https://github.com/${repo}/actions`,
    message:
      action === "approve"
        ? `Publish started for ${date}. Your Reel will go live in ~1 minute.`
        : `Cloud workflow started (${workflowFile}). Refresh in ~2 minutes to see the updated preview.`,
  });
}
