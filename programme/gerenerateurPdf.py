import os
from reportlab.lib.pagesizes import A4,A3
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm
from datetime import datetime, timedelta
from programme.Creat_data import creat_rapports


class AttendanceReportService:
    def format_timedelta(self, tdelta):
        total_seconds = int(tdelta.total_seconds())
        sign = "-" if total_seconds < 0 else ""
        total_seconds = abs(total_seconds)

        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        seconds = total_seconds % 60

        return f"{sign}{hours:02d}:{minutes:02d}:{seconds:02d}"

    @staticmethod
    def _duree(valeur):
        """timedelta, nombre d'heures ou « HH:MM:SS » → timedelta."""
        if isinstance(valeur, timedelta):
            return valeur
        if isinstance(valeur, (int, float)):
            return timedelta(hours=float(valeur))
        if isinstance(valeur, str) and valeur.strip():
            texte = valeur.strip()
            signe = -1 if texte.startswith("-") else 1
            try:
                h, m, sec = (list(map(int, texte.lstrip("-").split(":"))) + [0, 0])[:3]
                return signe * timedelta(hours=h, minutes=m, seconds=sec)
            except ValueError:
                return timedelta(0)
        return timedelta(0)

    @staticmethod
    def _heures(delta, signe=False):
        """timedelta → « 12 h 30 » (« +0 h 15 » / « −1 h 05 » avec signe)."""
        minutes = int(round(delta.total_seconds() / 60))
        prefixe = "−" if minutes < 0 else ("+" if signe and minutes > 0 else "")
        minutes = abs(minutes)
        return f"{prefixe}{minutes // 60} h {minutes % 60:02d}"

    @staticmethod
    def _taux(effectuees, prevues):
        return round(effectuees / prevues * 100) if prevues.total_seconds() > 0 else 0

    @staticmethod
    def _date(valeur):
        if hasattr(valeur, "strftime"):
            return valeur.strftime("%d/%m/%Y")
        try:
            return datetime.strptime(str(valeur)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            return str(valeur or "")

    def preparer(self, data):
        """Lignes de la requête → contenu du rapport (détail, synthèse, totaux).

        Colonnes, dans l'ordre des requêtes generer_presence* : enseignant,
        jour, date, section, heures prévues, heures effectuées, écart,
        observation.
        """
        classes = {"Complet": "complet", "Manque du temps": "manque", "Excédent": "excedent"}
        lignes, par_enseignant = [], {}
        totaux = {"prevues": timedelta(0), "effectuees": timedelta(0), "ecart": timedelta(0),
                  "jours": 0, "complets": 0, "manques": 0, "excedents": 0}

        for row in data:
            row = list(row) + [""] * (8 - len(row))
            enseignant, jour, date_pointage, section, prevues, effectuees, ecart, observation = row[:8]
            prevues, effectuees, ecart = self._duree(prevues), self._duree(effectuees), self._duree(ecart)
            observation = str(observation or "Non défini")

            lignes.append({
                "date": self._date(date_pointage), "jour": str(jour or ""),
                "enseignant": str(enseignant or ""), "section": str(section or "—"),
                "prevues": self._heures(prevues), "effectuees": self._heures(effectuees),
                "ecart": self._heures(ecart, signe=True),
                "ecart_negatif": ecart < timedelta(0), "ecart_positif": ecart > timedelta(0),
                "observation": observation, "classe": classes.get(observation, "autre"),
            })

            e = par_enseignant.setdefault(str(enseignant or ""), {
                "prevues": timedelta(0), "effectuees": timedelta(0), "ecart": timedelta(0), "jours": 0})
            for cle, valeur in (("prevues", prevues), ("effectuees", effectuees), ("ecart", ecart)):
                e[cle] += valeur
                totaux[cle] += valeur
            e["jours"] += 1
            totaux["jours"] += 1
            totaux["complets"] += observation == "Complet"
            totaux["manques"] += observation == "Manque du temps"
            totaux["excedents"] += observation == "Excédent"

        enseignants = [
            {"nom": nom, "jours": e["jours"], "prevues": self._heures(e["prevues"]),
             "effectuees": self._heures(e["effectuees"]), "ecart": self._heures(e["ecart"], signe=True),
             "ecart_negatif": e["ecart"] < timedelta(0), "taux": self._taux(e["effectuees"], e["prevues"])}
            for nom, e in sorted(par_enseignant.items())
        ]
        total = dict(totaux, prevues=self._heures(totaux["prevues"]),
                     effectuees=self._heures(totaux["effectuees"]),
                     ecart=self._heures(totaux["ecart"], signe=True),
                     ecart_negatif=totaux["ecart"] < timedelta(0),
                     taux=self._taux(totaux["effectuees"], totaux["prevues"]))
        return lignes, enseignants, total

    def rendre_html(self, data, auteur, date_debut=None, date_fin=None):
        from pathlib import Path
        from jinja2 import Environment, FileSystemLoader

        racine = Path(__file__).resolve().parent.parent
        lignes, enseignants, total = self.preparer(data)
        if date_debut and date_fin:
            periode = f"Du {self._date(date_debut)} au {self._date(date_fin)}"
        else:
            periode = f"{lignes[0]['date']} – {lignes[-1]['date']}" if lignes else ""
        environnement = Environment(loader=FileSystemLoader(str(racine / "template")), autoescape=True)
        return environnement.get_template("rapport_presence.html").render(
            lignes=lignes, enseignants=enseignants, total=total, periode=periode,
            auteur=auteur, genere_le=datetime.now().strftime("%d/%m/%Y à %H:%M"),
            police=(racine / "static" / "fonts" / "Outfit.ttf").as_uri(), symbole=SYMBOLE_DIVIX,
        )

    def generer_fiche_presence_pdf(self, utilisateur, id_utilisateur, filename=None, data=None,
                                   date_debut=None, date_fin=None):
        try:
            if not data or len(data) == 0:
                print("⚠ Aucune donnée de présence fournie.")
                return False

            uploads_dir = os.path.join(os.path.dirname(__file__), 'uploads')
            os.makedirs(uploads_dir, exist_ok=True)
            if filename is None:
                filename = 'fiche_emargement.pdf'
            file_path = os.path.join(uploads_dir, filename)

            creat_rapports(file_path, utilisateur, id_utilisateur, 'Presence')
            html_content = self.rendre_html(data, utilisateur, date_debut, date_fin)

            # Génération du PDF avec WeasyPrint. Import ici et non en tête de
            # fichier : sous Windows, WeasyPrint exige les bibliothèques GTK ;
            # sans elles, seul le PDF échoue au lieu de toute l'application.
            from weasyprint import HTML
            HTML(string=html_content).write_pdf(file_path)

            if os.path.exists(file_path):
                print(f"✅ Fiche d’émargement générée : {file_path}")
                return True
            print("❌ Échec : fichier PDF non créé.")
            return False

        except Exception as e:
            print("❌ Erreur lors de la génération du PDF :", e)
            return False


# Symbole Divix (static/images/divix-symbole.svg), intégré au PDF.
SYMBOLE_DIVIX = (
    "M236.68,76.61v30.4c0,8.08,6.55,14.62,14.62,14.62h32.55c8.08,0,14.62,6.55,14.62,14.62v32.75"
    "c0,8.08-6.55,14.62-14.62,14.62h-32.75c-8.08,0-14.62-6.55-14.62-14.62v-31.57c0-8.08-6.55-14.62"
    "-14.62-14.62h-32.16c-8.08,0-14.62,6.55-14.62,14.62v31.57c0,8.08-6.55,14.62-14.62,14.62h-84.75"
    "c-6,0-11.39-3.66-13.6-9.24l-12.96-32.75c-3.8-9.6,3.28-20,13.6-20h97.32c8.08,0,14.62-6.55,14.62"
    "-14.62v-30.4c0-8.08-6.55-14.62-14.62-14.62H27.59c-6,0-11.39-3.66-13.6-9.24L1.04,20C-2.76,10.4,"
    "4.32,0,14.64,0h145.82c8.08,0,14.62,6.55,14.62,14.62v31.57c0,8.08,6.55,14.62,14.62,14.62h32.16"
    "c8.08,0,14.62-6.55,14.62-14.62V14.62c0-8.08,6.55-14.62,14.62-14.62h32.75c8.08,0,14.62,6.55,"
    "14.62,14.62v32.75c0,8.08-6.55,14.62-14.62,14.62h-32.55c-8.08,0-14.62,6.55-14.62,14.62Z"
)


_service = AttendanceReportService()
format_timedelta = _service.format_timedelta
generer_fiche_presence_pdf = _service.generer_fiche_presence_pdf
