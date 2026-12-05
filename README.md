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

Le benchmark compare une recherche dans `documents.json` (table non
partitionnée de référence) avec une recherche dans la seule partition
concernée. `result.txt` contient les volumes de fichiers lus par requête et
pour l'ensemble des itérations, ainsi que les temps mesurés. Les données
partitionnées sont dans `data/partitions/`.