"""Un passage (jalon 5) : pour chaque boîte active, lecture des nouveaux mails, tri, éléments,
planification des actions ; puis exécution des actions prêtes.

Lancé toutes les 10 minutes par postroom-cycle.timer (verrou flock dans l'unité systemd, et verrou
fcntl ici, pour qu'un lancement manuel ne double pas un passage en cours).
"""

import fcntl
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from postroom import actions, config, db
from postroom.config import charger_comptes, libelles_exclus

log = logging.getLogger("postroom.cycle")

JOURS_SYNCHRO = 7  # fenêtre relue à chaque passage (les mails déjà en base ne sont pas relus)


@dataclass
class RapportCycle:
    debut: str = ""
    fin: str = ""
    comptes: dict = field(default_factory=dict)
    actions: dict = field(default_factory=dict)
    erreurs: list = field(default_factory=list)


def _reglage(con, cle: str, valeur: str) -> None:
    con.execute("INSERT INTO reglages (cle, valeur) VALUES (?, ?) ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur",
                (cle, valeur))
    con.commit()


def _adresses(con) -> set[str]:
    from postroom.elements.commun import adresse

    adresses = {adresse(c.utilisateur) for c in charger_comptes().values() if c.utilisateur}
    adresses |= {adresse(a) for (a,) in con.execute("SELECT adresse FROM comptes WHERE adresse IS NOT NULL")}
    return {a for a in adresses if a}


def passage_compte(con, cle: str, *, jours: int = JOURS_SYNCHRO, trier_mails: bool = True,
                   verifier: bool = False) -> dict:
    """Synchronisation (lecture seule), tri, éléments et planification pour une boîte."""
    from postroom.boites.gmail import BoiteGmail
    from postroom.elements import construire
    from postroom.elements.synchro import presence
    from postroom.ingestion import scanner
    from postroom.tri.decision import trier

    comptes = charger_comptes()
    compte = comptes[cle]
    r: dict = {}
    if not compte.configure:
        raise RuntimeError("identifiants absents de accounts.env")
    boite = BoiteGmail(compte)
    try:
        rapports = scanner(con, compte, boite, jours, exclus=libelles_exclus(cle, comptes), afficher=lambda _: None)
        p = presence(con, compte, boite)
    finally:
        boite.fermer()
    r["nouveaux"] = sum(x.ajoutes for x in rapports)
    r["partis"] = p.partis
    con.execute("UPDATE comptes SET derniere_synchro = ?, erreur = NULL WHERE cle = ?", (db.maintenant(), cle))
    con.commit()
    if trier_mails:
        t = trier(con, cle)
        r["tries"] = t.tries
        r["erreurs_tri"] = t.erreurs
        if t.limite:
            r["limite"] = t.limite
    e = construire(con, cle, _adresses(con))
    r["elements"] = e.traites
    plan = actions.planifier(con, cle)
    r["plan"] = plan.tri
    r["purge"] = plan.purge
    if verifier and actions.mode(con, cle) == "reel":
        from postroom.boites.ecriture import EcrivainGmail

        s, c = actions.libelles(con)
        ec = EcrivainGmail(compte, "reel", s, c)
        try:
            r["emplacements"] = actions.verifier_emplacements(con, cle, ec)
        finally:
            ec.fermer()
    return r


def passage(*, comptes: list[str] | None = None, verifier: bool = False) -> RapportCycle:
    """Un passage complet. Une erreur sur une boîte n'arrête pas les autres."""
    verrou = open(config.DOSSIER_DONNEES / "cycle.lock", "w")
    try:
        fcntl.flock(verrou, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise RuntimeError("un passage est déjà en cours")
    con = db.connecter()
    db.migrer(con)
    r = RapportCycle(debut=db.maintenant())
    _reglage(con, "cycle_debut", r.debut)
    cles = comptes or [l["cle"] for l in con.execute("SELECT cle FROM comptes WHERE mode <> 'inactif' ORDER BY cle")]
    for cle in cles:
        t0 = time.monotonic()
        try:
            r.comptes[cle] = passage_compte(con, cle, verifier=verifier)
            r.comptes[cle]["secondes"] = round(time.monotonic() - t0)
        except Exception as e:  # noté sur la boîte, visible dans Réglages et /api/status
            log.exception("passage %s", cle)
            message = f"{type(e).__name__}: {e}"[:300]
            con.execute("UPDATE comptes SET erreur = ? WHERE cle = ?", (message, cle))
            con.commit()
            r.erreurs.append(f"{cle} : {message}")
    try:
        x = actions.executer(con)
        r.actions = {"executees": x.executees, "simulees": x.simulees, "erreurs": x.erreurs}
    except Exception as e:
        log.exception("actions")
        r.erreurs.append(f"actions : {type(e).__name__}: {e}"[:300])
    r.fin = db.maintenant()
    _reglage(con, "cycle_fin", r.fin)
    _reglage(con, "cycle_erreur", "; ".join(r.erreurs))
    fcntl.flock(verrou, fcntl.LOCK_UN)
    verrou.close()
    return r


def executer_actions() -> dict:
    """Exécution seule des actions prêtes (postroom-actions.timer, chaque minute)."""
    verrou = open(config.DOSSIER_DONNEES / "cycle.lock", "w")
    try:
        fcntl.flock(verrou, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:  # un passage est en cours : il exécutera les actions lui-même
        return {"ignore": "passage en cours"}
    try:
        con = db.connecter()
        db.migrer(con)
        x = actions.executer(con)
        return {"executees": x.executees, "simulees": x.simulees, "erreurs": x.erreurs}
    finally:
        fcntl.flock(verrou, fcntl.LOCK_UN)
        verrou.close()


def maintenant_utc() -> datetime:
    return datetime.now(timezone.utc)
