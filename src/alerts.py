"""Envoi d'alertes par email (smtplib).

Les identifiants sont lus dans le fichier .env (jamais sur GitHub, voir .env.example).
Sans identifiants valides, le module passe en MODE SIMULATION : il affiche l'alerte
au lieu de l'envoyer, ce qui permet de développer sans compte email.

Trois types d'alertes, avec chacune son anti-spam :
  - traiter()         : chute confirmée (état ALERTE)
  - traiter_corps()   : SUSPICION d'immobilité prolongée (état IMMOBILITE_PROLONGEE)
  - traiter_absence() : SUSPICION d'absence prolongée devant la caméra (ABSENCE_PROLONGEE)

Test d'envoi réel :  python src/alerts.py --test
"""
import argparse
import os
import smtplib
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage

from fall_detector import ALERTE
from etat_corporel import IMMOBILITE
from absence import ABSENCE_PROLONGEE


def charger_env(chemin=".env"):
    """Lit un fichier .env (CLE=valeur, # commentaires) dans os.environ.
    Les variables déjà définies dans l'environnement ne sont pas écrasées."""
    if not os.path.exists(chemin):
        return
    with open(chemin, encoding="utf-8") as fichier:
        for ligne in fichier:
            ligne = ligne.strip()
            if not ligne or ligne.startswith("#") or "=" not in ligne:
                continue
            cle, valeur = ligne.split("=", 1)
            os.environ.setdefault(cle.strip(), valeur.strip().strip('"').strip("'"))


@dataclass
class ConfigEmail:
    expediteur: str = ""
    mot_de_passe: str = ""
    destinataire: str = ""
    serveur: str = "smtp.gmail.com"
    port: int = 465

    @classmethod
    def depuis_env(cls):
        return cls(
            expediteur=os.environ.get("EMAIL_EXPEDITEUR", ""),
            mot_de_passe=os.environ.get("EMAIL_MOT_DE_PASSE_APP", ""),
            destinataire=os.environ.get("EMAIL_DESTINATAIRE", ""),
            serveur=os.environ.get("SMTP_SERVEUR", "smtp.gmail.com"),
            port=int(os.environ.get("SMTP_PORT", "465")),
        )

    def complete(self):
        return bool(self.expediteur and self.mot_de_passe and self.destinataire)


def envoyer_email(config, sujet, corps, image_jpeg=None):
    """Envoie un email via SMTP sécurisé (SSL). image_jpeg : octets d'une image à joindre."""
    msg = EmailMessage()
    msg["From"] = config.expediteur
    msg["To"] = config.destinataire
    msg["Subject"] = sujet
    msg.set_content(corps)
    if image_jpeg:
        msg.add_attachment(image_jpeg, maintype="image", subtype="jpeg",
                           filename="alerte.jpg")
    with smtplib.SMTP_SSL(config.serveur, config.port, timeout=15) as smtp:
        smtp.login(config.expediteur, config.mot_de_passe)
        smtp.send_message(msg)


class GestionnaireAlertes:
    """Déclenche un email quand l'état PASSE à ALERTE (chute), à IMMOBILITE_PROLONGEE
    ou à ABSENCE_PROLONGEE (suspicions), avec un délai minimum entre deux emails du
    même type (anti-spam). L'envoi se fait dans un thread pour ne pas figer la vidéo."""

    def __init__(self, config=None, delai_minimum=300.0, delai_minimum_corps=1800.0,
                 delai_minimum_absence=3600.0,
                 asynchrone=True, envoyeur=None, horloge=time.monotonic):
        self.config = config or ConfigEmail.depuis_env()
        self.delai_minimum = delai_minimum              # s entre deux emails de chute
        self.delai_minimum_corps = delai_minimum_corps  # s entre deux emails d'immobilité
        self.delai_minimum_absence = delai_minimum_absence  # s entre deux emails d'absence
        self.asynchrone = asynchrone
        self._envoyeur = envoyeur or envoyer_email
        self._horloge = horloge
        self._etat_prec = None
        self._dernier_envoi = None
        self._corps_prec = None
        self._dernier_envoi_corps = None
        self._absence_prec = None
        self._dernier_envoi_absence = None
        self.simulation = not self.config.complete()
        if self.simulation:
            print("[alertes] Identifiants email absents : MODE SIMULATION (rien n'est envoyé).")

    def traiter(self, etat, raison="", image_jpeg=None):
        """Chute. À appeler à chaque frame. Renvoie True si une alerte part."""
        nouvelle_alerte = (etat == ALERTE and self._etat_prec != ALERTE)
        self._etat_prec = etat
        if not nouvelle_alerte:
            return False
        maintenant = self._horloge()
        if (self._dernier_envoi is not None
                and maintenant - self._dernier_envoi < self.delai_minimum):
            return False
        self._dernier_envoi = maintenant

        heure = datetime.now().strftime("%d/%m/%Y à %H:%M:%S")
        sujet = "ALERTE : chute détectée"
        corps = (f"Une chute a été détectée le {heure} et la personne ne s'est pas relevée.\n"
                 f"Détail : {raison or 'non précisé'}\n\n"
                 "Merci de vérifier rapidement que tout va bien.")
        self._expedier(sujet, corps, image_jpeg)
        return True

    def traiter_corps(self, etat_corps, raison=""):
        """Immobilité prolongée sans chute. À appeler à chaque frame.
        Renvoie True si un email part. C'est une SUSPICION, jamais un constat."""
        nouvelle = (etat_corps == IMMOBILITE and self._corps_prec != IMMOBILITE)
        self._corps_prec = etat_corps
        if not nouvelle:
            return False
        maintenant = self._horloge()
        if (self._dernier_envoi_corps is not None
                and maintenant - self._dernier_envoi_corps < self.delai_minimum_corps):
            return False
        self._dernier_envoi_corps = maintenant

        heure = datetime.now().strftime("%d/%m/%Y à %H:%M:%S")
        sujet = "Attention : immobilité prolongée"
        corps = (f"Aucun mouvement significatif détecté le {heure}.\n"
                 f"Détail : {raison or 'non précisé'}\n\n"
                 "Ceci est une SUSPICION : la personne dort peut-être ou se repose. "
                 "Merci de vérifier si possible.")
        self._expedier(sujet, corps, None)
        return True

    def traiter_absence(self, etat_absence, raison=""):
        """Absence prolongée de la caméra. À appeler à chaque frame.
        Renvoie True si un email part. C'est une SUSPICION, jamais un constat."""
        nouvelle = (etat_absence == ABSENCE_PROLONGEE and self._absence_prec != ABSENCE_PROLONGEE)
        self._absence_prec = etat_absence
        if not nouvelle:
            return False
        maintenant = self._horloge()
        if (self._dernier_envoi_absence is not None
                and maintenant - self._dernier_envoi_absence < self.delai_minimum_absence):
            return False
        self._dernier_envoi_absence = maintenant

        heure = datetime.now().strftime("%d/%m/%Y à %H:%M:%S")
        sujet = "Attention : absence prolongée devant la caméra"
        corps = (f"La personne n'est plus vue par la caméra ({heure}).\n"
                 f"Détail : {raison or 'non précisé'}\n\n"
                 "Ceci est une SUSPICION : elle est peut-être simplement dans une autre pièce "
                 "ou sortie. Merci de vérifier si possible.")
        self._expedier(sujet, corps, None)
        return True

    def _expedier(self, sujet, corps, image_jpeg):
        if self.simulation:
            print(f"[alertes][SIMULATION] {sujet}\n{corps}")
            return

        def tache():
            try:
                self._envoyeur(self.config, sujet, corps, image_jpeg)
                print("[alertes] Email envoyé.")
            except Exception as erreur:   # réseau, mot de passe, etc. : ne jamais planter la détection
                print(f"[alertes] ÉCHEC de l'envoi : {erreur}")

        if self.asynchrone:
            threading.Thread(target=tache, daemon=True).start()
        else:
            tache()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="envoie un email de test")
    args = parser.parse_args()
    charger_env()
    config = ConfigEmail.depuis_env()
    if not args.test:
        parser.print_help()
        return
    if not config.complete():
        raise SystemExit("Remplissez .env (voir .env.example) avant le test.")
    envoyer_email(config, "Test - Assistant de sécurité",
                  "Si vous lisez ce message, l'envoi d'emails fonctionne.")
    print(f"Email de test envoyé à {config.destinataire}")


if __name__ == "__main__":
    main()