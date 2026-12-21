"""Écriture sur une boîte Gmail (jalon 4) : libellés Suppression et Conservés, Corbeille, restauration.

Deux verrous avant toute écriture :
1. la boîte est en mode « reel » dans la table comptes ;
2. sa clé figure dans ECRITURE_AUTORISEE, une constante du code élargie seulement à la mise en
   service (jalon 9), boîte par boîte, sur le go de Toma.

L'enveloppe `Ecriture` ne laisse passer que les commandes utiles : ajout ou retrait d'un libellé
(UID STORE ±X-GM-LABELS), déplacement vers la Corbeille ou la boîte de réception (UID MOVE), création
des libellés de Postroom. Jamais d'EXPUNGE, de drapeau \\Deleted, ni de suppression de dossier :
un mail purgé va dans la Corbeille de Gmail, qui le garde encore 30 jours.
"""

import re

from postroom.boites.base import ErreurEcriture, analyser_list, decoder_utf7, nom_imap, ouvrir_imap
from postroom.boites.gmail import analyser_fetch
from postroom.config import Compte

# boîtes où Postroom a le droit d'écrire (jalon 4 : la boîte de test seulement)
ECRITURE_AUTORISEE = frozenset({"test"})

INBOX = "\\Inbox"


def peut_ecrire(cle: str, mode: str | None) -> bool:
    return mode == "reel" and cle in ECRITURE_AUTORISEE


class Ecriture:
    """Enveloppe imaplib limitée aux commandes de Postroom."""

    PERMISES = {"capability", "list", "response", "noop", "logout"}

    def __init__(self, imap, libelles: set[str], destinations: set[str]):
        self._imap = imap
        self._libelles = set(libelles)  # noms décodés que Postroom peut poser, retirer ou créer
        self._destinations = set(destinations)  # noms IMAP (encodés) autorisés pour MOVE

    def select(self, dossier="INBOX", readonly=False):
        return self._imap.select(dossier, readonly=readonly)

    def create(self, dossier):
        nom = decoder_utf7(dossier.strip('"'))
        if nom not in self._libelles:
            raise ErreurEcriture(f"CREATE {nom} refusé")
        return self._imap.create(dossier)

    def uid(self, commande, *args):
        commande = commande.upper()
        if commande == "SEARCH":
            return self._imap.uid(commande, *args)
        if commande == "FETCH":
            elements = " ".join(str(a) for a in args[1:]).upper()
            if re.search(r"BODY\[|RFC822(?![.]SIZE)", elements.replace("BODY.PEEK[", "")):
                raise ErreurEcriture("FETCH sans PEEK refusé (poserait \\Seen)")
            return self._imap.uid(commande, *args)
        if commande == "STORE":
            _, operation, valeur = args
            if operation not in ("+X-GM-LABELS", "-X-GM-LABELS", "+X-GM-LABELS.SILENT", "-X-GM-LABELS.SILENT"):
                raise ErreurEcriture(f"STORE {operation} refusé")
            nom = valeur.strip("()").strip('"')
            nom = nom.replace('\\"', '"').replace("\\\\", "\\")
            if nom != INBOX and decoder_utf7(nom) not in self._libelles:
                raise ErreurEcriture(f"libellé {nom} refusé")
            return self._imap.uid(commande, *args)
        if commande == "MOVE":
            _, destination = args
            if destination not in self._destinations:
                raise ErreurEcriture(f"MOVE vers {destination} refusé")
            return self._imap.uid(commande, *args)
        raise ErreurEcriture(f"UID {commande} refusé")

    def __getattr__(self, nom):
        if nom in self.PERMISES:
            return getattr(self._imap, nom)
        raise ErreurEcriture(f"{nom} refusé")


def _citer(nom: str) -> str:
    return nom if nom == INBOX else nom_imap(nom)


class EcrivainGmail:
    """Applique les actions de Postroom sur une boîte Gmail.

    Chaque mail est retrouvé par X-GM-MSGID dans « Tous les messages », puis dans la Corbeille :
    son UID dans INBOX change quand on le déplace, son X-GM-MSGID jamais. Chaque opération peut être
    rejouée : si le mail est déjà en place, rien ne change.
    """

    def __init__(self, compte: Compte, mode: str | None, suppression: str, conserves: str, ouvrir=ouvrir_imap):
        if not peut_ecrire(compte.cle, mode):
            raise ErreurEcriture(f"écriture refusée sur {compte.cle} (mode {mode}, "
                                 f"autorisées : {', '.join(sorted(ECRITURE_AUTORISEE))})")
        # une boîte transférée (cours) a les identifiants de la boîte qui la reçoit (perso1) : on écrit
        # dans celle-ci, mais le verrou porte sur la clé de la boîte transférée
        self.compte = compte
        self.suppression = suppression
        self.conserves = conserves
        brut = ouvrir(compte)
        typ, lignes = brut.list()
        speciaux = analyser_list(lignes) if typ == "OK" else {}
        if "\\All" not in speciaux or "\\Trash" not in speciaux:
            raise RuntimeError("dossiers « Tous les messages » ou « Corbeille » introuvables (SPECIAL-USE)")
        self.tous = speciaux["\\All"]
        self.corbeille = speciaux["\\Trash"]
        existants = {decoder_utf7(n) for n in _noms(lignes)}
        self.imap = Ecriture(brut, {suppression, conserves}, {nom_imap(self.corbeille), "INBOX"})
        for libelle in (suppression, conserves):
            if libelle not in existants:
                typ, donnees = self.imap.create(nom_imap(libelle))
                if typ != "OK":
                    raise RuntimeError(f"CREATE {libelle} : {donnees!r}")
        self._ouvert = None

    # --- recherche ---------------------------------------------------------

    def _ouvrir(self, dossier: str) -> None:
        if self._ouvert != dossier:
            typ, donnees = self.imap.select(nom_imap(dossier))
            if typ != "OK":
                raise RuntimeError(f"SELECT {dossier} : {donnees!r}")
            self._ouvert = dossier

    def _chercher(self, dossier: str, msgid: int) -> int | None:
        self._ouvrir(dossier)
        typ, donnees = self.imap.uid("SEARCH", None, "X-GM-MSGID", str(msgid))
        if typ != "OK":
            raise RuntimeError(f"SEARCH : {donnees!r}")
        uids = (donnees[0] or b"").split()
        return int(uids[0]) if uids else None

    def localiser(self, msgid: int) -> tuple[str, int, list[str]] | None:
        """('tous' | 'corbeille', uid, libellés) ou None si le mail n'existe plus."""
        for ou, dossier in (("tous", self.tous), ("corbeille", self.corbeille)):
            uid = self._chercher(dossier, msgid)
            if uid is not None:
                typ, donnees = self.imap.uid("FETCH", str(uid), "(UID X-GM-MSGID X-GM-LABELS)")
                bruts = analyser_fetch(donnees) if typ == "OK" else []
                return ou, uid, (bruts[0].libelles if bruts else [])
        return None

    def emplacement(self, msgid: int) -> str:
        """Emplacement Postroom d'après Gmail : inbox · suppression · conserves · corbeille · ailleurs · absent."""
        trouve = self.localiser(msgid)
        if trouve is None:
            return "absent"
        ou, _, libelles = trouve
        if ou == "corbeille":
            return "corbeille"
        if INBOX in libelles:
            return "inbox"
        if self.suppression in libelles:
            return "suppression"
        if self.conserves in libelles:
            return "conserves"
        return "ailleurs"

    # --- opérations --------------------------------------------------------

    def _store(self, uid: int, operation: str, libelle: str) -> None:
        typ, donnees = self.imap.uid("STORE", str(uid), operation, f"({_citer(libelle)})")
        if typ != "OK":
            raise RuntimeError(f"STORE {operation} {libelle} : {donnees!r}")

    def _vers_libelle(self, msgid: int, libelle: str, autre: str) -> str:
        trouve = self.localiser(msgid)
        if trouve is None:
            raise LookupError("mail introuvable dans Gmail")
        ou, uid, libelles = trouve
        if ou == "corbeille":
            raise LookupError("mail déjà dans la Corbeille")
        self._ouvrir(self.tous)
        if libelle not in libelles:
            self._store(uid, "+X-GM-LABELS", libelle)
        if autre in libelles:
            self._store(uid, "-X-GM-LABELS", autre)
        if INBOX in libelles:
            self._store(uid, "-X-GM-LABELS", INBOX)
        return "suppression" if libelle == self.suppression else "conserves"

    def vers_suppression(self, msgid: int) -> str:
        return self._vers_libelle(msgid, self.suppression, self.conserves)

    def vers_conserves(self, msgid: int) -> str:
        return self._vers_libelle(msgid, self.conserves, self.suppression)

    def vers_corbeille(self, msgid: int) -> str:
        trouve = self.localiser(msgid)
        if trouve is None:
            raise LookupError("mail introuvable dans Gmail")
        ou, uid, _ = trouve
        if ou == "corbeille":
            return "corbeille"
        self._ouvrir(self.tous)
        typ, donnees = self.imap.uid("MOVE", str(uid), nom_imap(self.corbeille))
        if typ != "OK":
            raise RuntimeError(f"MOVE Corbeille : {donnees!r}")
        return "corbeille"

    def restaurer(self, msgid: int) -> str:
        """Remet le mail dans la boîte de réception et retire les libellés de Postroom."""
        trouve = self.localiser(msgid)
        if trouve is None:
            raise LookupError("mail introuvable dans Gmail")
        ou, uid, _ = trouve
        if ou == "corbeille":
            self._ouvrir(self.corbeille)
            typ, donnees = self.imap.uid("MOVE", str(uid), "INBOX")
            if typ != "OK":
                raise RuntimeError(f"MOVE INBOX : {donnees!r}")
            trouve = self.localiser(msgid)
            if trouve is None:
                raise LookupError("mail introuvable après sa sortie de la Corbeille")
            ou, uid, _ = trouve
        _, uid, libelles = trouve
        self._ouvrir(self.tous)
        if INBOX not in libelles:
            self._store(uid, "+X-GM-LABELS", INBOX)
        for libelle in (self.suppression, self.conserves):
            if libelle in libelles:
                self._store(uid, "-X-GM-LABELS", libelle)
        return "inbox"

    def appliquer(self, type_: str, msgid: int) -> str:
        operation = {"suppression": self.vers_suppression, "conserves": self.vers_conserves,
                     "corbeille": self.vers_corbeille, "restaurer": self.restaurer}[type_]
        return operation(msgid)

    def fermer(self) -> None:
        try:
            self.imap.logout()
        except Exception:
            pass


_NOM_LIST = re.compile(rb'\([^)]*\) (?:"[^"]*"|NIL) (.+)')


def _noms(lignes) -> list[str]:
    noms = []
    for ligne in lignes or []:
        if not isinstance(ligne, bytes):
            continue
        m = _NOM_LIST.match(ligne)
        if m:
            nom = m[1].decode().strip()
            if nom.startswith('"') and nom.endswith('"'):
                nom = nom[1:-1].replace('\\"', '"').replace("\\\\", "\\")
            noms.append(nom)
    return noms
