"""API REST (jalon 5) : routes principales, gestes, corrections, règles, réglages, sécurité (sans réseau)."""

import json

import pytest

from postroom import db


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("POSTROOM_DB", str(tmp_path / "t.db"))
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><div id=app></div>")
    (dist / "assets" / "a.js").write_text("1")
    from postroom.app import creer_app

    app = creer_app(dist)
    c = db.connecter()
    c.execute("INSERT INTO comptes (cle, nom, fournisseur, adresse, mode) VALUES ('perso1', 'Principale', 'gmail', "
              "'moi@example.org', 'simulation')")
    c.execute("INSERT INTO comptes (cle, nom, fournisseur, mode) VALUES ('perso2', 'Secondaire', 'gmail', 'simulation')")
    c.commit()
    c.close()
    return app.test_client()


def _mail(c, compte="perso1", categorie="offre", action="suppression", objet="objet", expediteur="Promo <promo@site.fr>",
          traite=True, emplacement="inbox", msgid=None):
    msgid = msgid or (c.execute("SELECT COALESCE(MAX(gmail_msgid), 0) + 1 FROM mails").fetchone()[0])
    cur = c.execute(
        """INSERT INTO mails (compte, dossier, gmail_msgid, thread_id, objet, expediteur, date, corps_texte, liens,
             emplacement, vu_le) VALUES (?, 'principal', ?, '1234', ?, ?, '2026-12-20T10:00:00+00:00', ?, '[]', ?, 'x')""",
        (compte, msgid, objet, expediteur, "Bonjour,\n\nTexte du mail.", emplacement))
    c.execute(
        """INSERT INTO decisions (mail_id, categorie_auto, source, confiance, action, extraction, decide_le, traite_le)
           VALUES (?, ?, 'ia', 55, ?, '{}', 'x', ?)""", (cur.lastrowid, categorie, action, "x" if traite else None))
    c.commit()
    return cur.lastrowid


def _element(c, mail_id, type_="offre", compte="perso1", **champs):
    cur = c.execute(
        """INSERT INTO elements (type, categorie, cle, compte, titre, mail_id, date, cree_le, priorite, echeance)
           VALUES (?, ?, ?, ?, ?, ?, '2026-12-20T10:00:00+00:00', 'x', ?, ?)""",
        (type_, champs.get("categorie", type_), f"mail:{mail_id}", compte, champs.get("titre", "Titre"), mail_id,
         champs.get("priorite"), champs.get("echeance")))
    c.execute("INSERT INTO element_mails VALUES (?, ?)", (cur.lastrowid, mail_id))
    c.commit()
    return cur.lastrowid


def test_status_et_front(client):
    r = client.get("/api/status").get_json()
    assert r["service"] == "jamais lancé" and {x["cle"] for x in r["comptes"]} == {"perso1", "perso2"}
    assert client.get("/").status_code == 200
    reponse = client.get("/inbox/reply")  # repli du router
    assert reponse.status_code == 200 and b"id=app" in reponse.data
    assert "default-src 'self'" in reponse.headers["Content-Security-Policy"]
    assert client.get("/assets/a.js").headers["Cache-Control"].startswith("public")
    assert client.get("/api/inconnu").status_code == 404
    assert client.get("/../config/accounts.env").status_code in (200, 404)  # jamais le fichier
    assert b"PASS" not in client.get("/../config/accounts.env").data


def test_listes_et_filtre_boite(client):
    c = db.connecter()
    e1 = _element(c, _mail(c), "offre")
    _element(c, _mail(c, compte="perso2"), "offre", compte="perso2")
    _element(c, _mail(c, categorie="a_repondre", action="garder"), "reponse", categorie="a_repondre", priorite="haute")
    assert len(client.get("/api/notifs/offers").get_json()) == 2
    assert [x["id"] for x in client.get("/api/notifs/offers?box=perso1").get_json()] == [e1]
    assert client.get("/api/inbox/reply").get_json()[0]["priorite"] == "haute"
    assert client.get("/api/notifs/inconnu").status_code == 404
    home = client.get("/api/home").get_json()
    assert len(home["offers"]) == 2 and len(home["reply"]) == 1
    assert client.get("/api/status").get_json()["non_lus"]["notifs"] == 2


def test_lu_et_suppression_annulee(client):
    c = db.connecter()
    m = _mail(c, categorie="a_repondre", action="garder")
    e = _element(c, m, "reponse", categorie="a_repondre")
    assert client.post("/api/items/%d/read" % e, json={"lu": True}).get_json()["lu"] is True
    r = client.delete("/api/items/%d" % e).get_json()
    assert r["ok"] and len(r["actions"]) == 1
    assert client.get("/api/inbox/reply").get_json() == []
    assert client.post("/api/gestes/%d/cancel" % r["geste_id"]).get_json()["ok"]
    assert len(client.get("/api/inbox/reply").get_json()) == 1


def test_flux_et_mail(client):
    c = db.connecter()
    m = _mail(c)
    f = c.execute("INSERT INTO flux (mail_id, compte, heure, type, icone, texte) VALUES (?, 'perso1', "
                  "'2026-12-20T10:00:00+00:00', 'Promos', 'sell', 'Promo')", (m,)).lastrowid
    c.commit()
    lignes = client.get("/api/flux?type=Promos").get_json()
    assert lignes[0]["gmail"].endswith("#all/4d2")  # 1234 en hexadécimal
    assert client.get("/api/flux?type=Paiements").get_json() == []
    detail = client.get("/api/mails/%d" % m).get_json()
    assert detail["paragraphes"] == ["Bonjour,", "Texte du mail."] and detail["adresse"] == "promo@site.fr"
    assert client.delete("/api/flux/%d" % f).get_json()["ok"]
    assert client.get("/api/flux").get_json() == []


def test_correction_propose_une_regle(client):
    c = db.connecter()
    m = _mail(c, categorie="a_trier", action="garder", traite=False)
    d = c.execute("SELECT id FROM decisions WHERE mail_id = ?", (m,)).fetchone()[0]
    assert len(client.get("/api/debug/tri").get_json()) == 1
    r = client.post("/api/tri/%d/validate" % d, json={"categorie": "offre"}).get_json()
    assert r["action"] == "suppression" and r["regle"]["etat"] == "proposee" and r["regle"]["valeur"] == "promo@site.fr"
    assert client.get("/api/debug/tri").get_json() == []
    assert len(client.get("/api/notifs/offers").get_json()) == 1  # élément reconstruit
    assert client.post("/api/rules/%d/accept" % r["regle"]["id"]).get_json()["ok"]
    regle = [x for x in client.get("/api/rules").get_json() if x["id"] == r["regle"]["id"]][0]
    assert regle["etat"] == "active"
    corrigees = client.get("/api/debug/decisions?fixed=1").get_json()
    assert corrigees[0]["categorie_auto"] == "a_trier" and corrigees[0]["corrige"]
    assert client.post("/api/decisions/%d/category" % d, json={"categorie": "inconnue"}).status_code == 400


def test_regles_jamais_effacees(client):
    r = client.post("/api/rules", json={"type": "domaine", "valeur": "Exemple.org", "categorie": "offre"}).get_json()
    assert client.post("/api/rules", json={"type": "domaine", "valeur": "exemple.org", "categorie": "offre"}).status_code == 409
    assert client.delete("/api/rules/%d" % r["id"]).get_json()["ok"]
    c = db.connecter()
    assert c.execute("SELECT etat FROM regles WHERE id = ?", (r["id"],)).fetchone()[0] == "refusee"


def test_reglages(client):
    assert client.put("/api/settings", json={"attente_jours": 6, "libelle_suppression": "Postroom-Suppr"}).get_json()["ok"]
    s = client.get("/api/settings").get_json()
    assert s["attente_jours"] == "6" and s["libelle_suppression"] == "Postroom-Suppr"
    assert client.put("/api/settings", json={"inconnu": 1}).status_code == 400
    assert client.put("/api/settings", json={"attente_jours": "abc"}).status_code == 400
    assert client.put("/api/settings", json={"libelle_conserves": "[Gmail]/Corbeille"}).status_code == 400


def test_comptes_et_mode(client, tmp_path, monkeypatch):
    comptes = client.get("/api/accounts").get_json()
    assert [x["cle"] for x in comptes] == ["perso1", "perso2", "voile", "cours", "test"]
    assert all("mot_de_passe" not in x for x in comptes)
    assert client.post("/api/accounts/perso1/mode", json={"mode": "reel"}).status_code == 409  # verrou du code
    assert client.post("/api/accounts/perso2/mode", json={"mode": "inactif"}).get_json()["mode"] == "inactif"
    assert client.post("/api/accounts/inconnu/mode", json={"mode": "inactif"}).status_code == 404


def test_ecrire_identifiants(tmp_path):
    from postroom.api import ecrire_identifiants

    f = tmp_path / "accounts.env"
    f.write_text("# entête\nPERSO1_HOST=imap.gmail.com\nPERSO1_USER=a@example.com\nPERSO1_PASS=ancien\n")
    ecrire_identifiants(f, "perso1", "imap.gmail.com", "a@example.com", "nouveau123")
    ecrire_identifiants(f, "voile", "imap.gmail.com", "v@example.com", "abcdabcdabcdabcd")
    texte = f.read_text()
    assert "PERSO1_PASS=nouveau123" in texte and "ancien" not in texte and "VOILE_USER=v@example.com" in texte
    assert texte.startswith("# entête") and oct(f.stat().st_mode)[-3:] == "600"


def test_origine_refusee(client):
    assert client.put("/api/settings", json={}, headers={"Origin": "http://ailleurs.example"}).status_code == 403
    assert client.put("/api/settings", json={}, headers={"Origin": "http://localhost"}).status_code == 200


def test_usage(client):
    r = client.get("/api/usage?period=day").get_json()
    assert r["passages"] == 0 and r["moteur"] in ("abonnement", "api")
