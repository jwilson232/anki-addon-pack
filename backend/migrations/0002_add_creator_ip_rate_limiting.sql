-- Tracks the creating IP so handleCreate can rate-limit pack creation.
-- Never exposed via GET/list - only used server-side for the count check.
ALTER TABLE packs ADD COLUMN creator_ip TEXT;
CREATE INDEX idx_packs_creator_ip_created_at ON packs (creator_ip, created_at);
