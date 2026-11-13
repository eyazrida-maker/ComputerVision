"""Dashboard Streamlit : analyse en direct d'une vidéo / webcam.

Lancer depuis la racine du dépôt :   streamlit run dashboard/app.py
"""
import base64
import glob
import os
import sys
import tempfile
from dataclasses import fields

import cv2
import pandas as pd
import streamlit as st

RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(RACINE, "src"))

from alerts import GestionnaireAlertes, charger_env  # noqa: E402
from fall_detector import Seuils, NORMAL, CHUTE_DETECTEE, ALERTE  # noqa: E402
from pipeline import traiter_source  # noqa: E402

COULEURS = {NORMAL: "#2e9e44", CHUTE_DETECTEE: "#f08c00", ALERTE: "#d6282b"}
LIBELLES = {NORMAL: "Tout va bien", CHUTE_DETECTEE: "Chute détectée — surveillance",
            ALERTE: "ALERTE — personne au sol"}
HISTORIQUE_MAX = 300   # nombre de points affichés sur les courbes

st.set_page_config(page_title="Assistant de sécurité", page_icon="🛡️", layout="wide")
st.title("🛡️ Assistant de sécurité — détection de chutes")

# ---------------------------------------------------------------- barre latérale
with st.sidebar:
    st.header("Source")
    mode = st.radio("Origine de la vidéo", ["Fichier du dossier data/", "Téléverser une vidéo", "Webcam"])
    chemin_fichier, televerse = None, None
    if mode == "Fichier du dossier data/":
        fichiers = sorted(f for ext in ("*.mp4", "*.avi", "*.mov")
                          for f in glob.glob(os.path.join(RACINE, "data", ext)))
        if fichiers:
            chemin_fichier = st.selectbox("Vidéo", fichiers, format_func=os.path.basename)
        else:
            st.info("Aucune vidéo dans data/. Ajoutez-en (UR Fall) ou téléversez-en une.")
    elif mode == "Téléverser une vidéo":
        televerse = st.file_uploader("Vidéo", type=["mp4", "avi", "mov"])
    else:
        index_webcam = st.number_input("Index de la webcam", min_value=0, value=0, step=1)

    st.header("Affichage")
    afficher_video = st.checkbox("Afficher l'image", value=True,
                                 help="Décochez pour ne montrer que l'état (respect de la vie privée).")
    afficher_squelette = st.checkbox("Dessiner le squelette", value=True)

    st.header("Alertes email")
    envoyer = st.checkbox("Envoyer un email en cas d'ALERTE", value=False,
                          help="Identifiants dans le fichier .env (voir README).")

    with st.expander("Seuils du détecteur"):
        defauts = Seuils()
        seuils = Seuils(
            vitesse_chute=st.slider("Vitesse de chute", 0.1, 2.0, defauts.vitesse_chute, 0.05),
            fenetre_chute=st.slider("Fenêtre de chute (s)", 0.5, 4.0, defauts.fenetre_chute, 0.1),
            angle_couche=st.slider("Angle « couché » (°)", 30.0, 85.0, defauts.angle_couche, 1.0),
            ratio_couche=st.slider("Ratio « couché »", 0.5, 2.0, defauts.ratio_couche, 0.05),
            duree_alerte=st.slider("Délai avant ALERTE (s)", 1.0, 30.0, defauts.duree_alerte, 0.5),
            duree_relevee=st.slider("Durée « relevé » (s)", 0.5, 5.0, defauts.duree_relevee, 0.5),
            lissage=defauts.lissage,
        )
    demarrer = st.button("▶ Démarrer l'analyse", type="primary", width="stretch")
    st.caption("Pour arrêter : cliquez sur n'importe quel réglage ou rechargez la page.")

# ---------------------------------------------------------------- zones d'affichage
bandeau = st.empty()
colonne_video, colonne_infos = st.columns([3, 2])
zone_video = colonne_video.empty()
zone_metriques = colonne_infos.empty()
zone_courbe_vitesse = colonne_infos.empty()
zone_courbe_angle = colonne_infos.empty()
st.subheader("Journal des événements")
zone_journal = st.empty()


def afficher_etat(etat, raison=""):
    bandeau.markdown(
        f"<div style='background:{COULEURS[etat]};color:white;padding:14px 20px;"
        f"border-radius:10px;font-size:1.4rem;font-weight:700'>{LIBELLES[etat]}"
        f"<div style='font-size:.9rem;font-weight:400'>{raison}</div></div>",
        unsafe_allow_html=True)


def afficher_image(zone, frame_bgr):
    """Affiche une image sans passer par le fichier temporaire de Streamlit
    (évite l'icône cassée causée par la suppression trop rapide de ce fichier)."""
    ok, buf = cv2.imencode(".jpg", frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if ok:
        b64 = base64.b64encode(buf).decode()
        zone.markdown(
            f'<img src="data:image/jpeg;base64,{b64}" style="width:100%">',
            unsafe_allow_html=True,
        )


afficher_etat(NORMAL, "En attente du démarrage")

# ---------------------------------------------------------------- analyse
if demarrer:
    source, fichier_temp = None, None
    if mode == "Fichier du dossier data/":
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
        etat_prec = NORMAL
        flux = None
        try:
            flux = traiter_source(source, seuils, dessiner=afficher_squelette)
            for r in flux:
                etat, feats, t = r["etat"], r["features"], r["t"]
                if alertes:
                    alertes.traiter(etat, r["raison"])
                if feats:
                    historique.append({"t": round(t, 2), "Vitesse verticale": feats["vitesse_v"],
                                       "Angle du tronc (°)": feats["angle_tronc"],
                                       "Ratio": feats["ratio"]})
                    del historique[:-HISTORIQUE_MAX]
                if etat != etat_prec:
                    journal.append({"t (s)": round(t, 1), "De": etat_prec, "Vers": etat,
                                    "Détail": r["raison"]})
                    etat_prec = etat
                    afficher_etat(etat, r["raison"])
                    zone_journal.dataframe(pd.DataFrame(journal), width="stretch",
                                           hide_index=True)

                if r["n"] % 3 == 0:        # on n'affiche qu'une frame sur 3 (fluidité)
                    if afficher_video:
                        afficher_image(zone_video, r["frame"])
                    if feats:
                        with zone_metriques.container():
                            c1, c2, c3 = st.columns(3)
                            c1.metric("Angle tronc", f"{feats['angle_tronc']:.0f}°")
                            c2.metric("Ratio", f"{feats['ratio']:.2f}")
                            c3.metric("Vitesse", f"{feats['vitesse_v']:+.2f}")
                    else:
                        zone_metriques.info("Aucune personne détectée")
                    if r["n"] % 9 == 0 and historique:
                        df = pd.DataFrame(historique).set_index("t")
                        zone_courbe_vitesse.line_chart(df[["Vitesse verticale"]], height=160)
                        zone_courbe_angle.line_chart(df[["Angle du tronc (°)"]], height=160)
            st.success(f"Analyse terminée — état final : {etat_prec}")
        except RuntimeError as erreur:
            st.error(str(erreur))
        finally:
            if flux is not None:
                flux.close()
            if fichier_temp and os.path.exists(fichier_temp):
                os.unlink(fichier_temp)