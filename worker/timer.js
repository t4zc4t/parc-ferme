// starts update.yml every 10 min (cron trigger set in cloudflare)
// GH_TOKEN: fine-grained, this repo only, actions read/write
//
// also fetches team radio clips for radio.yml, because F1's server turns away GitHub's
// runners. Only this repo's radio workflow can use it: the request carries the short-lived
// token GitHub signs for that run, and only F1 team radio files are fetched, nothing else

const DISPATCH = "https://api.github.com/repos/t4zc4t/parc-ferme/actions/workflows/update.yml/dispatches";
const ISSUER = "https://token.actions.githubusercontent.com";
const AUDIENCE = "parc-ferme-radio";
const WORKFLOW = "t4zc4t/parc-ferme/.github/workflows/radio.yml@refs/heads/main";
const CLIP = /^\/static\/\d{4}\/[^?#]+\/TeamRadio\/[A-Za-z0-9_]+\.mp3$/;

let keys = null;

function b64url(s) {
  s = s.replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(s + "===".slice((s.length + 3) % 4)), c => c.charCodeAt(0));
}

async function signedByGitHub(token) {
  const parts = (token || "").split(".");
  if (parts.length !== 3) return false;
  const head = JSON.parse(new TextDecoder().decode(b64url(parts[0])));
  const claims = JSON.parse(new TextDecoder().decode(b64url(parts[1])));
  if (head.alg !== "RS256") return false;
  if (!keys || !keys.find(k => k.kid === head.kid)) {
    keys = (await (await fetch(ISSUER + "/.well-known/jwks")).json()).keys;
  }
  const jwk = keys.find(k => k.kid === head.kid);
  if (!jwk) return false;
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const ok = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64url(parts[2]),
    new TextEncoder().encode(parts[0] + "." + parts[1]));
  const now = Date.now() / 1000;
  return ok && claims.iss === ISSUER && claims.aud === AUDIENCE && claims.exp > now && claims.nbf <= now + 60
    && claims.repository === "t4zc4t/parc-ferme" && claims.workflow_ref === WORKFLOW;
}

export default {
  async scheduled(event, env, ctx) {
    const res = await fetch(DISPATCH, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "parc-ferme-timer",
      },
      body: JSON.stringify({ ref: "main", inputs: { force: false } }),
    });
    if (res.status !== 204) {
      throw new Error(`github said ${res.status}: ${(await res.text()).slice(0, 200)}`);
    }
  },

  async fetch(request) {
    const url = new URL(request.url);
    const clip = url.searchParams.get("path") || "";
    if (request.method !== "GET" || url.pathname !== "/radio" || !CLIP.test(clip)) {
      return new Response("Not found", { status: 404 });
    }
    const token = (request.headers.get("Authorization") || "").replace(/^Bearer /, "");
    // a mangled token is a plain no, not a crash
    if (!(await signedByGitHub(token).catch(() => false))) {
      return new Response("Not allowed", { status: 403 });
    }
    const res = await fetch("https://livetiming.formula1.com" + clip);
    return new Response(res.body, {
      status: res.status,
      headers: { "Content-Type": "audio/mpeg", "Cache-Control": "no-store" },
    });
  },
};
