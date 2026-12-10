"""Absence prolongée de la caméra : la personne n'est plus vue depuis longtemps.

Critère : aucune détection depuis `duree_absence` secondes (absence CONTINUE).

États : PRESENT -> ABSENT (pas vue, mais depuis peu) -> ABSENCE_PROLONGEE (suspicion)

Remarques :
  - Une chute en cours (état != NORMAL) est gérée par le détecteur de chute : on
    remet alors l'analyse d'absence à zéro pour ne pas envoyer deux emails.
  - `tolerance` évite de compter comme « absente » une détection qui clignote.
  - C'est une SUSPICION : la personne est peut-être simplement dans une autre pièce.
Tous les seuils sont des valeurs initiales à calibrer.
"""
from dataclasses import dataclass

NORMAL = "NORMAL"          # même valeur que fall_detector.NORMAL
PRESENT = "PRESENT"
ABSENT = "ABSENT"
ABSENCE_PROLONGEE = "ABSENCE_PROLONGEE"


@dataclass
class SeuilsAbsence:
    tolerance: float = 3.0         # s sans détection avant de compter « absente »
    duree_absence: float = 1800.0  # s d'absence continue -> alerte (30 min)
    duree_retour: float = 2.0      # s de présence continue pour revenir à PRESENT


def _duree(sec):
    """45 -> '45 s', 1800 -> '30 min', 7200 -> '2.0 h'."""
    if sec < 120:
        return f"{sec:.0f} s"
    if sec < 7200:
        return f"{sec / 60:.0f} min"
    return f"{sec / 3600:.1f} h"


class AnalyseurAbsence:
    def __init__(self, seuils=None):
        self.seuils = seuils or SeuilsAbsence()
        self.reset()

    def reset(self):
        self.etat, self.raison = PRESENT, ""
        self._t_derniere_vue = None     # dernier instant où la personne a été détectée
        self._t_retour = None           # début de la présence continue après absence

    def mettre_a_jour(self, presente, t, etat_chute=NORMAL):
        """presente : True si une pose est détectée. t : temps en secondes.
        etat_chute : état du détecteur de chute. Renvoie l'état d'absence."""
        s = self.seuils

        if etat_chute != NORMAL:
            # le module de chute prend le relais
            self.reset()
            self._t_derniere_vue = t
            return self.etat

        if self._t_derniere_vue is None:
            self._t_derniere_vue = t        # début de l'analyse : on suppose « vue »
        if presente:
            self._t_derniere_vue = t

        sans_detection = t - self._t_derniere_vue
        absente = (not presente) and sans_detection >= s.tolerance

        if self.etat == ABSENCE_PROLONGEE:
            if presente:
                if self._t_retour is None:
                    self._t_retour = t
                if t - self._t_retour >= s.duree_retour:
                    self.reset()                # retour confirmé : on repart de zéro
                    self._t_derniere_vue = t
            else:
                self._t_retour = None
            return self.etat

        if absente and sans_detection >= s.duree_absence:
            self.etat = ABSENCE_PROLONGEE
            self.raison = f"personne non vue depuis {_duree(sans_detection)}"
            return self.etat

        self.etat = ABSENT if absente else PRESENT
        self.raison = ""
        return self.etat