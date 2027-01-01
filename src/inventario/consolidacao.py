"""Junta as fichas de uma pasta e gera CSV e HTML."""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime
from html import escape
from io import StringIO
from pathlib import Path

from .modelos import FichaInvalida, Maquina


@dataclass(frozen=True)
class Item:
    maquina: Maquina
    alertas: list[str]


def ler_pasta(pasta: Path) -> tuple[list[Maquina], list[str]]:
    """Lê as fichas. Se uma máquina aparece mais de uma vez, vale a coleta mais nova."""
    maquinas: dict[str, Maquina] = {}
    problemas = []
    for arquivo in sorted(pasta.glob("*.json")):
        try:
            maquina = Maquina.de_dict(json.loads(arquivo.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError, FichaInvalida) as erro:
            problemas.append(f"{arquivo.name}: {erro}")
            continue
        chave = maquina.nome.casefold()
        if chave not in maquinas or maquina.coletado_em > maquinas[chave].coletado_em:
            maquinas[chave] = maquina
    return [maquinas[chave] for chave in sorted(maquinas)], problemas


def em_csv(itens: list[Item]) -> str:
    saida = StringIO()
    escritor = csv.writer(saida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(
        ["Máquina", "Sistema", "Versão", "Processador", "Núcleos", "Memória (GB)", "Discos",
         "IPs", "Fabricante", "Modelo", "Série", "Coletado em", "Alertas"]
    )  # fmt: skip
    for item in itens:
        m = item.maquina
        discos = ", ".join(
            f"{d.ponto} {_numero(d.livre_gb)} de {_numero(d.total_gb)} GB livres" for d in m.discos
        )
        linha = [
            m.nome, m.sistema, m.versao, m.processador, str(m.nucleos), _numero(m.memoria_gb),
            discos, ", ".join(m.ips), m.fabricante or "", m.modelo or "", m.serie or "",
            m.coletado_em.astimezone().strftime("%d/%m/%Y %H:%M"), " | ".join(item.alertas),
        ]  # fmt: skip
        escritor.writerow([_seguro(valor) for valor in linha])
    return saida.getvalue()


def em_html(itens: list[Item], agora: datetime) -> str:
    com_alerta = sum(bool(item.alertas) for item in itens)
    linhas = []
    for item in sorted(itens, key=lambda i: (-len(i.alertas), i.maquina.nome.casefold())):
        m = item.maquina
        discos = "".join(_barra(d.ponto, d.percentual_livre, d.livre_gb) for d in m.discos)
        alertas = "".join(f"<li>{escape(a)}</li>" for a in item.alertas)
        equipamento = " ".join(filter(None, [m.fabricante, m.modelo])) or "Modelo não informado"
        memoria = f"{_numero(m.memoria_gb)} GB" if m.memoria_gb else "não informada"
        linhas.append(
            f"<tr><td><b>{escape(m.nome)}</b><small>{escape(equipamento)}</small></td>"
            f"<td>{escape(m.sistema)}<small>{escape(', '.join(m.ips) or 'sem IP')}</small></td>"
            f'<td class="n">{memoria}<small>{m.nucleos} núcleos</small></td>'
            f"<td>{discos}</td>"
            f"<td>{f'<ul>{alertas}</ul>' if alertas else '<span class=ok>Sem alertas</span>'}</td>"
            f"</tr>"
        )
    return _PAGINA.format(
        total=len(itens),
        alertas=com_alerta,
        momento=agora.astimezone().strftime("%d/%m/%Y às %H:%M"),
        linhas="\n".join(linhas),
    )


def _barra(ponto: str, livre: float, livre_gb: float) -> str:
    usado = min(100.0, max(0.0, 100 - livre))
    return (
        f'<div class="d"><span>{escape(ponto)}</span><i><b style="width:{usado:.0f}%"></b></i>'
        f"<span>{_numero(livre_gb)} GB livres</span></div>"
    )


def _numero(valor: float | None) -> str:
    return "" if valor is None else f"{valor:g}".replace(".", ",")


def _seguro(valor: str) -> str:
    """Evita que o Excel execute como fórmula um texto vindo de outra máquina."""
    return f"'{valor}" if valor[:1] in {"=", "+", "-", "@", "\t", "\r"} else valor


_PAGINA = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Inventário de máquinas</title>
<style>
:root{{color-scheme:light dark;--f:#f5f5f1;--c:#fff;--t:#20231f;--s:#62675f;--l:#dfe1da;
--b:#257de0;--v:#e4e8ec;--a:#9a3412;--k:#0b6b3a}}
@media(prefers-color-scheme:dark){{:root{{--f:#151714;--c:#1f221e;--t:#ecefe9;--s:#a4aaa0;
--l:#343832;--b:#338ced;--v:#363c42;--a:#ffb08a;--k:#7fdca6}}}}
*{{box-sizing:border-box}}
body{{margin:0;padding:32px 20px;background:var(--f);color:var(--t);
font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1180px;margin:auto}}h1{{margin:0;font-size:28px}}
p{{margin:4px 0 24px;color:var(--s)}}
section{{overflow-x:auto;background:var(--c);border:1px solid var(--l);border-radius:10px}}
table{{width:100%;border-collapse:collapse}}
th,td{{padding:14px 16px;text-align:left;vertical-align:top;border-bottom:1px solid var(--l)}}
tr:last-child td{{border-bottom:0}}th{{font-size:14px;color:var(--s)}}
small{{display:block;color:var(--s)}}.n{{white-space:nowrap}}
.d{{display:grid;grid-template-columns:3.5em 90px auto;gap:8px;align-items:center;
font-size:14px;white-space:nowrap}}
.d i{{height:8px;border-radius:4px;background:var(--v);overflow:hidden}}
.d i b{{display:block;height:100%;background:var(--b)}}
ul{{margin:0;padding-left:18px;color:var(--a);font-weight:600}}.ok{{color:var(--k)}}
</style></head><body><main>
<h1>Inventário de máquinas</h1>
<p>{total} máquina(s), {alertas} com alerta. Gerado em {momento}.</p>
<section><table><thead><tr><th>Máquina</th><th>Sistema e rede</th><th>Memória</th>
<th>Espaço usado</th><th>Alertas</th></tr></thead><tbody>
{linhas}
</tbody></table></section></main></body></html>
"""
