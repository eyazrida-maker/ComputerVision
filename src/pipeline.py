"""Chaîne de traitement partagée par main.py et le dashboard.

traiter_source(...) est un GÉNÉRATEUR : à chaque frame il produit un dictionnaire
    {"n", "t", "frame", "points", "features", "etat", "raison"}
Le consommateur (affichage OpenCV, Streamlit, export CSV...) décide quoi en faire.
"""
import cv2

from capture import ouvrir_source
from pose import DetecteurPose
from features import CalculateurFeatures
from fall_detector import DetecteurChute


def traiter_source(source, seuils=None, detecteur_pose=None, dessiner=False):
    """source : '0' (webcam) ou chemin de vidéo.
    detecteur_pose : injectable (tests) ; par défaut un vrai DetecteurPose.
    dessiner : dessine le squelette sur `frame` (si le détecteur sait le faire)."""
    cap = ouvrir_source(source)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    aspect = cap.get(cv2.CAP_PROP_FRAME_WIDTH) / max(cap.get(cv2.CAP_PROP_FRAME_HEIGHT), 1)

    cree_ici = detecteur_pose is None
    detecteur_pose = detecteur_pose or DetecteurPose()
    calculateur = CalculateurFeatures()
    detecteur = DetecteurChute(seuils)

    n = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = n / fps   # temps issu du numéro de frame : correct aussi pour une vidéo
            points = detecteur_pose.detecter(frame)
            if points is None:
                calculateur.reinitialiser()
            feats = calculateur.calculer(points, t, aspect)
            etat = detecteur.mettre_a_jour(feats)
            if dessiner and hasattr(detecteur_pose, "dessiner"):
                detecteur_pose.dessiner(frame)
            yield {"n": n, "t": t, "frame": frame, "points": points,
                   "features": feats, "etat": etat, "raison": detecteur.raison}
            n += 1
    finally:
        cap.release()
        if cree_ici:
            detecteur_pose.fermer()
