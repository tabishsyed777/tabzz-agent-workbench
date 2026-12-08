CREATE TABLE stages (
    project TEXT NOT NULL REFERENCES projects(id),
    number INTEGER NOT NULL CHECK (number >= 0),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    worker INTEGER REFERENCES workers(id),
    PRIMARY KEY (project, number)
);

-- Archive IDs and paths remain owned by the existing download service.
CREATE TABLE artifact_metadata (
    id INTEGER PRIMARY KEY,
    project TEXT NOT NULL,
    stage INTEGER NOT NULL,
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 255),
    archive_id INTEGER UNIQUE REFERENCES artifacts(id),
    FOREIGN KEY (project, stage) REFERENCES stages(project, number)
);

INSERT INTO stages(project, number, name)
SELECT project, stage, 'Stage ' || stage FROM artifacts
UNION SELECT project, stage, 'Stage ' || stage FROM attempts;

INSERT INTO artifact_metadata(id, project, stage, name, archive_id)
SELECT id, project, stage, path, id FROM artifacts;

CREATE TRIGGER index_archive AFTER INSERT ON artifacts BEGIN
    INSERT INTO stages(project, number, name)
    VALUES (NEW.project, NEW.stage, 'Stage ' || NEW.stage)
    ON CONFLICT(project, number) DO NOTHING;
    INSERT INTO artifact_metadata(project, stage, name, archive_id)
    VALUES (NEW.project, NEW.stage, NEW.path, NEW.id);
END;
PRAGMA user_version=2;
