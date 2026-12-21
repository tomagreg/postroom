"""Ligne de commande : python -m postroom <commande>."""

import argparse
import sys

from postroom.config import COMPTES, charger_comptes


def cmd_verifier_boites(args) -> int:
    from postroom.verification import verifier

    comptes = charger_comptes()
    cles = [args.compte] if args.compte else list(COMPTES)
    echec = False
    for cle in cles:
        c = comptes[cle]
        r = verifier(c)
        via = f", via {c.via}" if c.via else ""
        print(f"{cle} ({c.nom}, {c.fournisseur}{via}) : {r.statut}" + (f" — {r.detail}" if r.detail else ""))
        if r.statut == "ok":
            print(f"    {c.dossier} : {r.messages} messages, UIDVALIDITY {r.uidvalidity}")
            for usage, nom in sorted(r.speciaux.items()):
                print(f"    {usage:8} {nom}")
            print(f"    capacités : {' '.join(r.capacites) or '—'}")
        echec |= r.statut == "erreur"
    return 1 if echec else 0


def cmd_connecter_oauth(args) -> int:
    from postroom.boites.oauth import ErreurOAuth, connecter

    compte = charger_comptes()[args.compte]
    if compte.auth != "oauth2" or not compte.client_id:
        print(f"{args.compte} : AUTH=oauth2 et CLIENT_ID absents de accounts.env")
        return 1
    try:
        connecter(compte)
    except ErreurOAuth as e:
        print(f"échec : {e}")
        return 1
    print("jeton enregistré")
    return 0


def cmd_migrer(args) -> int:
    from postroom import config, db

    con = db.connecter()
    appliquees = db.migrer(con)
    print(f"base {config.fichier_base()} : schéma v{db.version(con)}"
          + (f" (migrations appliquées : {', '.join(map(str, appliquees))})" if appliquees else " (à jour)"))
    return 0


def cmd_importer_regles(args) -> int:
    from postroom import db
    from postroom.tri.regles import importer

    con = db.connecter()
    db.migrer(con)
    r = importer(con)
    print(f"règles : {r.ajoutees} ajoutées, {r.deja_presentes} déjà présentes")
    for nom in r.ignorees:
        print(f"    ignorée : {nom}")
    for etat, n in con.execute("SELECT etat, COUNT(*) FROM regles GROUP BY etat ORDER BY etat"):
        print(f"    {etat} : {n}")
    return 0


def cmd_scan(args) -> int:
    import time

    from postroom import db
    from postroom.boites.gmail import BoiteGmail
    from postroom.config import libelles_exclus
    from postroom.ingestion import scanner

    comptes = charger_comptes()
    compte = comptes[args.compte]
    if not compte.configure:
        print(f"{args.compte} : identifiants absents de accounts.env")
        return 1
    con = db.connecter()
    db.migrer(con)
    exclus = libelles_exclus(compte.cle, comptes)
    debut = time.monotonic()
    boite = BoiteGmail(compte)
    try:
        rapports = scanner(con, compte, boite, args.jours, exclus=exclus, lot=args.lot, limite=args.limite)
    finally:
        boite.fermer()
    print(f"{compte.cle} ({compte.nom}), {args.jours} jours, {time.monotonic() - debut:.0f} s :")
    for r in rapports:
        print(f"    {r.dossier} ({r.nom_imap}) : {r.trouves} trouvés, {r.ajoutes} ajoutés, "
              f"{r.deja_en_base} déjà en base, {r.exclus} exclus, {r.erreurs} erreurs")
    if exclus:
        print(f"    libellés exclus : {', '.join(sorted(exclus))}")
    return 1 if any(r.erreurs for r in rapports) else 0


def cmd_etat(args) -> int:
    from postroom import config, db

    chemin = config.fichier_base()
    con = db.connecter()
    db.migrer(con)
    taille = chemin.stat().st_size / 1e6 if chemin.exists() else 0
    print(f"base {chemin} : schéma v{db.version(con)}, {taille:.1f} Mo")
    lignes = con.execute(
        """SELECT m.compte, m.dossier, COUNT(*) AS n, SUM(m.corps_texte <> '') AS corps,
                  SUM(m.a_pj) AS pj, SUM(LENGTH(m.corps_texte)) AS octets, MIN(m.date) AS du, MAX(m.date) AS au
           FROM mails m GROUP BY m.compte, m.dossier ORDER BY m.compte, m.dossier"""
    ).fetchall()
    if not lignes:
        print("    aucun mail")
    for l in lignes:
        print(f"    {l['compte']:7} {l['dossier']:9} {l['n']:5} mails, {l['corps']} avec corps, {l['pj']} avec PJ, "
              f"{(l['octets'] or 0) / 1e6:.1f} Mo de texte, du {(l['du'] or '?')[:10]} au {(l['au'] or '?')[:10]}")
    n_pj = con.execute("SELECT COUNT(*) FROM pieces_jointes").fetchone()[0]
    n_regles = con.execute("SELECT COUNT(*) FROM regles").fetchone()[0]
    print(f"    pièces jointes : {n_pj} ; règles : {n_regles}")
    for c in con.execute("SELECT cle, derniere_synchro FROM comptes ORDER BY cle"):
        print(f"    dernière lecture de {c['cle']} : {c['derniere_synchro'] or 'jamais'}")
    return 0


def cmd_trier(args) -> int:
    import time

    from postroom import db
    from postroom.config import cle_anthropic, jeton_abonnement, moteur_ia
    from postroom.tri import ia
    from postroom.tri.decision import trier

    if moteur_ia() == "api" and not cle_anthropic():
        print("IA_MOTEUR=api mais ANTHROPIC_API_KEY absente de accounts.env")
        return 1
    if moteur_ia() == "abonnement" and not jeton_abonnement():
        print("CLAUDE_CODE_OAUTH_TOKEN (jeton de l'abonnement, comme pour RogerLeJardinier) absent de accounts.env")
        return 1
    con = db.connecter()
    db.migrer(con)
    debut = time.monotonic()
    r = trier(con, args.compte, refaire=args.refaire, limite=args.limite, categorie=args.categorie)
    j = r.jetons
    print(f"{args.compte} : {r.a_trier} mails à trier, {r.tries} triés en {time.monotonic() - debut:.0f} s "
          f"(passage {r.passage_id})")
    print(f"    par règle {r.par_regle}, par l'IA {r.par_ia} (dont {r.sous_seuil} sous le seuil), erreurs {r.erreurs}")
    for erreur, n in r.detail_erreurs.items():
        print(f"    erreur : {erreur} ×{n}")
    if r.limite:
        print(f"    limite de l'abonnement atteinte, {r.non_tries} mails laissés pour le passage suivant : {r.limite}")
    print(f"    jetons : {j.entree} entrée, {j.sortie} sortie, {j.cache_ecrits} cache écrits, {j.cache_lus} cache lus"
          f" ; {'équivalent API' if r.moteur == 'abonnement' else 'coût'} {j.cout():.4f} $ ({ia.MODELE}, {r.moteur})")
    return 1 if r.erreurs or r.limite else 0


def cmd_rapport_tri(args) -> int:
    from datetime import datetime

    from postroom import config, db
    from postroom.tri.rapport import rapport

    con = db.connecter()
    db.migrer(con)
    resume, echantillon = rapport(con, args.compte, args.echantillon)
    print(resume)
    print()
    print(echantillon)
    dossier = config.DOSSIER_DONNEES / "rapports"
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"tri-{args.compte}-{datetime.now(config.FUSEAU):%Y-%m-%d-%H%M}.txt"
    fichier.write_text(f"{resume}\n\n{echantillon}\n", encoding="utf-8")
    print(f"\nrapport écrit dans {fichier}")
    return 0


def _adresses() -> set[str]:
    """Adresses de Toma (identifiants des boîtes et adresses connues en base), sans « +étiquette »."""
    from postroom import db
    from postroom.elements.commun import adresse

    adresses = {adresse(c.utilisateur) for c in charger_comptes().values() if c.utilisateur}
    con = db.connecter()
    adresses |= {adresse(a) for (a,) in con.execute("SELECT adresse FROM comptes WHERE adresse IS NOT NULL")}
    return {a for a in adresses if a}


def cmd_synchroniser(args) -> int:
    from postroom import db
    from postroom.boites.gmail import BoiteGmail
    from postroom.config import libelles_exclus
    from postroom.elements.synchro import presence
    from postroom.ingestion import scanner

    comptes = charger_comptes()
    compte = comptes[args.compte]
    if not compte.configure:
        print(f"{args.compte} : identifiants absents de accounts.env")
        return 1
    con = db.connecter()
    db.migrer(con)
    boite = BoiteGmail(compte)
    try:
        rapports = scanner(con, compte, boite, args.jours, exclus=libelles_exclus(compte.cle, comptes),
                           afficher=lambda _: None)
        r = presence(con, compte, boite)
    finally:
        boite.fermer()
    nouveaux = ", ".join(f"{x.dossier} {x.ajoutes}" for x in rapports)
    print(f"{compte.cle} : nouveaux mails ({nouveaux}) ; boîte de réception : {r.verifies} vérifiés, "
          f"{r.presents} présents, {r.partis} partis (archivés ou supprimés dans Gmail), {r.revenus} revenus")
    return 1 if any(x.erreurs for x in rapports) else 0


def cmd_elements(args) -> int:
    from postroom import db
    from postroom.elements import construire

    adresses = _adresses()
    con = db.connecter()
    db.migrer(con)
    r = construire(con, args.compte, adresses, refaire=args.refaire)
    detail = ", ".join(f"{k} {n}" for k, n in sorted(r.par_comportement.items())) or "aucune"
    print(f"{args.compte} : {r.traites} décisions transformées ({detail})")
    print(f"    À répondre : {r.reponses}")
    print(f"    En attente : {r.attentes}")
    print(f"    expirations : {r.expirations}")
    return 0


def cmd_rapport_elements(args) -> int:
    from datetime import datetime, timezone

    from postroom import config, db
    from postroom.elements.rapport import rapport

    con = db.connecter()
    db.migrer(con)
    quand = datetime.now(timezone.utc)
    texte = rapport(con, args.compte, quand)
    print(texte)
    dossier = config.DOSSIER_DONNEES / "rapports"
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"elements-{args.compte}-{quand.astimezone(config.FUSEAU):%Y-%m-%d-%H%M}.txt"
    fichier.write_text(texte + "\n", encoding="utf-8")
    print(f"\nrapport écrit dans {fichier}")
    return 0


def _assurer_compte(con, cle: str) -> None:
    """Ligne de la table comptes (créée au premier scan, ou ici pour changer le mode avant)."""
    from postroom.config import COMPTES as C

    nom, fournisseur = C[cle]
    con.execute("INSERT OR IGNORE INTO comptes (cle, nom, fournisseur) VALUES (?, ?, ?)", (cle, nom, fournisseur))


def cmd_mode(args) -> int:
    from postroom import actions, db

    con = db.connecter()
    db.migrer(con)
    _assurer_compte(con, args.compte)
    if args.mode is None:
        print(f"{args.compte} : mode {actions.mode(con, args.compte)}")
        return 0
    actions.changer_mode(con, args.compte, args.mode)
    from postroom.boites.ecriture import peut_ecrire

    note = "" if args.mode != "reel" or peut_ecrire(args.compte, "reel") else \
        " (écriture non autorisée dans le code pour cette boîte : les actions resteront en erreur)"
    print(f"{args.compte} : mode {args.mode}{note}")
    return 0


def cmd_planifier(args) -> int:
    from postroom import actions, db

    con = db.connecter()
    db.migrer(con)
    r = actions.planifier(con, args.compte)
    detail = ", ".join(f"{k} {n}" for k, n in sorted(r.tri.items())) or "rien"
    print(f"{args.compte} (mode {actions.mode(con, args.compte)}) : tri {detail} ; purge {r.purge}")
    return 0


def cmd_executer_actions(args) -> int:
    from postroom import actions, db

    con = db.connecter()
    db.migrer(con)
    r = actions.executer(con, args.compte, maintenant_=args.maintenant)
    detail = ", ".join(f"{k} {n}" for k, n in sorted(r.par_type.items())) or "rien"
    print(f"actions : {r.executees} exécutées, {r.simulees} simulées, {r.erreurs} erreurs "
          f"({r.abandonnees} abandonnées) ; {detail}")
    for aid, msg in r.detail_erreurs[:20]:
        print(f"    #{aid} : {msg}")
    return 1 if r.erreurs else 0


def cmd_annuler(args) -> int:
    from postroom import actions, db

    con = db.connecter()
    db.migrer(con)
    try:
        if args.geste:
            actions.annuler_geste(con, args.geste)
        else:
            actions.annuler_action(con, args.action)
    except actions.ErreurGeste as e:
        print(f"échec : {e}")
        return 1
    print("annulé")
    return 0


def cmd_supprimer(args) -> int:
    from postroom import actions, db

    con = db.connecter()
    db.migrer(con)
    try:
        r = actions.supprimer_element(con, args.element) if args.element else actions.supprimer_flux(con, args.flux)
    except actions.ErreurGeste as e:
        print(f"échec : {e}")
        return 1
    print(f"geste {r['geste_id']} : {len(r['actions'])} action(s) planifiée(s) {r['actions']}")
    return 0


def cmd_restaurer(args) -> int:
    from postroom import actions, db

    con = db.connecter()
    db.migrer(con)
    try:
        r = actions.restaurer(con, args.mail)
    except actions.ErreurGeste as e:
        print(f"échec : {e}")
        return 1
    print(f"geste {r['geste_id']} : action {r['action_id']}, éléments réaffichés {r['elements']}")
    return 0


def cmd_purger(args) -> int:
    from datetime import datetime, time, timezone

    from postroom import actions, config, db

    con = db.connecter()
    db.migrer(con)
    quand = datetime.now(timezone.utc)
    if args.date:  # simule la date du jour (tests de la purge sans attendre 30 jours)
        quand = datetime.combine(datetime.fromisoformat(args.date).date(), time(12), config.FUSEAU)
    n = actions.planifier_purge(con, args.compte, quand)
    con.commit()
    print(f"{args.compte} : {n} mail(s) vers la Corbeille planifié(s)")
    return 0


def cmd_rapport_actions(args) -> int:
    from postroom import actions, db

    con = db.connecter()
    db.migrer(con)
    print(actions.rapport(con, args.compte))
    return 0


def cmd_verifier_emplacements(args) -> int:
    from postroom import actions, db
    from postroom.boites.ecriture import EcrivainGmail

    con = db.connecter()
    db.migrer(con)
    compte = charger_comptes()[args.compte]
    s, c = actions.libelles(con)
    ec = EcrivainGmail(compte, actions.mode(con, args.compte), s, c)
    try:
        r = actions.verifier_emplacements(con, args.compte, ec)
    finally:
        ec.fermer()
    print(f"{args.compte} : {r['verifies']} vérifiés, {r['changes']} changés")
    return 0


def cmd_serveur(args) -> int:
    import logging

    from postroom.app import servir

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    servir(args.host, args.port)
    return 0


def cmd_passage(args) -> int:
    """Un passage : toutes les boîtes actives (timer), ou une boîte (ajout guidé, avec --jours)."""
    import json
    import logging

    from postroom import cycle

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if args.compte and args.jours:
        from postroom import db

        con = db.connecter()
        db.migrer(con)
        r = cycle.passage_compte(con, args.compte, jours=args.jours, verifier=args.verifier)
        print(json.dumps(r, ensure_ascii=False))
        return 0
    try:
        r = cycle.passage(comptes=[args.compte] if args.compte else None, verifier=args.verifier)
    except RuntimeError as e:
        print(e)
        return 0
    print(json.dumps({"comptes": r.comptes, "actions": r.actions, "erreurs": r.erreurs}, ensure_ascii=False))
    return 1 if r.erreurs else 0


def cmd_actions_pretes(args) -> int:
    from postroom import cycle

    r = cycle.executer_actions()
    if r.get("executees") or r.get("erreurs"):
        print(r)
    return 1 if r.get("erreurs") else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="postroom")
    sous = parser.add_subparsers(dest="commande", required=True)
    p = sous.add_parser("verifier-boites", help="teste la connexion des boîtes en lecture seule")
    p.add_argument("--compte", choices=list(COMPTES))
    p.set_defaults(func=cmd_verifier_boites)
    p = sous.add_parser("connecter-oauth", help="connexion OAuth2 Microsoft (device code)")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.set_defaults(func=cmd_connecter_oauth)
    p = sous.add_parser("migrer", help="crée ou met à jour le schéma de la base")
    p.set_defaults(func=cmd_migrer)
    p = sous.add_parser("importer-regles", help="reprend rules.yaml et whitelist.yaml dans la base")
    p.set_defaults(func=cmd_importer_regles)
    p = sous.add_parser("scan", help="lit une boîte en lecture seule et enregistre les mails")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.add_argument("--jours", type=int, default=30)
    p.add_argument("--lot", type=int, default=50)
    p.add_argument("--limite", type=int, help="au plus N mails par dossier (les plus récents)")
    p.set_defaults(func=cmd_scan)
    p = sous.add_parser("etat", help="résumé de la base")
    p.set_defaults(func=cmd_etat)
    p = sous.add_parser("trier", help="trie les mails reçus (règles, puis IA) ; rien ne touche la boîte")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.add_argument("--limite", type=int, help="au plus N mails (les plus récents)")
    p.add_argument("--refaire", action="store_true", help="retrie aussi les mails déjà triés (sauf corrigés)")
    p.add_argument("--categorie", help="retrie seulement les mails de cette catégorie (retenue ou proposée par l'IA)")
    p.set_defaults(func=cmd_trier)
    p = sous.add_parser("rapport-tri", help="répartition, coût et échantillon à relire")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.add_argument("--echantillon", type=int, default=40)
    p.set_defaults(func=cmd_rapport_tri)
    p = sous.add_parser("synchroniser", help="nouveaux mails et présence dans la boîte (lecture seule)")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.add_argument("--jours", type=int, default=30)
    p.set_defaults(func=cmd_synchroniser)
    p = sous.add_parser("elements", help="transforme les décisions en éléments et lignes de Flux ; rien ne touche la boîte")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.add_argument("--refaire", action="store_true", help="repart de zéro pour ce compte (éléments, Flux, envois)")
    p.set_defaults(func=cmd_elements)
    p = sous.add_parser("rapport-elements", help="éléments par type, suivis et Flux, sans corps de mail")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.set_defaults(func=cmd_rapport_elements)
    p = sous.add_parser("mode", help="affiche ou change le mode d une boîte (inactif, simulation, reel)")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.add_argument("mode", nargs="?", choices=["inactif", "simulation", "reel"])
    p.set_defaults(func=cmd_mode)
    p = sous.add_parser("planifier", help="planifie le sort des mails triés et la purge (file d actions)")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.set_defaults(func=cmd_planifier)
    p = sous.add_parser("executer-actions", help="exécute les actions prêtes (simulées hors mode reel)")
    p.add_argument("--compte", choices=list(COMPTES))
    p.add_argument("--maintenant", action="store_true", help="sans attendre le délai d annulation")
    p.set_defaults(func=cmd_executer_actions)
    p = sous.add_parser("annuler", help="annule un geste ou une action pas encore exécutés")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--geste", type=int)
    g.add_argument("--action", type=int)
    p.set_defaults(func=cmd_annuler)
    p = sous.add_parser("supprimer", help="✕ sur un élément ou une ligne du Flux")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--element", type=int)
    g.add_argument("--flux", type=int)
    p.set_defaults(func=cmd_supprimer)
    p = sous.add_parser("restaurer", help="remet un mail dans la boîte de réception")
    p.add_argument("--mail", type=int, required=True)
    p.set_defaults(func=cmd_restaurer)
    p = sous.add_parser("purger", help="planifie la purge vers la Corbeille (J+purge_jours)")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.add_argument("--date", help="AAAA-MM-JJ : date du jour simulée")
    p.set_defaults(func=cmd_purger)
    p = sous.add_parser("rapport-actions", help="file d actions et emplacements")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.set_defaults(func=cmd_rapport_actions)
    p = sous.add_parser("verifier-emplacements", help="relit dans Gmail l emplacement des mails déplacés")
    p.add_argument("--compte", choices=list(COMPTES), required=True)
    p.set_defaults(func=cmd_verifier_emplacements)
    p = sous.add_parser("serveur", help="API et front (waitress)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5002)
    p.set_defaults(func=cmd_serveur)
    p = sous.add_parser("passage", help="un passage : lecture, tri, éléments, actions (postroom-cycle.timer)")
    p.add_argument("--compte", choices=list(COMPTES))
    p.add_argument("--jours", type=int, help="avec --compte : fenêtre lue (ajout d une boîte)")
    p.add_argument("--verifier", action="store_true", help="relit aussi les emplacements dans Gmail (mode réel)")
    p.set_defaults(func=cmd_passage)
    p = sous.add_parser("actions-pretes", help="exécute les actions dont le délai est passé (postroom-actions.timer)")
    p.set_defaults(func=cmd_actions_pretes)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
