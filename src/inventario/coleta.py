"""Coleta dos dados da máquina atual, só com a biblioteca padrão.

Dados que o sistema não informa ficam como ``None``: a coleta nunca falha por
causa de um campo opcional. Nenhum dado de usuário é lido.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .modelos import Disco, Maquina

GB = 1024**3

_CONSULTA_WINDOWS = (
    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
    "$c=Get-CimInstance Win32_ComputerSystem;$b=Get-CimInstance Win32_BIOS;"
    "$p=Get-CimInstance Win32_Processor|Select-Object -First 1;"
    "$o=Get-CimInstance Win32_OperatingSystem;"
    "$d=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3'|"
    "ForEach-Object{@{ponto=$_.DeviceID;total=$_.Size;livre=$_.FreeSpace}});"
    "@{sistema=$o.Caption;versao=$o.Version;fabricante=$c.Manufacturer;modelo=$c.Model;"
    "serie=$b.SerialNumber;processador=$p.Name;memoria=$c.TotalPhysicalMemory;discos=$d}"
    "|ConvertTo-Json -Depth 4 -Compress"
)

# Textos que alguns fabricantes gravam quando não preenchem o campo.
_SEM_VALOR = {"", "to be filled by o.e.m.", "default string", "system serial number", "none", "0"}

_DISCOS_VIRTUAIS = {
    "tmpfs", "devtmpfs", "overlay", "squashfs", "proc", "sysfs", "iso9660", "ramfs", "autofs",
}  # fmt: skip


def coletar() -> Maquina:
    sistema = platform.system()
    if sistema == "Windows":
        extras = interpretar_windows(_consultar_windows())
    elif sistema == "Linux":
        extras = _dados_linux()
    else:
        extras = {}
    return Maquina(
        nome=socket.gethostname(),
        sistema=extras.get("sistema") or f"{sistema} {platform.release()}",
        versao=extras.get("versao") or platform.version(),
        arquitetura=platform.machine(),
        processador=extras.get("processador") or platform.processor() or "não informado",
        nucleos=os.cpu_count() or 0,
        memoria_gb=extras.get("memoria_gb"),
        fabricante=extras.get("fabricante"),
        modelo=extras.get("modelo"),
        serie=extras.get("serie"),
        ips=_ips(),
        coletado_em=datetime.now(timezone.utc),
        discos=extras.get("discos") or [_uso_de_disco(os.path.abspath(os.sep))],
    )


def interpretar_windows(texto: str) -> dict[str, Any]:
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError:
        return {}
    if not isinstance(dados, dict):
        return {}
    discos = dados.get("discos") or []
    if isinstance(discos, dict):  # o PowerShell pode desfazer listas de um item só
        discos = [discos]
    memoria = dados.get("memoria")
    return {
        "sistema": _limpar(dados.get("sistema")),
        "versao": _limpar(dados.get("versao")),
        "fabricante": _limpar(dados.get("fabricante")),
        "modelo": _limpar(dados.get("modelo")),
        "serie": _limpar(dados.get("serie")),
        "processador": _limpar(dados.get("processador")),
        "memoria_gb": _gb(memoria) if memoria else None,
        "discos": [
            Disco(d["ponto"], _gb(d["total"]), _gb(d.get("livre") or 0))
            for d in discos
            if d.get("total")
        ],
    }


def interpretar_os_release(texto: str) -> dict[str, str]:
    pares = (linha.split("=", 1) for linha in texto.splitlines() if "=" in linha)
    return {chave.strip(): valor.strip().strip("\"'") for chave, valor in pares}


def interpretar_meminfo(texto: str) -> float | None:
    for linha in texto.splitlines():
        if linha.startswith("MemTotal:"):
            return round(int(linha.split()[1]) * 1024 / GB, 1)
    return None


def pontos_de_montagem(texto: str) -> list[str]:
    """Um ponto por dispositivo real, ignorando sistemas de arquivos virtuais."""
    vistos: dict[str, str] = {}
    for linha in texto.splitlines():
        campos = linha.split()
        if len(campos) < 3 or not campos[0].startswith("/dev/") or campos[2] in _DISCOS_VIRTUAIS:
            continue
        ponto = campos[1].replace("\\040", " ")
        atual = vistos.get(campos[0])
        if atual is None or len(ponto) < len(atual):
            vistos[campos[0]] = ponto
    return sorted(vistos.values())


def _consultar_windows() -> str:
    try:
        processo = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _CONSULTA_WINDOWS],
            capture_output=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return processo.stdout.decode("utf-8-sig", errors="replace")


def _dados_linux() -> dict[str, Any]:
    versao = interpretar_os_release(_ler("/etc/os-release"))
    processador = next(
        (
            linha.split(":", 1)[1].strip()
            for linha in _ler("/proc/cpuinfo").splitlines()
            if linha.lower().startswith("model name")
        ),
        None,
    )
    discos = []
    for ponto in pontos_de_montagem(_ler("/proc/mounts")):
        try:
            if os.path.isdir(ponto):
                discos.append(_uso_de_disco(ponto))
        except OSError:
            continue
    return {
        "sistema": versao.get("PRETTY_NAME"),
        "versao": platform.release(),
        "processador": processador,
        "memoria_gb": interpretar_meminfo(_ler("/proc/meminfo")),
        "fabricante": _limpar(_ler("/sys/class/dmi/id/sys_vendor")),
        "modelo": _limpar(_ler("/sys/class/dmi/id/product_name")),
        "serie": _limpar(_ler("/sys/class/dmi/id/product_serial")),
        "discos": discos,
    }


def _ips() -> list[str]:
    """IPs locais. O socket UDP só escolhe a rota: nenhum pacote é enviado."""
    encontrados = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            encontrados.add(str(s.getsockname()[0]))
    except OSError:
        pass
    try:
        for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            encontrados.add(str(item[4][0]))
    except OSError:
        pass
    return sorted(ip for ip in encontrados if not ip.startswith("127."))


def _uso_de_disco(ponto: str) -> Disco:
    uso = shutil.disk_usage(ponto)
    return Disco(ponto, _gb(uso.total), _gb(uso.free))


def _gb(valor: Any) -> float:
    return round(float(valor) / GB, 1)


def _limpar(valor: Any) -> str | None:
    texto = str(valor).strip() if valor is not None else ""
    return None if texto.lower() in _SEM_VALOR else texto


def _ler(caminho: str) -> str:
    try:
        return Path(caminho).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
