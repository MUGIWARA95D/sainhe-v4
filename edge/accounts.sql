-- Accounts of SAINHE (23 Dec 2026). Cloudflare D1, placed in Europe. Nothing here ever goes to git, to /data or to a public log.
CREATE TABLE IF NOT EXISTS users      (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, notice TEXT NOT NULL);          -- id: random, means nothing outside
CREATE TABLE IF NOT EXISTS identities (provider TEXT NOT NULL, subject TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                                       PRIMARY KEY (provider, subject));                                               -- how someone signs in; changing the door keeps the profile
CREATE TABLE IF NOT EXISTS tickers    (ticker TEXT PRIMARY KEY, state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'ready', 'na')),
                                       reason TEXT, asked_at TEXT NOT NULL, updated_at TEXT, orphan_since TEXT, result TEXT);   -- result: JSON written by the night job
CREATE TABLE IF NOT EXISTS follows    (user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, ticker TEXT NOT NULL REFERENCES tickers(ticker) ON DELETE CASCADE,
                                       added_at TEXT NOT NULL, PRIMARY KEY (user_id, ticker));
CREATE TABLE IF NOT EXISTS adds       (user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, day TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (user_id, day));
CREATE TABLE IF NOT EXISTS settings   (user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, body TEXT NOT NULL, updated_at TEXT NOT NULL);   -- body: the guest's lists (accounts.js, settings)
CREATE INDEX IF NOT EXISTS follows_ticker ON follows (ticker);
CREATE INDEX IF NOT EXISTS identities_user ON identities (user_id);
