"""Tests de features.py sur des poses synthétiques. Lancer : python tests/test_features.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from features import CalculateurFeatures  # noqa: E402

DEBOUT = {
    "nez": (0.50, 0.15),
    "epaule_g": (0.45, 0.25), "epaule_d": (0.55, 0.25),
    "hanche_g": (0.46, 0.55), "hanche_d": (0.54, 0.55),
    "genou_g": (0.46, 0.75), "genou_d": (0.54, 0.75),
    "cheville_g": (0.46, 0.95), "cheville_d": (0.54, 0.95),
}
ALLONGE = {  # même corps, couché horizontalement
    "nez": (0.15, 0.80),
    "epaule_g": (0.25, 0.78), "epaule_d": (0.25, 0.84),
    "hanche_g": (0.55, 0.79), "hanche_d": (0.55, 0.83),
    "genou_g": (0.75, 0.79), "genou_d": (0.75, 0.83),
    "cheville_g": (0.95, 0.79), "cheville_d": (0.95, 0.83),
}


class TestFeatures(unittest.TestCase):
    def test_aucune_personne(self):
        self.assertIsNone(CalculateurFeatures().calculer(None, 0.0))

    def test_debout(self):
        f = CalculateurFeatures().calculer(DEBOUT, 0.0)
        self.assertLess(f["ratio"], 0.5)
        self.assertLess(f["angle_tronc"], 10)
        self.assertEqual(f["vitesse_v"], 0.0)
        self.assertEqual(set(f), {"cg_y", "ratio", "angle_tronc", "vitesse_v", "t"})

    def test_allonge(self):
        f = CalculateurFeatures().calculer(ALLONGE, 1.0)
        self.assertGreater(f["ratio"], 1.0)
        self.assertGreater(f["angle_tronc"], 70)

    def test_vitesse_positive_quand_ca_descend(self):
        calc = CalculateurFeatures()
        calc.calculer(DEBOUT, 0.0)
        f = calc.calculer(ALLONGE, 0.5)   # cg_y passe de 0.40 à ~0.80 en 0.5 s
        self.assertGreater(f["vitesse_v"], 0.5)

    def test_reinitialiser(self):
        calc = CalculateurFeatures()
        calc.calculer(DEBOUT, 0.0)
        calc.reinitialiser()
        self.assertEqual(calc.calculer(ALLONGE, 5.0)["vitesse_v"], 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
