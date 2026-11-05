"""Calcul des caractéristiques (features) à partir des points de pose.

Interface (voir README) : renvoie
    {"cg_y": ..., "ratio": ..., "angle_tronc": ..., "vitesse_v": ..., "t": ...}
ou None si les points sont None (aucune personne détectée).

Conventions :
- coordonnées normalisées, y augmente vers le BAS de l'image ;
- cg_y      : hauteur du centre de gravité (moyenne épaules + hanches), 0 = haut, 1 = bas ;
- ratio     : largeur / hauteur de la boîte englobante du corps
              (< 1 debout, > 1 allongé) ;
- angle_tronc : angle du tronc par rapport à la verticale en degrés
              (0 = debout, 90 = horizontal) ;
- vitesse_v : vitesse verticale du centre de gravité en "hauteurs d'image" par seconde,
              POSITIVE quand la personne descend ;
- t         : temps en secondes.
"""
import math


class CalculateurFeatures:
    def __init__(self):
        self._cg_prec = None
        self._t_prec = None

    def calculer(self, points, t, aspect=1.0):
        """points : dict de pose.py ou None.
        t : temps en secondes (ex. numéro_frame / fps).
        aspect : largeur/hauteur de l'image (ex. 640/480), pour que
                 ratio et angle soient justes malgré la normalisation 0-1.
        """
        if points is None:
            return None

        def p(nom):  # remet x à l'échelle de y pour des mesures non déformées
            x, y = points[nom]
            return (x * aspect, y)

        eg, ed = p("epaule_g"), p("epaule_d")
        hg, hd = p("hanche_g"), p("hanche_d")

        milieu_epaules = ((eg[0] + ed[0]) / 2, (eg[1] + ed[1]) / 2)
        milieu_hanches = ((hg[0] + hd[0]) / 2, (hg[1] + hd[1]) / 2)

        # Centre de gravité approximé : moyenne épaules + hanches
        cg_y = (milieu_epaules[1] + milieu_hanches[1]) / 2

        # Boîte englobante de tous les points visibles
        xs = [p(nom)[0] for nom in points]
        ys = [p(nom)[1] for nom in points]
        largeur = max(xs) - min(xs)
        hauteur = max(ys) - min(ys)
        ratio = largeur / hauteur if hauteur > 1e-6 else float("inf")

        # Angle du tronc (hanches -> épaules) par rapport à la verticale
        dx = milieu_epaules[0] - milieu_hanches[0]
        dy = milieu_epaules[1] - milieu_hanches[1]
        angle_tronc = math.degrees(math.atan2(abs(dx), abs(dy)))

        # Vitesse verticale (positive = vers le bas)
        vitesse_v = 0.0
        if self._cg_prec is not None and t > self._t_prec:
            vitesse_v = (cg_y - self._cg_prec) / (t - self._t_prec)
        self._cg_prec, self._t_prec = cg_y, t

        return {
            "cg_y": cg_y,
            "ratio": ratio,
            "angle_tronc": angle_tronc,
            "vitesse_v": vitesse_v,
            "t": t,
        }

    def reinitialiser(self):
        """À appeler quand la personne disparaît (évite une fausse vitesse au retour)."""
        self._cg_prec = None
        self._t_prec = None
