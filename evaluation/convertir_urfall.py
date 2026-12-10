"""Convertit les séquences UR Fall (suites d'images) en vidéos .mp4.

Entrée : un dossier contenant des archives .zip et/ou des dossiers de séquences, par ex.
    data/ur_fall_brut/fall-01-cam0-rgb.zip
    data/ur_fall_brut/adl-03-cam0-rgb/   (dossier déjà dézippé)

Sortie : data/chute_01.mp4, data/normal_03.mp4 ...
    fall-XX -> chute_XX.mp4      adl-XX -> normal_XX.mp4
Seules les séquences caméra 0 en couleur (cam0 + rgb) sont converties.

Lancer depuis la racine du dépôt :
    python evaluation/convertir_urfall.py
    python evaluation/convertir_urfall.py --entree data/ur_fall_brut --sortie data --fps 30
"""
import argparse
import glob
import os
import re
import sys
import tempfile
import zipfile

import cv2

RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EXTENSIONS = (".png", ".jpg", ".jpeg")


def tri_naturel(texte):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", texte)]


def nom_sortie(nom_sequence):
    """'fall-01-cam0-rgb' -> 'chute_01.mp4' ; 'adl-12-cam0-rgb' -> 'normal_12.mp4'."""
    nom = nom_sequence.lower()
    if "cam0" not in nom or "rgb" not in nom:
        return None
    m = re.search(r"(fall|adl)-?(\d+)", nom)
    if not m:
        return None
    prefixe = "chute" if m.group(1) == "fall" else "normal"
    return f"{prefixe}_{int(m.group(2)):02d}.mp4"


def lister_images(dossier):
    images = []
    for racine, _, fichiers in os.walk(dossier):
        for f in fichiers:
            if f.lower().endswith(EXTENSIONS):
                images.append(os.path.join(racine, f))
    return sorted(images, key=tri_naturel)


def ecrire_video(images, chemin_sortie, fps):
    premiere = cv2.imread(images[0])
    if premiere is None:
        raise RuntimeError(f"Image illisible : {images[0]}")
    h, w = premiere.shape[:2]
    writer = cv2.VideoWriter(chemin_sortie, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    if not writer.isOpened():
        raise RuntimeError("Impossible de créer la vidéo (codec mp4v indisponible ?)")
    try:
        for chemin in images:
            img = cv2.imread(chemin)
            if img is None:
                continue
            if img.shape[:2] != (h, w):
                img = cv2.resize(img, (w, h))
            writer.write(img)
    finally:
        writer.release()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--entree", default=os.path.join(RACINE, "data", "ur_fall_brut"))
    ap.add_argument("--sortie", default=os.path.join(RACINE, "data"))
    ap.add_argument("--fps", type=float, default=30.0,
                    help="images par seconde (UR Fall : 30)")
    ap.add_argument("--force", action="store_true", help="écraser les vidéos existantes")
    args = ap.parse_args()

    if not os.path.isdir(args.entree):
        sys.exit(f"Dossier introuvable : {args.entree}")
    os.makedirs(args.sortie, exist_ok=True)

    # sources = archives .zip + sous-dossiers de séquences
    sources = sorted(glob.glob(os.path.join(args.entree, "*.zip")), key=tri_naturel)
    sources += sorted((d for d in glob.glob(os.path.join(args.entree, "*")) if os.path.isdir(d)),
                      key=tri_naturel)

    convertis, ignores = 0, []
    for src in sources:
        base = os.path.splitext(os.path.basename(src))[0]
        sortie_nom = nom_sortie(base)
        if sortie_nom is None:
            ignores.append(os.path.basename(src))
            continue
        chemin_sortie = os.path.join(args.sortie, sortie_nom)
        if os.path.exists(chemin_sortie) and not args.force:
            print(f"Déjà présent : {sortie_nom} (--force pour écraser)")
            continue

        print(f"{os.path.basename(src)} -> {sortie_nom} ...", flush=True)
        try:
            if src.lower().endswith(".zip"):
                with tempfile.TemporaryDirectory() as tmp:
                    with zipfile.ZipFile(src) as z:
                        z.extractall(tmp)
                    images = lister_images(tmp)
                    if not images:
                        print("  aucune image trouvée, ignoré")
                        continue
                    ecrire_video(images, chemin_sortie, args.fps)
            else:
                images = lister_images(src)
                if not images:
                    print("  aucune image trouvée, ignoré")
                    continue
                ecrire_video(images, chemin_sortie, args.fps)
            convertis += 1
            print(f"  {len(images)} images, {len(images) / args.fps:.1f} s")
        except (RuntimeError, zipfile.BadZipFile) as e:
            print(f"  ERREUR : {e}")

    print(f"\n{convertis} vidéo(s) créée(s) dans {args.sortie}")
    if ignores:
        print(f"Ignorés (pas cam0/rgb ou nom non reconnu) : {', '.join(ignores)}")


if __name__ == "__main__":
    main()