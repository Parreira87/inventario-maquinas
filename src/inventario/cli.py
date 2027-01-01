"""Inventário de computadores: coleta em cada máquina e relatório único."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .coleta import coletar
from .consolidacao import Item, em_csv, em_html, ler_pasta
from .regras import Limites, avaliar


def criar_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="inventario-maquinas", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    comandos = parser.add_subparsers(dest="comando", required=True)

    coleta = comandos.add_parser("coletar", help="grava a ficha desta máquina")
    coleta.add_argument("pasta", type=Path, help="pasta de destino, pode ser de rede")

    relatorio = comandos.add_parser("relatorio", help="junta as fichas em CSV e HTML")
    relatorio.add_argument("pasta", type=Path)
    relatorio.add_argument("--saida", type=Path, default=Path("relatorio"))
    relatorio.add_argument("--memoria-minima", type=float, default=8.0, metavar="GB")
    relatorio.add_argument("--disco-livre", type=float, default=10.0, metavar="PERCENTUAL")
    relatorio.add_argument("--dias-sem-coleta", type=int, default=45, metavar="DIAS")
    return parser


def main(argumentos: Sequence[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    opcoes = criar_parser().parse_args(argumentos)
    try:
        return _coletar(opcoes) if opcoes.comando == "coletar" else _relatorio(opcoes)
    except OSError as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 2


def _coletar(opcoes: argparse.Namespace) -> int:
    maquina = coletar()
    opcoes.pasta.mkdir(parents=True, exist_ok=True)
    nome = re.sub(r"[^A-Za-z0-9._-]", "_", maquina.nome)
    destino = opcoes.pasta / f"{nome}.json"
    destino.write_text(
        json.dumps(maquina.para_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Ficha gravada em {destino}")
    return 0


def _relatorio(opcoes: argparse.Namespace) -> int:
    if not opcoes.pasta.is_dir():
        print(f"Erro: pasta não encontrada: {opcoes.pasta}", file=sys.stderr)
        return 2
    maquinas, problemas = ler_pasta(opcoes.pasta)
    for problema in problemas:
        print(f"Aviso: ficha ignorada: {problema}", file=sys.stderr)
    if not maquinas:
        print("Erro: nenhuma ficha válida na pasta", file=sys.stderr)
        return 2
    agora = datetime.now(timezone.utc)
    limites = Limites(opcoes.disco_livre, opcoes.memoria_minima, opcoes.dias_sem_coleta)
    itens = [Item(maquina, avaliar(maquina, agora, limites)) for maquina in maquinas]

    opcoes.saida.mkdir(parents=True, exist_ok=True)
    # utf-8-sig: sem a marca inicial, o Excel mostra os acentos errados.
    (opcoes.saida / "inventario.csv").write_bytes(em_csv(itens).encode("utf-8-sig"))
    (opcoes.saida / "inventario.html").write_text(em_html(itens, agora), encoding="utf-8")
    for item in itens:
        print(f"{item.maquina.nome}: {'; '.join(item.alertas) or 'sem alertas'}")
    print(f"\n{len(itens)} máquina(s). Relatórios em {opcoes.saida}")
    return 0
