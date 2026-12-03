# -*- coding: utf-8 -*-
"""
Smoke test de frentes sob carga de CPU (Item E da F8c).

Roda N rodadas do harness_smoke.py --mode frentes, das quais M rodadas
têm processos Python ocupando (CPU_COUNT - 1) núcleos em loop de hash.

Uso:
    python tools/smoke_carga_cpu.py [--rodadas N] [--com-cpu M]

Exemplo (20 rodadas, 10 com carga):
    python tools/smoke_carga_cpu.py --rodadas 20 --com-cpu 10

Saída: resumo x/N e lista de falhas com caminhos de log/screenshot.
Se alguma rodada falhar, guarda artefatos e PARA (não ajusta timeout).
"""
from __future__ import annotations

import argparse
import multiprocessing
import os
import subprocess
import sys
import time
from pathlib import Path


PROJETO = Path(__file__).resolve().parent.parent
HARNESS = PROJETO / "tools" / "harness_smoke.py"
PYTHON = PROJETO / ".venv" / "Scripts" / "python.exe"


def cpu_burn_worker(stop_event: multiprocessing.Event) -> None:
    """Worker que ocupa um núcleo fazendo SHA-256 em loop até ser parado."""
    import hashlib

    data = b"x" * 4096
    while not stop_event.is_set():
        hashlib.sha256(data).digest()


class CpuLoadGenerator:
    """Gerencia processos de carga de CPU."""

    def __init__(self, num_workers: int) -> None:
        self.num_workers = max(0, num_workers)
        self.stop_event = multiprocessing.Event()
        self.processes: list[multiprocessing.Process] = []

    def start(self) -> None:
        if self.num_workers <= 0:
            return
        self.stop_event.clear()
        for _ in range(self.num_workers):
            p = multiprocessing.Process(target=cpu_burn_worker, args=(self.stop_event,), daemon=True)
            p.start()
            self.processes.append(p)
        print(f"  [CPU] {len(self.processes)} workers de carga iniciados.")

    def stop(self) -> None:
        self.stop_event.set()
        for p in self.processes:
            p.join(timeout=5)
            if p.is_alive():
                p.terminate()
        self.processes.clear()


def run_smoke_round(rodada: int, artefatos_dir: Path, com_carga: bool, cpu_gen: CpuLoadGenerator) -> dict:
    """Executa uma rodada do smoke frentes e retorna resultado estruturado."""
    log_file = artefatos_dir / f"rodada_{rodada:03d}.log"
    shot_dir = artefatos_dir / f"rodada_{rodada:03d}_shots"
    shot_dir.mkdir(parents=True, exist_ok=True)

    modo = "COM_CPU" if com_carga else "SEM_CPU"
    print(f"\n--- Rodada {rodada} ({modo}) ---")

    if com_carga:
        cpu_gen.start()

    try:
        env = os.environ.copy()
        env["SMOKE_SHOT_DIR"] = str(shot_dir)

        inicio = time.monotonic()
        proc = subprocess.run(
            [str(PYTHON), str(HARNESS), "--mode", "frentes"],
            cwd=str(PROJETO),
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        duracao = time.monotonic() - inicio

        # Salva log completo
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"=== RODADA {rodada} ({modo}) ===\n")
            f.write(f"Duração: {duracao:.1f}s\n")
            f.write(f"Exit code: {proc.returncode}\n\n")
            f.write("=== STDOUT ===\n")
            f.write(proc.stdout)
            f.write("\n=== STDERR ===\n")
            f.write(proc.stderr)

        ok = proc.returncode == 0 and "SMOKE_FRENTES_HARNESS_OK" in proc.stdout
        return {
            "rodada": rodada,
            "modo": modo,
            "ok": ok,
            "duracao_s": round(duracao, 1),
            "exit_code": proc.returncode,
            "log": str(log_file),
            "shots": str(shot_dir),
        }
    except subprocess.TimeoutExpired:
        duracao = time.monotonic() - inicio
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"=== RODADA {rodada} ({modo}) === TIMEOUT após {duracao:.1f}s ===\n")
        return {
            "rodada": rodada,
            "modo": modo,
            "ok": False,
            "duracao_s": round(duracao, 1),
            "exit_code": -1,
            "log": str(log_file),
            "shots": str(shot_dir),
            "error": "TIMEOUT",
        }
    finally:
        if com_carga:
            cpu_gen.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke frentes sob carga de CPU.")
    parser.add_argument("--rodadas", type=int, default=20, help="Número total de rodadas (default: 20)")
    parser.add_argument("--com-cpu", type=int, default=10, help="Quantas rodadas com carga de CPU (default: 10)")
    args = parser.parse_args()

    if not HARNESS.exists():
        print(f"[ERRO] Harness não encontrado: {HARNESS}", file=sys.stderr)
        sys.exit(2)
    if not PYTHON.exists():
        print(f"[ERRO] Python do venv não encontrado: {PYTHON}", file=sys.stderr)
        sys.exit(2)

    artefatos_dir = PROJETO / "test_results" / "smoke_carga"
    artefatos_dir.mkdir(parents=True, exist_ok=True)

    # Número de workers = CPU_COUNT - 1 (deixa um núcleo livre para o smoke)
    num_workers = max(1, multiprocessing.cpu_count() - 1)
    cpu_gen = CpuLoadGenerator(num_workers)

    print(f"=== Smoke Frentes sob Carga ===")
    print(f"Rodadas: {args.rodadas} (com CPU: {args.com_cpu}, sem CPU: {args.rodadas - args.com_cpu})")
    print(f"Workers de carga: {num_workers}")
    print(f"Artefatos: {artefatos_dir}")

    resultados: list[dict] = []
    falhas: list[dict] = []

    for i in range(1, args.rodadas + 1):
        com_carga = i <= args.com_cpu
        resultado = run_smoke_round(i, artefatos_dir, com_carga, cpu_gen)
        resultados.append(resultado)

        status = "OK" if resultado["ok"] else "FALHA"
        print(f"  [{status}] Rodada {i} ({resultado['modo']}) — {resultado['duracao_s']}s")

        if not resultado["ok"]:
            falhas.append(resultado)
            print(f"  [!] Falha detectada. Log: {resultado['log']}")
            print(f"  [!] Screenshots: {resultado['shots']}")
            print(f"\n=== PARANDO: falha na rodada {i}. Investigue antes de continuar. ===")
            break

    # Resumo final
    total = len(resultados)
    passed = sum(1 for r in resultados if r["ok"])
    print(f"\n{'=' * 50}")
    print(f"RESUMO: {passed}/{total} rodadas passaram")
    if falhas:
        print(f"Falhas ({len(falhas)}):")
        for f in falhas:
            err = f.get("error", f"exit={f['exit_code']}")
            print(f"  - Rodada {f['rodada']} ({f['modo']}): {err}")
            print(f"    Log: {f['log']}")
            print(f"    Shots: {f['shots']}")
    else:
        print("Todas as rodadas passaram!")
    print(f"Artefatos em: {artefatos_dir}")
    print(f"{'=' * 50}")

    sys.exit(0 if not falhas else 1)


if __name__ == "__main__":
    main()