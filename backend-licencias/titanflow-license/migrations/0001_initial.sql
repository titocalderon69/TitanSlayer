CREATE TABLE IF NOT EXISTS licenses (
  digest TEXT PRIMARY KEY,
  status TEXT NOT NULL DEFAULT 'active',
  hwid_hash TEXT,
  expires_at TEXT,
  created_at TEXT NOT NULL,
  source TEXT NOT NULL,
  code TEXT
);
CREATE INDEX IF NOT EXISTS idx_licenses_created_at ON licenses (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_licenses_status_expires ON licenses (status, expires_at);

CREATE TABLE IF NOT EXISTS lootlabs_sessions (
  id TEXT PRIMARY KEY,
  provider TEXT NOT NULL DEFAULT 'lootlabs',
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  verified INTEGER NOT NULL DEFAULT 0,
  used INTEGER NOT NULL DEFAULT 0,
  ip TEXT,
  postback_at TEXT,
  postback_unique_id TEXT,
  postback_click_id TEXT,
  issued_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_lootlabs_ip_created ON lootlabs_sessions (ip, created_at DESC);

CREATE TABLE IF NOT EXISTS polar_checkouts (
  checkout_id TEXT PRIMARY KEY,
  order_id TEXT,
  license_digest TEXT NOT NULL,
  license_key TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  product_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS polar_events (
  event_id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS rate_limits (
  bucket_key TEXT PRIMARY KEY,
  count INTEGER NOT NULL,
  reset_at INTEGER NOT NULL
);
