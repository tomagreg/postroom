-- Jalon 9+ : sort « conserves » pour une catégorie (libellé Conservés même sans pièce jointe)
-- et catégorie « À conserver ». Aucune clé étrangère ne vise categories : reconstruction directe.
CREATE TABLE categories_v7 (
    cle          TEXT PRIMARY KEY,
    nom          TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    sort         TEXT NOT NULL CHECK (sort IN ('garder', 'suppression', 'conserves')),
    comportement TEXT NOT NULL
                 CHECK (comportement IN ('aucun', 'reponse', 'commande', 'evenement', 'alerte', 'offre', 'simple', 'candidature')),
    rubrique     TEXT REFERENCES rubriques (cle),
    flux         TEXT CHECK (flux IN ('Paiements', 'Sécurité', 'Livraisons', 'Promos', 'Autres')),
    choix_ia     INTEGER NOT NULL DEFAULT 1,
    systeme      INTEGER NOT NULL DEFAULT 0,
    ordre        INTEGER NOT NULL DEFAULT 0,
    active       INTEGER NOT NULL DEFAULT 1,
    duree_jours  INTEGER
);
INSERT INTO categories_v7 (cle, nom, description, sort, comportement, rubrique, flux, choix_ia, systeme, ordre, active, duree_jours)
    SELECT cle, nom, description, sort, comportement, rubrique, flux, choix_ia, systeme, ordre, active, duree_jours FROM categories;
DROP TABLE categories;
ALTER TABLE categories_v7 RENAME TO categories;
UPDATE categories SET ordre = ordre + 1 WHERE ordre >= 8 AND ordre < 90;
INSERT INTO categories (cle, nom, description, sort, comportement, rubrique, flux, choix_ia, systeme, ordre) VALUES
    ('a_conserver', 'À conserver',
     'document à garder durablement, sans action attendue : contrat, bail, bulletin de salaire, attestation (employeur, assurance, mutuelle, CAF, scolarité), avis d''imposition, diplôme ou relevé de notes, garantie, papier officiel ou administratif. Une simple facture ou un reçu d''achat courant reste « Reçu ou paiement » ; si une action est demandée, c''est « À répondre ».',
     'conserves', 'aucun', NULL, 'Autres', 1, 0, 8);
