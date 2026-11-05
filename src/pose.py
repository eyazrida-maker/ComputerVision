"""Détection de pose avec MediaPipe.

Interface (voir README) : pour chaque frame, renvoie un dictionnaire
{"epaule_g": (x, y), ...} avec des coordonnées normalisées entre 0 et 1
(origine en haut à gauche, y augmente vers le BAS), ou None si aucune
personne n'est détectée.

"g" / "d" = gauche / droite DE LA PERSONNE (convention MediaPipe).
"""
import argparse

import cv2
import mediapipe as mp

from capture import ouvrir_source

# nom du point -> index MediaPipe
POINTS = {
    "nez": 0,
    "epaule_g": 11, "epaule_d": 12,
    "hanche_g": 23, "hanche_d": 24,
    "genou_g": 25, "genou_d": 26,
    "cheville_g": 27, "cheville_d": 28,
}
# Le tronc doit être visible pour que les features soient calculables.
POINTS_OBLIGATOIRES = ("epaule_g", "epaule_d", "hanche_g", "hanche_d")
SEUIL_VISIBILITE = 0.5


class DetecteurPose:
    def __init__(self, complexite=1):
        self._mp_pose = mp.solutions.pose
        self._pose = self._mp_pose.Pose(
            static_image_mode=False,
            model_complexity=complexite,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.derniers_landmarks = None  # gardé pour l'affichage

    def detecter(self, frame_bgr):
        """Renvoie {nom: (x, y)} ou None."""
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        resultat = self._pose.process(rgb)
        self.derniers_landmarks = resultat.pose_landmarks
        if resultat.pose_landmarks is None:
            return None
        return extraire_points(resultat.pose_landmarks.landmark)

    def dessiner(self, frame_bgr):
        """Dessine le squelette sur la frame (si une pose a été détectée)."""
        if self.derniers_landmarks is not None:
            mp.solutions.drawing_utils.draw_landmarks(
                frame_bgr, self.derniers_landmarks,
                self._mp_pose.POSE_CONNECTIONS)
        return frame_bgr

    def fermer(self):
        self._pose.close()


def extraire_points(landmarks):
    """Convertit les landmarks MediaPipe en dict. None si le tronc est incomplet."""
    points = {}
    for nom, idx in POINTS.items():
        lm = landmarks[idx]
        if lm.visibility >= SEUIL_VISIBILITE:
            points[nom] = (float(lm.x), float(lm.y))
    if any(nom not in points for nom in POINTS_OBLIGATOIRES):
        return None
    return points


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="0")
    args = parser.parse_args()

    cap = ouvrir_source(args.source)
    detecteur = DetecteurPose()
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        points = detecteur.detecter(frame)
        detecteur.dessiner(frame)
        texte = "Personne detectee" if points else "Aucune personne"
        cv2.putText(frame, texte, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                    0.8, (0, 255, 0) if points else (0, 0, 255), 2)
        cv2.imshow("Pose", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    detecteur.fermer()
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
