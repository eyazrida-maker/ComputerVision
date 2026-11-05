"""Chaîne complète en ligne de commande : capture -> pose -> features -> détecteur -> alertes.

Exemples :
  python src/main.py                                   # webcam
  python src/main.py --source data/video.avi           # vidéo, avec affichage
  python src/main.py --source data/video.avi --sans-affichage --csv data/features.csv
  python src/main.py --alertes                         # + email quand l'état passe à ALERTE
  python src/main.py --alertes --joindre-image         # + photo de la frame jointe à l'email
(--csv sert à calibrer les seuils : tracer les courbes dans notebooks/ avec matplotlib)
"""
import argparse
import csv

import cv2

from pipeline import traiter_source
from fall_detector import NORMAL, CHUTE_DETECTEE, ALERTE
from alerts import GestionnaireAlertes, charger_env

COULEURS = {NORMAL: (0, 200, 0), CHUTE_DETECTEE: (0, 165, 255), ALERTE: (0, 0, 255)}
CHAMPS_CSV = ["t", "cg_y", "ratio", "angle_tronc", "vitesse_v", "etat"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="0")
    parser.add_argument("--sans-affichage", action="store_true")
    parser.add_argument("--csv", help="exporte les features et l'état à chaque frame")
    parser.add_argument("--alertes", action="store_true",
                        help="envoie un email en cas d'ALERTE (identifiants dans .env)")
    parser.add_argument("--joindre-image", action="store_true",
                        help="joint une image de la scène à l'email (vie privée : désactivé par défaut)")
    args = parser.parse_args()

    alertes = None
    if args.alertes:
        charger_env()
        alertes = GestionnaireAlertes()
    fichier = writer = None
    if args.csv:
        fichier = open(args.csv, "w", newline="", encoding="utf-8")
        writer = csv.DictWriter(fichier, fieldnames=CHAMPS_CSV)
        writer.writeheader()

    n, etat_prec = 0, NORMAL
    flux = traiter_source(args.source, dessiner=not args.sans_affichage)
    try:
        for r in flux:
            n, t, etat, feats, frame = r["n"] + 1, r["t"], r["etat"], r["features"], r["frame"]

            if alertes:
                image = None
                if args.joindre_image and etat == ALERTE:
                    image = cv2.imencode(".jpg", frame)[1].tobytes()
                alertes.traiter(etat, r["raison"], image)

            if etat != etat_prec:
                print(f"[t={t:6.2f}s] {etat_prec} -> {etat}  {r['raison']}")
                etat_prec = etat
            if writer and feats:
                writer.writerow({**{k: round(feats[k], 4) for k in CHAMPS_CSV[:-1]}, "etat": etat})

            if not args.sans_affichage:
                cv2.putText(frame, etat, (10, 35), cv2.FONT_HERSHEY_SIMPLEX, 1.1, COULEURS[etat], 3)
                cv2.imshow("Assistant securite", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        flux.close()
        if fichier:
            fichier.close()
        if not args.sans_affichage:
            cv2.destroyAllWindows()
    print(f"Terminé : {n} frames, état final = {etat_prec}")


if __name__ == "__main__":
    main()
