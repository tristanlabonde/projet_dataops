# Benchmark — Impact de l'indexation

## 1. Configuration

| Paramètre | Valeur |
|---|---:|
| Champ recherché | Score |
| Valeur recherchée | 29 |
| Nombre de recherches par mode | 100 |
| Taille du fichier | 10.74 Mio |

## 2. Résultats

| Métrique | Sans index | Avec index |
|---|---:|---:|
| Documents trouvés | 44 | 44 |
| Temps total | 97.520139 s | 1.579488 s |
| Temps moyen | 975.201388 ms | 15.794878 ms |
| Octets lus par recherche | 11263946 | 60285 |
| Volume lu par recherche | 10.74 Mio | 58.87 Kio |
| Volume total lu | 1.05 Gio | 5.75 Mio |

## 3. Gains de performances

| Indicateur | Résultat |
|---|---:|
| Accélération | **61.74x** |
| Réduction du temps de recherche | **98.38%** |
| Réduction du volume lu | **99.46%** |

## 4. Vérification de la cohérence

✅ Les recherches retournent les mêmes documents.
