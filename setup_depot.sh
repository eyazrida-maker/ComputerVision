#!/usr/bin/env bash
# À lancer par C (créateur du dépôt) APRÈS avoir créé le repo vide sur GitHub.
# Usage : bash setup_depot.sh https://github.com/VOTRE_NOM/assistant-securite-seniors.git
set -e
git init -b main
git add .
git commit -m "Structure initiale du projet"
git remote add origin "$1"
git push -u origin main
