"""Détecteur de chute par seuils (machine à états).

Interface (voir README) : mettre_a_jour(features) renvoie un état parmi
    "NORMAL", "CHUTE_DETECTEE", "ALERTE".

Logique :
  NORMAL          -> CHUTE_DETECTEE : descente RAPIDE du centre de gravité dans les
                     derniers instants ET posture maintenant couchée.
  CHUTE_DETECTEE  -> ALERTE         : la personne reste couchée `duree_alerte` secondes.
  CHUTE_DETECTEE  -> NORMAL         : la personne se relève (fausse alarme évitée).
  ALERTE          -> NORMAL         : la personne se relève, ou reset() manuel.

Une personne qui s'allonge lentement (sieste, canapé) ne déclenche rien : il faut
la descente rapide. Une personne qui se penche (angle élevé mais lent) non plus.

TOUS LES SEUILS SONT DES VALEURS INITIALES À CALIBRER sur les vidéos UR Fall.
"""
from collections import deque
from dataclasses import dataclass

NORMAL = "NORMAL"
CHUTE_DETECTEE = "CHUTE_DETECTEE"
ALERTE = "ALERTE"


@dataclass
class Seuils:
    vitesse_chute: float = 0.5    # descente rapide si vitesse_v lissée > ce seuil (hauteurs d'image / s)
    fenetre_chute: float = 1.5    # s : durée pendant laquelle une descente rapide reste "récente"
    angle_couche: float = 55.0    # ° : tronc plus incliné que ça = couché
    ratio_couche: float = 1.0     # largeur/hauteur au-dessus de ça = couché
    duree_alerte: float = 5.0     # s couché après la chute avant de passer en ALERTE
    duree_relevee: float = 1.0    # s debout en continu pour considérer que la personne s'est relevée
    lissage: int = 3              # nb de mesures pour lisser la vitesse (réduit le bruit de MediaPipe)


class DetecteurChute:
    def __init__(self, seuils=None):
        self.seuils = seuils or Seuils()
        self.reset()

    def reset(self):
        self.etat = NORMAL
        self.raison = ""
        self._vitesses = deque(maxlen=self.seuils.lissage)
        self._descente_rapide_t = None   # dernier instant de descente rapide
        self._t_chute = None             # instant de la chute détectée
        self._t_debut_relevee = None     # début de la période "pas couché"

    def est_couche(self, f):
        s = self.seuils
        return f["angle_tronc"] > s.angle_couche or f["ratio"] > s.ratio_couche

    def mettre_a_jour(self, features):
        """features : dict de features.py, ou None si personne détectée.
        Renvoie l'état courant."""
        if features is None:
            # Pas d'information : on garde l'état (une personne tombée hors champ
            # reste en alerte), mais on efface l'historique de vitesse.
            self._vitesses.clear()
            return self.etat

        s = self.seuils
        t = features["t"]
        couche = self.est_couche(features)

        self._vitesses.append(features["vitesse_v"])
        vitesse_lissee = sum(self._vitesses) / len(self._vitesses)
        if vitesse_lissee > s.vitesse_chute:
            self._descente_rapide_t = t

        if self.etat == NORMAL:
            descente_recente = (self._descente_rapide_t is not None
                                and t - self._descente_rapide_t <= s.fenetre_chute)
            if descente_recente and couche:
                self.etat = CHUTE_DETECTEE
                self._t_chute = t
                self._t_debut_relevee = None
                self.raison = (f"descente rapide puis posture couchée "
                               f"(angle={features['angle_tronc']:.0f}°, ratio={features['ratio']:.2f})")

        else:  # CHUTE_DETECTEE ou ALERTE
            if couche:
                self._t_debut_relevee = None
                if self.etat == CHUTE_DETECTEE and t - self._t_chute >= s.duree_alerte:
                    self.etat = ALERTE
                    self.raison = f"couché depuis {t - self._t_chute:.1f} s après la chute"
            else:
                if self._t_debut_relevee is None:
                    self._t_debut_relevee = t
                if t - self._t_debut_relevee >= s.duree_relevee:
                    self.reset()

        return self.etat
