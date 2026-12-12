CREATE TABLE article_version (
    id            text PRIMARY KEY,
    num           text NOT NULL,
    status        text NOT NULL,
    start_date    date NOT NULL,
    end_date      date,
    text          text NOT NULL,
    hierarchy     jsonb NOT NULL DEFAULT '[]',
    breadcrumb    text NOT NULL DEFAULT '',
    content_hash  text NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX article_version_num_idx ON article_version (num);
CREATE INDEX article_version_status_idx ON article_version (status);

CREATE TABLE link (
    source_id       text NOT NULL REFERENCES article_version (id) ON DELETE CASCADE,
    position        int NOT NULL,
    target_id       text NOT NULL,
    target_text_id  text NOT NULL,
    target_num      text NOT NULL,
    link_type       text NOT NULL,
    direction       text NOT NULL,
    label           text NOT NULL,
    PRIMARY KEY (source_id, position)
);

CREATE INDEX link_target_idx ON link (target_id);

CREATE TABLE ingestion_run (
    id           bigserial PRIMARY KEY,
    source       text NOT NULL,
    status       text NOT NULL DEFAULT 'running'
                 CHECK (status IN ('running', 'succeeded', 'failed')),
    started_at   timestamptz NOT NULL DEFAULT now(),
    finished_at  timestamptz,
    added        int,
    updated      int,
    unchanged    int,
    deleted      int,
    error        text
);
