"""Version de bureau compilée (Divix.exe) : sans console, une seule instance.

* Compilé sans console, Windows ne fournit pas de sys.stdout : les messages
  (pointeuses, erreurs, conflits de carte) vont dans un fichier journal,
  %LOCALAPPDATA%\\Divix Biometric\\journaux\\divix.log, limité en taille.
* Une seule instance à la fois : un deuxième lancement (icône cliquée alors
  que Divix tourne déjà depuis le démarrage de Windows) demande seulement à
  la première de réafficher sa fenêtre, sans relancer le serveur ni les fils
  des pointeuses, qui interrogeraient sinon les mêmes pointeuses en double.
"""

import os
import socket
import sys
import threading
from pathlib import Path

TAILLE_MAX_JOURNAL = 5 * 1024 * 1024
# Port local du verrou d'instance (127.0.0.1 seulement : jamais visible du réseau).
PORT_VERROU = 47213

_verrou_instance = None


def dossier_donnees():
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    dossier = Path(base) / "Divix Biometric"
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


class JournalTournant:
    """Fichier texte partagé par tous les fils ; repart sur un fichier neuf
    (l'ancien devient divix.log.1) au-delà de TAILLE_MAX_JOURNAL."""

    def __init__(self, chemin, taille_max=TAILLE_MAX_JOURNAL):
        self._chemin = Path(chemin)
        self._chemin.parent.mkdir(parents=True, exist_ok=True)
        self._taille_max = taille_max
        self._garde = threading.Lock()
        self._fichier = self._ouvrir()

    def _ouvrir(self):
        return open(self._chemin, "a", encoding="utf-8", errors="replace")

    def write(self, texte):
        with self._garde:
            self._fichier.write(texte)
            self._fichier.flush()
            if self._fichier.tell() > self._taille_max:
                self._fichier.close()
                ancien = self._chemin.with_name(self._chemin.name + ".1")
                if ancien.exists():
                    ancien.unlink()
                self._chemin.rename(ancien)
                self._fichier = self._ouvrir()
        return len(texte)

    def flush(self):
        with self._garde:
            self._fichier.flush()

    def isatty(self):
        return False


def rediriger_vers_fichier():
    """À appeler avant tout autre import quand il n'y a pas de console."""
    journal = JournalTournant(dossier_donnees() / "journaux" / "divix.log")
    sys.stdout = journal
    sys.stderr = journal
    return journal


def deja_lance():
    """Vrai si une autre instance de Divix tourne déjà sur cet ordinateur.

    Le verrou est un port local tenu ouvert tant que Divix tourne : Windows
    le libère tout seul quand le programme s'arrête, même brutalement. La
    première instance y écoute les demandes d'affichage (voir
    ecouter_demandes).
    """
    global _verrou_instance
    prise = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "nt":
        # Sans cette option, Windows laisserait un second programme réutiliser le port.
        prise.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        prise.bind(("127.0.0.1", PORT_VERROU))
        prise.listen(5)
    except OSError:
        prise.close()
        return True
    _verrou_instance = prise
    return False


def demander_affichage():
    """Depuis un second lancement : demande à l'instance en cours de
    réafficher sa fenêtre."""
    try:
        with socket.create_connection(("127.0.0.1", PORT_VERROU), timeout=3) as prise:
            prise.sendall(b"afficher")
    except OSError as erreur:
        print(f"[AVERTISSEMENT] Instance Divix en cours injoignable ({erreur}).")


def ecouter_demandes(afficher):
    """Dans l'instance en cours : appelle afficher() à chaque second lancement."""
    if _verrou_instance is None:
        return

    def boucle():
        while True:
            try:
                connexion, _ = _verrou_instance.accept()
            except OSError:
                return  # verrou fermé : Divix s'arrête
            with connexion:
                try:
                    afficher()
                except Exception as erreur:
                    print(f"[AVERTISSEMENT] Fenêtre non réaffichée : {erreur}")

    threading.Thread(target=boucle, name="instance-unique", daemon=True).start()


def attendre_serveur(port, delai=20):
    """Attend que le serveur web réponde avant d'ouvrir la fenêtre (sinon
    elle afficherait une page d'erreur au premier chargement)."""
    import time

    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.2)
    return False
