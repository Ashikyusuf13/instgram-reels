import { readFile } from "node:fs/promises";
import path from "node:path";

/**
 * Fetches latest posts manifest from GitHub repo (so mobile always sees
 * fresh cloud drafts immediately), falling back to bundled public/data/posts.json.
 */
export default async function handler(req, res) {
  if (req.method !== "GET") {
    return res.status(405).json({ error: "Method not allowed" });
  }

  const repo = process.env.GITHUB_REPO || "Ashikyusuf13/instgram-reels";
  const ref = process.env.GITHUB_REF || "master";
  const token = process.env.GITHUB_TOKEN || "";

  if (token) {
    try {
      const url = `https://api.github.com/repos/${repo}/contents/web/public/data/posts.json?ref=${encodeURIComponent(ref)}`;
      const ghRes = await fetch(url, {
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "application/vnd.github.raw+json",
          "User-Agent": "instagram-reels-dashboard",
        },
      });
      if (ghRes.ok) {
        const liveData = await ghRes.json();
        return res.status(200).json({ ...liveData, _source: "github_live" });
      }
    } catch {
      // Fall back to static bundled manifest below
    }
  }

  try {
    const filePath = path.join(process.cwd(), "public", "data", "posts.json");
    const raw = await readFile(filePath, "utf-8");
    const bundled = JSON.parse(raw);
    return res.status(200).json({ ...bundled, _source: "bundled" });
  } catch (err) {
    return res.status(500).json({ error: "Could not load posts manifest", details: String(err) });
  }
}
