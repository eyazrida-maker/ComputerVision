"""Tests de alerts.py avec un faux serveur SMTP. Lancer : python tests/test_alerts.py"""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import alerts  # noqa: E402
from alerts import ConfigEmail, GestionnaireAlertes, charger_env, envoyer_email  # noqa: E402

CONFIG = ConfigEmail("moi@test.com", "secret", "proche@test.com")


class Horloge:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t


def gestionnaire(delai=300.0):
    envois, horloge = [], Horloge()
    g = GestionnaireAlertes(CONFIG, delai_minimum=delai, asynchrone=False, horloge=horloge,
                            envoyeur=lambda c, s, b, i: envois.append((s, b, i)))
    return g, envois, horloge


class TestGestionnaire(unittest.TestCase):
    def test_envoi_une_seule_fois_pendant_alerte(self):
        g, envois, _ = gestionnaire()
        for _ in range(50):
            g.traiter("ALERTE", "raison")
        self.assertEqual(len(envois), 1)

    def test_pas_d_envoi_pour_normal_ou_chute_detectee(self):
        g, envois, _ = gestionnaire()
        for etat in ["NORMAL", "CHUTE_DETECTEE", "CHUTE_DETECTEE", "NORMAL"]:
            g.traiter(etat)
        self.assertEqual(envois, [])

    def test_anti_spam_puis_nouvel_envoi_apres_delai(self):
        g, envois, h = gestionnaire(delai=300)
        g.traiter("ALERTE"); g.traiter("NORMAL")
        h.t = 100; g.traiter("ALERTE")            # trop tôt
        self.assertEqual(len(envois), 1)
        g.traiter("NORMAL")
        h.t = 400; g.traiter("ALERTE")            # délai écoulé
        self.assertEqual(len(envois), 2)

    def test_image_jointe_transmise(self):
        g, envois, _ = gestionnaire()
        g.traiter("ALERTE", "r", image_jpeg=b"JPEG")
        self.assertEqual(envois[0][2], b"JPEG")

    def test_erreur_d_envoi_ne_plante_pas(self):
        def casse(*a): raise OSError("réseau coupé")
        g = GestionnaireAlertes(CONFIG, asynchrone=False, envoyeur=casse)
        self.assertTrue(g.traiter("ALERTE"))      # pas d'exception

    def test_mode_simulation_sans_identifiants(self):
        g = GestionnaireAlertes(ConfigEmail(), asynchrone=False)
        self.assertTrue(g.simulation)
        self.assertTrue(g.traiter("ALERTE"))      # affiche, n'envoie rien


class TestEmailEtEnv(unittest.TestCase):
    def test_envoyer_email_utilise_smtp_ssl(self):
        with mock.patch.object(alerts.smtplib, "SMTP_SSL") as ssl_cls:
            smtp = ssl_cls.return_value.__enter__.return_value
            envoyer_email(CONFIG, "Sujet", "Corps", image_jpeg=b"\xff\xd8img")
            ssl_cls.assert_called_once_with("smtp.gmail.com", 465, timeout=15)
            smtp.login.assert_called_once_with("moi@test.com", "secret")
            msg = smtp.send_message.call_args[0][0]
            self.assertEqual(msg["To"], "proche@test.com")
            self.assertEqual(msg["Subject"], "Sujet")
            self.assertEqual(len(list(msg.iter_attachments())), 1)

    def test_charger_env(self):
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False, encoding="utf-8") as f:
            f.write('# commentaire\nEMAIL_EXPEDITEUR="a@b.c"\n\nEMAIL_DESTINATAIRE = x@y.z \nVIDE\n')
        for cle in ("EMAIL_EXPEDITEUR", "EMAIL_DESTINATAIRE"):
            os.environ.pop(cle, None)
        charger_env(f.name)
        os.unlink(f.name)
        self.assertEqual(os.environ["EMAIL_EXPEDITEUR"], "a@b.c")
        self.assertEqual(os.environ["EMAIL_DESTINATAIRE"], "x@y.z")


if __name__ == "__main__":
    unittest.main(verbosity=2)
