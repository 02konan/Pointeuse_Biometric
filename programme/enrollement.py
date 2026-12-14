
import time

from programme.base_donnee import connexion
from programme.pointeuses import journal, ouvrir, verrou

ATTENTE_VERROU = 30  
# Vérification de l'empreinte après l'enrôlement : quelques essais, la
# pointeuse pouvant mettre un instant à enregistrer le modèle.
ESSAIS_VERIFICATION = 3
PAUSE_VERIFICATION = 1.5


class FingerprintEnrollmentService:
    def __init__(self, connection_factory=None):
        self._connection_factory = (
            connexion if connection_factory is None else connection_factory
        )
        self._verrous_tenus = {}
        self._ouvrir = lambda ip: ouvrir(ip, timeout=20)

    def pointeuses_candidates(self):
        with self._connection_factory() as db:
            with db.cursor() as cursor:
                cursor.execute(
                    "SELECT AdresseIp FROM pointeuse "
                    "ORDER BY (EstEnligne = 'En ligne') DESC, idPointeuse"
                )
                return [ip.strip() for (ip,) in cursor.fetchall() if ip and ip.strip()]

    @staticmethod
    def _find_user(conn, user_id):
        return next(
            (user for user in conn.get_users() if str(user.user_id) == str(user_id)),
            None,
        )

    def _open_connection(self):
       
        for ip in self.pointeuses_candidates():
            acces = verrou(ip)
            if not acces.acquire(timeout=ATTENTE_VERROU):
                journal(f"Enrôlement : pointeuse {ip} occupée, essai de la suivante.")
                continue
            try:
                conn = self._ouvrir(ip)
            except Exception as erreur:
                acces.release()
                journal(f"Enrôlement : pointeuse {ip} injoignable ({erreur}).")
                continue
            self._verrous_tenus[id(conn)] = acces
            return None, conn, ip
        print("❌ Aucune pointeuse en ligne disponible pour l'enrôlement.")
        return None

    def _fermer(self, connexion_pointeuse):
        conn = connexion_pointeuse[1]
        try:
            conn.disconnect()
            print("Déconnecté de la pointeuse")
        except Exception:
            pass  # déjà fermée (voir enroler_utilisateur)
        finally:
            acces = self._verrous_tenus.pop(id(conn), None)
            if acces is not None:
                acces.release()

    @staticmethod
    def _empreinte(conn, uid, finger_index):
        """Modèle d'empreinte présent sur la pointeuse pour ce doigt, ou None.

        Lecture groupée (get_templates), celle de la sauvegarde automatique
        qui fonctionne sur les pointeuses en place ; get_user_template, que
        certains firmwares ne gèrent pas, sert seulement de repli.
        """
        try:
            for modele in conn.get_templates() or []:
                if modele.uid == int(uid) and modele.fid == int(finger_index) and modele.size:
                    return bytes(modele.template)
        except Exception:
            pass
        try:
            modele = conn.get_user_template(uid=int(uid), temp_id=int(finger_index))
            if modele is not None and modele.size:
                return bytes(modele.template)
        except Exception:
            pass
        return None

    def _empreinte_enregistree(self, ip, uid, finger_index, avant):
        """Nouvelle empreinte de ce doigt sur la pointeuse, ou None.

        Lue par une connexion neuve : après un enrôlement dont pyzk n'a pas
        compris la fin, la première connexion est inutilisable.
        """
        for essai in range(ESSAIS_VERIFICATION):
            if essai:
                time.sleep(PAUSE_VERIFICATION)
            try:
                conn = self._ouvrir(ip)
            except Exception:
                continue
            try:
                apres = self._empreinte(conn, uid, finger_index)
            finally:
                try:
                    conn.disconnect()
                except Exception:
                    pass
            if apres is not None and apres != avant:
                return apres
        return None

    def _memoriser(self, ip, uid, user_id, nom, finger_index, modele):
        """Enregistre tout de suite l'empreinte en base, sans attendre la
        sauvegarde automatique (30 min) : la page Employés affiche ainsi
        l'employé comme enrôlé dès son retour."""
        if not modele:
            return
        try:
            with self._connection_factory() as db:
                with db.cursor() as cursor:
                    cursor.execute("SELECT idPointeuse FROM pointeuse WHERE TRIM(AdresseIp) = %s LIMIT 1", (ip,))
                    ligne = cursor.fetchone()
                    if not ligne:
                        return
                    cursor.execute(
                        "SELECT 1 FROM empreintes WHERE IDEmploye = %s AND IDEmpreinte = %s",
                        (str(user_id), int(finger_index)),
                    )
                    if cursor.fetchone():
                        # Ré-enrôlement du même doigt : la nouvelle empreinte remplace l'ancienne.
                        cursor.execute(
                            "UPDATE empreintes SET Empreintes = %s, ID_DEVICE = %s, IDPointeuse = %s "
                            "WHERE IDEmploye = %s AND IDEmpreinte = %s",
                            (modele, int(uid), ligne[0], str(user_id), int(finger_index)),
                        )
                    else:
                        cursor.execute(
                            "INSERT INTO empreintes (ID_DEVICE, IDEmploye, Nom, IDEmpreinte, Empreintes, IDPointeuse) "
                            "VALUES (%s, %s, %s, %s, %s, %s)",
                            (int(uid), str(user_id), str(nom), int(finger_index), modele, ligne[0]),
                        )
                db.commit()
        except Exception as erreur:
            journal(f"Enrôlement de {user_id} : empreinte non enregistrée en base ({erreur}), "
                    "elle le sera à la prochaine sauvegarde automatique.")

    def _memoriser_carte(self, user_id, nom, card_number):
        """Enregistre tout de suite la carte dans utilisateurs_pointeuse (table
        du partage entre pointeuses) : la page Employés est à jour aussitôt."""
        try:
            with self._connection_factory() as db:
                with db.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO utilisateurs_pointeuse (identifiant, nom, carte) VALUES (%s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE carte = VALUES(carte)",
                        (str(user_id), str(nom)[:64], int(card_number)),
                    )
                db.commit()
        except Exception as erreur:
            journal(f"Enrôlement de la carte de {user_id} : non enregistrée en base ({erreur}), "
                    "elle le sera à la prochaine synchronisation.")

    def enroler_utilisateur(self, uid=None, user_id:str="", name:str="", finger_index:int=0):
        connexion_pointeuse = None
        try:
            connexion_pointeuse = self._open_connection()
            if connexion_pointeuse is None:
                return False
            _, conn, pointeuse = connexion_pointeuse
            print(f"Connecté à la pointeuse {pointeuse}")
            utilisateur_existant = self._find_user(conn, user_id)
            if uid is None:
                uid = utilisateur_existant.uid if utilisateur_existant else conn.next_uid
            if utilisateur_existant is None:
                conn.set_user(uid=int(uid), name=str(name), user_id=str(user_id))
            avant = self._empreinte(conn, uid, finger_index)
            print(f"Placez le doigt pour enrôler {name} (ID={user_id})...")
            # Avec certains firmwares, pyzk ne reconnaît pas la fin de
            # l'enrôlement : il renvoie False, ou lève une exception au bout de
            # 60 s d'attente, alors que l'empreinte est bien enregistrée.
            try:
                signale = conn.enroll_user(uid=int(uid), temp_id=int(finger_index), user_id=str(user_id))
            except Exception as erreur:
                journal(f"Enrôlement de {user_id} : fin non reconnue par pyzk ({erreur}), vérification sur la pointeuse.")
                signale = False
            if signale:
                print(f"Utilisateur {name} enrôlé avec succès (ID={user_id}, doigt={finger_index})")
                self._memoriser(pointeuse, uid, user_id, name, finger_index,
                                self._empreinte(conn, uid, finger_index))
                return True
            # Vérification sur la pointeuse elle-même, par une connexion neuve
            # (la pointeuse n'en accepte souvent qu'une à la fois).
            try:
                conn.disconnect()
            except Exception:
                pass
            modele = self._empreinte_enregistree(pointeuse, uid, finger_index, avant)
            if modele is not None:
                print(f"Utilisateur {name} enrôlé avec succès (ID={user_id}, doigt={finger_index}), vérifié sur la pointeuse")
                self._memoriser(pointeuse, uid, user_id, name, finger_index, modele)
                return True
            print(f"Échec de l'enrôlement de l'utilisateur {name} (ID={user_id}, doigt={finger_index})")
            return False
        except Exception as e:
            print(f"Erreur pendant l’enrôlement : {e}")
            return False
        finally:
            if connexion_pointeuse is not None:
                self._fermer(connexion_pointeuse)

    def enroler_carte(self, user_id:str="", name:str="", card_number:int=0):
        connexion_pointeuse = None
        try:
            connexion_pointeuse = self._open_connection()
            if connexion_pointeuse is None:
                return False
            _, conn, pointeuse = connexion_pointeuse
            print(f"Connecté à la pointeuse {pointeuse}")
            utilisateur_existant = self._find_user(conn, user_id)
            for user in conn.get_users():
                if user.card == int(card_number) and str(user.user_id) != str(user_id):
                    print(f"Cette carte est déjà attribuée à l'utilisateur {user.user_id}.")
                    return False
            uid = utilisateur_existant.uid if utilisateur_existant else conn.next_uid
            # set_user de pyzk ne renvoie rien en cas de succès (il lève une
            # exception en cas d'échec) : tester son retour faisait conclure à
            # un échec à chaque fois. On relit plutôt la carte sur la pointeuse.
            conn.set_user(
                uid=int(uid),
                name=str(name),
                user_id=str(user_id),
                card=int(card_number),
            )
            enregistre = self._find_user(conn, user_id)
            if enregistre is None or int(enregistre.card or 0) != int(card_number):
                print(f"Carte non retrouvée sur la pointeuse pour {name} (ID={user_id}).")
                return False
            print(f"Carte enrôlée pour {name} (ID={user_id}).")
            self._memoriser_carte(user_id, name, card_number)
            return True
        except Exception as e:
            print(f"Erreur pendant l’enrôlement de la carte : {e}")
            return False
        finally:
            if connexion_pointeuse is not None:
                self._fermer(connexion_pointeuse)


_service = FingerprintEnrollmentService(connection_factory=connexion)
enroler_utilisateur = _service.enroler_utilisateur
enroler_carte = _service.enroler_carte
