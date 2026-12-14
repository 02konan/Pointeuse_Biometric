import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from programme.enrollement import FingerprintEnrollmentService


class FingerprintEnrollmentServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = FingerprintEnrollmentService()
        self.connection = Mock()
        self.connection.get_users.return_value = []
        self.connection.next_uid = 12
        self.connection.set_user.return_value = True
        self.service._open_connection = Mock(
            return_value=("device", self.connection, "192.168.1.10")
        )

    def test_enrols_fingerprint_for_new_employee(self):
        self.connection.enroll_user.return_value = True

        result = self.service.enroler_utilisateur(
            user_id="123", name="Ada", finger_index=0
        )

        self.assertTrue(result)
        self.connection.set_user.assert_called_once_with(
            uid=12, name="Ada", user_id="123"
        )
        self.connection.enroll_user.assert_called_once_with(
            uid=12, temp_id=0, user_id="123"
        )
        self.connection.disconnect.assert_called_once_with()

    def _verification(self, modeles):
        """Connexions neuves ouvertes pour vérifier, une par essai."""
        connexions = []
        for liste in modeles:
            c = Mock()
            c.get_templates.return_value = liste
            connexions.append(c)
        self.service._ouvrir = Mock(side_effect=connexions)
        return connexions

    def test_detects_fingerprint_saved_although_pyzk_reports_failure(self):
        # Firmware dont pyzk ne comprend pas les codes de fin : False, mais
        # l'empreinte est bien sur la pointeuse.
        self.connection.enroll_user.return_value = False
        self.connection.get_templates.return_value = []
        verif = self._verification([[SimpleNamespace(uid=12, fid=0, size=512, template=b"empreinte")]])

        self.assertTrue(self.service.enroler_utilisateur(user_id="123", name="Ada"))
        self.connection.disconnect.assert_called()       # fermée avant la vérification
        verif[0].disconnect.assert_called_once()

    def test_detects_fingerprint_when_pyzk_times_out(self):
        # pyzk attend des messages que le firmware n'envoie pas, puis lève une
        # exception au bout de 60 s : l'empreinte est pourtant enregistrée.
        self.connection.enroll_user.side_effect = TimeoutError("timed out")
        self.connection.get_templates.return_value = []
        self._verification([[SimpleNamespace(uid=12, fid=0, size=512, template=b"empreinte")]])

        self.assertTrue(self.service.enroler_utilisateur(user_id="123", name="Ada"))

    def test_retries_while_the_device_saves(self):
        self.connection.enroll_user.return_value = False
        self.connection.get_templates.return_value = []
        self._verification([[], [SimpleNamespace(uid=12, fid=0, size=512, template=b"empreinte")]])

        with patch("programme.enrollement.PAUSE_VERIFICATION", 0):
            self.assertTrue(self.service.enroler_utilisateur(user_id="123", name="Ada"))

    def test_saves_the_new_fingerprint_in_database_right_away(self):
        curseur = Mock()
        curseur.fetchone.side_effect = [(5,), None]   # pointeuse 5 ; empreinte absente
        db = Mock()
        db.__enter__ = Mock(return_value=db)
        db.__exit__ = Mock(return_value=False)
        db.cursor.return_value.__enter__ = Mock(return_value=curseur)
        db.cursor.return_value.__exit__ = Mock(return_value=False)
        self.service._connection_factory = Mock(return_value=db)
        self.connection.enroll_user.return_value = False
        self.connection.get_templates.return_value = []
        self._verification([[SimpleNamespace(uid=12, fid=0, size=512, template=b"empreinte")]])

        self.assertTrue(self.service.enroler_utilisateur(user_id="123", name="Ada"))

        insertion = curseur.execute.call_args_list[-1].args
        self.assertIn("INSERT INTO empreintes", insertion[0])
        self.assertEqual(insertion[1], (12, "123", "Ada", 0, b"empreinte", 5))
        db.commit.assert_called_once()

    def test_reports_failure_when_no_new_fingerprint(self):
        ancienne = SimpleNamespace(uid=12, fid=0, size=512, template=b"ancienne")
        self.connection.enroll_user.return_value = False
        self.connection.get_templates.return_value = [ancienne]
        self._verification([[ancienne]] * 3)

        with patch("programme.enrollement.PAUSE_VERIFICATION", 0):
            self.assertFalse(self.service.enroler_utilisateur(user_id="123", name="Ada"))

    def test_assigns_card_to_existing_employee(self):
        # Comme pyzk : set_user ne renvoie rien en cas de succès ; la carte se
        # retrouve à la relecture des utilisateurs.
        self.connection.set_user.return_value = None
        avant = [SimpleNamespace(user_id="123", uid=5, card=0)]
        apres = [SimpleNamespace(user_id="123", uid=5, card=45678)]
        self.connection.get_users.side_effect = [avant, avant, apres]

        result = self.service.enroler_carte(
            user_id="123", name="Ada", card_number=45678
        )

        self.assertTrue(result)
        self.connection.set_user.assert_called_once_with(
            uid=5, name="Ada", user_id="123", card=45678
        )
        self.connection.disconnect.assert_called_once_with()

    def test_reports_failure_when_card_not_found_on_device(self):
        self.connection.set_user.return_value = None
        self.connection.get_users.return_value = [SimpleNamespace(user_id="123", uid=5, card=0)]

        self.assertFalse(self.service.enroler_carte(user_id="123", name="Ada", card_number=45678))

    def test_rejects_card_already_assigned_to_another_employee(self):
        self.connection.get_users.return_value = [
            SimpleNamespace(user_id="456", uid=5, card=45678)
        ]

        result = self.service.enroler_carte(
            user_id="123", name="Ada", card_number=45678
        )

        self.assertFalse(result)
        self.connection.set_user.assert_not_called()
        self.connection.disconnect.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
