import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from programme import bureau


class JournalTournantTests(unittest.TestCase):
    def test_repart_sur_un_fichier_neuf_au_dela_de_la_taille(self):
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "journaux" / "divix.log"
            journal = bureau.JournalTournant(chemin, taille_max=100)

            journal.write("a" * 80 + "\n")
            journal.write("b" * 40 + "\n")   # dépasse : bascule vers divix.log.1
            journal.write("nouveau\n")

            self.assertEqual(chemin.with_name("divix.log.1").read_text(encoding="utf-8"),
                             "a" * 80 + "\n" + "b" * 40 + "\n")
            self.assertEqual(chemin.read_text(encoding="utf-8"), "nouveau\n")

    def test_plusieurs_fils_sans_ligne_perdue(self):
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "divix.log"
            journal = bureau.JournalTournant(chemin)
            fils = [
                threading.Thread(target=lambda n=n: [journal.write(f"fil {n} ligne {i}\n") for i in range(200)])
                for n in range(5)
            ]
            for f in fils:
                f.start()
            for f in fils:
                f.join()
            self.assertEqual(len(chemin.read_text(encoding="utf-8").splitlines()), 1000)


class InstanceUniqueTests(unittest.TestCase):
    def test_un_second_lancement_detecte_le_premier(self):
        port = 47299
        script = (
            "import sys, time; sys.path.insert(0, %r)\n"
            "from programme import bureau; bureau.PORT_VERROU = %d\n"
            "print('libre' if not bureau.deja_lance() else 'pris', flush=True); time.sleep(3)\n"
        ) % (str(Path(bureau.__file__).resolve().parents[1]), port)
        premier = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(premier.stdout.readline().strip(), "libre")
            with patch.object(bureau, "PORT_VERROU", port), patch.object(bureau, "_verrou_instance", None):
                self.assertTrue(bureau.deja_lance())
        finally:
            premier.kill()
            premier.wait()
        # Programme arrêté : le verrou est libéré.
        with patch.object(bureau, "PORT_VERROU", port):
            self.assertFalse(bureau.deja_lance())
            bureau._verrou_instance.close()


class DemandeAffichageTests(unittest.TestCase):
    def test_un_second_lancement_fait_reafficher_la_fenetre(self):
        affichee = threading.Event()
        with patch.object(bureau, "PORT_VERROU", 47298), patch.object(bureau, "_verrou_instance", None):
            self.assertFalse(bureau.deja_lance())      # première instance
            try:
                bureau.ecouter_demandes(affichee.set)
                self.assertTrue(bureau.deja_lance())   # second lancement : refusé…
                bureau.demander_affichage()            # … qui demande l'affichage
                self.assertTrue(affichee.wait(3))
            finally:
                bureau._verrou_instance.close()


if __name__ == "__main__":
    unittest.main()
