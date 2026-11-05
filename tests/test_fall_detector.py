"""Scénarios simulés (features à 10 images/s). Lancer : python tests/test_fall_detector.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from fall_detector import DetecteurChute, NORMAL, CHUTE_DETECTEE, ALERTE  # noqa: E402

DT = 0.1


def f(t, angle, ratio, v):
    return {"cg_y": 0.5, "ratio": ratio, "angle_tronc": angle, "vitesse_v": v, "t": t}


def debout(t):          return f(t, 5, 0.4, 0.0)
def couche(t):          return f(t, 85, 2.0, 0.0)
def en_chute(t):        return f(t, 60, 1.2, 1.0)      # descente rapide


def jouer(det, sequence):
    """sequence = liste de (fonction_pose, durée_s). Renvoie la liste des états."""
    etats, t = [], 0.0
    for pose, duree in sequence:
        for _ in range(int(round(duree / DT))):
            etats.append(det.mettre_a_jour(pose(t)))
            t += DT
    return etats


class TestDetecteur(unittest.TestCase):
    def test_marche_normale(self):
        self.assertEqual(set(jouer(DetecteurChute(), [(debout, 10)])), {NORMAL})

    def test_chute_puis_reste_au_sol(self):
        etats = jouer(DetecteurChute(), [(debout, 2), (en_chute, 0.5), (couche, 8)])
        self.assertIn(CHUTE_DETECTEE, etats)
        self.assertEqual(etats[-1], ALERTE)
        self.assertLess(etats.index(CHUTE_DETECTEE), etats.index(ALERTE))

    def test_chute_puis_se_releve(self):
        etats = jouer(DetecteurChute(), [(debout, 2), (en_chute, 0.5), (couche, 2), (debout, 3)])
        self.assertIn(CHUTE_DETECTEE, etats)
        self.assertNotIn(ALERTE, etats)
        self.assertEqual(etats[-1], NORMAL)

    def test_alerte_puis_se_releve(self):
        etats = jouer(DetecteurChute(), [(en_chute, 0.5), (couche, 8), (debout, 3)])
        self.assertIn(ALERTE, etats)
        self.assertEqual(etats[-1], NORMAL)

    def test_s_allonger_lentement_pas_de_chute(self):
        self.assertEqual(set(jouer(DetecteurChute(), [(debout, 2), (couche, 15)])), {NORMAL})

    def test_se_pencher_lentement_pas_de_chute(self):
        penche = lambda t: f(t, 70, 0.6, 0.1)
        self.assertEqual(set(jouer(DetecteurChute(), [(debout, 2), (penche, 5), (debout, 2)])), {NORMAL})

    def test_descente_rapide_mais_reste_debout(self):   # ex. s'asseoir vite
        assis_vite = lambda t: f(t, 10, 0.5, 0.8)
        self.assertEqual(set(jouer(DetecteurChute(), [(debout, 1), (assis_vite, 0.5), (debout, 3)])), {NORMAL})

    def test_personne_disparait_apres_chute_reste_en_alerte(self):
        det = DetecteurChute()
        jouer(det, [(en_chute, 0.5), (couche, 1)])
        self.assertEqual(det.etat, CHUTE_DETECTEE)
        for _ in range(100):
            det.mettre_a_jour(None)
        self.assertEqual(det.etat, CHUTE_DETECTEE)

    def test_reset(self):
        det = DetecteurChute()
        jouer(det, [(en_chute, 0.5), (couche, 8)])
        det.reset()
        self.assertEqual(det.etat, NORMAL)


if __name__ == "__main__":
    unittest.main(verbosity=2)
