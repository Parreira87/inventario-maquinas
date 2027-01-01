"""Ficha de uma máquina e sua conversão de e para JSON."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


class FichaInvalida(ValueError):
    """O arquivo não é uma ficha de inventário."""


@dataclass(frozen=True)
class Disco:
    ponto: str
    total_gb: float
    livre_gb: float

    @property
    def percentual_livre(self) -> float:
        return 100 * self.livre_gb / self.total_gb if self.total_gb else 0.0


@dataclass(frozen=True)
class Maquina:
    nome: str
    sistema: str
    versao: str
    arquitetura: str
    processador: str
    nucleos: int
    memoria_gb: float | None
    fabricante: str | None
    modelo: str | None
    serie: str | None
    ips: list[str]
    coletado_em: datetime
    discos: list[Disco] = field(default_factory=list)

    def para_dict(self) -> dict[str, Any]:
        dados = asdict(self)
        dados["coletado_em"] = self.coletado_em.isoformat(timespec="seconds")
        return dados

    @classmethod
    def de_dict(cls, dados: Any) -> Maquina:
        try:
            momento = datetime.fromisoformat(dados["coletado_em"])
            if momento.tzinfo is None:
                raise ValueError("data sem fuso horário")
            memoria = dados.get("memoria_gb")
            return cls(
                nome=str(dados["nome"]),
                sistema=str(dados["sistema"]),
                versao=str(dados["versao"]),
                arquitetura=str(dados["arquitetura"]),
                processador=str(dados["processador"]),
                nucleos=int(dados["nucleos"]),
                memoria_gb=None if memoria is None else float(memoria),
                fabricante=_opcional(dados.get("fabricante")),
                modelo=_opcional(dados.get("modelo")),
                serie=_opcional(dados.get("serie")),
                ips=[str(ip) for ip in dados["ips"]],
                coletado_em=momento,
                discos=[
                    Disco(str(d["ponto"]), float(d["total_gb"]), float(d["livre_gb"]))
                    for d in dados["discos"]
                ],
            )
        except (KeyError, TypeError, ValueError, AttributeError) as erro:
            raise FichaInvalida(f"ficha incompleta ou inválida ({erro})") from erro


def _opcional(valor: Any) -> str | None:
    texto = str(valor).strip() if valor is not None else ""
    return texto or None
