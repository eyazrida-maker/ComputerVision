"""Chaîne de traitement partagée par main.py et le dashboard.

traiter_source(...) est un GÉNÉRATEUR : à chaque frame il produit un dictionnaire
    {"n", "t", "frame", "points", "features", "etat", "raison",
     "etat_corps", "raison_corps", "etat_absence", "raison_absence"}
Le consommateur (affichage OpenCV, Streamlit, export CSV...) décide quoi en faire.

Paramètres utiles pour l'immobilité :
  seuils_immobilite : SeuilsImmobilite (valeurs courtes pour une démo)
  zone_repos        : True (lit/canapé), False (autre pièce), None (inconnu)
  nuit              : True / False, ou None = automatique (22h-7h, webcam seulement)
"""
import time
from datetime import datetime

import cv2

from capture import ouvrir_source
from pose import DetecteurPose
from features import CalculateurFeatures
from fall_detector import DetecteurChute
from etat_corporel import AnalyseurImmobilite
from absence import AnalyseurAbsence


def est_nuit(maintenant=None):
    """True entre 22h et 7h."""
    h = (maintenant or datetime.now()).hour
    return h >= 22 or h < 7


def traiter_source(source, seuils=None, detecteur_pose=None, dessiner=False,
                   zone_repos=None, nuit=None, seuils_immobilite=None,
                   seuils_absence=None):
    cap = ouvrir_source(source)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    aspect = cap.get(cv2.CAP_PROP_FRAME_WIDTH) / max(cap.get(cv2.CAP_PROP_FRAME_HEIGHT), 1)

    est_webcam = str(source).isdigit()
    if nuit is None:
        nuit_auto = est_webcam          # pour une vidéo enregistrée, l'heure actuelle n'a pas de sens
    else:
        nuit_auto = False

    cree_ici = detecteur_pose is None
    detecteur_pose = detecteur_pose or DetecteurPose()
    calculateur = CalculateurFeatures()
    detecteur = DetecteurChute(seuils)
    analyseur = AnalyseurImmobilite(seuils_immobilite)
    analyseur_absence = AnalyseurAbsence(seuils_absence)

    n = 0
    t0 = time.monotonic()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            # Webcam : horloge réelle (le fps annoncé est souvent faux).
            # Fichier vidéo : numéro de frame / fps (indépendant de la vitesse de calcul).
            t = (time.monotonic() - t0) if est_webcam else n / fps
            points = detecteur_pose.detecter(frame)
            if points is None:
                calculateur.reinitialiser()
            feats = calculateur.calculer(points, t, aspect)
            etat = detecteur.mettre_a_jour(feats)
            couche = detecteur.est_couche(feats) if feats else False
            nuit_actuelle = est_nuit() if nuit_auto else bool(nuit)
            etat_corps = analyseur.mettre_a_jour(points, feats, couche, etat,
                                                 aspect, zone_repos, nuit_actuelle)
            etat_absence = analyseur_absence.mettre_a_jour(points is not None, t, etat)
            if dessiner and hasattr(detecteur_pose, "dessiner"):
                detecteur_pose.dessiner(frame)
            yield {"n": n, "t": t, "frame": frame, "points": points,
                   "features": feats, "etat": etat, "raison": detecteur.raison,
                   "etat_corps": etat_corps, "raison_corps": analyseur.raison,
                   "etat_absence": etat_absence, "raison_absence": analyseur_absence.raison}
            n += 1
    finally:
        cap.release()
        if cree_ici:
            detecteur_pose.fermer()