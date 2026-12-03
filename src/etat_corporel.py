"""Immobilité prolongée SANS chute : repos normal / endormi / suspicion de problème.

(Après une chute -> module « inactivité post-chute » des camarades ; ce module est ignoré.)

Mouvement significatif : on compare la pose actuelle à une pose de RÉFÉRENCE (prise au
dernier mouvement). Si les points s'en écartent de plus de `deplacement_mvt` (en tailles
de corps), c'est un mouvement et la référence est mise à jour. Cela détecte un
retournement LENT (faible vitesse) tout en ignorant le bruit de MediaPipe.

Idée : une caméra ne peut pas distinguer « endormi » de « inconscient / décédé ».
Elle voit seulement le MOUVEMENT. Une personne qui dort change de position de temps
en temps (se retourne), une personne qui ne va pas bien ne bouge plus du tout.
On mesure donc le temps écoulé depuis le DERNIER MOUVEMENT SIGNIFICATIF, et on le
compare à un seuil qui dépend du contexte (lit / nuit = tolérant, sinon strict).
Le résultat est une SUSPICION envoyée à l'aidant, jamais un constat.

États : ACTIF -> ENDORMI (couché, calme, contexte compatible) -> IMMOBILITE_PROLONGEE
Tous les seuils sont des valeurs initiales à calibrer.
"""
import math
from dataclasses import dataclass

from fall_detector import NORMAL

ACTIF = "ACTIF"
ENDORMI = "ENDORMI"
IMMOBILITE = "IMMOBILITE_PROLONGEE"


@dataclass
class SeuilsImmobilite:
    deplacement_mvt: float = 0.08    # déplacement des points / taille du corps, par rapport à la
                                     # pose de référence = mouvement significatif (ex. se retourner)
    lissage_energie: int = 15        # lissage de l'énergie affichée (bruit de MediaPipe)
    duree_sommeil: float = 60.0      # s couché et calme -> ENDORMI (si contexte compatible)
    seuil_repos: float = 7200.0      # s sans mouvement : lit / nuit (2 h : on se retourne avant)
    seuil_hors_repos: float = 900.0  # s sans mouvement couché ailleurs (15 min)
    seuil_redresse: float = 1800.0   # s sans mouvement assis/debout (30 min : TV, lecture)


class MesureMouvement:
    """Énergie de mouvement = déplacement moyen des points clés entre 2 frames,
    divisé par la taille du corps (indépendant de la distance) et par Δt."""

    def __init__(self):
        self.reinitialiser()

    def reinitialiser(self):
        self._prec, self._t_prec = None, None

    def calculer(self, points, t, aspect=1.0):
        pts = {n: (x * aspect, y) for n, (x, y) in points.items()}
        xs = [p[0] for p in pts.values()]
        ys = [p[1] for p in pts.values()]
        taille = max(max(xs) - min(xs), max(ys) - min(ys), 1e-6)
        energie = 0.0
        if self._prec is not None and t > self._t_prec:
            communs = pts.keys() & self._prec.keys()
            if communs:
                dep = sum(math.hypot(pts[n][0] - self._prec[n][0],
                                     pts[n][1] - self._prec[n][1]) for n in communs) / len(communs)
                energie = dep / taille / (t - self._t_prec)
        self._prec, self._t_prec = pts, t
        return energie


def ecart_pose(pts, ref, aspect=1.0):
    """Déplacement moyen des points communs entre deux poses, / taille du corps."""
    a = {n: (x * aspect, y) for n, (x, y) in pts.items()}
    b = {n: (x * aspect, y) for n, (x, y) in ref.items()}
    communs = a.keys() & b.keys()
    if not communs:
        return 0.0
    xs = [p[0] for p in a.values()]
    ys = [p[1] for p in a.values()]
    taille = max(max(xs) - min(xs), max(ys) - min(ys), 1e-6)
    return sum(math.hypot(a[n][0] - b[n][0], a[n][1] - b[n][1]) for n in communs) / len(communs) / taille


class AnalyseurImmobilite:
    def __init__(self, seuils=None):
        self.seuils = seuils or SeuilsImmobilite()
        self.mesure = MesureMouvement()
        self.reset()

    def reset(self):
        self.etat, self.raison, self.energie = ACTIF, "", 0.0
        self.mesure.reinitialiser()
        self._energies = []
        self._t_dernier_mvt = None
        self._t_couche = None
        self._pose_ref = None

    def _repart_a_zero(self):
        self.mesure.reinitialiser()
        self._energies.clear()
        self._t_dernier_mvt = None
        self._t_couche = None
        self._pose_ref = None
        self.etat, self.raison = ACTIF, ""

    def mettre_a_jour(self, points, features, couche, etat_chute=NORMAL,
                      aspect=1.0, zone_repos=None, nuit=False):
        """zone_repos : True (lit/canapé), False (autre pièce), None (inconnu) -> module zones.
        nuit : True entre ex. 22h et 7h."""
        s = self.seuils
        if points is None or features is None or etat_chute != NORMAL:
            # personne absente (module zones) ou chute en cours (module post-chute)
            self._repart_a_zero()
            return self.etat

        t = features["t"]
        self._energies.append(self.mesure.calculer(points, t, aspect))
        del self._energies[:-s.lissage_energie]
        self.energie = sum(self._energies) / len(self._energies)

        if self._pose_ref is None or ecart_pose(points, self._pose_ref, aspect) > s.deplacement_mvt:
            self._pose_ref = points
            self._t_dernier_mvt = t
        duree = t - self._t_dernier_mvt

        if couche:
            if self._t_couche is None:
                self._t_couche = t
        else:
            self._t_couche = None

        repos = (zone_repos is True) or nuit
        if couche:
            seuil = s.seuil_repos if repos else s.seuil_hors_repos
        else:
            seuil = s.seuil_redresse

        if duree >= seuil:
            self.etat = IMMOBILITE
            posture = "couché" if couche else "assis/debout"
            self.raison = (f"aucun mouvement depuis {duree / 60:.0f} min ({posture}, "
                           f"seuil {seuil / 60:.0f} min)")
        elif couche and zone_repos is not False and duree >= s.duree_sommeil:
            self.etat = ENDORMI
            self.raison = f"couché et calme depuis {duree:.0f} s, sans chute"
        else:
            self.etat, self.raison = ACTIF, ""
        return self.etat