# projet_dataops

## Partitionnement et benchmark

La table est répartie selon le champ `id`, par plages de 100 identifiants
(par exemple `1–100`, `101–200`). Une recherche `read(id)` calcule la plage et
ne lit que le fichier correspondant. Ce choix convient aux identifiants
numériques et rend les plages faciles à inspecter. Une requête sans filtre
d'identifiant doit parcourir toutes les partitions : elle ne bénéficie pas de
l'élagage des partitions.

Depuis la racine du projet, lancez la comparaison avec :

```bash
PYTHONPATH=src python3 test/benchmark.py --id 1000 --iterations 1000
```

La base de test contient 1 000 documents avec des identifiants uniques. Par
défaut, le benchmark cherche le document 1000, en fin de fichier, pour mesurer
une recherche complète. Il écrit le résultat et les mesures dans `result.txt`
à la racine du projet sans modifier `documents.json`.

# NoSQL Database

Base de données NoSQL orientée document développée en Python
dans le cadre du projet DataOps.

## Fonctionnalités

- Opérations CRUD.
- Stockage des documents au format JSONL.
- Stockage append-only.
- Indexation avec des BTree.
- Persistance incrémentale des index.
- Compactage des documents et des index.
- API REST avec FastAPI.
- Déploiement avec Docker Compose.

## Lancement

Construire et démarrer le conteneur :

```bash
docker compose up --build
```

Démarrer en arrière-plan :

```bash
docker compose up -d
```

Arrêter le conteneur :

```bash
docker compose down
```

Afficher les logs :

```bash
docker compose logs -f
```

## Interroger la base de données

### Vérifier l'état du serveur

```bash
curl http://localhost:8000/health
```

### CREATE - Créer un document

```bash
curl -X POST http://localhost:8000/documents \
    -H "Content-Type: application/json" \
    -d '{"id": 1, "nom": "Paul", "age": 22}'
```

Créer un deuxième document :

```bash
curl -X POST http://localhost:8000/documents \
    -H "Content-Type: application/json" \
    -d '{"id": 2, "nom": "Alice", "age": 24}'
```

### READ - Récupérer tous les documents

```bash
curl http://localhost:8000/documents
```

### READ - Récupérer un document par son identifiant

```bash
curl http://localhost:8000/documents/1
```

### UPDATE - Modifier un document

```bash
curl -X PATCH http://localhost:8000/documents/1 \
    -H "Content-Type: application/json" \
    -d '{"age": 23}'
```

### DELETE - Supprimer un document

```bash
curl -X DELETE http://localhost:8000/documents/1
```

## Gestion des index

### Lister les index existants

```bash
curl http://localhost:8000/indexes
```

L'index sur le champ `id` est automatiquement créé
au démarrage s'il n'existe pas.

### Créer un index

Créer un index sur le champ `age` :

```bash
curl -X POST http://localhost:8000/indexes/age
```

Créer un index sur le champ `nom` :

```bash
curl -X POST http://localhost:8000/indexes/nom
```

### Rechercher avec un index

Rechercher les documents dont l'âge est égal à 24 :

```bash
curl -G http://localhost:8000/search \
    --data-urlencode 'champ=age' \
    --data-urlencode 'valeur=24'
```

Rechercher les documents dont le nom est Alice :

```bash
curl -G http://localhost:8000/search \
    --data-urlencode 'champ=nom' \
    --data-urlencode 'valeur="Alice"'
```

Les valeurs recherchées doivent être au format JSON.

## Compactage

### Compacter les documents et les index

```bash
curl -X POST http://localhost:8000/compact
```

Supprime les anciennes versions des documents et les
tombstones, puis reconstruit les index.

### Compacter uniquement les index

```bash
curl -X POST http://localhost:8000/compact/indexes
```

Remplace les BTree initiaux et leurs journaux de modifications
par une sauvegarde de leur état actuel.

## Documentation Swagger

L'interface Swagger permet de consulter et de tester
les endpoints de l'API depuis un navigateur :

http://localhost:8000/docs

## Tests

Exécuter les tests fonctionnels du moteur de stockage :

```bash
docker compose run --rm nosql-db python src/main.py
```

Les tests utilisent un dossier temporaire et ne modifient
pas les données de la base principale.

## Benchmark

Arrêter le serveur avant d'exécuter le benchmark :

```bash
docker compose stop
```

Comparer les performances de lecture avec et sans index :

```bash
docker compose run --rm nosql-db \
    sh -c 'python src/benchmark.py --id 1000 --iterations 1000 && cat result.txt'
```

L'identifiant recherché doit exister dans la base.

Le benchmark mesure :

- Le temps total de lecture.
- Le temps moyen par lecture.
- Le volume logique de données lues en octets.
- Le facteur d'accélération apporté par l'indexation.

Redémarrer le serveur :

```bash
docker compose up -d
```

## Persistance des données

Les données sont conservées dans le dossier `data/` :

- `documents.jsonl` : documents et historique des modifications.
- `indexes/` : BTree et journaux de modifications.

Les données sont conservées après l'arrêt, la suppression
ou le redémarrage du conteneur.
