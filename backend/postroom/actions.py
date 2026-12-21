"""File d'actions sur les boîtes (jalon 4) : planification, gestes annulables, exécution, purge, restauration.

Chaque changement voulu sur une boîte est d'abord une ligne de la table `actions`. Une action
s'exécute quand son délai est passé (30 s, le temps d'« Annuler » dans le front), au passage suivant.
- mode `simulation` : l'action est marquée `simulee`, rien ne touche la boîte ; au passage en mode
  réel, les actions du tri sont replanifiées pour de bon ;
- mode `reel` : l'action est appliquée par `EcrivainGmail` (verrous : voir boites/ecriture.py) ;
- mode `inactif` : rien n'est planifié.
"""

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from postroom.db import maintenant
from postroom.elements.commun import iso, instant, reglages

TYPES = ("suppression", "conserves", "corbeille", "restaurer")
# emplacement attendu après chaque action
APRES = {"suppression": "suppression", "conserves": "conserves", "corbeille": "corbeille", "restaurer": "inbox"}


class ErreurGeste(Exception):
    pass


def _maintenant(quand: datetime | None) -> datetime:
    return quand or datetime.now(timezone.utc)


def mode(con: sqlite3.Connection, compte: str) -> str:
    ligne = con.execute("SELECT mode FROM comptes WHERE cle = ?", (compte,)).fetchone()
    return ligne["mode"] if ligne else "inactif"


def changer_mode(con: sqlite3.Connection, compte: str, nouveau: str, quand: datetime | None = None) -> None:
    if nouveau not in ("inactif", "simulation", "reel"):
        raise ValueError(nouveau)
    q = iso(_maintenant(quand))
    con.execute(
        """UPDATE comptes SET mode = ?,
             simulation_depuis = CASE WHEN ? = 'simulation' AND mode <> 'simulation' THEN ? ELSE simulation_depuis END
           WHERE cle = ?""", (nouveau, nouveau, q, compte))
    con.commit()


def libelles(con: sqlite3.Connection) -> tuple[str, str]:
    valeurs = dict(con.execute("SELECT cle, valeur FROM reglages WHERE cle LIKE 'libelle_%'").fetchall())
    return valeurs.get("libelle_suppression", "Suppression"), valeurs.get("libelle_conserves", "Conservés")


def ajouter(con, mail_id: int, compte: str, type_: str, origine: str, quand: datetime, *, geste_id=None,
            delai: int | None = None) -> int:
    if type_ not in TYPES:
        raise ValueError(type_)
    if delai is None:
        delai = reglages(con).get("delai_action_secondes", 30)
    cur = con.execute(
        """INSERT INTO actions (mail_id, compte, type, origine, geste_id, cree_le, executer_apres)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (mail_id, compte, type_, origine, geste_id, iso(quand), iso(quand + timedelta(seconds=delai))))
    return cur.lastrowid


def _en_attente(con, mail_id: int) -> bool:
    return con.execute("SELECT 1 FROM actions WHERE mail_id = ? AND execute_le IS NULL AND annule = 0",
                       (mail_id,)).fetchone() is not None


# --- planification -----------------------------------------------------------


@dataclass
class RapportPlan:
    tri: dict = field(default_factory=dict)
    purge: int = 0


def planifier(con: sqlite3.Connection, compte: str, quand: datetime | None = None) -> RapportPlan:
    """Planifie le sort des mails triés (§ 5 du plan v2) et la purge à J+purge_jours.

    Seuls les mails encore dans la boîte de réception sont concernés. En simulation, un mail n'est
    planifié qu'une fois ; en réel, un mail dont l'action n'a été que simulée est replanifié.
    """
    quand = _maintenant(quand)
    r = RapportPlan()
    m = mode(con, compte)
    if m == "inactif":
        return r
    reel = m == "reel"
    lignes = con.execute(
        f"""SELECT ml.id, d.action FROM mails ml JOIN decisions d ON d.mail_id = ml.id
            WHERE ml.compte = ? AND ml.dossier = 'principal' AND ml.emplacement = 'inbox'
              AND d.traite_le IS NOT NULL AND d.action IN ('suppression', 'conserves')
              AND NOT EXISTS (SELECT 1 FROM actions a WHERE a.mail_id = ml.id AND a.origine = 'tri' AND a.annule = 0
                              {'AND a.simulee = 0' if reel else ''})
              AND NOT EXISTS (SELECT 1 FROM actions a WHERE a.mail_id = ml.id AND a.origine = 'restauration'
                              AND a.annule = 0)""", (compte,)).fetchall()
    for l in lignes:
        if _en_attente(con, l["id"]):
            continue
        ajouter(con, l["id"], compte, l["action"], "tri", quand, delai=0)
        r.tri[l["action"]] = r.tri.get(l["action"], 0) + 1
    r.purge = planifier_purge(con, compte, quand)
    con.commit()
    return r


def planifier_purge(con, compte: str, quand: datetime) -> int:
    """Mails dans Suppression depuis purge_jours ou plus : vers la Corbeille de Gmail."""
    jours = reglages(con).get("purge_jours", 30)
    limite = iso(quand - timedelta(days=jours))
    lignes = con.execute(
        """SELECT id FROM mails WHERE compte = ? AND emplacement = 'suppression'
             AND emplacement_depuis IS NOT NULL AND emplacement_depuis <= ?""", (compte, limite)).fetchall()
    n = 0
    for l in lignes:
        if not _en_attente(con, l["id"]):
            ajouter(con, l["id"], compte, "corbeille", "purge", quand, delai=0)
            n += 1
    return n


# --- gestes de Toma (annulables) ----------------------------------------------


def _mails_element(con, element_id: int) -> list[sqlite3.Row]:
    return con.execute(
        """SELECT DISTINCT m.id, m.compte, m.emplacement FROM mails m
           WHERE m.id IN (SELECT mail_id FROM element_mails WHERE element_id = ?
                          UNION SELECT mail_id FROM elements WHERE id = ? AND mail_id IS NOT NULL)""",
        (element_id, element_id)).fetchall()


def _supprimer_mails(con, mails, geste_id: int, quand: datetime) -> list[int]:
    ids = []
    for m in mails:
        if m["emplacement"] in ("inbox", "conserves") and mode(con, m["compte"]) != "inactif":
            con.execute("UPDATE actions SET annule = 1 WHERE mail_id = ? AND execute_le IS NULL AND annule = 0",
                        (m["id"],))
            ids.append(ajouter(con, m["id"], m["compte"], "suppression", "utilisateur", quand, geste_id=geste_id))
    return ids


def supprimer_element(con: sqlite3.Connection, element_id: int, quand: datetime | None = None) -> dict:
    """✕ sur un élément : il disparaît, et ses mails encore dans la boîte ou dans Conservés partent
    dans Suppression après le délai d'annulation."""
    quand = _maintenant(quand)
    e = con.execute("SELECT id, supprime_le FROM elements WHERE id = ?", (element_id,)).fetchone()
    if e is None:
        raise ErreurGeste("élément introuvable")
    cur = con.execute("INSERT INTO gestes (type, element_id, cree_le) VALUES ('supprimer_element', ?, ?)",
                      (element_id, iso(quand)))
    geste = cur.lastrowid
    con.execute("UPDATE elements SET supprime_le = COALESCE(supprime_le, ?) WHERE id = ?", (iso(quand), element_id))
    ids = _supprimer_mails(con, _mails_element(con, element_id), geste, quand)
    con.commit()
    return {"geste_id": geste, "actions": ids}


def supprimer_flux(con: sqlite3.Connection, flux_id: int, quand: datetime | None = None) -> dict:
    """✕ sur une ligne du Flux : la ligne est masquée, et le mail part dans Suppression s'il existe encore."""
    quand = _maintenant(quand)
    f = con.execute("SELECT id, mail_id FROM flux WHERE id = ?", (flux_id,)).fetchone()
    if f is None:
        raise ErreurGeste("ligne du Flux introuvable")
    cur = con.execute("INSERT INTO gestes (type, flux_id, mail_id, cree_le) VALUES ('supprimer_flux', ?, ?, ?)",
                      (flux_id, f["mail_id"], iso(quand)))
    geste = cur.lastrowid
    con.execute("UPDATE flux SET masque_le = COALESCE(masque_le, ?) WHERE id = ?", (iso(quand), flux_id))
    mails = con.execute("SELECT id, compte, emplacement FROM mails WHERE id = ?", (f["mail_id"],)).fetchall() \
        if f["mail_id"] else []
    ids = _supprimer_mails(con, mails, geste, quand)
    con.commit()
    return {"geste_id": geste, "actions": ids}


def annuler_geste(con: sqlite3.Connection, geste_id: int, quand: datetime | None = None) -> None:
    """« Annuler » du toast : possible tant qu'aucune action du geste n'a été exécutée pour de bon."""
    quand = _maintenant(quand)
    g = con.execute("SELECT * FROM gestes WHERE id = ?", (geste_id,)).fetchone()
    if g is None:
        raise ErreurGeste("geste introuvable")
    if g["annule_le"]:
        return
    if con.execute("SELECT 1 FROM actions WHERE geste_id = ? AND execute_le IS NOT NULL AND simulee = 0",
                   (geste_id,)).fetchone():
        raise ErreurGeste("trop tard : le mail a déjà été déplacé (utiliser Restaurer)")
    con.execute("UPDATE actions SET annule = 1 WHERE geste_id = ? AND execute_le IS NULL", (geste_id,))
    if g["type"] == "supprimer_element":
        con.execute("UPDATE elements SET supprime_le = NULL WHERE id = ?", (g["element_id"],))
    elif g["type"] == "supprimer_flux":
        con.execute("UPDATE flux SET masque_le = NULL WHERE id = ?", (g["flux_id"],))
    con.execute("UPDATE gestes SET annule_le = ? WHERE id = ?", (iso(quand), geste_id))
    con.commit()


def annuler_action(con: sqlite3.Connection, action_id: int) -> None:
    a = con.execute("SELECT * FROM actions WHERE id = ?", (action_id,)).fetchone()
    if a is None:
        raise ErreurGeste("action introuvable")
    if a["execute_le"]:
        raise ErreurGeste("action déjà exécutée")
    if a["geste_id"]:
        annuler_geste(con, a["geste_id"])
        return
    con.execute("UPDATE actions SET annule = 1 WHERE id = ?", (action_id,))
    con.commit()


def restaurer(con: sqlite3.Connection, mail_id: int, quand: datetime | None = None) -> dict:
    """« Restaurer » (Debug) : le mail revient dans la boîte de réception, ses éléments réapparaissent,
    et le tri ne le renverra plus ailleurs."""
    quand = _maintenant(quand)
    m = con.execute("SELECT id, compte, emplacement FROM mails WHERE id = ?", (mail_id,)).fetchone()
    if m is None:
        raise ErreurGeste("mail introuvable")
    cur = con.execute("INSERT INTO gestes (type, mail_id, cree_le) VALUES ('restaurer', ?, ?)", (mail_id, iso(quand)))
    geste = cur.lastrowid
    con.execute("UPDATE actions SET annule = 1 WHERE mail_id = ? AND execute_le IS NULL AND annule = 0", (mail_id,))
    action = None
    if m["emplacement"] != "inbox" or mode(con, m["compte"]) == "simulation":
        action = ajouter(con, mail_id, m["compte"], "restaurer", "restauration", quand, geste_id=geste, delai=0)
    ids = [r[0] for r in con.execute(
        """SELECT id FROM elements WHERE mail_id = ? OR id IN (SELECT element_id FROM element_mails WHERE mail_id = ?)""",
        (mail_id, mail_id))]
    for eid in ids:
        con.execute("UPDATE elements SET supprime_le = NULL, retire_le = NULL, retire_motif = NULL WHERE id = ?",
                    (eid,))
    con.execute("UPDATE flux SET masque_le = NULL WHERE mail_id = ?", (mail_id,))
    con.commit()
    return {"geste_id": geste, "action_id": action, "elements": ids}


# --- exécution ---------------------------------------------------------------


@dataclass
class RapportExecution:
    executees: int = 0
    simulees: int = 0
    erreurs: int = 0
    abandonnees: int = 0
    par_type: dict = field(default_factory=dict)
    detail_erreurs: list = field(default_factory=list)


def pretes(con, compte: str | None, quand: datetime, maintenant_: bool = False) -> list[sqlite3.Row]:
    essais_max = reglages(con).get("essais_max", 3)
    sql = """SELECT a.*, m.gmail_msgid, m.emplacement FROM actions a JOIN mails m ON m.id = a.mail_id
             WHERE a.execute_le IS NULL AND a.annule = 0 AND a.essais < ?"""
    params: list = [essais_max]
    if not maintenant_:
        sql += " AND a.executer_apres <= ?"
        params.append(iso(quand))
    if compte:
        sql += " AND a.compte = ?"
        params.append(compte)
    return con.execute(sql + " ORDER BY a.compte, a.id", params).fetchall()


def executer(con: sqlite3.Connection, compte: str | None = None, quand: datetime | None = None,
             maintenant_: bool = False, ecrivain=None) -> RapportExecution:
    """Exécute les actions prêtes. `ecrivain(cle, mode, suppression, conserves)` ouvre un EcrivainGmail
    (remplaçable dans les tests)."""
    quand = _maintenant(quand)
    r = RapportExecution()
    essais_max = reglages(con).get("essais_max", 3)
    actions = pretes(con, compte, quand, maintenant_)
    par_compte: dict[str, list] = {}
    for a in actions:
        par_compte.setdefault(a["compte"], []).append(a)
    suppression, conserves = libelles(con)
    for cle, liste in par_compte.items():
        m = mode(con, cle)
        if m != "reel":
            for a in liste:
                con.execute("UPDATE actions SET simulee = 1, execute_le = ? WHERE id = ?", (iso(quand), a["id"]))
                r.simulees += 1
                r.par_type[a["type"]] = r.par_type.get(a["type"], 0) + 1
            con.commit()
            continue
        try:
            if ecrivain is None:
                from postroom.boites.ecriture import EcrivainGmail
                from postroom.config import charger_comptes

                compte_ = charger_comptes()[cle]
                ec = EcrivainGmail(compte_, m, suppression, conserves)
            else:
                ec = ecrivain(cle, m, suppression, conserves)
        except Exception as e:  # connexion ou verrou : toutes les actions du compte attendent
            for a in liste:
                _echec(con, a, f"{type(e).__name__}: {e}", essais_max, r)
            con.commit()
            continue
        try:
            for a in liste:
                try:
                    emplacement = ec.appliquer(a["type"], a["gmail_msgid"])
                except LookupError as e:  # mail parti de Gmail : rien à refaire
                    con.execute("UPDATE actions SET execute_le = ?, erreur = ? WHERE id = ?",
                                (iso(quand), str(e), a["id"]))
                    con.execute("UPDATE mails SET emplacement = 'ailleurs', emplacement_depuis = ? WHERE id = ?",
                                (iso(quand), a["mail_id"]))
                    r.erreurs += 1
                    r.detail_erreurs.append((a["id"], str(e)))
                    con.commit()
                    continue
                except Exception as e:
                    _echec(con, a, f"{type(e).__name__}: {e}", essais_max, r)
                    con.commit()
                    continue
                con.execute("UPDATE actions SET execute_le = ?, essais = essais + 1, erreur = NULL WHERE id = ?",
                            (iso(quand), a["id"]))
                con.execute("UPDATE mails SET emplacement = ?, emplacement_depuis = ? WHERE id = ?",
                            (emplacement, iso(quand), a["mail_id"]))
                r.executees += 1
                r.par_type[a["type"]] = r.par_type.get(a["type"], 0) + 1
                con.commit()
        finally:
            ec.fermer()
    return r


def _echec(con, a, message: str, essais_max: int, r: RapportExecution) -> None:
    con.execute("UPDATE actions SET essais = essais + 1, erreur = ? WHERE id = ?", (message[:500], a["id"]))
    r.erreurs += 1
    r.detail_erreurs.append((a["id"], message))
    if a["essais"] + 1 >= essais_max:
        r.abandonnees += 1


# --- synchronisation des emplacements ---------------------------------------


def verifier_emplacements(con: sqlite3.Connection, compte: str, ecrivain) -> dict[str, int]:
    """Relit dans Gmail l'emplacement des mails placés par Postroom (Suppression, Conservés, Corbeille) :
    un déplacement fait à la main dans Gmail est repris en base."""
    r = {"verifies": 0, "changes": 0}
    for m in con.execute(
        """SELECT id, gmail_msgid, emplacement FROM mails
           WHERE compte = ? AND emplacement IN ('suppression', 'conserves', 'corbeille')""", (compte,)).fetchall():
        r["verifies"] += 1
        actuel = ecrivain.emplacement(m["gmail_msgid"])
        actuel = "ailleurs" if actuel == "absent" else actuel
        if actuel != m["emplacement"]:
            con.execute("UPDATE mails SET emplacement = ?, emplacement_depuis = ? WHERE id = ?",
                        (actuel, maintenant(), m["id"]))
            r["changes"] += 1
    con.commit()
    return r


# --- rapport -----------------------------------------------------------------


def rapport(con: sqlite3.Connection, compte: str) -> str:
    lignes = [f"actions de {compte} (mode {mode(con, compte)})"]
    for l in con.execute(
        """SELECT type, origine, simulee, annule, execute_le IS NOT NULL AS faite, erreur IS NOT NULL AS err,
                  COUNT(*) AS n FROM actions WHERE compte = ? GROUP BY 1, 2, 3, 4, 5, 6 ORDER BY 1, 2""", (compte,)):
        etat = "annulée" if l["annule"] else ("simulée" if l["simulee"] else ("faite" if l["faite"] else "en attente"))
        lignes.append(f"    {l['type']:11} {l['origine']:12} {etat:10}{' (erreur)' if l['err'] else '':9} {l['n']:5}")
    lignes.append("emplacements :")
    for l in con.execute("""SELECT emplacement, COUNT(*) AS n FROM mails WHERE compte = ? AND dossier = 'principal'
                            GROUP BY 1 ORDER BY 1""", (compte,)):
        lignes.append(f"    {l['emplacement']:11} {l['n']:5}")
    lignes.append("échantillon (20 dernières) :")
    for l in con.execute(
        """SELECT a.id, a.type, a.origine, a.simulee, a.annule, a.execute_le, a.erreur, m.expediteur, m.objet
           FROM actions a JOIN mails m ON m.id = a.mail_id WHERE a.compte = ? ORDER BY a.id DESC LIMIT 20""",
            (compte,)):
        objet = (l["objet"] or "")[:55]
        etat = "annulée" if l["annule"] else ("simulée" if l["simulee"] else ("faite" if l["execute_le"] else "attente"))
        lignes.append(f"    #{l['id']:<5} {l['type']:11} {etat:8} {objet}" + (f"  [{l['erreur'][:60]}]" if l["erreur"] else ""))
    return "\n".join(lignes)
