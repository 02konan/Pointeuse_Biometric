import unittest
from unittest.mock import MagicMock

from zk.finger import Finger
from zk.user import User

from programme.transfert_utilisateurs import ErreurTransfert, TransfertUtilisateurs


def pointeuse(utilisateurs, empreintes=()):
    conn = MagicMock()
    conn.get_users.return_value = list(utilisateurs)
    conn.get_templates.return_value = list(empreintes)
    return conn


class TransfertTests(unittest.TestCase):
    def setUp(self):
        self.source = pointeuse(
            [
                User(1, "KOUASSI Jean", 0, "", "", "PROF001", 111),
                User(2, "YAO Awa", 14, "1234", "", "PROF002", 222),   # administratrice
                User(3, "KONAN Paul", 0, "", "", "PROF003", 333),
                User(4, "Sans identifiant", 0, "", "", "", 0),        # ignoré
            ],
            [Finger(1, 0, 1, b"empreinte-jean"), Finger(3, 6, 1, b"empreinte-paul")],
        )
        self.cible = pointeuse(
            [
                User(7, "YAO Awa", 14, "1234", "", "PROF002", 222),   # identique
                User(9, "Ancien nom", 0, "", "", "PROF003", 0),       # à mettre à jour
                User(12, "BAMBA Ali", 0, "", "", "PROF099", 111),     # possède déjà la carte 111
            ]
        )
        self.connexions = {"192.168.1.100": self.source, "192.168.1.204": self.cible}

    def service(self, connexions=None):
        connexions = connexions or self.connexions

        def ouvrir(ip):
            if ip not in connexions:
                raise TimeoutError("timed out")
            return connexions[ip]

        return TransfertUtilisateurs(connection_factory=MagicMock(), ouvrir_pointeuse=ouvrir)

    def test_cree_met_a_jour_et_protege_les_cartes(self):
        lus, [bilan] = self.service().transferer("192.168.1.100", [("Bâtiment B", "192.168.1.204")])

        self.assertEqual(lus, 3)
        self.assertEqual((bilan.crees, bilan.mis_a_jour, bilan.inchanges), (0, 1, 1))
        # PROF001 n'est pas créé : sa carte appartient déjà à PROF099 sur la cible.
        self.assertEqual(len(bilan.erreurs), 1)
        self.assertIn("carte 111", bilan.erreurs[0])
        self.cible.set_user.assert_called_once_with(
            uid=9, name="KONAN Paul", privilege=0, password="", group_id="", user_id="PROF003", card=333
        )
        self.cible.enable_device.assert_called_once()
        self.cible.disconnect.assert_called_once()

    def test_cree_avec_un_numero_interne_libre(self):
        self.cible.get_users.return_value = [User(7, "X", 0, "", "", "PROF050", 0)]
        _, [bilan] = self.service().transferer("192.168.1.100", [("B", "192.168.1.204")])

        self.assertEqual(bilan.crees, 3)
        uids = [appel.kwargs["uid"] for appel in self.cible.set_user.call_args_list]
        self.assertEqual(uids, [8, 9, 10])
        self.assertEqual(self.cible.set_user.call_args_list[1].kwargs["privilege"], 14)

    def test_empreintes_renumerotees_pour_la_cible(self):
        _, [bilan] = self.service().transferer(
            "192.168.1.100", [("B", "192.168.1.204")], avec_empreintes=True
        )

        self.assertEqual(bilan.empreintes, 1)  # PROF003 ; PROF001 bloqué par la carte
        utilisateur, doigts = self.cible.save_user_template.call_args.args
        self.assertEqual((utilisateur.uid, utilisateur.user_id), (9, "PROF003"))
        self.assertEqual([(d.uid, d.fid, d.template) for d in doigts], [(9, 6, b"empreinte-paul")])

    def test_cible_hors_ligne_sans_bloquer_les_autres(self):
        autre = pointeuse([])
        connexions = dict(self.connexions, **{"192.168.1.209": autre})
        _, bilans = self.service(connexions).transferer(
            "192.168.1.100", [("Hors ligne", "192.168.1.207"), ("C", "192.168.1.209")]
        )

        self.assertFalse(bilans[0].joignable)
        self.assertIn("injoignable", bilans[0].erreurs[0])
        self.assertEqual(bilans[1].crees, 3)

    def test_source_injoignable(self):
        with self.assertRaises(ErreurTransfert):
            self.service().transferer("192.168.1.250", [("B", "192.168.1.204")])

    def test_la_source_n_est_jamais_une_cible(self):
        _, bilans = self.service().transferer("192.168.1.100", [("A", "192.168.1.100")])
        self.assertEqual(bilans, [])
        self.source.set_user.assert_not_called()


if __name__ == "__main__":
    unittest.main()
