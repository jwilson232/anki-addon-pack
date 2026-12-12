// anki-addon-pack backend worker.
//
// Packs are immutable, anonymous snapshots: POST creates one, GET reads
// one. There is no update or delete route on purpose - a new pack is a
// new code, so a leaked/shared code can never be used to tamper with
// anyone else's data.

const CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"; // no 0/O/1/I/L
const CODE_LENGTH = 10;
// Not a secret - the add-on's own source sends this. Just filters out
// generic bots/scrapers hitting the endpoint blind; doesn't stop anyone
// who deliberately reads the source and replicates it.
const REQUIRED_USER_AGENT = "anki-addon-pack";
const MAX_ADDONS = 300;
const MAX_NAME_LENGTH = 100;
const MAX_ADDON_NAME_LENGTH = 200;
const MAX_LIST_RESULTS = 100;
const MAX_CREATES_PER_IP_PER_DAY = 20;

function corsHeaders() {
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
  };
}

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...corsHeaders() },
  });
}

function generateCode() {
  const bytes = new Uint8Array(CODE_LENGTH);
  crypto.getRandomValues(bytes);
  let code = "";
  for (let i = 0; i < CODE_LENGTH; i++) {
    code += CODE_ALPHABET[bytes[i] % CODE_ALPHABET.length];
  }
  return code;
}

function validatePack(body) {
  if (typeof body !== "object" || body === null) {
    return "body must be a JSON object";
  }
  const { pack_name, addons } = body;

  if (typeof pack_name !== "string" || pack_name.length < 1 || pack_name.length > MAX_NAME_LENGTH) {
    return `pack_name must be a string of 1-${MAX_NAME_LENGTH} characters`;
  }
  if (!Array.isArray(addons) || addons.length < 1 || addons.length > MAX_ADDONS) {
    return `addons must be an array of 1-${MAX_ADDONS} items`;
  }
  for (const addon of addons) {
    if (
      typeof addon !== "object" ||
      addon === null ||
      !Number.isInteger(addon.id) ||
      addon.id <= 0 ||
      typeof addon.name !== "string" ||
      addon.name.length < 1 ||
      addon.name.length > MAX_ADDON_NAME_LENGTH
    ) {
      return "each addon must be {id: positive integer, name: string}";
    }
  }
  return null;
}

async function isRateLimited(env, ip) {
  if (!ip) {
    // No CF-Connecting-IP header means this isn't really coming through
    // Cloudflare's edge - fail closed rather than let it bypass the limit.
    return true;
  }
  const since = new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString();
  const row = await env.DB.prepare(
    "SELECT COUNT(*) as count FROM packs WHERE creator_ip = ? AND created_at > ?"
  )
    .bind(ip, since)
    .first();
  return (row?.count ?? 0) >= MAX_CREATES_PER_IP_PER_DAY;
}

async function handleCreate(request, env) {
  let body;
  try {
    body = await request.json();
  } catch {
    return jsonResponse({ error: "invalid JSON body" }, 400);
  }

  const error = validatePack(body);
  if (error) {
    return jsonResponse({ error }, 400);
  }

  const ip = request.headers.get("CF-Connecting-IP") || "";
  if (await isRateLimited(env, ip)) {
    return jsonResponse({ error: "rate limit exceeded, try again later" }, 429);
  }

  const { pack_name, addons } = body;
  const createdAt = new Date().toISOString();

  // Retry on the astronomically unlikely chance of a code collision.
  for (let attempt = 0; attempt < 5; attempt++) {
    const code = generateCode();
    try {
      await env.DB.prepare(
        "INSERT INTO packs (code, pack_name, addons, created_at, creator_ip) VALUES (?, ?, ?, ?, ?)"
      )
        .bind(code, pack_name, JSON.stringify(addons), createdAt, ip)
        .run();
      return jsonResponse({ code, pack_name, addons, created_at: createdAt }, 201);
    } catch (err) {
      if (!String(err).includes("UNIQUE")) {
        return jsonResponse({ error: "failed to save pack" }, 500);
      }
      // collision - loop and try another code
    }
  }
  return jsonResponse({ error: "failed to generate a unique code, try again" }, 500);
}

function isValidCode(code) {
  if (code.length !== CODE_LENGTH) {
    return false;
  }
  for (const ch of code) {
    if (!CODE_ALPHABET.includes(ch)) {
      return false;
    }
  }
  return true;
}

async function handleGet(code, env) {
  if (!isValidCode(code)) {
    return jsonResponse({ error: "pack not found" }, 404);
  }

  const row = await env.DB.prepare(
    "SELECT code, pack_name, addons, created_at FROM packs WHERE code = ?"
  )
    .bind(code)
    .first();

  if (!row) {
    return jsonResponse({ error: "pack not found" }, 404);
  }

  return jsonResponse({
    code: row.code,
    pack_name: row.pack_name,
    addons: JSON.parse(row.addons),
    created_at: row.created_at,
  });
}

async function handleListAll(env) {
  const { results } = await env.DB.prepare(
    "SELECT code, pack_name, addons, created_at FROM packs ORDER BY created_at DESC LIMIT ?"
  )
    .bind(MAX_LIST_RESULTS)
    .all();

  return jsonResponse({
    packs: results.map((row) => ({
      code: row.code,
      pack_name: row.pack_name,
      addon_count: JSON.parse(row.addons).length,
      created_at: row.created_at,
    })),
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, { headers: corsHeaders() });
    }

    // Reads are public - a pack's contents aren't sensitive, and a
    // website needs to fetch these from a plain browser.
    if (request.method === "GET" && url.pathname === "/packs") {
      return handleListAll(env);
    }

    const getMatch = url.pathname.match(/^\/packs\/([A-Z0-9]+)$/i);
    if (request.method === "GET" && getMatch) {
      return handleGet(getMatch[1].toUpperCase(), env);
    }

    // Writes are Anki-client-only, to filter generic bots/scrapers.
    if (request.headers.get("User-Agent") !== REQUIRED_USER_AGENT) {
      return jsonResponse({ error: "not found" }, 404);
    }

    if (request.method === "POST" && url.pathname === "/packs") {
      return handleCreate(request, env);
    }

    return jsonResponse({ error: "not found" }, 404);
  },
};
