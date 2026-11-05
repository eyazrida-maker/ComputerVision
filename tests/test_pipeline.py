"""Test de bout en bout avec une fausse pose (chute simulée). Lancer : python tests/test_pipeline.py"""
import os
import sys
import tempfile
import unittest

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from pipeline import traiter_source  # noqa: E402

FPS = 10


def video_vide(n_frames):
    chemin = os.path.join(tempfile.mkdtemp(), "vide.avi")
    out = cv2.VideoWriter(chemin, cv2.VideoWriter_fourcc(*"MJPG"), FPS, (320, 240))
    for _ in range(n_frames):
        out.write(np.zeros((240, 320, 3), np.uint8))
    out.release()
    return chemin


def pose_debout():
    return {"nez": (.5, .15), "epaule_g": (.45, .25), "epaule_d": (.55, .25),
            "hanche_g": (.46, .55), "hanche_d": (.54, .55)}


def pose_couche(y=0.8):
    return {"nez": (.15, y), "epaule_g": (.25, y - .02), "epaule_d": (.25, y + .02),
            "hanche_g": (.55, y - .02), "hanche_d": (.55, y + .02)}


class FausseePose:
    """Debout 20 frames, chute en 3 frames, puis couché."""
    def __init__(self, relevee_apres=None):
        self.i, self.relevee_apres = -1, relevee_apres

    def detecter(self, frame):
        self.i += 1
        if self.i < 20:
            return pose_debout()
        if self.i < 23:
            return pose_couche(y=0.5 + 0.1 * (self.i - 19))
        if self.relevee_apres and self.i >= 23 + self.relevee_apres:
            return pose_debout()
        return pose_couche()


class TestPipeline(unittest.TestCase):
    def test_chute_puis_alerte(self):
        etats = [r["etat"] for r in traiter_source(video_vide(120), detecteur_pose=FausseePose())]
        self.assertEqual(etats[0], "NORMAL")
        self.assertIn("CHUTE_DETECTEE", etats)
        self.assertEqual(etats[-1], "ALERTE")

    def test_chute_puis_relevee_pas_d_alerte(self):
        etats = [r["etat"] for r in
                 traiter_source(video_vide(120), detecteur_pose=FausseePose(relevee_apres=20))]
        self.assertIn("CHUTE_DETECTEE", etats)
        self.assertNotIn("ALERTE", etats)
        self.assertEqual(etats[-1], "NORMAL")

    def test_video_sans_personne(self):
        class Aucune:
            def detecter(self, frame): return None
        rs = list(traiter_source(video_vide(30), detecteur_pose=Aucune()))
        self.assertEqual(len(rs), 30)
        self.assertTrue(all(r["etat"] == "NORMAL" and r["features"] is None for r in rs))

    def test_source_inexistante(self):
        with self.assertRaises(RuntimeError):
            list(traiter_source("fichier_inexistant.avi", detecteur_pose=FausseePose()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
