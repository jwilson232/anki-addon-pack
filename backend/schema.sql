CREATE TABLE packs (
  code TEXT PRIMARY KEY,
  pack_name TEXT NOT NULL,
  addons TEXT NOT NULL, -- JSON array of {"id": number, "name": string}
  created_at TEXT NOT NULL,
  creator_ip TEXT -- used server-side only, for rate limiting; never returned to clients
);
CREATE INDEX idx_packs_creator_ip_created_at ON packs (creator_ip, created_at);
