"""Chaîne complète en ligne de commande : capture -> pose -> features -> détecteur -> alertes.

Exemples :
  python src/main.py                                   # webcam
  python src/main.py --source data/video.avi           # vidéo, avec affichage
  python src/main.py --source data/video.avi --sans-affichage --csv data/features.csv
  python src/main.py --alertes                         # + email (chute, immobilité, absence)
  python src/main.py --alertes --joindre-image         # + photo de la frame jointe à l'email

Immobilité (seuils courts pour une démo) :
  python src/main.py --source data/dort_01.mp4 --zone-repos --immo duree_sommeil=10 --immo seuil_repos=60
  Options : --zone-repos (la personne est dans son lit) / --hors-repos (autre pièce) / --nuit

Absence (seuils courts pour une démo) :
  python src/main.py --source data/video.mp4 --alertes --absence tolerance=2 --absence duree_absence=15
(--csv sert à calibrer les seuils : tracer les courbes dans notebooks/ avec matplotlib)
"""
import argparse
import csv
import sys
from dataclasses import fields, replace

import cv2

from pipeline import traiter_source
from fall_detector import NORMAL, CHUTE_DETECTEE, ALERTE
from etat_corporel import SeuilsImmobilite, ACTIF, ENDORMI, IMMOBILITE
from alerts import GestionnaireAlertes, charger_env
from absence import SeuilsAbsence, PRESENT, ABSENCE_PROLONGEE

COULEURS = {NORMAL: (0, 200, 0), CHUTE_DETECTEE: (0, 165, 255), ALERTE: (0, 0, 255)}
COULEURS_CORPS = {ACTIF: (200, 200, 200), ENDORMI: (255, 200, 0), IMMOBILITE: (0, 140, 255)}
CHAMPS_CSV = ["t", "cg_y", "ratio", "angle_tronc", "vitesse_v", "etat", "etat_corps"]


def construire_seuils_immobilite(items):
    """['duree_sommeil=10', ...] -> SeuilsImmobilite (conversion selon le type du champ)."""
    seuils = SeuilsImmobilite()
    defauts = {f.name: getattr(seuils, f.name) for f in fields(seuils)}
    for item in items:
        nom, _, valeur = item.partition("=")
        if nom not in defauts:
            sys.exit(f"Seuil inconnu : {nom}. Disponibles : {', '.join(defauts)}")
        seuils = replace(seuils, **{nom: type(defauts[nom])(valeur)})
    return seuils


def construire_seuils_absence(items):
    """['duree_absence=15', ...] -> SeuilsAbsence."""
    seuils = SeuilsAbsence()
    defauts = {f.name: getattr(seuils, f.name) for f in fields(seuils)}
    for item in items:
        nom, _, valeur = item.partition("=")
        if nom not in defauts:
            sys.exit(f"Seuil inconnu : {nom}. Disponibles : {', '.join(defauts)}")
        seuils = replace(seuils, **{nom: type(defauts[nom])(valeur)})
    return seuils


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="0")
    parser.add_argument("--sans-affichage", action="store_true")
    parser.add_argument("--csv", help="exporte les features et les états à chaque frame")
    parser.add_argument("--alertes", action="store_true",
                        help="envoie un email en cas d'ALERTE / immobilité / absence (identifiants dans .env)")
    parser.add_argument("--joindre-image", action="store_true",
                        help="joint une image de la scène à l'email (vie privée : désactivé par défaut)")
    groupe = parser.add_mutually_exclusive_group()
    groupe.add_argument("--zone-repos", action="store_true",
                        help="la personne est dans une zone de repos (lit, canapé)")
    groupe.add_argument("--hors-repos", action="store_true",
                        help="la personne est hors zone de repos")
    parser.add_argument("--nuit", action="store_true", help="forcer le mode nuit")
    parser.add_argument("--immo", action="append", default=[], metavar="NOM=VALEUR",
                        help="remplace un seuil d'immobilité (option répétable)")
    parser.add_argument("--absence", action="append", default=[], metavar="NOM=VALEUR",
                        help="remplace un seuil d'absence (option répétable)")
    args = parser.parse_args()

    zone_repos = True if args.zone_repos else (False if args.hors_repos else None)
    nuit = True if args.nuit else None      # None = automatique (webcam) / jour (vidéo)
    seuils_immo = construire_seuils_immobilite(args.immo)
    seuils_abs = construire_seuils_absence(args.absence)

    alertes = None
    if args.alertes:
        charger_env()
        alertes = GestionnaireAlertes()
    fichier = writer = None
    if args.csv:
        fichier = open(args.csv, "w", newline="", encoding="utf-8")
        writer = csv.DictWriter(fichier, fieldnames=CHAMPS_CSV)
        writer.writeheader()

    n, etat_prec, corps_prec, abs_prec = 0, NORMAL, ACTIF, PRESENT
    flux = traiter_source(args.source, dessiner=not args.sans_affichage,
                          zone_repos=zone_repos, nuit=nuit, seuils_immobilite=seuils_immo,
                          seuils_absence=seuils_abs)
    try:
        for r in flux:
            n, t, etat, feats, frame = r["n"] + 1, r["t"], r["etat"], r["features"], r["frame"]
            etat_corps = r["etat_corps"]

            if alertes:
                image = None
                if args.joindre_image and etat == ALERTE:
                    image = cv2.imencode(".jpg", frame)[1].tobytes()
                alertes.traiter(etat, r["raison"], image)
                alertes.traiter_corps(etat_corps, r["raison_corps"])
                alertes.traiter_absence(r["etat_absence"], r["raison_absence"])

            if etat != etat_prec:
                print(f"[t={t:6.2f}s] CHUTE   {etat_prec} -> {etat}  {r['raison']}")
                etat_prec = etat
            if etat_corps != corps_prec:
                print(f"[t={t:6.2f}s] CORPS   {corps_prec} -> {etat_corps}  {r['raison_corps']}")
                corps_prec = etat_corps

            etat_abs = r["etat_absence"]
            if etat_abs != abs_prec:
                print(f"[t={t:6.2f}s] ABSENCE {abs_prec} -> {etat_abs}  {r['raison_absence']}")
                abs_prec = etat_abs

            if writer and feats:
                ligne = {k: round(feats[k], 4) for k in CHAMPS_CSV[:5]}
                writer.writerow({**ligne, "etat": etat, "etat_corps": etat_corps})

            if not args.sans_affichage:
                if etat_abs == ABSENCE_PROLONGEE:
                    cv2.putText(frame, "ABSENCE PROLONGEE", (10, 105), cv2.FONT_HERSHEY_SIMPLEX,
                                0.9, (0, 0, 255), 2)
                cv2.putText(frame, etat, (10, 35), cv2.FONT_HERSHEY_SIMPLEX, 1.1, COULEURS[etat], 3)
                if etat_corps != ACTIF:
                    cv2.putText(frame, etat_corps, (10, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                                COULEURS_CORPS.get(etat_corps, (255, 255, 255)), 2)
                cv2.imshow("Assistant securite", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        flux.close()
        if fichier:
            fichier.close()
        if not args.sans_affichage:
            cv2.destroyAllWindows()
    print(f"Terminé : {n} frames, état chute = {etat_prec}, état corps = {corps_prec}, "
          f"état absence = {abs_prec}")


if __name__ == "__main__":
    main()