
import sys
import threading
import time
from datetime import datetime
import pymysql
from zk import ZK

from programme.base_donnee import connexion

PORT = 4370
DELAI_CONNEXION = 5          # secondes avant d'abandonner une connexion
INTERVALLE_POINTAGES = 15    # entre deux lectures des pointages
INTERVALLE_UTILISATEURS = 600
INTERVALLE_EMPREINTES = 1800
ATTENTE_MIN = 5              # première attente après un échec de connexion
ATTENTE_MAX = 120
INTERVALLE_LISTE = 60        # relecture de la table pointeuse
EMPREINTES_PAR_CYCLE = 100   # empreintes envoyées au plus par passage

TABLE_UTILISATEURS = """
CREATE TABLE IF NOT EXISTS utilisateurs_pointeuse (
    identifiant VARCHAR(32) NOT NULL PRIMARY KEY,
    nom VARCHAR(64) NOT NULL DEFAULT '',
    carte BIGINT UNSIGNED NOT NULL DEFAULT 0,
    privilege SMALLINT NOT NULL DEFAULT 0,
    id_pointeuse_origine INT NULL,
    date_maj DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) DEFAULT CHARSET=utf8mb4
"""

JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]

_verrous = {}
_verrous_garde = threading.Lock()


def verrou(ip):
    """Verrou exclusif d'une pointeuse : à tenir pendant toute connexion."""
    with _verrous_garde:
        return _verrous.setdefault(ip, threading.Lock())


def journal(message):
    # Une seule écriture par ligne, retour à la ligne compris : avec print,
    # deux fils qui écrivent en même temps collaient leurs lignes.
    sortie = sys.stdout
    if sortie is not None:
        sortie.write(f"[{datetime.now():%H:%M:%S}] {message}\n")
        sortie.flush()


def ouvrir(ip, timeout=DELAI_CONNEXION):
    """Connexion directe, sans ping préalable : l'échec de connexion suffit
    à savoir qu'une pointeuse est injoignable, et le ping de Windows
    écrivait dans la console."""
    return ZK(ip, port=PORT, timeout=timeout, ommit_ping=True).connect()


class SurveillancePointeuse(threading.Thread):
    def __init__(self, id_pointeuse, ip, connection_factory=None):
        super().__init__(name=f"pointeuse-{id_pointeuse}", daemon=True)
        self.id_pointeuse = id_pointeuse
        self.ip = ip
        self._connection_factory = connexion if connection_factory is None else connection_factory
        self._arret = threading.Event()
        self.en_ligne = None
        self._prochaine = {"utilisateurs": 0.0, "empreintes": 0.0}

    @property
    def nom(self):
        return f"Pointeuse {self.id_pointeuse} ({self.ip})"

    def arreter(self):
        self._arret.set()

    def run(self):
        attente = ATTENTE_MIN
        while not self._arret.is_set():
            try:
                joignable = self._cycle()
            except Exception as erreur:  # le fil ne doit jamais mourir
                journal(f"{self.nom} : erreur inattendue : {erreur!r}")
                joignable = False
            if joignable:
                attente = ATTENTE_MIN
                pause = INTERVALLE_POINTAGES
            else:
                pause = attente
                attente = min(attente * 2, ATTENTE_MAX)
            self._arret.wait(pause)

    # ------------------------------------------------------------------

    def _cycle(self):
        """Un échange complet avec la pointeuse ; False si elle est injoignable."""
        with verrou(self.ip):
            try:
                conn = ouvrir(self.ip)
            except Exception as erreur:
                self._changer_etat(False, erreur)
                return False

            self._changer_etat(True)
            try:
                self._recuperer_pointages(conn)
                maintenant = time.monotonic()
                if maintenant >= self._prochaine["utilisateurs"]:
                    self._synchroniser_utilisateurs(conn)
                    self._synchroniser_cartes(conn)
                    self._prochaine["utilisateurs"] = maintenant + INTERVALLE_UTILISATEURS
                if maintenant >= self._prochaine["empreintes"]:
                    self._sauvegarder_empreintes(conn)
                    self._distribuer_empreintes(conn)
                    self._prochaine["empreintes"] = maintenant + INTERVALLE_EMPREINTES
                return True
            except pymysql.MySQLError as erreur:
                # La base est en cause, pas la pointeuse : on réessaiera.
                journal(f"{self.nom} : base de données indisponible : {erreur}")
                return True
            except Exception as erreur:
                self._changer_etat(False, erreur)
                return False
            finally:
                for action in (conn.enable_device, conn.disconnect):
                    try:
                        action()
                    except Exception:
                        pass

    def _changer_etat(self, en_ligne, cause=None):
        if en_ligne == self.en_ligne:
            return
        premier_etat = self.en_ligne is None
        self.en_ligne = en_ligne
        if en_ligne:
            journal(f"{self.nom} : {'en ligne' if premier_etat else 'reconnectée'}.")
        else:
            journal(f"{self.nom} : hors ligne ({cause}). Nouvelles tentatives automatiques.")
        try:
            with self._connection_factory() as db:
                with db.cursor() as curseur:
                    curseur.execute(
                        "UPDATE pointeuse SET EstEnligne = %s WHERE idPointeuse = %s",
                        ("En ligne" if en_ligne else "Hors ligne", self.id_pointeuse),
                    )
                db.commit()
        except pymysql.MySQLError as erreur:
            journal(f"{self.nom} : état non enregistré en base : {erreur}")

    # ------------------------------------------------------------------
    # Pointages
    # ------------------------------------------------------------------

    def _recuperer_pointages(self, conn):
        enregistrements = conn.get_attendance() or []
        if not enregistrements:
            return
        with self._connection_factory() as db:
            with db.cursor() as curseur:
                # Dernier pointage propre à CETTE pointeuse : une horloge en
                # retard sur une autre ne fait plus perdre de pointages.
                curseur.execute(
                    "SELECT MAX(date_pointage) FROM pointages WHERE idPointeuse = %s",
                    (self.id_pointeuse,),
                )
                ligne = curseur.fetchone()
                dernier = ligne[0] if ligne else None
                nouveaux = sorted(
                    (r for r in enregistrements if dernier is None or r.timestamp > dernier),
                    key=lambda r: r.timestamp,
                )
                for enregistrement in nouveaux:
                    self._enregistrer_pointage(curseur, enregistrement)
            db.commit()
        if nouveaux:
            journal(f"{self.nom} : {len(nouveaux)} nouveau(x) pointage(s).")

    def _enregistrer_pointage(self, curseur, enregistrement):
        """1er pointage du jour = arrivée, 2e = départ, suivants = départ mis à jour."""
        employe, horodatage = enregistrement.user_id, enregistrement.timestamp
        jour = JOURS[horodatage.weekday()]
        curseur.execute(
            """
            SELECT COUNT(*) FROM pointages
            WHERE IDEmploye = %s AND DATE(date_pointage) = DATE(%s) AND idPointeuse = %s
            """,
            (employe, horodatage, self.id_pointeuse),
        )
        deja = curseur.fetchone()[0]
        if deja < 2:
            curseur.execute(
                """
                INSERT IGNORE INTO pointages (IDEmploye, date_pointage, jour_pointage, idPointeuse, Status)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (employe, horodatage, jour, self.id_pointeuse,
                 "Arrivée enregistrée" if deja == 0 else "Départ enregistré"),
            )
            return
        curseur.execute(
            """
            SELECT id FROM pointages
            WHERE IDEmploye = %s AND DATE(date_pointage) = DATE(%s) AND idPointeuse = %s
            ORDER BY date_pointage ASC LIMIT 1 OFFSET 1
            """,
            (employe, horodatage, self.id_pointeuse),
        )
        depart = curseur.fetchone()
        if depart:
            curseur.execute(
                "UPDATE pointages SET date_pointage = %s, Status = %s WHERE id = %s",
                (horodatage, "Départ enregistré", depart[0]),
            )

    # ------------------------------------------------------------------
    # Enseignants et empreintes
    # ------------------------------------------------------------------

    def _synchroniser_utilisateurs(self, conn):
        """Crée sur la pointeuse les enseignants de l'emploi du temps absents."""
        with self._connection_factory() as db:
            with db.cursor() as curseur:
                curseur.execute("SELECT DISTINCT professeur_code, professeur_nom FROM Programme")
                enseignants = curseur.fetchall()
        presents = {str(u.user_id) for u in conn.get_users()}
        manquants = [(code, nom) for code, nom in enseignants if code and str(code) not in presents]
        if not manquants:
            return
        conn.disable_device()
        try:
            for code, nom in manquants:
                try:
                    conn.set_user(user_id=str(code), name=str(nom or code)[:24])
                except Exception as erreur:
                    journal(f"{self.nom} : enseignant {code} non créé : {erreur}")
        finally:
            conn.enable_device()
        journal(f"{self.nom} : {len(manquants)} enseignant(s) ajouté(s).")

    def _sauvegarder_empreintes(self, conn):
        """Copie en base les empreintes de la pointeuse qui n'y sont pas encore."""
        conn.disable_device()
        try:
            utilisateurs = {u.uid: u for u in conn.get_users()}
            # Une seule requête pour toutes les empreintes, au lieu d'une par
            # utilisateur et par doigt.
            empreintes = conn.get_templates() or []
        finally:
            conn.enable_device()

        ajoutees = 0
        with self._connection_factory() as db:
            with db.cursor() as curseur:
                for empreinte in empreintes:
                    utilisateur = utilisateurs.get(empreinte.uid)
                    if utilisateur is None or not empreinte.size:
                        continue
                    curseur.execute(
                        "SELECT 1 FROM empreintes WHERE IDEmploye = %s AND IDEmpreinte = %s",
                        (utilisateur.user_id, empreinte.fid),
                    )
                    if curseur.fetchone():
                        continue
                    curseur.execute(
                        """
                        INSERT INTO empreintes (ID_DEVICE, IDEmploye, Nom, IDEmpreinte, Empreintes, IDPointeuse)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (utilisateur.uid, utilisateur.user_id, utilisateur.name,
                         empreinte.fid, empreinte.template, self.id_pointeuse),
                    )
                    ajoutees += 1
            db.commit()
        if ajoutees:
            journal(f"{self.nom} : {ajoutees} empreinte(s) sauvegardée(s).")


    # ------------------------------------------------------------------
    # Utilisateurs, cartes et empreintes partagés entre pointeuses
    # ------------------------------------------------------------------

    def _synchroniser_cartes(self, conn):
        """Partage les utilisateurs et leurs cartes entre pointeuses, via la base.

        Récupération : la pointeuse verse dans `utilisateurs_pointeuse` les
        utilisateurs (identifiant, nom, carte, droits) qui n'y sont pas, et
        les cartes qui y manquent. Distribution : elle reçoit les utilisateurs
        de la base qu'elle n'a pas, et les cartes qui lui manquent.

        Règle : compléter, jamais écraser. Une carte déjà présente n'est
        jamais remplacée (sinon deux pointeuses en désaccord se corrigeraient
        sans fin), et une carte détenue par un autre utilisateur sur la
        pointeuse n'est jamais réattribuée : le conflit est journalisé. Pour
        changer une carte, utiliser le transfert manuel de la page Pointeuses.
        Les codes PIN ne sont ni enregistrés en base ni copiés.
        """
        utilisateurs = [u for u in conn.get_users() if str(u.user_id or "").strip()]
        sur_pointeuse = {str(u.user_id).strip(): u for u in utilisateurs}

        with self._connection_factory() as db:
            with db.cursor() as curseur:
                curseur.execute("SELECT identifiant, nom, carte, privilege FROM utilisateurs_pointeuse")
                reference = {str(i): (n or "", int(c or 0), int(p or 0)) for i, n, c, p in curseur.fetchall()}

                versees = 0
                for identifiant, u in sur_pointeuse.items():
                    carte = int(u.card or 0)
                    connu = reference.get(identifiant)
                    if connu is None:
                        curseur.execute(
                            "INSERT INTO utilisateurs_pointeuse (identifiant, nom, carte, privilege, id_pointeuse_origine) "
                            "VALUES (%s, %s, %s, %s, %s)",
                            (identifiant, str(u.name or "")[:64], carte, int(u.privilege or 0), self.id_pointeuse),
                        )
                        reference[identifiant] = (str(u.name or ""), carte, int(u.privilege or 0))
                        versees += 1
                    elif carte and not connu[1]:
                        curseur.execute(
                            "UPDATE utilisateurs_pointeuse SET carte = %s WHERE identifiant = %s AND carte = 0",
                            (carte, identifiant),
                        )
                        reference[identifiant] = (connu[0], carte, connu[2])
                        versees += 1
            db.commit()
        if versees:
            journal(f"{self.nom} : {versees} utilisateur(s) ou carte(s) récupéré(s) en base.")

        cartes = {int(u.card): i for i, u in sur_pointeuse.items() if int(u.card or 0)}
        prochain_uid = max([u.uid for u in utilisateurs] + [0]) + 1
        a_creer, a_completer, conflits = [], [], []
        for identifiant, (nom, carte, privilege) in reference.items():
            present = sur_pointeuse.get(identifiant)
            if present is not None and (not carte or int(present.card or 0)):
                continue  # rien à compléter
            if carte and cartes.get(carte, identifiant) != identifiant:
                conflits.append(f"{identifiant} : carte {carte} déjà détenue par {cartes[carte]}")
                if present is not None:
                    continue
                carte = 0  # l'utilisateur est créé, sans la carte en conflit
            if present is None:
                a_creer.append((identifiant, nom, carte, privilege))
            else:
                a_completer.append((present, carte))
            if carte:
                cartes[carte] = identifiant

        if a_creer or a_completer:
            conn.disable_device()
            try:
                for identifiant, nom, carte, privilege in a_creer:
                    try:
                        conn.set_user(uid=prochain_uid, name=nom[:24], privilege=privilege,
                                      user_id=identifiant, card=carte)
                        prochain_uid += 1
                    except Exception as erreur:
                        journal(f"{self.nom} : utilisateur {identifiant} non créé : {erreur}")
                for present, carte in a_completer:
                    try:
                        conn.set_user(uid=present.uid, name=present.name, privilege=present.privilege,
                                      password=present.password, group_id=present.group_id or "",
                                      user_id=present.user_id, card=carte)
                    except Exception as erreur:
                        journal(f"{self.nom} : carte de {present.user_id} non ajoutée : {erreur}")
            finally:
                conn.enable_device()
            journal(f"{self.nom} : {len(a_creer)} utilisateur(s) ajouté(s), {len(a_completer)} carte(s) complétée(s).")
        for conflit in conflits[:20]:
            journal(f"{self.nom} : conflit de carte, {conflit} (non modifié).")

    def _distribuer_empreintes(self, conn):
        """Envoie à la pointeuse les empreintes de la base qui lui manquent
        (jamais de remplacement d'une empreinte déjà présente)."""
        from zk.finger import Finger

        utilisateurs = {str(u.user_id).strip(): u for u in conn.get_users() if str(u.user_id or "").strip()}
        presentes = {(e.uid, e.fid) for e in (conn.get_templates() or [])}
        with self._connection_factory() as db:
            with db.cursor() as curseur:
                curseur.execute("SELECT IDEmploye, IDEmpreinte, Empreintes FROM empreintes")
                lignes = curseur.fetchall()

        par_utilisateur, total, vus = {}, 0, set()
        for identifiant, doigt, modele in lignes:
            u = utilisateurs.get(str(identifiant).strip())
            cle = (str(identifiant).strip(), int(doigt))
            if u is None or not modele or cle in vus or (u.uid, int(doigt)) in presentes:
                continue
            vus.add(cle)
            par_utilisateur.setdefault(cle[0], (u, []))[1].append(Finger(u.uid, int(doigt), 1, bytes(modele)))
            total += 1
            if total >= EMPREINTES_PAR_CYCLE:
                break  # la suite au prochain passage : la pointeuse n'est pas bloquée longtemps

        if not par_utilisateur:
            return
        envoyees = 0
        conn.disable_device()
        try:
            for u, doigts in par_utilisateur.values():
                try:
                    conn.save_user_template(u, doigts)
                    envoyees += len(doigts)
                except Exception as erreur:
                    journal(f"{self.nom} : empreintes de {u.user_id} non envoyées : {erreur}")
        finally:
            conn.enable_device()
        journal(f"{self.nom} : {envoyees} empreinte(s) reçue(s) depuis la base.")


class SuperviseurPointeuses:
    """Démarre un fil par pointeuse et suit les changements de la table."""

    def __init__(self, connection_factory=None, fabrique_surveillance=SurveillancePointeuse):
        self._connection_factory = connexion if connection_factory is None else connection_factory
        self._fabrique = fabrique_surveillance
        self._surveillances = {}
        self._fil = None
        self._table_prete = False

    def demarrer(self):
        if self._fil and self._fil.is_alive():
            return
        self._fil = threading.Thread(target=self._boucle, name="superviseur-pointeuses", daemon=True)
        self._fil.start()

    def _boucle(self):
        while True:
            try:
                self.actualiser()
            except Exception as erreur:
                journal(f"Superviseur : liste des pointeuses illisible : {erreur}")
            time.sleep(INTERVALLE_LISTE)

    def actualiser(self):
        with self._connection_factory() as db:
            with db.cursor() as curseur:
                if not self._table_prete:
                    # Table des utilisateurs partagés, créée au premier démarrage.
                    curseur.execute(TABLE_UTILISATEURS)
                    db.commit()
                    self._table_prete = True
                curseur.execute("SELECT idPointeuse, AdresseIp FROM pointeuse")
                lignes = curseur.fetchall()
        voulues = {id_p: (ip or "").strip() for id_p, ip in lignes if (ip or "").strip()}

        for id_p, surveillance in list(self._surveillances.items()):
            if voulues.get(id_p) != surveillance.ip or not surveillance.is_alive():
                surveillance.arreter()
                del self._surveillances[id_p]

        for id_p, ip in voulues.items():
            if id_p not in self._surveillances:
                surveillance = self._fabrique(id_p, ip, self._connection_factory)
                self._surveillances[id_p] = surveillance
                surveillance.start()
                journal(f"Surveillance démarrée : pointeuse {id_p} ({ip}).")

    def etats(self):
        return {id_p: s.en_ligne for id_p, s in self._surveillances.items()}


superviseur = SuperviseurPointeuses()
