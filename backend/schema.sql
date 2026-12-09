CREATE TABLE packs (
  code TEXT PRIMARY KEY,
  pack_name TEXT NOT NULL,
  username TEXT NOT NULL,
  addons TEXT NOT NULL, -- JSON array of {"id": number, "name": string}
  created_at TEXT NOT NULL
);
