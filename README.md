# Assistant de sécurité intelligent pour personnes âgées

Détection de chutes par vision (webcam / vidéo) : capture → pose (MediaPipe) → features → détecteur → alertes → dashboard.

## Installation

```bash
git clone https://github.com/VOTRE_NOM/assistant-securite-seniors.git
cd assistant-securite-seniors
python -m venv venv
# Windows : venv\Scripts\activate    |    Mac/Linux : source venv/bin/activate
pip install -r requirements.txt
```

Python 3.10 ou 3.11 recommandé. Copier `.env.example` en `.env` (ne jamais le commiter).

## Test de la capture (Étape 1)

```bash
python src/capture.py                          # webcam
python src/capture.py --source data/video.avi  # fichier vidéo
```
Touche `q` pour quitter.

## Test de la pose (Étape 2)

```bash
python src/pose.py                          # webcam, squelette affiché
python src/pose.py --source data/video.avi
python tests/test_features.py               # tests des features
```

## Test de la chaîne complète (Étapes 3-4)

```bash
python src/main.py --source data/video.avi
python src/main.py --source data/video.avi --sans-affichage --csv data/features.csv
python tests/test_fall_detector.py
```

Les seuils du détecteur (classe `Seuils` dans `src/fall_detector.py`) sont des **valeurs initiales
non calibrées** : à ajuster sur les vidéos UR Fall (chutes + activités normales).

## Alertes email (Étape 5)

1. Copier `.env.example` en `.env` et le remplir (mot de passe d'**application** Gmail, pas le mot de passe du compte).
2. Vérifier l'envoi : `python src/alerts.py --test`
3. Lancer la chaîne avec alertes : `python src/main.py --alertes`

Sans `.env`, le module passe en **mode simulation** (l'alerte est seulement affichée).
Un seul email par chute, et au moins 5 minutes entre deux emails. `.env` ne doit **jamais** être commité.
Tests : `python tests/test_alerts.py`

## Dashboard (Étape 6)

```bash
streamlit run dashboard/app.py      # depuis la racine du dépôt, venv activé
```
Choisir une source (vidéo de `data/`, vidéo téléversée ou webcam), régler les seuils dans la barre
latérale, puis **Démarrer**. Affichage : état en couleur, image + squelette, courbes de vitesse et
d'angle, journal des événements. Les seuils réglés ici servent à calibrer le détecteur (puis les
reporter dans `Seuils` de `src/fall_detector.py`). Case « Afficher l'image » décochable (vie privée).

Architecture : `src/pipeline.py` (générateur partagé) est utilisé par `main.py` **et** par le dashboard.
Tests de bout en bout : `python tests/test_pipeline.py`.

> Les versions de `mediapipe`, `opencv-python` et `numpy` sont **fixées** dans `requirements.txt` :
> ne pas les mettre à jour sans prévenir l'équipe.

## Structure

| Fichier | Rôle | Responsable | Étape |
|---|---|---|---|
| `src/capture.py` | Lecture webcam / vidéo | A | 1 |
| `src/pose.py` | Points du corps (MediaPipe) | A | 2 |
| `src/features.py` | Calcul des caractéristiques | A | 2 |
| `src/fall_detector.py` | Logique de détection | B | 3-4 |
| `src/alerts.py` | Envoi d'email | C | 5 |
| `src/main.py` | Assemblage | Tous | - |
| `dashboard/app.py` | Interface Streamlit | C | 6 |

## Interfaces entre modules (contrat à respecter)

**`pose.py`** renvoie, pour chaque frame, un dictionnaire de points avec coordonnées normalisées entre 0 et 1, ou `None` si aucune personne n'est détectée :
```python
{"epaule_g": (x, y), "epaule_d": (x, y), "hanche_g": (x, y), "hanche_d": (x, y), ...}
```

**`features.py`** renvoie :
```python
{"cg_y": ..., "ratio": ..., "angle_tronc": ..., "vitesse_v": ..., "t": ...}
```

**`fall_detector.py`** renvoie un état parmi : `"NORMAL"`, `"CHUTE_DETECTEE"`, `"ALERTE"`.

## Workflow Git

- Une branche par fonctionnalité : `feature/capture`, `feature/pose`, ...
- Pull Request relue par un autre membre avant fusion dans `main`.
- Jamais de vidéos ni de mot de passe sur GitHub (Drive partagé pour les vidéos).
