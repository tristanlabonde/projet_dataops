import argparse
import json
import time
from pathlib import Path

from CRUD import read
from Index import FICHIER, load_indexes, create_index, indexes


RESULT_FILE = Path(__file__).resolve().parents[1] / "result.md"


def benchmark(id, iterations):
    start = time.perf_counter()

    document = None

    for _ in range(iterations):
        document = read(id)

    elapsed = time.perf_counter() - start

    return document, elapsed


def measure_bytes(id):
    if "id" not in indexes:
        return FICHIER.stat().st_size

    positions = indexes["id"].get(id, [])
    total = 0

    with open(FICHIER, "rb") as fichier:
        for position in positions:
            fichier.seek(position)
            total += len(fichier.readline())

    return total


def format_bytes(size):
    for unit in ["o", "Kio", "Mio", "Gio", "Tio"]:
        if size < 1024 or unit == "Tio":
            return f"{size:.2f} {unit}"

        size /= 1024


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare les lectures avec et sans index."
    )

    parser.add_argument(
        "--id",
        type=int,
        default=1000,
        help="identifiant à rechercher (défaut : 1000)",
    )

    parser.add_argument(
        "--iterations",
        type=int,
        default=1000,
        help="nombre de lectures par mode (défaut : 1000)",
    )

    args = parser.parse_args()

    if args.iterations < 1:
        parser.error("--iterations doit être supérieur ou égal à 1")

    # Chargement et création de l'index si nécessaire
    load_indexes()

    if "id" not in indexes:
        create_index("id")

    # Benchmark avec index
    document_with, elapsed_with = benchmark(
        args.id, args.iterations
    )

    bytes_with = measure_bytes(args.id)

    # Désactivation temporaire de l'index
    id_index = indexes.pop("id")

    # Benchmark sans index
    try:
        document_without, elapsed_without = benchmark(
            args.id, args.iterations
        )

        bytes_without = measure_bytes(args.id)

    finally:
        indexes["id"] = id_index

    # Vérification de la cohérence des résultats
    if document_with != document_without:
        status = "❌ Les deux lectures retournent des résultats différents."
        exit_code = 1

    elif document_with is None:
        status = "❌ Aucun document trouvé."
        exit_code = 1

    else:
        status = "✅ Les deux lectures retournent le même document."
        exit_code = 0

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
        # Génération du rapport Markdown
    fence = chr(96) * 3

    result = f"""# Benchmark — Impact de l'indexation

## 1. Configuration

| Paramètre | Valeur |
|---|---:|
| Identifiant recherché | {args.id} |
| Nombre de lectures par mode | {args.iterations} |
| Taille du fichier | {format_bytes(FICHIER.stat().st_size)} |

## 2. Résultats

| Métrique | Sans index | Avec index |
|---|---:|---:|
| Temps total | {elapsed_without:.6f} s | {elapsed_with:.6f} s |
| Temps moyen | {average_without:.6f} ms | {average_with:.6f} ms |
| Octets lus par lecture | {bytes_without} | {bytes_with} |
| Volume lu par lecture | {format_bytes(bytes_without)} | {format_bytes(bytes_with)} |
| Volume total lu | {format_bytes(bytes_without * args.iterations)} | {format_bytes(bytes_with * args.iterations)} |

## 3. Gains de performances

| Indicateur | Résultat |
|---|---:|
| Accélération | **{acceleration}** |
| Réduction du temps de lecture | **{time_reduction}** |
| Réduction du volume lu | **{reduction}** |

## 4. Vérification de la cohérence

{status}

## 5. Document retrouvé

{fence}json
{json.dumps(document_with, indent=4, ensure_ascii=False)}
{fence}
"""

    RESULT_FILE.write_text(result, encoding="utf-8")

    print(f"Résultats disponibles dans : {RESULT_FILE}")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())