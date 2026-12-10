"""Tests de etat_corporel.py avec des poses synthétiques (pas besoin de vidéo ni de MediaPipe).

Lancer depuis la racine :   pytest tests/
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from etat_corporel import (AnalyseurImmobilite, SeuilsImmobilite,  # noqa: E402
                           ACTIF, ENDORMI, IMMOBILITE)
from fall_detector import NORMAL, ALERTE  # noqa: E402

DT = 0.1  # 10 images / seconde

SEUILS = SeuilsImmobilite(deplacement_mvt=0.08, duree_sommeil=10.0,
                          seuil_repos=60.0, seuil_hors_repos=30.0, seuil_redresse=40.0)


def pose(dx=0.0, bruit=0.0):
    """Personne couchée (horizontale), décalée de dx."""
    return {"epaule_g": (0.30 + dx + bruit, 0.60), "epaule_d": (0.30 + dx, 0.65),
            "hanche_g": (0.55 + dx, 0.60), "hanche_d": (0.55 + dx, 0.65),
            "genou_g": (0.70 + dx, 0.62), "genou_d": (0.70 + dx, 0.66),
            "cheville_g": (0.85 + dx, 0.62), "cheville_d": (0.85 + dx, 0.66)}


def pas(analyseur, i, points, couche=True, etat_chute=NORMAL, **kw):
    return analyseur.mettre_a_jour(points, {"t": i * DT}, couche, etat_chute, **kw)


def test_immobile_puis_endormi_puis_immobilite():
    a = AnalyseurImmobilite(SEUILS)
    etats = {}
    for i in range(400):                      # 40 s sans bouger
        etats[i] = pas(a, i, pose(bruit=0.001 * (i % 2)))   # léger bruit MediaPipe
    assert etats[50] == ACTIF                 # 5 s : trop tôt
    assert etats[150] == ENDORMI              # 15 s : couché et calme (zone_repos inconnue)
    assert etats[399] == IMMOBILITE           # 40 s > seuil_hors_repos (30 s)


def test_zone_repos_est_plus_tolerante():
    a = AnalyseurImmobilite(SEUILS)
    for i in range(400):
        etat = pas(a, i, pose(), zone_repos=True)
    assert etat == ENDORMI                    # 40 s < seuil_repos (60 s)


def test_mouvement_lent_remet_a_zero():
    a = AnalyseurImmobilite(SEUILS)
    for i in range(1000):                     # 100 s : se retourne toutes les 5 s
        dx = 0.2 if (i // 50) % 2 else 0.0
        etat = pas(a, i, pose(dx))
        assert etat != IMMOBILITE


def test_assis_debout_utilise_seuil_redresse():
    a = AnalyseurImmobilite(SEUILS)
    for i in range(300):                      # 30 s < 40 s
        etat = pas(a, i, pose(), couche=False)
    assert etat == ACTIF
    for i in range(300, 500):                 # jusqu'à 50 s
        etat = pas(a, i, pose(), couche=False)
    assert etat == IMMOBILITE


def test_chute_en_cours_remet_a_zero():
    a = AnalyseurImmobilite(SEUILS)
    for i in range(400):
        pas(a, i, pose())
    assert a.etat == IMMOBILITE
    assert pas(a, 400, pose(), etat_chute=ALERTE) == ACTIF


def test_personne_absente_remet_a_zero():
    a = AnalyseurImmobilite(SEUILS)
    for i in range(400):
        pas(a, i, pose())
    assert a.mettre_a_jour(None, None, False) == ACTIF