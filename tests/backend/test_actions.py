"""Actions sur les boîtes (jalon 4) : garde-fous d'écriture, file d'actions, gestes, purge, restauration
(faux serveur Gmail en mémoire, sans réseau)."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from postroom import actions, db
from postroom.boites.base import ErreurEcriture, LectureSeule
from postroom.boites.ecriture import Ecriture, EcrivainGmail, peut_ecrire
from postroom.config import Compte

QUAND = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
TOUS = "[Gmail]/Tous les messages"
CORBEILLE = "[Gmail]/Corbeille"


class FauxGmail:
    """Boîte Gmail minimale : chaque mail a un X-GM-MSGID, des libellés, et peut être dans la Corbeille."""

    def __init__(self, mails: dict[int, set[str]]):
        self.mails = {m: {"libelles": set(l), "corbeille": False} for m, l in mails.items()}
        self.libelles = set()
        self.ouvert = None
        self.journal: list[tuple] = []

    def list(self):
        lignes = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"',
                  b'(\\HasNoChildren \\Trash) "/" "[Gmail]/Corbeille"']
        lignes += [f'(\\HasNoChildren) "/" "{l}"'.encode() for l in sorted(self.libelles)]
        return "OK", lignes

    def create(self, nom):
        self.journal.append(("CREATE", nom))
        self.libelles.add(nom.strip('"'))
        return "OK", [b"ok"]

    def select(self, dossier, readonly=False):
        self.journal.append(("SELECT", dossier, readonly))
        self.ouvert = dossier.strip('"')
        return "OK", [str(len(self.mails)).encode()]

    def _visibles(self):
        if self.ouvert == CORBEILLE:
            return [m for m, e in self.mails.items() if e["corbeille"]]
        if self.ouvert == TOUS:
            return [m for m, e in self.mails.items() if not e["corbeille"]]
        return [m for m, e in self.mails.items() if not e["corbeille"] and "\\Inbox" in e["libelles"]]

    def uid(self, commande, *args):
        self.journal.append((commande, *args))
        if commande == "SEARCH":
            msgid = int(args[-1])
            return "OK", [str(msgid).encode() if msgid in self._visibles() else b""]
        if commande == "FETCH":
            uid = int(args[0])
            libs = " ".join(f'"{l}"' if not l.startswith("\\") else f'"\\\\{l[1:]}"'
                            for l in sorted(self.mails[uid]["libelles"]))
            return "OK", [f"1 (UID {uid} X-GM-MSGID {uid} X-GM-LABELS ({libs}))".encode()]
        if commande == "STORE":
            uid, operation, valeur = args
            nom = valeur.strip("()").strip('"').replace("\\\\", "\\")
            from postroom.boites.base import decoder_utf7
            nom = decoder_utf7(nom)
            if operation.startswith("+"):
                self.mails[int(uid)]["libelles"].add(nom)
            else:
                self.mails[int(uid)]["libelles"].discard(nom)
            return "OK", [b"ok"]
        if commande == "MOVE":
            uid, destination = args
            e = self.mails[int(uid)]
            if destination.strip('"') == CORBEILLE:
                e["corbeille"] = True
                e["libelles"].discard("\\Inbox")
            elif destination == "INBOX":
                e["corbeille"] = False
                e["libelles"].add("\\Inbox")
            return "OK", [b"ok"]
        raise AssertionError(commande)

    def logout(self):
        return "BYE", []

    def ecritures(self):
        return [j for j in self.journal if j[0] in ("STORE", "MOVE", "CREATE")]


def compte(cle="test", via=""):
    return Compte(cle=cle, nom="Test", fournisseur="gmail", hote="imap.example.com", utilisateur="user@example.com",
                  mot_de_passe="x", via=via)


def ecrivain(faux, cle="test", mode="reel"):
    return EcrivainGmail(compte(cle), mode, "Suppression", "Conservés", ouvrir=lambda c: faux)


# --- garde-fous --------------------------------------------------------------


def test_verrous():
    assert peut_ecrire("test", "reel")
    assert not peut_ecrire("test", "simulation")
    assert not peut_ecrire("perso1", "reel")
    with pytest.raises(ErreurEcriture):
        ecrivain(FauxGmail({}), cle="perso1")
    with pytest.raises(ErreurEcriture):
        ecrivain(FauxGmail({}), mode="simulation")


def test_enveloppe_refuse_le_reste():
    imap = Ecriture(FauxGmail({}), {"Suppression"}, {'"[Gmail]/Corbeille"', "INBOX"})
    for appel in (lambda: imap.expunge(), lambda: imap.delete("x"), lambda: imap.store("1", "+FLAGS", "\\Deleted"),
                  lambda: imap.uid("STORE", "1", "+FLAGS", "(\\Deleted)"), lambda: imap.uid("COPY", "1", "x"),
                  lambda: imap.uid("MOVE", "1", '"Autre"'), lambda: imap.uid("STORE", "1", "+X-GM-LABELS", "(Perso)"),
                  lambda: imap.create('"Perso"'), lambda: imap.uid("FETCH", "1", "(BODY[])")):
        with pytest.raises(ErreurEcriture):
            appel()


def test_lecture_seule_inchangee():
    imap = LectureSeule(FauxGmail({}))
    with pytest.raises(ErreurEcriture):
        imap.uid("STORE", "1", "+X-GM-LABELS", "(Suppression)")
    with pytest.raises(ErreurEcriture):
        imap.select("INBOX")


# --- opérations Gmail ----------------------------------------------------------


def test_libelles_crees_et_deplacements():
    f = FauxGmail({1: {"\\Inbox"}, 2: {"\\Inbox"}})
    ec = ecrivain(f)
    assert {"Suppression", "Conserv&AOk-s"} <= f.libelles  # Conservés en UTF-7 IMAP
    assert ec.appliquer("suppression", 1) == "suppression"
    assert f.mails[1]["libelles"] == {"Suppression"}
    assert ec.appliquer("conserves", 2) == "conserves"
    assert f.mails[2]["libelles"] == {"Conservés"}
    assert ec.emplacement(1) == "suppression" and ec.emplacement(2) == "conserves"
    n = len(f.ecritures())
    ec.appliquer("suppression", 1)  # rejouée : rien ne change
    assert len(f.ecritures()) == n
    ec.appliquer("suppression", 2)  # de Conservés vers Suppression
    assert f.mails[2]["libelles"] == {"Suppression"}


def test_corbeille_et_restauration():
    f = FauxGmail({1: {"\\Inbox"}})
    ec = ecrivain(f)
    ec.appliquer("suppression", 1)
    assert ec.appliquer("corbeille", 1) == "corbeille"
    assert f.mails[1]["corbeille"] and ec.emplacement(1) == "corbeille"
    assert ec.appliquer("corbeille", 1) == "corbeille"  # rejouée
    assert ec.appliquer("restaurer", 1) == "inbox"
    assert not f.mails[1]["corbeille"]
    assert f.mails[1]["libelles"] == {"\\Inbox"}
    assert not any(j[0] == "STORE" and "FLAGS" in j[2] for j in f.ecritures())  # jamais de \Deleted


def test_mail_introuvable():
    ec = ecrivain(FauxGmail({}))
    with pytest.raises(LookupError):
        ec.appliquer("suppression", 99)
    assert ec.emplacement(99) == "absent"


# --- file d'actions --------------------------------------------------------------


@pytest.fixture
def con(tmp_path):
    c = db.connecter(tmp_path / "t.db")
    db.migrer(c)
    c.execute("INSERT INTO comptes (cle, nom, fournisseur, mode) VALUES ('test', 'Test', 'gmail', 'simulation')")
    c.commit()
    return c


def mail(con, msgid, action, *, traite=True, emplacement="inbox"):
    cur = con.execute(
        """INSERT INTO mails (compte, dossier, gmail_msgid, objet, date, liens, emplacement, vu_le)
           VALUES ('test', 'principal', ?, 'objet', '2026-12-01T10:00:00+00:00', '[]', ?, '2026-12-01')""",
        (msgid, emplacement))
    con.execute(
        """INSERT INTO decisions (mail_id, categorie_auto, source, confiance, action, extraction, decide_le, traite_le)
           VALUES (?, 'offre', 'ia', 90, ?, ?, '2026-12-01', ?)""",
        (cur.lastrowid, action, json.dumps({}), "2026-12-01" if traite else None))
    con.commit()
    return cur.lastrowid


def element(con, mail_id):
    cur = con.execute("""INSERT INTO elements (type, cle, compte, mail_id, cree_le) VALUES ('offre', ?, 'test', ?, ?)""",
                      (f"mail:{mail_id}", mail_id, "2026-12-01"))
    con.execute("INSERT INTO element_mails VALUES (?, ?)", (cur.lastrowid, mail_id))
    con.commit()
    return cur.lastrowid


def test_planifier_selon_la_decision(con):
    a = mail(con, 1, "suppression")
    b = mail(con, 2, "conserves")
    mail(con, 3, "garder")
    mail(con, 4, "suppression", traite=False)
    mail(con, 5, "suppression", emplacement="ailleurs")
    r = actions.planifier(con, "test", QUAND)
    assert r.tri == {"suppression": 1, "conserves": 1}
    assert {x["mail_id"] for x in con.execute("SELECT mail_id FROM actions")} == {a, b}
    assert actions.planifier(con, "test", QUAND).tri == {}  # une seule fois


def test_inactif_ne_planifie_rien(con):
    con.execute("UPDATE comptes SET mode = 'inactif'")
    mail(con, 1, "suppression")
    assert actions.planifier(con, "test", QUAND).tri == {}


def test_simulation_puis_reel(con):
    m = mail(con, 1, "suppression")
    actions.planifier(con, "test", QUAND)
    f = FauxGmail({1: {"\\Inbox"}})
    fabrique = lambda cle, mode, s, c: ecrivain(f, cle, mode)
    r = actions.executer(con, "test", QUAND, ecrivain=fabrique)
    assert r.simulees == 1 and r.executees == 0 and f.ecritures() == []
    assert con.execute("SELECT emplacement FROM mails WHERE id = ?", (m,)).fetchone()[0] == "inbox"
    actions.changer_mode(con, "test", "reel", QUAND)
    assert actions.planifier(con, "test", QUAND).tri == {"suppression": 1}  # replanifiée pour de bon
    r = actions.executer(con, "test", QUAND, ecrivain=fabrique)
    assert r.executees == 1
    ligne = con.execute("SELECT emplacement, emplacement_depuis FROM mails WHERE id = ?", (m,)).fetchone()
    assert ligne["emplacement"] == "suppression" and ligne["emplacement_depuis"]
    assert f.mails[1]["libelles"] == {"Suppression"}


def test_geste_annule_avant_execution(con):
    con.execute("UPDATE comptes SET mode = 'reel'")
    m = mail(con, 1, "garder")
    e = element(con, m)
    g = actions.supprimer_element(con, e, QUAND)
    assert len(g["actions"]) == 1
    assert con.execute("SELECT supprime_le FROM elements WHERE id = ?", (e,)).fetchone()[0]
    f = FauxGmail({1: {"\\Inbox"}})
    fabrique = lambda cle, mode, s, c: ecrivain(f, cle, mode)
    assert actions.executer(con, "test", QUAND + timedelta(seconds=10), ecrivain=fabrique).executees == 0  # délai
    actions.annuler_geste(con, g["geste_id"], QUAND + timedelta(seconds=10))
    assert con.execute("SELECT supprime_le FROM elements WHERE id = ?", (e,)).fetchone()[0] is None
    assert actions.executer(con, "test", QUAND + timedelta(minutes=1), ecrivain=fabrique).executees == 0
    assert f.ecritures() == []


def test_geste_execute_puis_trop_tard(con):
    con.execute("UPDATE comptes SET mode = 'reel'")
    m = mail(con, 1, "garder")
    e = element(con, m)
    g = actions.supprimer_element(con, e, QUAND)
    f = FauxGmail({1: {"\\Inbox"}})
    fabrique = lambda cle, mode, s, c: ecrivain(f, cle, mode)
    assert actions.executer(con, "test", QUAND + timedelta(seconds=31), ecrivain=fabrique).executees == 1
    with pytest.raises(actions.ErreurGeste):
        actions.annuler_geste(con, g["geste_id"])


def test_flux_supprime_le_mail(con):
    con.execute("UPDATE comptes SET mode = 'reel'")
    m = mail(con, 1, "garder")
    fid = con.execute("INSERT INTO flux (mail_id, compte, heure, type) VALUES (?, 'test', '2026-12-01', 'Autres')",
                      (m,)).lastrowid
    g = actions.supprimer_flux(con, fid, QUAND)
    assert len(g["actions"]) == 1
    assert con.execute("SELECT masque_le FROM flux WHERE id = ?", (fid,)).fetchone()[0]


def test_purge_et_restauration(con):
    con.execute("UPDATE comptes SET mode = 'reel'")
    m = mail(con, 1, "suppression")
    e = element(con, m)
    f = FauxGmail({1: {"\\Inbox"}})
    fabrique = lambda cle, mode, s, c: ecrivain(f, cle, mode)
    actions.planifier(con, "test", QUAND)
    actions.executer(con, "test", QUAND, ecrivain=fabrique)
    assert actions.planifier_purge(con, "test", QUAND + timedelta(days=29)) == 0
    assert actions.planifier_purge(con, "test", QUAND + timedelta(days=30)) == 1
    actions.executer(con, "test", QUAND + timedelta(days=30), ecrivain=fabrique)
    assert f.mails[1]["corbeille"]
    con.execute("UPDATE elements SET retire_le = '2026-12-10', retire_motif = 'expire' WHERE id = ?", (e,))
    r = actions.restaurer(con, m, QUAND + timedelta(days=31))
    assert r["elements"] == [e]
    actions.executer(con, "test", QUAND + timedelta(days=31), ecrivain=fabrique)
    assert not f.mails[1]["corbeille"] and "\\Inbox" in f.mails[1]["libelles"]
    assert con.execute("SELECT emplacement FROM mails WHERE id = ?", (m,)).fetchone()[0] == "inbox"
    assert con.execute("SELECT retire_le FROM elements WHERE id = ?", (e,)).fetchone()[0] is None
    assert actions.planifier(con, "test", QUAND + timedelta(days=32)).tri == {}  # le tri ne le renvoie plus


def test_erreurs_et_abandon(con):
    con.execute("UPDATE comptes SET mode = 'reel'")
    mail(con, 1, "suppression")
    actions.planifier(con, "test", QUAND)

    def en_panne(cle, mode, s, c):
        raise OSError("réseau")

    for _ in range(3):
        r = actions.executer(con, "test", QUAND, ecrivain=en_panne)
    assert r.abandonnees == 1
    assert actions.executer(con, "test", QUAND, ecrivain=en_panne).erreurs == 0  # plus retentée


def test_mail_parti_de_gmail(con):
    con.execute("UPDATE comptes SET mode = 'reel'")
    m = mail(con, 1, "suppression")
    actions.planifier(con, "test", QUAND)
    f = FauxGmail({})
    r = actions.executer(con, "test", QUAND, ecrivain=lambda cle, mode, s, c: ecrivain(f, cle, mode))
    assert r.erreurs == 1
    assert con.execute("SELECT emplacement FROM mails WHERE id = ?", (m,)).fetchone()[0] == "ailleurs"
    assert actions.executer(con, "test", QUAND, ecrivain=lambda *a: ecrivain(f)).erreurs == 0
