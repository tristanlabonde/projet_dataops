# Commandes utiles — Projet NoSQL

Toutes les commandes sont à lancer depuis la racine du dépôt `projet_dataops`. Les exemples sont adaptés à PowerShell (Windows), sauf indication contraire.

## 1. Docker Compose

```powershell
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

```powershell
# Créer un document sur le Leader
Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/documents' -ContentType 'application/json' -Body '{"id":1,"nom":"Alice","Score":29}'

# Vérifier sa réplication (après synchronisation)
Invoke-RestMethod -Uri 'http://localhost:8001/documents/1'
Invoke-RestMethod -Uri 'http://localhost:8002/documents/1'
```

## 3. Lancer le benchmark dans Docker Compose

Démarrer les conteneurs, puis s'assurer que la base contient des documents et que le champ à tester est indexé.

```powershell
# Créer l'index Score sur le Leader (une seule fois)
Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/indexes/Score'

# Comparer la recherche avec et sans index
docker compose exec leader python /app/src/benchmark.py --champ Score --valeur 29 --iterations 5

# Benchmark sur l'identifiant (index créé automatiquement)
docker compose exec leader python /app/src/benchmark.py --champ id --valeur 1000 --iterations 5

# Lister les rapports générés
docker compose exec leader ls -l /app/results
```

Le benchmark mesure le temps de recherche et le volume logique de données lues avec et sans index. Choisir une valeur réellement présente dans la base.

Les rapports Markdown sont générés dans `/app/results/`. Si le Leader possède le montage `./results:/app/results`, ils apparaissent directement dans le dossier local `results/`. Sinon, les récupérer avant de supprimer le conteneur :

```powershell
docker compose cp leader:/app/results ./results
```

Éviter les écritures, l'import de données et le compactage pendant le benchmark : il s'exécute dans un processus distinct de l'API et ne partage pas son verrou Python.

### Facultatif : importer des données de test

Si le fichier XML est disponible dans `datasets/` :

```powershell
python scripts/import_xml.py "datasets/Posts(1).xml" --limit 1000 --url http://localhost:8000
```

L'import passe par l'API du Leader afin de maintenir les index et la réplication. Installer les dépendances Python localement si nécessaire (voir ci-dessous).

## 4. Lancer les tests unitaires

Les tests pytest utilisent des fichiers temporaires isolés. Il n'est pas nécessaire de démarrer Docker Compose ou Kubernetes.

```powershell
python -m pip install -r requirements.txt

# Rendre les modules de src/ importables par les tests
$env:PYTHONPATH = "src"

# Tous les tests
python -m pytest -v

# Tests ciblés
python -m pytest tests/test_crud.py -v
python -m pytest tests/test_index.py -v
python -m pytest tests/test_replication.py -v
```

Sous Linux (Bash) :

```bash
PYTHONPATH=src python -m pytest -v
```

Les tests ne sont pas inclus dans le Dockerfile applicatif que nous avons défini (seul `src/` est copié). Pour les exécuter malgré tout dans un conteneur temporaire, monter le dossier `tests/` :

```powershell
docker compose run --rm --no-deps -v "${PWD}/tests:/app/tests:ro" -e PYTHONPATH=/app/src leader python -m pytest /app/tests -v
```

Cette dernière commande suppose que pytest est installé dans l'image, comme dans notre `requirements.txt`.

## 5. Lancer l'API sans Docker

```powershell
python -m pip install -r requirements.txt

$env:ROLE = "leader"
$env:REPLICATION_TOKEN = "token-local-dev"

python -m uvicorn API:app --app-dir src --host 127.0.0.1 --port 8000 --reload
```

Swagger : http://localhost:8000/docs

Arrêt : `Ctrl+C`.

Ne pas lancer cette API sur le port 8000 si Docker Compose l'utilise déjà. Le lancement local utilise les fichiers `data/` du dépôt ; ce n'est pas nécessairement la même base que celle montée dans les conteneurs.

---

**Note :** commandes fondées sur la configuration du projet étudiée ensemble. Les noms des services (`leader`, `follower1`, `follower2`), les ports et les options du benchmark correspondent à cette configuration ; ils peuvent nécessiter une adaptation si le dépôt a changé depuis. Les commandes n'ont pas été exécutées sur le projet dans cette session.
