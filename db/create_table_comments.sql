-- ============================================================
-- LAYER 1: BRONZE (DATA MENTAH KOMENTAR)
-- ============================================================

CREATE TABLE IF NOT EXISTS bronze.comments (
    id BIGSERIAL PRIMARY KEY,

    article_url TEXT NOT NULL,

    comment_id VARCHAR(100) NOT NULL,

    comment_text TEXT NOT NULL,

    source VARCHAR(100) NOT NULL
        DEFAULT 'The Conservative Treehouse',

    created_at TIMESTAMP WITH TIME ZONE
        DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_article_comment
        UNIQUE (article_url, comment_id),

    CONSTRAINT chk_comment_text
        CHECK (LENGTH(TRIM(comment_text)) > 0)
);

-- Index untuk pencarian ID komentar
CREATE INDEX IF NOT EXISTS idx_bronze_comment_id
ON bronze.comments(comment_id);

-- Index untuk pencarian waktu crawling
CREATE INDEX IF NOT EXISTS idx_bronze_comments_created_at
ON bronze.comments(created_at);

-- ============================================================
-- LAYER 2: SILVER (DATA KOMENTAR BERSIH)
-- ============================================================

CREATE TABLE IF NOT EXISTS silver.comments (
    id BIGSERIAL PRIMARY KEY,

    bronze_id BIGINT NOT NULL UNIQUE
        REFERENCES bronze.comments(id),

    article_url TEXT NOT NULL,

    comment_id VARCHAR(100) NOT NULL,

    comment_text TEXT NOT NULL,

    source VARCHAR(100) NOT NULL,

    scraped_at TIMESTAMPTZ,

    processed_at TIMESTAMPTZ
        DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_silver_article_comment
        UNIQUE (article_url, comment_id),

    CONSTRAINT chk_silver_comment_text
        CHECK (LENGTH(TRIM(comment_text)) > 0)
);

-- Index untuk pencarian waktu preprocessing
CREATE INDEX IF NOT EXISTS idx_silver_comments_processed_at
ON silver.comments(processed_at);