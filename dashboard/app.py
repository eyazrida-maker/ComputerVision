"""Assistant de sécurité : tableau de bord de supervision.

Lancer depuis la racine du dépôt :   streamlit run dashboard/app.py
"""
import base64
import glob
import os
import sys
import tempfile

import cv2
import pandas as pd
import streamlit as st

RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(RACINE, "src"))

from absence import ABSENCE_PROLONGEE  # noqa: E402
from alerts import GestionnaireAlertes, charger_env  # noqa: E402
from config import (DEMO, DESCRIPTIONS, PROFILS, REEL, seuils_du_profil,  # noqa: E402
                    seuils_absence_du_profil)
from etat_corporel import ACTIF, ENDORMI, IMMOBILITE  # noqa: E402
from fall_detector import ALERTE, CHUTE_DETECTEE, NORMAL  # noqa: E402
from pipeline import traiter_source  # noqa: E402

HISTORIQUE_MAX = 300
EVENEMENTS_CHUTE = {NORMAL: "Retour à la normale", CHUTE_DETECTEE: "Chute détectée",
                    ALERTE: "ALERTE : personne au sol"}
EVENEMENTS_CORPS = {ACTIF: "Activité reprise", ENDORMI: "Personne au repos",
                    IMMOBILITE: "Immobilité prolongée"}

st.set_page_config(page_title="Assistant de sécurité", page_icon="🛡️", layout="wide")

st.markdown("""
<style>
.carte {border-radius:14px;padding:18px 24px;color:white;margin-bottom:12px}
.carte .titre {font-size:1.7rem;font-weight:800}
.carte .detail {font-size:1rem;opacity:.95;margin-top:2px}
.sous-titre {color:#6b7280;margin-top:-12px;margin-bottom:12px}
</style>""", unsafe_allow_html=True)

st.title("🛡️ Assistant de sécurité")
st.markdown("<div class='sous-titre'>Détection de chutes et d'immobilité anormale "
            "par vision par ordinateur — traitement 100 % local</div>", unsafe_allow_html=True)

# ================================================================ barre latérale
with st.sidebar:
    st.header("1 · Source vidéo")
    mode = st.radio("Origine", ["Vidéo du dossier data/", "Téléverser une vidéo", "Webcam"],
                    label_visibility="collapsed")
    chemin_fichier, televerse, index_webcam = None, None, 0
    if mode == "Vidéo du dossier data/":
        fichiers = sorted(f for ext in ("*.mp4", "*.avi", "*.mov")
                          for f in glob.glob(os.path.join(RACINE, "data", ext)))
        if fichiers:
            chemin_fichier = st.selectbox("Vidéo", fichiers, format_func=os.path.basename)
        else:
            st.info("Aucune vidéo dans data/. Ajoutez-en ou téléversez-en une.")
    elif mode == "Téléverser une vidéo":
        televerse = st.file_uploader("Vidéo", type=["mp4", "avi", "mov"])
    else:
        index_webcam = st.number_input("Numéro de la webcam", min_value=0, value=0, step=1)

    st.header("2 · Mode de fonctionnement")
    profil = st.radio("Mode", PROFILS, label_visibility="collapsed")
    st.caption(DESCRIPTIONS[profil])

    st.header("3 · Contexte")
    lieu = st.radio("Où se trouve la personne ?",
                    ["Non précisé", "Lit / canapé", "Autre pièce"],
                    help="Au lit, on tolère une immobilité plus longue (sommeil).")
    zone_repos = {"Non précisé": None, "Lit / canapé": True, "Autre pièce": False}[lieu]
    forcer_nuit = st.checkbox("Forcer le mode nuit",
                              help="Sans cette case : automatique avec la webcam (22 h – 7 h), "
                                   "jamais pour une vidéo enregistrée.")

    st.header("4 · Options")
    afficher_video = st.checkbox("Afficher l'image", value=True,
                                 help="Décochez pour ne voir que l'état (protection de la vie privée).")
    afficher_squelette = st.checkbox("Dessiner le squelette", value=True)
    envoyer = st.checkbox("Prévenir l'aidant par email",
                          help="Identifiants dans le fichier .env (voir README).")

    # ---- réglages avancés : cachés, avec des noms clairs et valeurs du profil par défaut
    seuils, seuils_immo = seuils_du_profil(profil)
    seuils_abs = seuils_absence_du_profil(profil)
    with st.expander("⚙️ Réglages avancés"):
        st.caption("Facultatif. Les valeurs par défaut dépendent du mode choisi.")
        seuils.vitesse_chute = st.slider(
            "Sensibilité à la chute", 0.2, 1.5, seuils.vitesse_chute, 0.05, key=f"v_{profil}",
            help="Vitesse de descente à partir de laquelle on suspecte une chute. "
                 "Plus petit = plus sensible (plus de fausses alertes).")
        seuils.angle_couche = st.slider(
            "Inclinaison « couché » (°)", 30.0, 85.0, seuils.angle_couche, 1.0, key=f"a_{profil}",
            help="Angle du tronc à partir duquel la personne est considérée couchée.")
        seuils.duree_alerte = st.slider(
            "Temps au sol avant alerte (s)", 1.0, 60.0, seuils.duree_alerte, 1.0, key=f"d_{profil}",
            help="Durée pendant laquelle la personne doit rester au sol avant l'alerte.")
        seuils_immo.deplacement_mvt = st.slider(
            "Sensibilité au mouvement", 0.02, 0.30, seuils_immo.deplacement_mvt, 0.01,
            key=f"m_{profil}",
            help="Écart de posture considéré comme un vrai mouvement. "
                 "Plus petit = le moindre geste compte.")

    demarrer = st.button("▶ Démarrer l'analyse", type="primary", width="stretch")
    st.caption("Pour arrêter : rechargez la page ou changez un réglage.")

# ================================================================ zones d'affichage
zone_statut = st.empty()
colonne_video, colonne_infos = st.columns([3, 2])
zone_video = colonne_video.empty()
zone_metriques = colonne_infos.empty()
with colonne_infos.expander("📈 Courbes techniques", expanded=False):
    zone_courbe_vitesse = st.empty()
    zone_courbe_angle = st.empty()
st.subheader("Journal des événements")
zone_journal = st.empty()


def statut_global(etat, etat_corps, raison, raison_corps,
                  etat_absence="PRESENT", raison_absence=""):
    """Un seul message pour l'aidant : le plus urgent d'abord."""
    if etat == ALERTE:
        return "#d6282b", "🚨", "ALERTE — personne au sol", raison
    if etat == CHUTE_DETECTEE:
        return "#f08c00", "⚠️", "Chute détectée — vérification en cours", raison
    if etat_absence == ABSENCE_PROLONGEE:
        return "#f08c00", "🚪", "Absence prolongée — à vérifier", raison_absence
    if etat_corps == IMMOBILITE:
        return "#f08c00", "⏳", "Immobilité prolongée — à vérifier", raison_corps
    if etat_corps == ENDORMI:
        return "#3b7dd8", "😴", "Personne au repos", raison_corps
    return "#2e9e44", "✅", "Tout va bien", ""


def afficher_statut(etat, etat_corps, raison="", raison_corps="", attente=False,
                    etat_absence="PRESENT", raison_absence=""):
    if attente:
        couleur, icone, titre, detail = "#6b7280", "⏸️", "En attente du démarrage", \
            "Choisissez une source puis cliquez sur « Démarrer l'analyse »."
    else:
        couleur, icone, titre, detail = statut_global(
            etat, etat_corps, raison, raison_corps, etat_absence, raison_absence)
    zone_statut.markdown(
        f"<div class='carte' style='background:{couleur}'>"
        f"<div class='titre'>{icone} {titre}</div>"
        f"<div class='detail'>{detail}</div></div>", unsafe_allow_html=True)


def afficher_image(frame_bgr):
    """Affiche une frame sans passer par le cache d'images de Streamlit."""
    largeur = 640
    hauteur = int(frame_bgr.shape[0] * largeur / frame_bgr.shape[1])
    ok, jpg = cv2.imencode(".jpg", cv2.resize(frame_bgr, (largeur, hauteur)),
                           [cv2.IMWRITE_JPEG_QUALITY, 80])
    if ok:
        b64 = base64.b64encode(jpg.tobytes()).decode()
        zone_video.markdown(
            f"<img src='data:image/jpeg;base64,{b64}' style='width:100%;border-radius:10px'>",
            unsafe_allow_html=True)


def minsec(t):
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


afficher_statut(NORMAL, ACTIF, attente=True)

# ================================================================ analyse
if demarrer:
    source, fichier_temp = None, None
    if mode == "Vidéo du dossier data/":
        source = chemin_fichier
    elif mode == "Téléverser une vidéo" and televerse is not None:
        suffixe = os.path.splitext(televerse.name)[1]
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffixe) as tmp:
            tmp.write(televerse.getbuffer())
            source = fichier_temp = tmp.name
    elif mode == "Webcam":
        source = str(int(index_webcam))

    if source is None:
        st.warning("Choisissez d'abord une source vidéo.")
    else:
        alertes = None
        if envoyer:
            charger_env(os.path.join(RACINE, ".env"))
            alertes = GestionnaireAlertes()
            if alertes.simulation:
                st.warning("Identifiants email absents : mode simulation (aucun email envoyé).")

        historique, journal = [], []
        etat_prec, corps_prec, abs_prec = NORMAL, ACTIF, "PRESENT"
        flux = None
        try:
            flux = traiter_source(source, seuils, dessiner=afficher_squelette,
                                  zone_repos=zone_repos,
                                  nuit=True if forcer_nuit else None,
                                  seuils_immobilite=seuils_immo,
                                  seuils_absence=seuils_abs)
            for r in flux:
                etat, etat_corps = r["etat"], r["etat_corps"]
                feats, t = r["features"], r["t"]
                if alertes:
                    alertes.traiter(etat, r["raison"])
                    alertes.traiter_corps(etat_corps, r["raison_corps"])
                    alertes.traiter_absence(r["etat_absence"], r["raison_absence"])
                if feats:
                    historique.append({"t": round(t, 2),
                                       "Vitesse de descente": feats["vitesse_v"],
                                       "Inclinaison du tronc (°)": feats["angle_tronc"]})
                    del historique[:-HISTORIQUE_MAX]

                change = False
                if etat != etat_prec:
                    journal.append({"Temps": minsec(t), "Événement": EVENEMENTS_CHUTE[etat],
                                    "Détail": r["raison"]})
                    etat_prec, change = etat, True
                if etat_corps != corps_prec:
                    journal.append({"Temps": minsec(t), "Événement": EVENEMENTS_CORPS[etat_corps],
                                    "Détail": r["raison_corps"]})
                    corps_prec, change = etat_corps, True
                if r["etat_absence"] != abs_prec:
                    journal.append({"Temps": minsec(t), "Événement": f"Absence : {r['etat_absence']}",
                                    "Détail": r["raison_absence"]})
                    abs_prec, change = r["etat_absence"], True
                if change or (etat_corps != ACTIF and r["n"] % 30 == 0):
                    afficher_statut(etat, etat_corps, r["raison"], r["raison_corps"],
                                    etat_absence=r["etat_absence"],
                                    raison_absence=r["raison_absence"])
                if change:
                    zone_journal.dataframe(pd.DataFrame(journal), width="stretch", hide_index=True)

                if r["n"] % 3 == 0:        # une frame sur 3 : plus fluide
                    if afficher_video:
                        afficher_image(r["frame"])

                    if feats:
                        couche = (feats["angle_tronc"] > seuils.angle_couche
                                  or feats["ratio"] > seuils.ratio_couche)
                        with zone_metriques.container():
                            c1, c2, c3 = st.columns(3)
                            c1.metric("Posture", "Couchée" if couche else "Debout / assise")
                            c2.metric("Inclinaison", f"{feats['angle_tronc']:.0f}°")
                            c3.metric("Temps", minsec(t))
                    else:
                        zone_metriques.info("Aucune personne détectée")
                    if r["n"] % 9 == 0 and historique:
                        df = pd.DataFrame(historique).set_index("t")
                        zone_courbe_vitesse.line_chart(df[["Vitesse de descente"]], height=150)
                        zone_courbe_angle.line_chart(df[["Inclinaison du tronc (°)"]], height=150)
            zone_video.empty()
            if not journal:
                zone_journal.info("Aucun événement : rien d'anormal détecté.")
            st.success("Analyse terminée.")
        except RuntimeError as erreur:
            st.error(str(erreur))
        finally:
            if flux is not None:
                flux.close()
            if fichier_temp and os.path.exists(fichier_temp):
                os.unlink(fichier_temp)