-- Bump SCHEMA_VERSION in db.py when this changes: the index is rebuilt from scratch.
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS containers (
    id INTEGER PRIMARY KEY,
    rel TEXT NOT NULL UNIQUE,          -- relative to the data dir: portable
    kind TEXT NOT NULL,                -- zip | dir
    fingerprint TEXT NOT NULL,
    mtime REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY,
    container_id INTEGER NOT NULL REFERENCES containers(id) ON DELETE CASCADE,
    path TEXT NOT NULL,                -- export-relative, normalized
    member TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    crc INTEGER,
    compress INTEGER,
    kind TEXT NOT NULL,                -- image | video | audio | json | other
    sha256 TEXT,
    canonical_id INTEGER               -- lowest id among byte-identical files (self if unique)
);
CREATE INDEX IF NOT EXISTS files_path ON files(path);
CREATE INDEX IF NOT EXISTS files_size ON files(size);
CREATE INDEX IF NOT EXISTS files_sha ON files(sha256);
CREATE INDEX IF NOT EXISTS files_canon ON files(canonical_id);
CREATE INDEX IF NOT EXISTS files_container ON files(container_id);

-- Everything below is derived by the parse phase and rebuilt whenever files change.
CREATE TABLE IF NOT EXISTS threads (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,          -- e.g. inbox/alicesmith_10001
    folder TEXT NOT NULL,
    title TEXT,
    participants TEXT NOT NULL,        -- JSON list of names
    message_count INTEGER NOT NULL DEFAULT 0,
    first_ts REAL,
    last_ts REAL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,            -- ordered by time within a thread
    thread_id INTEGER NOT NULL REFERENCES threads(id),
    ts REAL NOT NULL,
    sender TEXT,
    content TEXT,
    extra TEXT                         -- JSON: attachments, reactions, share, call...
);
CREATE INDEX IF NOT EXISTS messages_thread ON messages(thread_id, id);

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,                -- post | comment | story | video
    ts REAL,
    title TEXT,
    text TEXT
);

CREATE TABLE IF NOT EXISTS albums (
    id INTEGER PRIMARY KEY,
    name TEXT,
    description TEXT,
    source TEXT NOT NULL               -- albums | profile
);

CREATE TABLE IF NOT EXISTS media (
    id INTEGER PRIMARY KEY,
    file_id INTEGER NOT NULL UNIQUE,   -- the canonical file
    kind TEXT NOT NULL,                -- image | video
    source TEXT NOT NULL,              -- posts | albums | profile | stories | videos | messages | other
    ts REAL,                           -- best known capture/creation time
    sort_ts REAL NOT NULL,             -- ts or 0
    caption TEXT,
    dup_count INTEGER NOT NULL DEFAULT 1,
    thumb_file_id INTEGER,             -- FB-provided thumbnail (videos)
    thumb_key TEXT NOT NULL,           -- name of the .webp in .fbviewer/thumbs/
    width INTEGER,
    height INTEGER,
    thumb_status INTEGER NOT NULL DEFAULT 0   -- 0 pending, 1 ok, 2 failed
);
CREATE INDEX IF NOT EXISTS media_sort ON media(sort_ts DESC, id DESC);
CREATE INDEX IF NOT EXISTS media_source ON media(source, sort_ts DESC);

CREATE TABLE IF NOT EXISTS media_refs (
    media_id INTEGER NOT NULL REFERENCES media(id),
    source TEXT NOT NULL,
    context_type TEXT NOT NULL,        -- message | post | album | none
    context_id INTEGER,
    caption TEXT,
    ts REAL
);
CREATE INDEX IF NOT EXISTS refs_media ON media_refs(media_id);
CREATE INDEX IF NOT EXISTS refs_context ON media_refs(context_type, context_id);

CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(
    body, person, kind UNINDEXED, ref_id UNINDEXED, ts UNINDEXED,
    tokenize = 'unicode61 remove_diacritics 2'
);
