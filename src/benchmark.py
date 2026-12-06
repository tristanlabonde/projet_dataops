import argparse
import json
import re
import time

from datetime import datetime
from pathlib import Path

from CRUD import search
from Index import load_indexes, indexes
from PartitionCommon import PARTITION_DIR


RESULT_DIR = Path(__file__).resolve().parents[1] / "results"


def log(message):
    heure = datetime.now().strftime("%H:%M:%S")

    print(f"[{heure}] {message}", flush=True)


def benchmark(champ, valeur, iterations, mode):
    """Mesure une recherche avec ou sans index dans le stockage partitionné."""
    documents = []
    elapsed = 0

    log(f"Début du benchmark {mode}")

    for i in range(iterations):
        start = time.perf_counter()

        documents = search(champ, valeur)

        duration = time.perf_counter() - start
        elapsed += duration

        log(
            f"[{mode}] "
            f"{i + 1}/{iterations} - "
            f"{duration * 1000:.3f} ms - "
            f"{len(documents)} documents"
        )

    log(f"Benchmark {mode} terminé en {elapsed:.3f} s")

    return documents, elapsed


def measure_bytes(champ, valeur):
    """Estime les octets consultés par une recherche."""
    if champ not in indexes:
        return sum(
            file_path.stat().st_size
            for file_path in PARTITION_DIR.glob("documents_*.jsonl")
        )

    locations = indexes[champ].get(valeur, [])
    total = 0

    for file_path, position in locations:
        with open(PARTITION_DIR / file_path, "rb") as file:
            file.seek(position)
            total += len(file.readline())

    return total


def format_bytes(size):
    for unit in ["o", "Kio", "Mio", "Gio", "Tio"]:
        if size < 1024 or unit == "Tio":
            return f"{size:.2f} {unit}"

        size /= 1024


def safe_filename(value):
    return re.sub(r"[^a-zA-Z0-9_-]", "_", str(value))[:60]


def get_result_file(champ, valeur, iterations):
    RESULT_DIR.mkdir(parents=True, exist_ok=True)

    date = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")

    filename = (
        f"benchmark_{safe_filename(champ)}"
        f"_{safe_filename(valeur)}"
        f"_{iterations}iter"
        f"_{date}.md"
    )

    return RESULT_DIR / filename


def main() -> int:
    """Compare les recherches avec et sans index et écrit un rapport."""
    parser = argparse.ArgumentParser(
        description="Compare les recherches partitionnées avec et sans index."
    )

    parser.add_argument(
        "--champ",
        default="id",
        help="champ à rechercher (défaut : id)"
    )

    parser.add_argument(
        "--valeur",
        default="1000",
        help="valeur à rechercher (défaut : 1000)"
    )

    parser.add_argument(
        "--iterations",
        type=int,
        default=100,
        help="nombre de recherches par mode (défaut : 100)"
    )

    args = parser.parse_args()

    if args.iterations < 1:
        parser.error("--iterations doit être supérieur ou égal à 1")

    champ = args.champ

    # Conversion de la valeur recherchée
    try:
        valeur = json.loads(args.valeur)
    except json.JSONDecodeError:
        valeur = args.valeur

    if type(valeur) not in (int, float, str):
        parser.error("La valeur doit être un nombre ou une chaîne")

    log("Initialisation du benchmark")
    log(f"Champ recherché : {champ}")
    log(f"Valeur recherchée : {valeur}")
    log(f"Nombre d'itérations par mode : {args.iterations}")

    total_size = sum(
        file_path.stat().st_size
        for file_path in PARTITION_DIR.glob("documents_*.jsonl")
    )
    log(f"Taille des partitions : {format_bytes(total_size)}")

    # Chargement des index
    log("Chargement des index...")

    start = time.perf_counter()
    load_indexes()

    log(
        f"Index chargés en "
        f"{time.perf_counter() - start:.3f} s"
    )

    if champ not in indexes:
        log(f"Erreur : aucun index sur le champ {champ}")
        log(f"Créer l'index avec POST /indexes/{champ}")
        return 1

    # Benchmark avec index
    documents_with, elapsed_with = benchmark(
        champ, valeur, args.iterations, "AVEC INDEX"
    )

    log("Mesure du volume lu avec index...")
    bytes_with = measure_bytes(champ, valeur)

    # Désactivation temporaire de l'index
    log(f"Désactivation temporaire de l'index {champ}")

    saved_index = indexes.pop(champ)

    # Benchmark sans index
    try:
        documents_without, elapsed_without = benchmark(
            champ, valeur, args.iterations, "SANS INDEX"
        )

        log("Mesure du volume lu sans index...")
        bytes_without = measure_bytes(champ, valeur)

    finally:
        indexes[champ] = saved_index
        log(f"Index {champ} réactivé")

    # Vérification des résultats
    log("Vérification de la cohérence des résultats...")

    sorted_with = sorted(
        documents_with, key=lambda doc: doc["id"]
    )

    sorted_without = sorted(
        documents_without, key=lambda doc: doc["id"]
    )

    if sorted_with != sorted_without:
        status = "❌ Les recherches retournent des résultats différents."
        exit_code = 1

    else:
        status = "✅ Les recherches retournent les mêmes documents."
        exit_code = 0

    log(status)

    # Calcul des métriques
    average_with = elapsed_with / args.iterations * 1000
    average_without = elapsed_without / args.iterations * 1000

    acceleration = (
        f"{elapsed_without / elapsed_with:.2f}x"
        if elapsed_with > 0 else "N/A"
    )

    reduction = (
        f"{(1 - bytes_with / bytes_without) * 100:.2f}%"
        if bytes_without > 0 else "N/A"
    )

    time_reduction = (
        f"{(1 - elapsed_with / elapsed_without) * 100:.2f}%"
        if elapsed_without > 0 else "N/A"
    )

    # Génération du rapport Markdown
    result = f"""# Benchmark — Impact de l'indexation

## 1. Configuration

| Paramètre | Valeur |
|---|---:|
| Date | {datetime.now().strftime("%d/%m/%Y %H:%M:%S")} |
| Champ recherché | {champ} |
| Valeur recherchée | {valeur} |
| Nombre de recherches par mode | {args.iterations} |
| Taille totale des partitions | {format_bytes(total_size)} |

## 2. Résultats

| Métrique | Sans index | Avec index |
|---|---:|---:|
| Documents trouvés | {len(documents_without)} | {len(documents_with)} |
| Temps total | {elapsed_without:.6f} s | {elapsed_with:.6f} s |
| Temps moyen | {average_without:.6f} ms | {average_with:.6f} ms |
| Octets lus par recherche | {bytes_without} | {bytes_with} |
| Volume lu par recherche | {format_bytes(bytes_without)} | {format_bytes(bytes_with)} |
| Volume total lu | {format_bytes(bytes_without * args.iterations)} | {format_bytes(bytes_with * args.iterations)} |

## 3. Gains de performances

| Indicateur | Résultat |
|---|---:|
| Accélération | **{acceleration}** |
| Réduction du temps de recherche | **{time_reduction}** |
| Réduction du volume lu | **{reduction}** |

## 4. Vérification de la cohérence

{status}
"""

    result_file = get_result_file(
        champ, valeur, args.iterations
    )

    result_file.write_text(result, encoding="utf-8")

    log(f"Accélération : {acceleration}")
    log(f"Réduction du temps : {time_reduction}")
    log(f"Réduction du volume lu : {reduction}")
    log(f"Rapport enregistré : {result_file}")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())