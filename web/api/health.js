/**
 * Health check showing which Vercel dashboard integrations are configured
 * (never exposes secret values).
 */
export default function handler(req, res) {
  if (req.method !== "GET") {
    return res.status(405).json({ error: "Method not allowed" });
  }
  const repo = process.env.GITHUB_REPO || "Ashikyusuf13/instgram-reels";
  const ref = process.env.GITHUB_REF || "master";
  return res.status(200).json({
    ok: true,
    repo,
    ref,
    actions_url: `https://github.com/${repo}/actions`,
    configured: {
      github_token: Boolean(process.env.GITHUB_TOKEN),
      dashboard_pin: Boolean(process.env.DASHBOARD_PIN),
      blob_storage: Boolean(process.env.BLOB_READ_WRITE_TOKEN),
    },
  });
}
