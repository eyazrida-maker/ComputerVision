"""Tests de absence.py (aucune vidéo ni MediaPipe nécessaire).

Lancer depuis la racine :   pytest tests/
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from absence import (AnalyseurAbsence, SeuilsAbsence,  # noqa: E402
                     PRESENT, ABSENT, ABSENCE_PROLONGEE)

SEUILS = SeuilsAbsence(tolerance=2.0, duree_absence=15.0, duree_retour=2.0)


def simuler(presence, duree, seuils=SEUILS, etat_chute="NORMAL"):
    """presence(t) -> bool, une mesure par seconde. Renvoie la liste des états."""
    a = AnalyseurAbsence(seuils)
    return [a.mettre_a_jour(presence(float(t)), float(t), etat_chute) for t in range(duree)]


def test_presente_en_permanence():
    assert set(simuler(lambda t: True, 100)) == {PRESENT}


def test_detection_qui_clignote_nest_pas_une_absence():
    etats = simuler(lambda t: t % 10 != 0, 100)       # 1 s manquante sur 10
    assert set(etats) == {PRESENT}


def test_absence_courte_pas_d_alerte():
    etats = simuler(lambda t: not (10 <= t < 20), 60)  # 10 s d'absence < 15 s
    assert ABSENCE_PROLONGEE not in etats
    assert ABSENT in etats


def test_absence_continue_declenche():
    etats = simuler(lambda t: t < 10, 60)
    assert etats[-1] == ABSENCE_PROLONGEE
    assert etats[20] == ABSENT


def test_retour_de_la_personne():
    etats = simuler(lambda t: t < 5 or 40 <= t < 60, 60)
    assert ABSENCE_PROLONGEE in etats
    assert etats[-1] == PRESENT


def test_chute_en_cours_pas_d_absence():
    assert set(simuler(lambda t: False, 100, etat_chute="ALERTE")) == {PRESENT}