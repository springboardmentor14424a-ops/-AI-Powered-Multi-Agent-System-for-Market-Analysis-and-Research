BEGIN;
CREATE TABLE IF NOT EXISTS watchlists (
    watchlist_id SERIAL PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name         VARCHAR(60) NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_watchlists_user_name UNIQUE (user_id, name)
);
CREATE INDEX IF NOT EXISTS ix_watchlists_user_id ON watchlists (user_id);

ALTER TABLE saved_stocks ADD COLUMN IF NOT EXISTS watchlist_id INTEGER REFERENCES watchlists(watchlist_id) ON DELETE CASCADE;

INSERT INTO watchlists (user_id, name)
SELECT DISTINCT s.user_id, 'My Watchlist' FROM saved_stocks s
WHERE NOT EXISTS (SELECT 1 FROM watchlists w WHERE w.user_id = s.user_id AND w.name = 'My Watchlist');

UPDATE saved_stocks s SET watchlist_id = w.watchlist_id FROM watchlists w
WHERE w.user_id = s.user_id AND w.name = 'My Watchlist' AND s.watchlist_id IS NULL;

ALTER TABLE saved_stocks ALTER COLUMN watchlist_id SET NOT NULL;
ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS uq_saved_stocks_user_ticker;
ALTER TABLE saved_stocks DROP CONSTRAINT IF EXISTS uq_saved_stocks_list_ticker;
ALTER TABLE saved_stocks ADD CONSTRAINT uq_saved_stocks_list_ticker UNIQUE (watchlist_id, ticker);
CREATE INDEX IF NOT EXISTS ix_saved_stocks_watchlist_id ON saved_stocks (watchlist_id);
COMMIT;
