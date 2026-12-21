"""API REST de Postroom (jalon 5), consommée par le front Vue.

Dates en ISO UTC (le front les affiche en heure de Paris). Erreurs : {"error", "message"}.
Paramètre `box` (Toutes ou une clé de boîte) sur les listes. Les écritures vérifient l'en-tête
Origin (défense CSRF minimale, sans connexion : le service n'écoute que sur Tailscale).
"""

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import Blueprint, abort, g, jsonify, request

from postroom import actions, config, db
from postroom.elements.commun import adresse, instant, iso, nom_expediteur, reglages

api = Blueprint("api", __name__, url_prefix="/api")

# type d'élément -> rubrique (onglet) ; « simple » prend la rubrique de sa catégorie
RUBRIQUE_TYPE = {"reponse": "reply", "attente": "waiting", "commande": "orders", "evenement": "events",
                 "alerte": "alerts", "offre": "offers", "candidature": "applications"}
REGLAGES_MODIFIABLES = {
    "attente_jours", "relance_jours", "offre_jours", "social_jours", "purge_jours", "alerte_jours",
    "commande_livree_jours", "flux_jours", "seuil_confiance", "libelle_suppression", "libelle_conserves",
    "suggestion_jours", "candidature_close_jours", "simple_jours", "evenement_sans_date_jours", "expire_visible_jours",
}
SECURITE = re.compile(r"connexion|connect|s[ée]curit|mot de passe|password|appareil|device|2fa|v[ée]rification",
                      re.I)


class ErreurApi(Exception):
    def __init__(self, code: int, error: str, message: str):
        super().__init__(message)
        self.code, self.error, self.message = code, error, message


@api.errorhandler(ErreurApi)
def _erreur(e: ErreurApi):
    return jsonify(error=e.error, message=e.message), e.code


@api.errorhandler(actions.ErreurGeste)
def _erreur_geste(e):
    return jsonify(error="conflit", message=str(e)), 409


@api.errorhandler(404)
def _introuvable(e):
    return jsonify(error="introuvable", message="ressource introuvable"), 404


def con() -> sqlite3.Connection:
    if "con" not in g:
        g.con = db.connecter()
    return g.con


@api.teardown_app_request
def _fermer(_):
    c = g.pop("con", None)
    if c is not None:
        c.close()


@api.before_request
def _origine():
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        origine = request.headers.get("Origin")
        if origine and re.sub(r"^https?://", "", origine).rstrip("/") != request.host:
            raise ErreurApi(403, "origine", "requête refusée (origine)")


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


def corps() -> dict:
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def boite() -> str | None:
    b = request.args.get("box") or "Toutes"
    return None if b == "Toutes" else b


def _filtre_boite(alias: str = "e") -> tuple[str, list]:
    b = boite()
    return (f" AND {alias}.compte = ?", [b]) if b else ("", [])


# --- sérialisation -----------------------------------------------------------


def _json(valeur, defaut):
    try:
        return json.loads(valeur) if valeur else defaut
    except ValueError:
        return defaut


def element_json(r: sqlite3.Row, quand: datetime | None = None) -> dict:
    quand = quand or maintenant()
    d = {k: r[k] for k in ("id", "type", "sous_type", "categorie", "compte", "titre", "sous_titre", "resume", "lien",
                           "domaine", "priorite", "relance", "echeance", "expire_le", "date", "mail_id")}
    d["lu"] = bool(r["lu"])
    exp = instant(r["expire_le"])
    d["expire"] = bool(exp and exp <= quand)
    return d


def _elements(where: str, params: list, ordre: str = "e.date DESC") -> list[sqlite3.Row]:
    fb, pb = _filtre_boite()
    return con().execute(
        f"""SELECT e.* FROM elements e WHERE e.supprime_le IS NULL AND e.retire_le IS NULL AND {where}{fb}
            ORDER BY {ordre}""", [*params, *pb]).fetchall()


def _rubriques_simples() -> dict[str, str]:
    return {r[0]: r[1] for r in con().execute("SELECT cle, rubrique FROM categories WHERE rubrique IS NOT NULL")}


def liste_rubrique(rubrique: str) -> list[dict]:
    q = maintenant()
    types = [t for t, r in RUBRIQUE_TYPE.items() if r == rubrique]
    cats_simples = [c for c, r in _rubriques_simples().items() if r == rubrique]
    conditions, params = [], []
    if types:
        conditions.append(f"e.type IN ({','.join('?' * len(types))})")
        params += types
    if cats_simples:
        conditions.append(f"(e.type = 'simple' AND e.categorie IN ({','.join('?' * len(cats_simples))}))")
        params += cats_simples
    if not conditions:
        return []
    lignes = _elements("(" + " OR ".join(conditions) + ")", params)
    resultat = [element_json(r, q) for r in lignes]
    ids = [x["id"] for x in resultat]
    if not ids:
        return resultat
    marques = ",".join("?" * len(ids))
    if rubrique == "orders":
        cmd = {r["element_id"]: r for r in con().execute(f"SELECT * FROM commandes WHERE element_id IN ({marques})", ids)}
        for x in resultat:
            c = cmd.get(x["id"])
            if c:
                x["commande"] = {"boutique": c["boutique"], "numero": c["numero"], "etape": c["etape"] or 1,
                                 "dates": _json(c["dates"], {}), "alerte": c["alerte"]}
            else:
                x["commande"] = {"boutique": x["sous_titre"], "numero": None, "etape": 1, "dates": {}, "alerte": None}
    if rubrique == "applications":
        cand = {r["element_id"]: r for r in
                con().execute(f"SELECT * FROM candidatures WHERE element_id IN ({marques})", ids)}
        for x in resultat:
            c = cand.get(x["id"])
            x["candidature"] = {"entreprise": c["entreprise"], "poste": c["poste"], "reference": c["reference"],
                                "statut": c["statut"], "historique": _json(c["historique"], [])} if c else None
    if rubrique == "waiting":
        env = {r["mail_id"]: r for r in
               con().execute(f"SELECT * FROM envoyes WHERE mail_id IN (SELECT mail_id FROM elements WHERE id IN ({marques}))",
                             ids)}
        for x in resultat:
            s = env.get(x["mail_id"])
            depuis = instant(s["cycle_depuis"]) if s else instant(x["date"])
            x["destinataire"] = s["destinataire"] if s else x["sous_titre"]
            x["jours"] = (q - depuis).days if depuis else 0
            ech = instant(x["echeance"])
            x["sans_reponse"] = bool(ech and ech <= q)
    if rubrique == "alerts":
        for x in resultat:
            x["securite"] = bool(SECURITE.search(f"{x['titre'] or ''} {x['resume'] or ''}"))
    if rubrique == "reply":
        rang = {"haute": 0, "normale": 1, "basse": 2}
        resultat.sort(key=lambda x: (rang.get(x["priorite"] or "normale", 1), -(instant(x["date"]) or q).timestamp()))
    if rubrique == "events":
        resultat.sort(key=lambda x: (x["echeance"] is None, x["echeance"] or "", x["date"] or ""))
    return resultat


# --- état du service ---------------------------------------------------------


def _non_lus() -> dict:
    fb, pb = _filtre_boite()
    c = con()
    actifs = "e.supprime_le IS NULL AND e.retire_le IS NULL AND e.lu = 0"
    inbox = c.execute(f"SELECT COUNT(*) FROM elements e WHERE {actifs} AND e.type IN ('reponse', 'attente'){fb}",
                      pb).fetchone()[0]
    notifs = c.execute(f"SELECT COUNT(*) FROM elements e WHERE {actifs} AND e.type NOT IN ('reponse', 'attente'){fb}",
                       pb).fetchone()[0]
    ff, pf = _filtre_boite("f")
    flux = c.execute(f"SELECT COUNT(*) FROM flux f WHERE f.masque_le IS NULL AND f.lu = 0{ff}", pf).fetchone()[0]
    tri = c.execute(
        f"""SELECT COUNT(*) FROM decisions d JOIN mails e ON e.id = d.mail_id
            WHERE COALESCE(d.categorie, d.categorie_auto) = 'a_trier' AND e.emplacement = 'inbox'{fb}""",
        pb).fetchone()[0]
    return {"inbox": inbox, "notifs": notifs, "flux": flux, "debug": tri}


def _reglages_texte() -> dict[str, str]:
    return dict(con().execute("SELECT cle, valeur FROM reglages").fetchall())


@api.get("/status")
def status():
    r = _reglages_texte()
    comptes = [dict(x) for x in con().execute(
        "SELECT cle, nom, mode, derniere_synchro, erreur FROM comptes ORDER BY cle")]
    debut, fin = r.get("cycle_debut"), r.get("cycle_fin")
    en_cours = bool(debut and (not fin or fin < debut))
    actif = bool(fin and instant(fin) and maintenant() - instant(fin) < timedelta(minutes=25))
    return jsonify(service="actif" if actif or en_cours else "en retard" if fin else "jamais lancé",
                   en_cours=en_cours, dernier_passage=fin, erreur=r.get("cycle_erreur") or None,
                   comptes=comptes, non_lus=_non_lus(), maintenant=iso(maintenant()))


# --- Accueil -------------------------------------------------------------------


@api.get("/home")
def home():
    q = maintenant()
    c = con()
    listes = {k: liste_rubrique(k) for k in ("reply", "waiting", "orders", "events", "alerts", "offers", "applications")}
    fb, pb = _filtre_boite("m")
    depuis = iso(q - timedelta(days=7))
    # % sortis sur 7 jours glissants : mails reçus traités par Postroom qui ne sont plus dans la boîte
    sortis = c.execute(
        f"""SELECT COUNT(*) FROM mails m JOIN decisions d ON d.mail_id = m.id
            WHERE m.dossier = 'principal' AND m.date >= ? AND d.traite_le IS NOT NULL
              AND m.emplacement IN ('suppression', 'conserves', 'corbeille'){fb}""", [depuis, *pb]).fetchone()[0]
    prevus = c.execute(
        f"""SELECT COUNT(*) FROM mails m JOIN decisions d ON d.mail_id = m.id
            WHERE m.dossier = 'principal' AND m.date >= ? AND d.traite_le IS NOT NULL
              AND m.emplacement = 'inbox' AND d.action IN ('suppression', 'conserves'){fb}""", [depuis, *pb]).fetchone()[0]
    restent = c.execute(
        f"""SELECT COUNT(*) FROM mails m WHERE m.dossier = 'principal' AND m.emplacement = 'inbox'
              AND m.date >= ?{fb}""", [depuis, *pb]).fetchone()[0]
    convertis = c.execute(
        f"""SELECT COUNT(*) FROM flux m WHERE m.heure >= ? AND m.icone <> 'mail'{fb}""", [depuis, *pb]).fetchone()[0]
    tri = _non_lus()["debug"]
    par_boite = []
    for b in c.execute("SELECT cle, nom, mode, erreur, derniere_synchro FROM comptes ORDER BY cle"):
        rep = c.execute("""SELECT COUNT(*) FROM elements WHERE compte = ? AND type = 'reponse'
                           AND supprime_le IS NULL AND retire_le IS NULL""", (b["cle"],)).fetchone()[0]
        notif = c.execute("""SELECT COUNT(*) FROM elements WHERE compte = ? AND type NOT IN ('reponse', 'attente')
                             AND supprime_le IS NULL AND retire_le IS NULL AND lu = 0""", (b["cle"],)).fetchone()[0]
        traites = c.execute("SELECT COUNT(*) FROM flux WHERE compte = ? AND heure >= ?", (b["cle"], depuis)).fetchone()[0]
        par_boite.append({**dict(b), "reponses": rep, "notifs": notif, "traites": traites})
    return jsonify(**listes, a_trier=tri, par_boite=par_boite, maintenant=iso(q),
                   sortis={"sortis": sortis, "prevus": prevus, "restent": restent, "convertis": convertis,
                           "pct": round(100 * sortis / max(1, sortis + restent))},
                   reglages={k: v for k, v in reglages(c).items() if k.endswith("_jours")})


# --- listes ------------------------------------------------------------------


@api.get("/rubriques")
def rubriques():
    return jsonify([dict(r) for r in con().execute(
        "SELECT cle, nom, page, icone, ordre FROM rubriques WHERE active = 1 ORDER BY page, ordre")])


@api.get("/inbox/<onglet>")
def inbox(onglet):
    if onglet not in ("reply", "waiting"):
        abort(404)
    return jsonify(liste_rubrique(onglet))


@api.get("/notifs/<onglet>")
def notifs(onglet):
    if not con().execute("SELECT 1 FROM rubriques WHERE cle = ? AND page = 'notifs'", (onglet,)).fetchone():
        abort(404)
    return jsonify(liste_rubrique(onglet))


@api.get("/flux")
def flux():
    type_ = request.args.get("type")
    avant = request.args.get("before")
    limite = min(int(request.args.get("limit", 150)), 500)
    fb, pb = _filtre_boite("f")
    sql = f"""SELECT f.*, m.emplacement, m.thread_id, c.adresse FROM flux f LEFT JOIN mails m ON m.id = f.mail_id
              LEFT JOIN comptes c ON c.cle = f.compte WHERE f.masque_le IS NULL{fb}"""
    params = list(pb)
    if type_ and type_ != "Tous":
        sql += " AND f.type = ?"
        params.append(type_)
    if avant:
        sql += " AND f.heure < ?"
        params.append(avant)
    lignes = con().execute(sql + " ORDER BY f.heure DESC LIMIT ?", [*params, limite]).fetchall()
    return jsonify([{"id": r["id"], "mail_id": r["mail_id"], "compte": r["compte"], "heure": r["heure"], "type": r["type"],
                     "icone": r["icone"], "texte": r["texte"], "lu": bool(r["lu"]),
                     "gmail": lien_gmail(r["adresse"], r["thread_id"]) if r["emplacement"] not in (None, "corbeille")
                     else None} for r in lignes])


def lien_gmail(adresse_: str | None, thread_id) -> str | None:
    if not thread_id:
        return None
    compte = f"?authuser={adresse_}" if adresse_ else ""
    try:
        fil = format(int(thread_id), "x")
    except ValueError:
        return None
    return f"https://mail.google.com/mail/u/0/{compte}#all/{fil}"


@api.get("/mails/<int:mail_id>")
def mail(mail_id):
    c = con()
    m = c.execute("""SELECT m.*, c.adresse, COALESCE(c.adresse, (SELECT adresse FROM comptes WHERE cle = c.via)) AS boite
                     FROM mails m JOIN comptes c ON c.cle = m.compte WHERE m.id = ?""", (mail_id,)).fetchone()
    if m is None:
        abort(404)
    texte = (m["corps_texte"] or "").strip()
    paragraphes = [p.strip() for p in re.split(r"\n\s*\n", texte) if p.strip()][:80]
    pj = [dict(r) for r in c.execute("SELECT nom, taille, type FROM pieces_jointes WHERE mail_id = ?", (mail_id,))]
    d = c.execute("""SELECT id, COALESCE(categorie, categorie_auto) AS categorie, priorite, extraction
                     FROM decisions WHERE mail_id = ?""", (mail_id,)).fetchone()
    return jsonify(id=m["id"], compte=m["compte"], objet=m["objet"], expediteur=nom_expediteur(m["expediteur"]),
                   adresse=adresse(m["expediteur"]), destinataires=_json(m["destinataires"], []), date=m["date"],
                   paragraphes=paragraphes, pieces_jointes=pj, liens=_json(m["liens"], [])[:20],
                   emplacement=m["emplacement"], gmail=lien_gmail(m["boite"], m["thread_id"]),
                   decision={"id": d["id"], "categorie": d["categorie"], "priorite": d["priorite"]} if d else None)


# --- gestes sur les éléments ----------------------------------------------------


def _element(element_id: int) -> sqlite3.Row:
    e = con().execute("SELECT * FROM elements WHERE id = ?", (element_id,)).fetchone()
    if e is None:
        abort(404)
    return e


@api.post("/items/<int:element_id>/read")
def item_lu(element_id):
    _element(element_id)
    lu = bool(corps().get("lu", True))
    con().execute("UPDATE elements SET lu = ? WHERE id = ?", (int(lu), element_id))
    con().commit()
    return jsonify(ok=True, lu=lu)


@api.post("/flux/<int:flux_id>/read")
def flux_lu(flux_id):
    lu = bool(corps().get("lu", True))
    if con().execute("UPDATE flux SET lu = ? WHERE id = ?", (int(lu), flux_id)).rowcount == 0:
        abort(404)
    con().commit()
    return jsonify(ok=True, lu=lu)


@api.delete("/items/<int:element_id>")
def item_supprimer(element_id):
    _element(element_id)
    r = actions.supprimer_element(con(), element_id)
    return jsonify(ok=True, geste_id=r["geste_id"], actions=r["actions"])


@api.delete("/flux/<int:flux_id>")
def flux_supprimer(flux_id):
    r = actions.supprimer_flux(con(), flux_id)
    return jsonify(ok=True, geste_id=r["geste_id"], actions=r["actions"])


@api.post("/gestes/<int:geste_id>/cancel")
def geste_annuler(geste_id):
    actions.annuler_geste(con(), geste_id)
    return jsonify(ok=True)


@api.post("/actions/<int:action_id>/cancel")
def action_annuler(action_id):
    actions.annuler_action(con(), action_id)
    return jsonify(ok=True)


@api.post("/waiting/<int:element_id>/relance")
def attente_relancer(element_id):
    from postroom.elements import attente

    e = _element(element_id)
    if e["type"] != "attente":
        raise ErreurApi(400, "type", "ce n'est pas un élément En attente")
    rid = attente.relancer(con(), element_id, reglages(con()), maintenant())
    return jsonify(ok=True, reponse_id=rid)


@api.post("/waiting/<int:element_id>/archive")
def attente_archiver(element_id):
    from postroom.elements import attente

    e = _element(element_id)
    if e["type"] != "attente":
        raise ErreurApi(400, "type", "ce n'est pas un élément En attente")
    attente.archiver(con(), element_id, maintenant())
    return jsonify(ok=True)


@api.post("/waiting/<int:element_id>/unarchive")
def attente_desarchiver(element_id):
    e = _element(element_id)
    c = con()
    c.execute("UPDATE envoyes SET archive_le = NULL WHERE mail_id = ?", (e["mail_id"],))
    c.execute("UPDATE elements SET retire_le = NULL, retire_motif = NULL WHERE id = ? AND retire_motif = 'archive'",
              (element_id,))
    c.commit()
    return jsonify(ok=True)


# --- Debug ---------------------------------------------------------------------


def _categories_noms() -> dict[str, str]:
    return dict(con().execute("SELECT cle, nom FROM categories"))


@api.get("/categories")
def categories():
    return jsonify([dict(r) for r in con().execute("SELECT * FROM categories ORDER BY ordre, cle")])


@api.get("/debug/tri")
def debug_tri():
    fb, pb = _filtre_boite("m")
    lignes = con().execute(
        f"""SELECT d.id, d.mail_id, d.categorie_ia, d.confiance, m.objet, m.expediteur, m.compte, m.date
            FROM decisions d JOIN mails m ON m.id = d.mail_id
            WHERE COALESCE(d.categorie, d.categorie_auto) = 'a_trier' AND m.emplacement = 'inbox'{fb}
            ORDER BY m.date DESC""", pb).fetchall()
    return jsonify([{"id": r["id"], "mail_id": r["mail_id"], "objet": r["objet"],
                     "expediteur": nom_expediteur(r["expediteur"]), "adresse": adresse(r["expediteur"]),
                     "compte": r["compte"], "date": r["date"], "proposition": r["categorie_ia"],
                     "confiance": round(r["confiance"] or 0)} for r in lignes])


ACTION_TEXTE = {"garder": "Laissé dans Gmail", "suppression": "Libellé Suppression", "conserves": "Libellé Conservés"}


@api.get("/debug/decisions")
def debug_decisions():
    fb, pb = _filtre_boite("m")
    limite = min(int(request.args.get("limit", 100)), 500)
    corriges = request.args.get("fixed") == "1"
    lignes = con().execute(
        f"""SELECT d.*, m.objet, m.compte, m.date, m.emplacement FROM decisions d JOIN mails m ON m.id = d.mail_id
            WHERE m.dossier = 'principal'{' AND d.categorie IS NOT NULL AND d.categorie <> d.categorie_auto' if corriges else ''}{fb}
            ORDER BY m.date DESC LIMIT ?""", [*pb, limite]).fetchall()
    return jsonify([{"id": r["id"], "mail_id": r["mail_id"], "objet": r["objet"], "compte": r["compte"],
                     "date": r["date"], "categorie": r["categorie"] or r["categorie_auto"],
                     "categorie_auto": r["categorie_auto"], "corrige": bool(r["corrige_le"]), "source": r["source"],
                     "confiance": round(r["confiance"] if r["confiance"] is not None else 100),
                     "action": ACTION_TEXTE.get(r["action"], r["action"]), "emplacement": r["emplacement"],
                     "erreur": r["erreur"]} for r in lignes])


@api.get("/debug/trash")
def debug_trash():
    fb, pb = _filtre_boite("m")
    q = maintenant()
    purge = reglages(con()).get("purge_jours", 30)
    lignes = con().execute(
        f"""SELECT m.id, m.objet, m.expediteur, m.compte, m.emplacement, m.emplacement_depuis,
                   COALESCE(d.categorie, d.categorie_auto) AS categorie,
                   (SELECT origine FROM actions a WHERE a.mail_id = m.id AND a.annule = 0 AND a.simulee = 0
                    AND a.execute_le IS NOT NULL ORDER BY a.id DESC LIMIT 1) AS origine
            FROM mails m LEFT JOIN decisions d ON d.mail_id = m.id
            WHERE m.emplacement IN ('suppression', 'corbeille'){fb}
            ORDER BY m.emplacement_depuis DESC LIMIT 200""", pb).fetchall()
    noms = _categories_noms()
    res = []
    for r in lignes:
        depuis = instant(r["emplacement_depuis"]) or q
        restant = purge - (q - depuis).days if r["emplacement"] == "suppression" else 30 - (q - depuis).days
        res.append({"mail_id": r["id"], "objet": r["objet"], "expediteur": nom_expediteur(r["expediteur"]),
                    "compte": r["compte"], "emplacement": r["emplacement"], "depuis": r["emplacement_depuis"],
                    "jours_restants": max(0, restant), "categorie": noms.get(r["categorie"], r["categorie"]),
                    "origine": r["origine"]})
    return jsonify(res)


@api.get("/debug/simulated")
def debug_simulees():
    fb, pb = _filtre_boite("a")
    lignes = con().execute(
        f"""SELECT a.id, a.type, a.origine, a.compte, a.execute_le, m.objet, m.expediteur
            FROM actions a JOIN mails m ON m.id = a.mail_id WHERE a.simulee = 1 AND a.annule = 0{fb}
            ORDER BY a.id DESC LIMIT 200""", pb).fetchall()
    resume = con().execute(
        f"""SELECT a.compte, a.type, COUNT(*) AS n FROM actions a WHERE a.simulee = 1 AND a.annule = 0{fb}
            GROUP BY 1, 2""", pb).fetchall()
    return jsonify(resume=[dict(r) for r in resume],
                   actions=[{**dict(r), "expediteur": nom_expediteur(r["expediteur"])} for r in lignes])


@api.get("/debug/errors")
def debug_erreurs():
    lignes = con().execute(
        """SELECT a.id, a.type, a.compte, a.essais, a.erreur, m.objet FROM actions a JOIN mails m ON m.id = a.mail_id
           WHERE a.erreur IS NOT NULL AND a.annule = 0 ORDER BY a.id DESC LIMIT 100""").fetchall()
    return jsonify([dict(r) for r in lignes])


def corriger(decision_id: int, categorie: str) -> dict:
    """Correction de catégorie : la décision change, son action est recalculée, les éléments du mail sont
    reconstruits au passage suivant, et une règle par expéditeur est proposée."""
    from postroom.elements import construire
    from postroom.tri import categories as cats
    from postroom.tri.decision import action_prevue

    c = con()
    d = c.execute("""SELECT d.*, m.compte, m.expediteur, m.a_pj FROM decisions d JOIN mails m ON m.id = d.mail_id
                     WHERE d.id = ?""", (decision_id,)).fetchone()
    if d is None:
        abort(404)
    categories_ = cats.charger(c)
    if categorie not in categories_:
        raise ErreurApi(400, "categorie", f"catégorie inconnue ou inactive : {categorie}")
    q = maintenant()
    action = action_prevue(categories_[categorie], bool(d["a_pj"]), _json(d["extraction"], {}))
    c.execute("""UPDATE decisions SET categorie = ?, corrige_le = ?, action = ?, traite_le = NULL WHERE id = ?""",
              (categorie, iso(q), action, decision_id))
    # éléments de ce mail seul : retirés, puis reconstruits avec la nouvelle catégorie
    for (eid,) in c.execute(
            """SELECT e.id FROM elements e WHERE e.mail_id = ? AND e.retire_le IS NULL
               AND NOT EXISTS (SELECT 1 FROM element_mails em WHERE em.element_id = e.id AND em.mail_id <> ?)""",
            (d["mail_id"], d["mail_id"])).fetchall():
        c.execute("UPDATE elements SET retire_le = ?, retire_motif = 'archive' WHERE id = ?", (iso(q), eid))
    # action pas encore exécutée vers un autre sort : annulée (le planificateur replanifiera)
    c.execute("""UPDATE actions SET annule = 1 WHERE mail_id = ? AND origine = 'tri' AND execute_le IS NULL""",
              (d["mail_id"],))
    c.commit()
    from postroom.cycle import _adresses

    construire(c, d["compte"], _adresses(c))
    regle = None
    expediteur = adresse(d["expediteur"])
    if expediteur and categorie != "a_trier":
        existe = c.execute("""SELECT id, etat FROM regles WHERE type = 'expediteur' AND valeur = ? AND categorie = ?""",
                           (expediteur, categorie)).fetchone()
        if existe:
            regle = {"id": existe["id"], "etat": existe["etat"]}
        else:
            cur = c.execute(
                """INSERT INTO regles (type, valeur, categorie, groupe, origine, etat, cree_le)
                   VALUES ('expediteur', ?, ?, 'correction', 'proposee', 'proposee', ?)""",
                (expediteur, categorie, iso(q)))
            regle = {"id": cur.lastrowid, "etat": "proposee"}
        c.commit()
        regle.update(type="expediteur", valeur=expediteur, categorie=categorie)
    return {"ok": True, "action": action, "regle": regle}


@api.post("/decisions/<int:decision_id>/category")
def decision_categorie(decision_id):
    return jsonify(corriger(decision_id, str(corps().get("categorie") or "")))


@api.post("/tri/<int:decision_id>/validate")
def tri_valider(decision_id):
    return jsonify(corriger(decision_id, str(corps().get("categorie") or "")))


@api.post("/trash/<int:mail_id>/restore")
def corbeille_restaurer(mail_id):
    r = actions.restaurer(con(), mail_id)
    return jsonify(ok=True, **r)


# --- règles --------------------------------------------------------------------

TYPES_REGLE = ("domaine", "expediteur", "mot_cle", "mot_cle_objet", "exception_domaine")


@api.get("/rules")
def regles():
    etat = request.args.get("etat")
    sql = "SELECT * FROM regles WHERE etat <> 'refusee'" + (" AND etat = ?" if etat else "") + \
          " ORDER BY etat DESC, type, valeur"
    return jsonify([dict(r) for r in con().execute(sql, (etat,) if etat else ())])


def _valider_regle(d: dict) -> tuple[str, str, str]:
    type_, valeur, categorie = d.get("type"), (d.get("valeur") or "").strip(), d.get("categorie")
    if type_ not in TYPES_REGLE or not valeur:
        raise ErreurApi(400, "regle", "type ou valeur invalide")
    if not con().execute("SELECT 1 FROM categories WHERE cle = ?", (categorie,)).fetchone():
        raise ErreurApi(400, "categorie", "catégorie inconnue")
    return type_, valeur.lower() if type_ in ("domaine", "expediteur") else valeur, categorie


@api.post("/rules")
def regle_ajouter():
    type_, valeur, categorie = _valider_regle(corps())
    try:
        cur = con().execute(
            """INSERT INTO regles (type, valeur, categorie, groupe, origine, etat, cree_le)
               VALUES (?, ?, ?, 'manuelle', 'manuelle', 'active', ?)""", (type_, valeur, categorie, iso(maintenant())))
    except sqlite3.IntegrityError:
        raise ErreurApi(409, "doublon", "cette règle existe déjà")
    con().commit()
    return jsonify(ok=True, id=cur.lastrowid)


@api.put("/rules/<int:regle_id>")
def regle_modifier(regle_id):
    d = corps()
    r = con().execute("SELECT * FROM regles WHERE id = ?", (regle_id,)).fetchone()
    if r is None:
        abort(404)
    type_, valeur, categorie = _valider_regle({"type": d.get("type", r["type"]), "valeur": d.get("valeur", r["valeur"]),
                                               "categorie": d.get("categorie", r["categorie"])})
    try:
        con().execute("UPDATE regles SET type = ?, valeur = ?, categorie = ? WHERE id = ?",
                      (type_, valeur, categorie, regle_id))
    except sqlite3.IntegrityError:
        raise ErreurApi(409, "doublon", "cette règle existe déjà")
    con().commit()
    return jsonify(ok=True)


@api.delete("/rules/<int:regle_id>")
def regle_retirer(regle_id):
    # jamais effacée : passée à « refusee », elle ne s'applique plus et n'est plus proposée
    if con().execute("UPDATE regles SET etat = 'refusee' WHERE id = ?", (regle_id,)).rowcount == 0:
        abort(404)
    con().commit()
    return jsonify(ok=True)


@api.post("/rules/<int:regle_id>/accept")
def regle_accepter(regle_id):
    if con().execute("UPDATE regles SET etat = 'active' WHERE id = ?", (regle_id,)).rowcount == 0:
        abort(404)
    con().commit()
    return jsonify(ok=True)


# --- réglages, catégories, rubriques --------------------------------------------


@api.get("/settings")
def reglages_lire():
    r = _reglages_texte()
    return jsonify({k: r[k] for k in sorted(REGLAGES_MODIFIABLES) if k in r})


@api.put("/settings")
def reglages_ecrire():
    d = corps()
    inconnus = set(d) - REGLAGES_MODIFIABLES
    if inconnus:
        raise ErreurApi(400, "reglage", f"réglages inconnus : {', '.join(sorted(inconnus))}")
    for cle, valeur in d.items():
        texte = str(valeur).strip()
        if not cle.startswith("libelle_"):
            if not texte.isdigit() or not (0 <= int(texte) <= 365):
                raise ErreurApi(400, "valeur", f"{cle} : nombre de 0 à 365 attendu")
        elif not texte or len(texte) > 60 or texte.startswith("[Gmail]") or "/" in texte:
            raise ErreurApi(400, "valeur", f"{cle} : nom de libellé invalide")
        con().execute("INSERT INTO reglages (cle, valeur) VALUES (?, ?) ON CONFLICT (cle) DO UPDATE SET valeur = excluded.valeur",
                      (cle, texte))
    con().commit()
    return jsonify(ok=True)


CHAMPS_CATEGORIE = {"nom", "description", "sort", "comportement", "rubrique", "flux", "choix_ia", "ordre", "active",
                    "duree_jours"}


@api.put("/categories/<cle>")
def categorie_modifier(cle):
    c = con()
    r = c.execute("SELECT * FROM categories WHERE cle = ?", (cle,)).fetchone()
    if r is None:
        abort(404)
    d = {k: v for k, v in corps().items() if k in CHAMPS_CATEGORIE}
    if r["systeme"] and ({"comportement", "sort"} & set(d) or d.get("active") in (0, False)):
        raise ErreurApi(400, "systeme", "catégorie système : comportement, sort et activation non modifiables")
    if not d:
        return jsonify(ok=True)
    try:
        c.execute(f"UPDATE categories SET {', '.join(f'{k} = ?' for k in d)} WHERE cle = ?", [*d.values(), cle])
    except sqlite3.IntegrityError as e:
        raise ErreurApi(400, "valeur", str(e))
    c.commit()
    return jsonify(ok=True)


@api.post("/categories")
def categorie_ajouter():
    d = corps()
    cle = re.sub(r"[^a-z0-9_]", "", (d.get("cle") or "").lower())
    if not cle or not d.get("nom"):
        raise ErreurApi(400, "categorie", "clé et nom obligatoires")
    try:
        con().execute(
            """INSERT INTO categories (cle, nom, description, sort, comportement, rubrique, flux, choix_ia, ordre,
                 duree_jours) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
            (cle, d["nom"], d.get("description", ""), d.get("sort", "suppression"), d.get("comportement", "simple"),
             d.get("rubrique"), d.get("flux"), int(d.get("ordre", 50)), d.get("duree_jours")))
    except sqlite3.IntegrityError as e:
        raise ErreurApi(400, "categorie", str(e))
    con().commit()
    return jsonify(ok=True, cle=cle)


@api.put("/rubriques/<cle>")
def rubrique_modifier(cle):
    d = {k: v for k, v in corps().items() if k in ("nom", "icone", "ordre", "active")}
    if not d:
        return jsonify(ok=True)
    if con().execute(f"UPDATE rubriques SET {', '.join(f'{k} = ?' for k in d)} WHERE cle = ?",
                     [*d.values(), cle]).rowcount == 0:
        abort(404)
    con().commit()
    return jsonify(ok=True)


# --- comptes -------------------------------------------------------------------


@api.get("/accounts")
def comptes():
    from postroom.boites.ecriture import ECRITURE_AUTORISEE

    connus = {r["cle"]: dict(r) for r in con().execute("SELECT * FROM comptes")}
    charges = config.charger_comptes()
    res = []
    for cle, (nom, fournisseur) in config.COMPTES.items():
        b = connus.get(cle, {})
        c = charges[cle]
        n = con().execute("SELECT COUNT(*) FROM mails WHERE compte = ? AND dossier = 'principal'", (cle,)).fetchone()[0]
        res.append({"cle": cle, "nom": nom, "fournisseur": fournisseur, "adresse": b.get("adresse") or
                    (c.utilisateur if c.configure else None), "via": c.via or None, "configure": c.configure,
                    "mode": b.get("mode", "inactif"), "ajoutee_le": b.get("ajoutee_le"),
                    "simulation_depuis": b.get("simulation_depuis"), "derniere_synchro": b.get("derniere_synchro"),
                    "erreur": b.get("erreur"), "mails": n, "ecriture_autorisee": cle in ECRITURE_AUTORISEE})
    return jsonify(res)


def _cle_compte(cle: str) -> str:
    if cle not in config.COMPTES:
        abort(404)
    return cle


@api.post("/accounts/<cle>/test")
def compte_tester(cle):
    from postroom.verification import verifier

    r = verifier(config.charger_comptes()[_cle_compte(cle)])
    return jsonify(statut=r.statut, detail=r.detail, messages=r.messages)


@api.post("/accounts/<cle>/mode")
def compte_mode(cle):
    from postroom.boites.ecriture import peut_ecrire

    _cle_compte(cle)
    mode = corps().get("mode")
    if mode not in ("inactif", "simulation", "reel"):
        raise ErreurApi(400, "mode", "mode inconnu")
    if mode == "reel" and not peut_ecrire(cle, "reel"):
        raise ErreurApi(409, "ecriture", "écriture non autorisée pour cette boîte (ECRITURE_AUTORISEE dans le code)")
    nom, fournisseur = config.COMPTES[cle]
    con().execute("INSERT OR IGNORE INTO comptes (cle, nom, fournisseur, ajoutee_le) VALUES (?, ?, ?, ?)",
                  (cle, nom, fournisseur, iso(maintenant())))
    actions.changer_mode(con(), cle, mode)
    return jsonify(ok=True, mode=mode)


@api.post("/accounts/<cle>/credentials")
def compte_identifiants(cle):
    """Ajout guidé : écrit HOST, USER et PASS dans accounts.env (jamais renvoyés au front)."""
    _cle_compte(cle)
    d = corps()
    hote, utilisateur, mot_de_passe = (d.get("hote") or "imap.gmail.com").strip(), (d.get("utilisateur") or "").strip(), \
        (d.get("mot_de_passe") or "").replace(" ", "")
    if not re.fullmatch(r"[A-Za-z0-9.-]+", hote) or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", utilisateur) \
            or not re.fullmatch(r"[A-Za-z0-9]{8,64}", mot_de_passe):
        raise ErreurApi(400, "identifiants", "hôte, adresse ou mot de passe d'application invalide")
    ecrire_identifiants(config.FICHIER_COMPTES, cle, hote, utilisateur, mot_de_passe)
    return jsonify(ok=True)


def ecrire_identifiants(fichier, cle: str, hote: str, utilisateur: str, mot_de_passe: str) -> None:
    p = cle.upper()
    lignes = fichier.read_text(encoding="utf-8").splitlines() if fichier.exists() else []
    valeurs = {f"{p}_HOST": hote, f"{p}_USER": utilisateur, f"{p}_PASS": mot_de_passe}
    vues = set()
    for i, l in enumerate(lignes):
        k = l.split("=", 1)[0].strip()
        if k in valeurs:
            lignes[i] = f"{k}={valeurs[k]}"
            vues.add(k)
    manquants = [f"{k}={v}" for k, v in valeurs.items() if k not in vues]
    if manquants:
        lignes += ["", f"# Boîte {cle} (ajoutée depuis Réglages)", *manquants]
    temporaire = fichier.with_suffix(".env.tmp")
    temporaire.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    temporaire.chmod(0o600)
    temporaire.replace(fichier)


@api.post("/accounts/<cle>/scan")
def compte_scan(cle):
    """Lance en arrière-plan l'analyse du stock (30 jours par défaut) : lecture, tri, éléments."""
    import subprocess
    import sys

    _cle_compte(cle)
    jours = max(1, min(int(corps().get("jours", 30)), 365))
    journal = config.DOSSIER_DONNEES / f"scan-{cle}.log"
    with open(journal, "w") as f:
        subprocess.Popen([sys.executable, "-m", "postroom", "passage", "--compte", cle, "--jours", str(jours)],
                         cwd=str(config.RACINE / "backend"), stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    return jsonify(ok=True, journal=journal.name)


# --- usage de l'IA ---------------------------------------------------------------


@api.get("/usage")
def usage():
    from postroom.tri import ia

    periode = request.args.get("period", "month")
    q = maintenant().astimezone(config.FUSEAU)
    debut = q.replace(hour=0, minute=0, second=0, microsecond=0)
    if periode == "month":
        debut = debut.replace(day=1)
    r = con().execute(
        """SELECT COUNT(*) AS passages, COALESCE(SUM(appels_ia), 0) AS appels, COALESCE(SUM(mails_tries), 0) AS mails,
                  COALESCE(SUM(jetons_entree), 0) AS entree, COALESCE(SUM(jetons_sortie), 0) AS sortie,
                  COALESCE(SUM(jetons_cache_ecrits), 0) AS cache_ecrits, COALESCE(SUM(jetons_cache_lus), 0) AS cache_lus
           FROM passages WHERE debut >= ?""", (iso(debut),)).fetchone()
    j = ia.Jetons(entree=r["entree"], sortie=r["sortie"], cache_ecrits=r["cache_ecrits"], cache_lus=r["cache_lus"])
    return jsonify(periode=periode, depuis=iso(debut), passages=r["passages"], appels=r["appels"], mails=r["mails"],
                   jetons={"entree": r["entree"], "sortie": r["sortie"], "cache_ecrits": r["cache_ecrits"],
                           "cache_lus": r["cache_lus"]},
                   equivalent_api=round(j.cout(), 4), moteur=config.moteur_ia(), modele=ia.MODELE)
