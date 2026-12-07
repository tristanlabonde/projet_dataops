# Commandes utiles — Projet NoSQL (Debian)

Toutes les commandes sont à lancer depuis la racine du dépôt `projet_dataops`. Les commandes sont adaptées à Debian (Bash). Docker et le plugin Docker Compose doivent être installés pour les sections utilisant Docker. Si ton utilisateur ne dispose pas des droits nécessaires sur Docker, préfixe les commandes `docker` par `sudo`.

## 1. Docker Compose

```bash
# Construire les images et démarrer le Leader et les deux Followers
docker compose up --build -d

# Démarrer sans reconstruire
docker compose up -d

# Vérifier l'état des conteneurs
docker compose ps

# Consulter les logs en direct
docker compose logs -f

# Consulter uniquement les logs du Leader
docker compose logs -f leader

# Ouvrir un terminal dans le Leader
docker compose exec leader sh

# Redémarrer une instance
docker compose restart leader

# Arrêter les conteneurs sans les supprimer
docker compose stop

# Supprimer les conteneurs et le réseau Compose
docker compose down
```

Le fichier `.env` doit contenir le token de réplication attendu par Compose (`REPLICATION_TOKEN`). `docker compose down` conserve les volumes nommés et les données des bind mounts. Attention : `docker compose down -v` supprime également les volumes nommés déclarés par Compose (risque de perte de données).

## 2. Accéder à l'application

Avec les trois services Docker Compose démarrés :

| Instance | Swagger | Health |
|---|---|---|
| Leader | http://localhost:8000/docs | http://localhost:8000/health |
| Follower 1 | http://localhost:8001/docs | http://localhost:8001/health |
| Follower 2 | http://localhost:8002/docs | http://localhost:8002/health |

En Docker Compose, on accède directement à chaque instance : contrairement à Kubernetes, notre configuration Compose ne possède pas de Gateway Nginx.

```bash
# Créer un document sur le Leader
curl -X POST http://localhost:8000/documents \
  -H 'Content-Type: application/json' \
  -d '{"id":1,"nom":"Alice","Score":29}'

# Vérifier sa réplication (après synchronisation)
curl http://localhost:8001/documents/1
curl http://localhost:8002/documents/1
```

## 3. Lancer le benchmark dans Docker Compose

Démarrer les conteneurs, puis s'assurer que la base contient des documents et que le champ à tester est indexé.

```bash
# Créer l'index Score sur le Leader (une seule fois)
curl -X POST http://localhost:8000/indexes/Score

# Comparer la recherche avec et sans index
docker compose exec leader python /app/src/benchmark.py --champ Score --valeur 29 --iterations 5

# Benchmark sur l'identifiant (index créé automatiquement)
docker compose exec leader python /app/src/benchmark.py --champ id --valeur 1000 --iterations 5

# Lister les rapports générés
docker compose exec leader ls -l /app/results
```

Le benchmark mesure le temps de recherche et le volume logique de données lues avec et sans index. Choisir une valeur réellement présente dans la base.

Les rapports Markdown sont générés dans `/app/results/`. Si le Leader possède le montage `./results:/app/results`, ils apparaissent directement dans le dossier local `results/`. Sinon, les récupérer avant de supprimer le conteneur :

```bash
docker compose cp leader:/app/results ./results
```

Éviter les écritures, l'import de données et le compactage pendant le benchmark : il s'exécute dans un processus distinct de l'API et ne partage pas son verrou Python.

### Facultatif : importer des données de test

Si le fichier XML est disponible dans `datasets/` et que l’environnement virtuel de la section 4 est déjà préparé :

```bash
source .venv/bin/activate
python scripts/import_xml.py "datasets/Posts(1).xml" --limit 1000 --url http://localhost:8000
```

L'import passe par l'API du Leader afin de maintenir les index et la réplication. Activer l'environnement virtuel Python et installer les dépendances avant l'import (voir section 4).

## 4. Lancer les tests unitaires

Les tests pytest utilisent des fichiers temporaires isolés. Il n'est pas nécessaire de démarrer Docker Compose ou Kubernetes.

### Préparer l'environnement Python

Sur Debian, utiliser un environnement virtuel pour éviter de modifier le Python système.

```bash
# Installer les prérequis si nécessaire
sudo apt update
sudo apt install -y python3 python3-venv curl

# Créer et activer l'environnement virtuel
python3 -m venv .venv
source .venv/bin/activate

# Installer les dépendances du projet
python -m pip install -r requirements.txt
```

À chaque nouveau terminal, réactiver l'environnement avec `source .venv/bin/activate`.

### Exécuter les tests

```bash
# Rendre les modules de src/ importables par les tests
export PYTHONPATH=src

# Tous les tests
python -m pytest -v

# Tests ciblés
python -m pytest tests/test_crud.py -v
python -m pytest tests/test_index.py -v
python -m pytest tests/test_replication.py -v
```

On peut aussi définir `PYTHONPATH` uniquement pour une commande :

```bash
PYTHONPATH=src python -m pytest -v
```

Les tests ne sont pas inclus dans le Dockerfile applicatif que nous avons défini (seul `src/` est copié). Pour les exécuter malgré tout dans un conteneur temporaire, monter le dossier `tests/` :

```bash
docker compose run --rm --no-deps -v "${PWD}/tests:/app/tests:ro" -e PYTHONPATH=/app/src leader python -m pytest /app/tests -v
```

Cette dernière commande suppose que pytest est installé dans l'image, comme dans notre `requirements.txt`.

## 5. Lancer l'API sans Docker

Activer l'environnement virtuel créé à la section 4, puis lancer :

```bash
source .venv/bin/activate

export ROLE=leader
export REPLICATION_TOKEN=token-local-dev

python -m uvicorn API:app --app-dir src --host 127.0.0.1 --port 8000 --reload
```

Swagger : http://localhost:8000/docs

Arrêt : `Ctrl+C`. Pour quitter ensuite l’environnement virtuel : `deactivate`.

Ne pas lancer cette API sur le port 8000 si Docker Compose l'utilise déjà. Le lancement local utilise les fichiers `data/` du dépôt ; ce n'est pas nécessairement la même base que celle montée dans les conteneurs.

---

**Note :** commandes fondées sur la configuration du projet étudiée ensemble. Les noms des services (`leader`, `follower1`, `follower2`), les ports et les options du benchmark correspondent à cette configuration ; ils peuvent nécessiter une adaptation si le dépôt a changé depuis. Les commandes n'ont pas été exécutées sur le projet dans cette session.
