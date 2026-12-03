"""Copie des utilisateurs (identifiant, nom, carte, droits) d'une pointeuse
vers les autres, avec leurs empreintes si demandé.

Un utilisateur est reconnu par son identifiant (matricule), jamais par son
numéro interne (uid), qui diffère d'une pointeuse à l'autre :

* absent de la cible : il y est créé avec un numéro interne libre ;
* présent mais différent (nom, carte, droits, code) : il est mis à jour ;
* identique : rien n'est écrit.

Une carte déjà attribuée à un AUTRE utilisateur sur la cible n'est jamais
réattribuée : l'utilisateur est signalé en erreur pour vérification.

La source est lue en entier puis libérée avant d'écrire sur les cibles, une
par une : chaque pointeuse n'est ouverte que sous son propre verrou
(programme/pointeuses.py), sans jamais en tenir deux à la fois.
"""

from dataclasses import dataclass, field

import pymysql

from database.connection import DatabaseConfigurationError
from programme.base_donnee import connexion
from programme.pointeuses import journal, ouvrir, verrou

DELAI = 20  # secondes, les lectures complètes peuvent être longues


@dataclass
class BilanCible:
    nom: str
    ip: str
    crees: int = 0
    mis_a_jour: int = 0
    inchanges: int = 0
    empreintes: int = 0
    erreurs: list = field(default_factory=list)
    joignable: bool = True


class ErreurTransfert(Exception):
    pass


def _cle(utilisateur):
    return str(utilisateur.user_id).strip()


def _fiche(utilisateur):
    """Ce qui doit être identique d'une pointeuse à l'autre."""
    return (
        str(utilisateur.name or "").strip(),
        int(utilisateur.card or 0),
        int(utilisateur.privilege or 0),
        str(utilisateur.password or ""),
    )


class TransfertUtilisateurs:
    def __init__(self, connection_factory=None, ouvrir_pointeuse=None):
        self._connection_factory = connexion if connection_factory is None else connection_factory
        self._ouvrir = ouvrir_pointeuse or (lambda ip: ouvrir(ip, timeout=DELAI))

    def pointeuses(self):
        """[(id, nom, ip, état)] depuis la table pointeuse."""
        try:
            with self._connection_factory() as db:
                with db.cursor() as curseur:
                    curseur.execute(
                        "SELECT idPointeuse, NomPointeuse, AdresseIp, EstEnligne FROM pointeuse ORDER BY idPointeuse"
                    )
                    return [
                        (id_p, nom or f"Pointeuse {id_p}", (ip or "").strip(), etat)
                        for id_p, nom, ip, etat in curseur.fetchall()
                        if (ip or "").strip()
                    ]
        except (pymysql.MySQLError, DatabaseConfigurationError) as erreur:
            raise ErreurTransfert(f"Liste des pointeuses illisible : {erreur}")

    # ------------------------------------------------------------------

    def lire(self, ip, avec_empreintes):
        """Utilisateurs (et empreintes par identifiant) d'une pointeuse."""
        with verrou(ip):
            try:
                conn = self._ouvrir(ip)
            except Exception as erreur:
                raise ErreurTransfert(f"pointeuse source {ip} injoignable ({erreur})")
            try:
                utilisateurs = [u for u in conn.get_users() if _cle(u)]
                empreintes = {}
                if avec_empreintes:
                    par_uid = {u.uid: _cle(u) for u in utilisateurs}
                    for empreinte in conn.get_templates() or []:
                        identifiant = par_uid.get(empreinte.uid)
                        if identifiant and empreinte.size:
                            empreintes.setdefault(identifiant, []).append(empreinte)
                return utilisateurs, empreintes
            finally:
                try:
                    conn.disconnect()
                except Exception:
                    pass

    def transferer(self, ip_source, cibles, avec_empreintes=False):
        """Copie vers chaque cible [(nom, ip)] ; renvoie (nb lus, [BilanCible])."""
        utilisateurs, empreintes = self.lire(ip_source, avec_empreintes)
        journal(f"Transfert : {len(utilisateurs)} utilisateur(s) lu(s) sur {ip_source}.")
        bilans = []
        for nom, ip in cibles:
            if ip == ip_source:
                continue
            bilan = BilanCible(nom, ip)
            self._ecrire(ip, utilisateurs, empreintes, bilan)
            journal(
                f"Transfert vers {nom} ({ip}) : {bilan.crees} créé(s), {bilan.mis_a_jour} mis à jour, "
                f"{bilan.inchanges} inchangé(s), {bilan.empreintes} empreinte(s), {len(bilan.erreurs)} erreur(s)."
            )
            bilans.append(bilan)
        return len(utilisateurs), bilans

    def _ecrire(self, ip, utilisateurs, empreintes, bilan):
        with verrou(ip):
            try:
                conn = self._ouvrir(ip)
            except Exception as erreur:
                bilan.joignable = False
                bilan.erreurs.append(f"pointeuse injoignable ({erreur})")
                return
            try:
                conn.disable_device()
                existants = {_cle(u): u for u in conn.get_users() if _cle(u)}
                cartes = {int(u.card): _cle(u) for u in existants.values() if int(u.card or 0)}
                prochain_uid = max([u.uid for u in existants.values()] + [0]) + 1

                for source in utilisateurs:
                    identifiant = _cle(source)
                    nom, carte, privilege, code = _fiche(source)
                    proprietaire = cartes.get(carte) if carte else None
                    if proprietaire and proprietaire != identifiant:
                        bilan.erreurs.append(
                            f"{identifiant} ({nom}) : carte {carte} déjà attribuée à {proprietaire} sur cette pointeuse"
                        )
                        continue

                    cible = existants.get(identifiant)
                    try:
                        if cible is None:
                            uid = prochain_uid
                            prochain_uid += 1
                            conn.set_user(uid=uid, name=nom[:24], privilege=privilege, password=code,
                                          user_id=identifiant, card=carte)
                            bilan.crees += 1
                        elif _fiche(cible) != (nom, carte, privilege, code):
                            uid = cible.uid
                            conn.set_user(uid=uid, name=nom[:24], privilege=privilege, password=code,
                                          group_id=cible.group_id or "", user_id=identifiant, card=carte)
                            bilan.mis_a_jour += 1
                        else:
                            uid = cible.uid
                            bilan.inchanges += 1
                        if carte:
                            cartes[carte] = identifiant
                    except Exception as erreur:
                        bilan.erreurs.append(f"{identifiant} ({nom}) : {erreur}")
                        continue

                    doigts = empreintes.get(identifiant)
                    if doigts:
                        try:
                            self._copier_empreintes(conn, uid, nom, privilege, code, identifiant, carte, doigts)
                            bilan.empreintes += len(doigts)
                        except Exception as erreur:
                            bilan.erreurs.append(f"{identifiant} ({nom}) : empreintes non copiées ({erreur})")
            except Exception as erreur:
                bilan.erreurs.append(f"échec de la synchronisation ({erreur})")
            finally:
                for action in (conn.enable_device, conn.disconnect):
                    try:
                        action()
                    except Exception:
                        pass

    @staticmethod
    def _copier_empreintes(conn, uid, nom, privilege, code, identifiant, carte, doigts):
        from zk.finger import Finger
        from zk.user import User

        utilisateur = User(uid, nom[:24], privilege, code, "", identifiant, carte)
        # Les empreintes portent le numéro interne de la SOURCE : on les
        # renumérote avec celui de l'utilisateur sur la cible.
        conn.save_user_template(
            utilisateur, [Finger(uid, d.fid, d.valid, d.template) for d in doigts]
        )
