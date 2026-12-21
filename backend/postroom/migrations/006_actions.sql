-- Actions sur les boîtes (jalon 4) : file d'actions recréée (types alignés sur les emplacements),
-- gestes de Toma annulables (✕ sur un élément ou une ligne du Flux, restauration), date d'entrée dans
-- un emplacement (purge à J+30).

CREATE TABLE gestes (
    id         INTEGER PRIMARY KEY,
    type       TEXT NOT NULL CHECK (type IN ('supprimer_element', 'supprimer_flux', 'restaurer')),
    element_id INTEGER REFERENCES elements (id),
    flux_id    INTEGER REFERENCES flux (id),
    mail_id    INTEGER REFERENCES mails (id),
    cree_le    TEXT NOT NULL,
    annule_le  TEXT
);

DROP TABLE actions;  -- vide jusqu'ici
CREATE TABLE actions (
    id             INTEGER PRIMARY KEY,
    mail_id        INTEGER NOT NULL REFERENCES mails (id),
    compte         TEXT NOT NULL REFERENCES comptes (cle),
    type           TEXT NOT NULL CHECK (type IN ('suppression', 'conserves', 'corbeille', 'restaurer')),
    origine        TEXT NOT NULL CHECK (origine IN ('tri', 'utilisateur', 'purge', 'restauration')),
    geste_id       INTEGER REFERENCES gestes (id),
    cree_le        TEXT NOT NULL,
    executer_apres TEXT NOT NULL,
    execute_le     TEXT,
    annule         INTEGER NOT NULL DEFAULT 0,
    simulee        INTEGER NOT NULL DEFAULT 0,
    essais         INTEGER NOT NULL DEFAULT 0,
    erreur         TEXT
);
CREATE INDEX actions_attente ON actions (execute_le, annule, executer_apres);
CREATE INDEX actions_mail ON actions (mail_id);

ALTER TABLE mails ADD COLUMN emplacement_depuis TEXT;

INSERT OR IGNORE INTO reglages (cle, valeur) VALUES
    ('delai_action_secondes', '30'),
    ('essais_max', '3');
