-- Only test data exists so far - reset rather than migrate in place.
-- Rolling back owner_hash/owner_token: packs are fully anonymous.
DROP TABLE packs;
DROP TABLE owners;

CREATE TABLE packs (
  code TEXT PRIMARY KEY,
  pack_name TEXT NOT NULL,
  addons TEXT NOT NULL,
  created_at TEXT NOT NULL
);
