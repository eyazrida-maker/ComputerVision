"""Évaluation du détecteur de chute sur un dossier de vidéos.

Convention de nommage (la vérité terrain est lue dans le nom du fichier) :
    chute_01.mp4, chute_salon.mp4 ...   -> la vidéo contient une chute
    normal_01.mp4, normal_assis.mp4 ... -> pas de chute

Lancer depuis la racine du dépôt :
    python evaluation/evaluer.py
    python evaluation/evaluer.py --dossier data --alerte
    python evaluation/evaluer.py --seuil vitesse_chute=0.4 --seuil angle_couche=50

Par défaut, une vidéo est « détectée » si l'état atteint CHUTE_DETECTEE ou ALERTE.
Avec --alerte, seul l'état ALERTE compte (chute confirmée après le délai couché).
"""
import argparse
import csv
import glob
import os
import sys
from dataclasses import fields, replace

RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(RACINE, "src"))

from fall_detector import Seuils, NORMAL, CHUTE_DETECTEE, ALERTE  # noqa: E402
from pipeline import traiter_source  # noqa: E402


def lire_verite(nom_fichier):
    """Renvoie True (chute), False (normal) ou None (nom non reconnu)."""
    nom = os.path.basename(nom_fichier).lower()
    if nom.startswith("chute") or nom.startswith("fall"):
        return True
    if nom.startswith("normal") or nom.startswith("adl"):
        return False
    return None


def construire_seuils(overrides):
    seuils = Seuils()
    valides = {f.name: f.type for f in fields(seuils)}
    for item in overrides:
        nom, _, valeur = item.partition("=")
        if nom not in valides:
            sys.exit(f"Seuil inconnu : {nom}. Disponibles : {', '.join(valides)}")
        seuils = replace(seuils, **{nom: float(valeur)})
    return seuils


def analyser(chemin, seuils, critere_alerte):
    """Lance le détecteur sur une vidéo. Renvoie (détecté, t_détection, etat_final)."""
    cibles = {ALERTE} if critere_alerte else {CHUTE_DETECTEE, ALERTE}
    detecte, t_detection, etat = False, None, NORMAL
    flux = None
    try:
        flux = traiter_source(chemin, seuils, dessiner=False)
        for r in flux:
            etat = r["etat"]
            if not detecte and etat in cibles:
                detecte, t_detection = True, r["t"]
    finally:
        if flux is not None:
            flux.close()
    return detecte, t_detection, etat


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dossier", default=os.path.join(RACINE, "data"))
    ap.add_argument("--alerte", action="store_true",
                    help="ne compter que l'état ALERTE comme détection")
    ap.add_argument("--seuil", action="append", default=[], metavar="NOM=VALEUR",
                    help="remplace un seuil (option répétable)")
    ap.add_argument("--csv", default=None, help="exporter le détail dans ce fichier CSV")
    args = ap.parse_args()

    seuils = construire_seuils(args.seuil)
    videos = sorted(f for ext in ("*.mp4", "*.avi", "*.mov")
                    for f in glob.glob(os.path.join(args.dossier, ext)))
    if not videos:
        sys.exit(f"Aucune vidéo trouvée dans {args.dossier}")

    lignes, ignorees = [], []
    for chemin in videos:
        verite = lire_verite(chemin)
        if verite is None:
            ignorees.append(os.path.basename(chemin))
            continue
        print(f"Analyse de {os.path.basename(chemin)} ...", flush=True)
        try:
            detecte, t_det, etat_final = analyser(chemin, seuils, args.alerte)
        except RuntimeError as e:
            print(f"  ERREUR : {e}")
            continue
        lignes.append({"video": os.path.basename(chemin), "verite": verite,
                       "detecte": detecte, "t_detection": t_det,
                       "etat_final": etat_final})

    if not lignes:
        sys.exit("Aucune vidéo exploitable (noms attendus : chute_*.mp4 / normal_*.mp4).")

    vp = sum(1 for l in lignes if l["verite"] and l["detecte"])
    fn = sum(1 for l in lignes if l["verite"] and not l["detecte"])
    fp = sum(1 for l in lignes if not l["verite"] and l["detecte"])
    vn = sum(1 for l in lignes if not l["verite"] and not l["detecte"])

    precision = vp / (vp + fp) if (vp + fp) else 0.0
    rappel = vp / (vp + fn) if (vp + fn) else 0.0
    f1 = 2 * precision * rappel / (precision + rappel) if (precision + rappel) else 0.0

    print("\n" + "=" * 72)
    print(f"{'Vidéo':32} {'Réalité':10} {'Détecteur':10} {'t détect.':10} Verdict")
    print("-" * 72)
    for l in lignes:
        if l["verite"] and l["detecte"]:
            verdict = "OK"
        elif l["verite"]:
            verdict = "CHUTE MANQUÉE"
        elif l["detecte"]:
            verdict = "FAUSSE ALERTE"
        else:
            verdict = "OK"
        t = f"{l['t_detection']:.1f}s" if l["t_detection"] is not None else "-"
        print(f"{l['video']:32} {'chute' if l['verite'] else 'normal':10} "
              f"{'chute' if l['detecte'] else 'rien':10} {t:10} {verdict}")
    print("=" * 72)
    print(f"Critère de détection : {'ALERTE seule' if args.alerte else 'CHUTE_DETECTEE ou ALERTE'}")
    print(f"Seuils : {seuils}")
    print(f"\nMatrice de confusion :")
    print(f"  Vrais positifs  (chute détectée)       : {vp}")
    print(f"  Faux négatifs   (chute manquée)        : {fn}")
    print(f"  Faux positifs   (fausse alerte)        : {fp}")
    print(f"  Vrais négatifs  (normal, rien détecté) : {vn}")
    print(f"\nRappel    : {rappel:.2f}   (chutes détectées / chutes réelles)")
    print(f"Précision : {precision:.2f}   (vraies chutes / alertes déclenchées)")
    print(f"F1-score  : {f1:.2f}")
    if ignorees:
        print(f"\nIgnorées (nom non reconnu) : {', '.join(ignorees)}")

    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(lignes[0].keys()))
            w.writeheader()
            w.writerows(lignes)
        print(f"\nDétail exporté dans {args.csv}")


if __name__ == "__main__":
    main()