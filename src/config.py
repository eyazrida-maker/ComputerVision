"""Profils de réglage : un seul endroit où se trouvent les seuils « métier ».

Deux profils :
  - "Démo rapide" : durées courtes (secondes) pour tester et présenter le projet.
  - "Usage réel"  : durées réalistes (minutes / heures) pour une vraie surveillance.

Les profils renvoient des objets NEUFS (pas de partage d'état entre deux analyses).
"""
from fall_detector import Seuils
from etat_corporel import SeuilsImmobilite
from absence import SeuilsAbsence

DEMO = "Démo rapide"
REEL = "Usage réel"
PROFILS = (DEMO, REEL)

DESCRIPTIONS = {
    DEMO: "Alerte de chute après 5 s au sol. Immobilité détectée après 20 à 30 s. "
          "Pratique pour tester sur une courte vidéo ou devant le jury.",
    REEL: "Alerte de chute après 20 s au sol. Immobilité détectée après 15 min (couché), "
          "30 min (assis/debout) ou 2 h (lit / nuit).",
}


def seuils_du_profil(profil):
    """Renvoie (Seuils chute, SeuilsImmobilite) pour le profil demandé."""
    if profil == DEMO:
        return (Seuils(duree_alerte=5.0),
                SeuilsImmobilite(duree_sommeil=10.0, seuil_repos=60.0,
                                 seuil_hors_repos=20.0, seuil_redresse=30.0))
    if profil == REEL:
        return Seuils(duree_alerte=20.0), SeuilsImmobilite()
    raise ValueError(f"Profil inconnu : {profil}")


def seuils_absence_du_profil(profil):
    """Renvoie SeuilsAbsence pour le profil demandé."""
    if profil == DEMO:
        return SeuilsAbsence(tolerance=2.0, duree_absence=15.0, duree_retour=2.0)
    if profil == REEL:
        return SeuilsAbsence()   # 30 min d'absence continue
    raise ValueError(f"Profil inconnu : {profil}")