"""Génère les visuels de l'installateur Windows aux couleurs de la charte Divix.

Produit dans installer/images/ :
  * divix.ico                       icône de l'installateur et des raccourcis
  * assistant-<taille>.bmp          panneau gauche (pages d'accueil et de fin)
  * entete-<taille>.bmp             logo en haut à droite des autres pages

Chaque visuel est rendu à toutes les tailles qu'Inno Setup sait choisir selon
l'échelle d'affichage de Windows (100 % à 250 %), pour rester net partout.

Les images sont déjà dans le dépôt : ce script ne sert qu'à les refaire si le
logo ou la charte changent. Il demande Playwright (Chromium) et Pillow :

    pip install playwright pillow && playwright install chromium
    python installer/generer_images.py --police chemin/vers/Outfit.ttf

Outfit (police officielle de Divix) : https://fonts.google.com/specimen/Outfit
"""

import argparse
import base64
import io
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ICI = Path(__file__).resolve().parent
SORTIE = ICI / "images"

# Charte graphique Divix
BLEU_ELECTRIQUE = "#3d6dff"
BLEU_PROFOND = "#355fde"
BLANC = "#ffffff"

# Symbole Divix (logo_original.svg, viewBox 0 0 298.47 183.62)
SYMBOLE = (
    "M236.68,76.61v30.4c0,8.08,6.55,14.62,14.62,14.62h32.55c8.08,0,14.62,6.55,14.62,14.62v32.75"
    "c0,8.08-6.55,14.62-14.62,14.62h-32.75c-8.08,0-14.62-6.55-14.62-14.62v-31.57c0-8.08-6.55-14.62"
    "-14.62-14.62h-32.16c-8.08,0-14.62,6.55-14.62,14.62v31.57c0,8.08-6.55,14.62-14.62,14.62h-84.75"
    "c-6,0-11.39-3.66-13.6-9.24l-12.96-32.75c-3.8-9.6,3.28-20,13.6-20h97.32c8.08,0,14.62-6.55,14.62"
    "-14.62v-30.4c0-8.08-6.55-14.62-14.62-14.62H27.59c-6,0-11.39-3.66-13.6-9.24L1.04,20C-2.76,10.4,"
    "4.32,0,14.64,0h145.82c8.08,0,14.62,6.55,14.62,14.62v31.57c0,8.08,6.55,14.62,14.62,14.62h32.16"
    "c8.08,0,14.62-6.55,14.62-14.62V14.62c0-8.08,6.55-14.62,14.62-14.62h32.75c8.08,0,14.62,6.55,"
    "14.62,14.62v32.75c0,8.08-6.55,14.62-14.62,14.62h-32.55c-8.08,0-14.62,6.55-14.62,14.62Z"
)

# Tailles reconnues par Inno Setup, de 100 % à 250 %.
TAILLES_ASSISTANT = [(164, 314), (192, 386), (246, 459), (273, 556), (328, 604), (355, 700), (410, 797)]
TAILLES_ENTETE = [(55, 55), (64, 68), (83, 80), (92, 97), (110, 106), (119, 123), (138, 140)]
TAILLES_ICONE = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def symbole_svg(couleur, opacite=1.0):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 298.47 183.62">'
        f'<path fill="{couleur}" fill-opacity="{opacite}" d="{SYMBOLE}"/></svg>'
    )


def data_uri(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def page(corps, police_b64, fond):
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: Outfit; src: url(data:font/ttf;base64,{police_b64}); font-weight: 100 900; }}
html, body {{ margin: 0; width: 100vw; height: 100vh; overflow: hidden; background: {fond};
  font-family: Outfit, sans-serif; -webkit-font-smoothing: antialiased; }}
</style></head><body>{corps}</body></html>"""


def assistant(police_b64):
    """Panneau vertical : motif de la charte, symbole et signature « Divix. »."""
    motif = data_uri(symbole_svg(BLANC, 0.07))
    corps = f"""
<div style="position:absolute;inset:0;background:linear-gradient(170deg,{BLEU_ELECTRIQUE} 45%,{BLEU_PROFOND} 100%)"></div>
<div style="position:absolute;inset:-4vw;background-image:url({motif});background-size:34vw auto;
  background-repeat:repeat;background-position:0 0"></div>
<div style="position:absolute;left:0;right:0;top:27vh;display:flex;flex-direction:column;align-items:center;color:{BLANC}">
  <img src="{data_uri(symbole_svg(BLANC))}" style="width:56vw">
  <div style="font-weight:600;font-size:23vw;letter-spacing:-0.5vw;line-height:1;margin-top:7vw">Divix.</div>
  <div style="font-weight:300;font-size:8.6vw;letter-spacing:1.6vw;text-transform:uppercase;margin-top:2.6vw;opacity:.92">Biometric</div>
</div>
<div style="position:absolute;left:0;right:0;bottom:6.5vh;text-align:center;color:{BLANC};
  font-weight:400;font-size:6.2vw;opacity:.85">Gestion des présences</div>
"""
    return page(corps, police_b64, BLEU_ELECTRIQUE)


def tuile(police_b64, fond, marge_pct, rayon_pct, largeur_symbole_pct):
    """Carré arrondi bleu et symbole blanc (icône, en-tête)."""
    corps = f"""
<div style="position:absolute;inset:{marge_pct}%;margin:auto;aspect-ratio:1;max-width:{100 - 2 * marge_pct}vmin;
  max-height:{100 - 2 * marge_pct}vmin;border-radius:{rayon_pct}%;
  background:linear-gradient(160deg,{BLEU_ELECTRIQUE},{BLEU_PROFOND});display:flex;align-items:center;justify-content:center">
  <img src="{data_uri(symbole_svg(BLANC))}" style="width:{largeur_symbole_pct}%">
</div>"""
    return page(corps, police_b64, fond)


def rendre(navigateur, html, largeur, hauteur, transparent=False):
    contexte = navigateur.new_context(viewport={"width": largeur, "height": hauteur}, device_scale_factor=1)
    onglet = contexte.new_page()
    onglet.set_content(html)
    onglet.evaluate("document.fonts.ready")
    png = onglet.screenshot(omit_background=transparent)
    contexte.close()
    return Image.open(io.BytesIO(png))


def main():
    arguments = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    arguments.add_argument("--police", required=True, help="fichier Outfit.ttf")
    arguments.add_argument("--chromium", help="exécutable Chromium (facultatif)")
    options = arguments.parse_args()

    police_b64 = base64.b64encode(Path(options.police).read_bytes()).decode()
    SORTIE.mkdir(exist_ok=True)

    with sync_playwright() as pw:
        navigateur = pw.chromium.launch(executable_path=options.chromium) if options.chromium else pw.chromium.launch()

        for largeur, hauteur in TAILLES_ASSISTANT:
            image = rendre(navigateur, assistant(police_b64), largeur, hauteur)
            image.convert("RGB").save(SORTIE / f"assistant-{largeur}x{hauteur}.bmp")

        # L'en-tête de l'assistant moderne est blanc : fond blanc, sans transparence.
        for largeur, hauteur in TAILLES_ENTETE:
            image = rendre(navigateur, tuile(police_b64, BLANC, 4, 22, 66), largeur, hauteur)
            image.convert("RGB").save(SORTIE / f"entete-{largeur}x{hauteur}.bmp")

        # Icône : chaque taille est rendue à sa résolution propre pour rester nette.
        icones = [
            rendre(navigateur, tuile(police_b64, "transparent", 0 if t <= 32 else 3, 22, 74 if t <= 24 else 66),
                   t, t, transparent=True).convert("RGBA")
            for t in TAILLES_ICONE
        ]
        icones[-1].save(SORTIE / "divix.ico", sizes=[(t, t) for t in TAILLES_ICONE], append_images=icones[:-1])

        navigateur.close()
    print(f"Images générées dans {SORTIE}")


if __name__ == "__main__":
    main()
