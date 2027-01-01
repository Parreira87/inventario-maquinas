"""Regras que transformam a ficha em alertas."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

from .modelos import Maquina

# Fim do suporte gratuito publicado pela Microsoft e pelas distribuições.
# A ordem importa: a primeira expressão que combinar é usada.
FIM_DE_SUPORTE: list[tuple[str, date]] = [
    (r"Windows Server 2008", date(2020, 1, 14)),
    (r"Windows Server 2012", date(2023, 10, 10)),
    (r"Windows Server 2016", date(2027, 1, 12)),
    (r"Windows Server 2019", date(2029, 1, 9)),
    (r"Windows 7", date(2020, 1, 14)),
    (r"Windows 8", date(2023, 1, 10)),
    (r"Windows 10(?!.*LTS[BC])", date(2025, 10, 14)),
    (r"Ubuntu 18\.04", date(2023, 5, 31)),
    (r"Ubuntu 20\.04", date(2025, 5, 31)),
]


@dataclass(frozen=True)
class Limites:
    disco_livre_percentual: float = 10.0
    memoria_minima_gb: float = 8.0
    dias_sem_coleta: int = 45


def fim_de_suporte(sistema: str) -> date | None:
    for expressao, fim in FIM_DE_SUPORTE:
        if re.search(expressao, sistema, re.IGNORECASE):
            return fim
    return None


def avaliar(maquina: Maquina, agora: datetime, limites: Limites | None = None) -> list[str]:
    limites = limites or Limites()
    alertas = []
    fim = fim_de_suporte(maquina.sistema)
    if fim and fim < agora.date():
        alertas.append(f"Sistema sem suporte desde {fim:%d/%m/%Y}")
    for disco in maquina.discos:
        if disco.percentual_livre < limites.disco_livre_percentual:
            alertas.append(f"Disco {disco.ponto} com {disco.percentual_livre:.0f}% livre")
    # Tolerância de 0,5 GB: parte da memória é reservada para o vídeo e o firmware.
    if maquina.memoria_gb is not None and maquina.memoria_gb < limites.memoria_minima_gb - 0.5:
        alertas.append(f"Só {maquina.memoria_gb:g} GB de memória".replace(".", ","))
    dias = (agora - maquina.coletado_em).days
    if dias > limites.dias_sem_coleta:
        alertas.append(f"Sem coleta há {dias} dias")
    return alertas
