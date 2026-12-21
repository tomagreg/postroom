"""Application Flask : API REST (/api) et front compilé (frontend/dist), servis par waitress.

python -m postroom serveur [--host 100.67.37.21] [--port 5002]
Sans authentification : le service n'écoute que sur l'adresse Tailscale (ou en local pour les tests).
"""

from pathlib import Path

from flask import Flask, jsonify, send_from_directory

from postroom import config, db
from postroom.api import api

DIST = config.RACINE / "frontend" / "dist"

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")


def creer_app(dist: Path = DIST) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.json.ensure_ascii = False
    app.register_blueprint(api)
    con = db.connecter()
    db.migrer(con)
    con.close()

    @app.after_request
    def entetes(reponse):
        reponse.headers["Content-Security-Policy"] = CSP
        reponse.headers["X-Content-Type-Options"] = "nosniff"
        reponse.headers["Referrer-Policy"] = "no-referrer"
        reponse.headers["X-Frame-Options"] = "DENY"
        if reponse.mimetype == "application/json":
            reponse.headers["Cache-Control"] = "no-store"
        return reponse

    @app.get("/", defaults={"chemin": ""})
    @app.get("/<path:chemin>")
    def front(chemin):
        if chemin.startswith("api/"):
            return jsonify(error="introuvable", message="ressource introuvable"), 404
        fichier = dist / chemin
        if chemin and fichier.is_file() and dist in fichier.resolve().parents:
            reponse = send_from_directory(dist, chemin)
            if chemin.startswith("assets/"):  # noms avec empreinte : cache long
                reponse.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return reponse
        if not (dist / "index.html").is_file():
            return "front non compilé (cd frontend && npm run build)", 503
        reponse = send_from_directory(dist, "index.html")  # repli pour le router du front
        reponse.headers["Cache-Control"] = "no-cache"
        return reponse

    return app


def servir(hote: str = "127.0.0.1", port: int = 5002) -> None:
    from waitress import serve

    serve(creer_app(), host=hote, port=port, threads=8, ident="postroom")
