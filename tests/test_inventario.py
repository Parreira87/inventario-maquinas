import csv
import json
from datetime import datetime, timedelta, timezone
from io import StringIO

import pytest

from inventario.cli import main
from inventario.coleta import (
    coletar,
    interpretar_meminfo,
    interpretar_os_release,
    interpretar_windows,
    pontos_de_montagem,
)
from inventario.consolidacao import Item, em_csv, em_html, ler_pasta
from inventario.modelos import Disco, FichaInvalida, Maquina
from inventario.regras import avaliar, fim_de_suporte

AGORA = datetime(2026, 12, 1, tzinfo=timezone.utc)


def maquina(**mudancas):
    dados = {
        "nome": "PC-01", "sistema": "Microsoft Windows 11 Pro", "versao": "10.0", "nucleos": 4,
        "arquitetura": "AMD64", "processador": "CPU", "memoria_gb": 15.7, "fabricante": None,
        "modelo": None, "serie": None, "ips": ["192.168.0.2"], "coletado_em": AGORA,
        "discos": [Disco("C:", 100, 50)],
    }  # fmt: skip
    return Maquina(**{**dados, **mudancas})


def test_coleta_real_vira_ficha_valida():
    ficha = coletar()
    assert ficha.nome
    assert ficha.discos
    copia = Maquina.de_dict(json.loads(json.dumps(ficha.para_dict())))
    assert copia.discos == ficha.discos


def test_interpreta_resposta_do_windows():
    texto = json.dumps(
        {
            "sistema": "Microsoft Windows 10 Pro",
            "serie": "To be filled by O.E.M.",
            "memoria": 8 * 1024**3,
            "discos": {"ponto": "C:", "total": 100 * 1024**3, "livre": None},
        }
    )
    dados = interpretar_windows(texto)
    assert dados["serie"] is None
    assert dados["memoria_gb"] == 8
    assert dados["discos"] == [Disco("C:", 100, 0)]
    assert interpretar_windows("") == {}


def test_interpreta_arquivos_do_linux():
    assert interpretar_os_release('PRETTY_NAME="Ubuntu 24.04"\n')["PRETTY_NAME"] == "Ubuntu 24.04"
    assert interpretar_meminfo("MemTotal: 8388608 kB") == 8
    assert interpretar_meminfo("") is None
    montagens = "/dev/sda1 / ext4 rw\n/dev/sda1 /var/x ext4 rw\ntmpfs /run tmpfs rw\n"
    montagens += "/dev/sdb1 /mnt/meus\\040dados ext4 rw\n/dev/loop1 /snap/a squashfs ro\n"
    assert pontos_de_montagem(montagens) == ["/", "/mnt/meus dados"]


@pytest.mark.parametrize(
    ("mudancas", "trecho"),
    [
        ({"sistema": "Microsoft Windows 10 Pro"}, "sem suporte"),
        ({"sistema": "Microsoft Windows Server 2012 R2 Standard"}, "sem suporte"),
        ({"discos": [Disco("D:", 100, 5)]}, "D: com 5% livre"),
        ({"memoria_gb": 3.9}, "3,9 GB"),
        ({"coletado_em": AGORA - timedelta(days=60)}, "há 60 dias"),
    ],
)
def test_regras_de_alerta(mudancas, trecho):
    alertas = avaliar(maquina(**mudancas), AGORA)
    assert len(alertas) == 1
    assert trecho in alertas[0]


def test_maquina_em_dia_nao_gera_alerta():
    assert avaliar(maquina(memoria_gb=7.8), AGORA) == []
    assert avaliar(maquina(memoria_gb=None), AGORA) == []
    assert fim_de_suporte("Microsoft Windows 10 Enterprise LTSC") is None
    assert fim_de_suporte("Debian GNU/Linux 12") is None


def test_fica_com_a_coleta_mais_nova_e_ignora_ficha_ruim(tmp_path):
    antiga = maquina(coletado_em=AGORA - timedelta(days=9), memoria_gb=4.0)
    for nome, ficha in (("a", maquina()), ("b", antiga)):
        (tmp_path / f"{nome}.json").write_text(json.dumps(ficha.para_dict()), encoding="utf-8")
    (tmp_path / "c.json").write_text("{}", encoding="utf-8")
    (tmp_path / "d.json").write_text("[1]", encoding="utf-8")
    maquinas, problemas = ler_pasta(tmp_path)
    assert [m.memoria_gb for m in maquinas] == [15.7]
    assert len(problemas) == 2


def test_recusa_ficha_com_data_sem_fuso():
    with pytest.raises(FichaInvalida):
        Maquina.de_dict({**maquina().para_dict(), "coletado_em": "2026-01-01T00:00:00"})


def test_saidas_neutralizam_formula_e_html():
    item = Item(maquina(nome="=1+1", modelo="<script>"), [])
    linhas = list(csv.reader(StringIO(em_csv([item])), delimiter=";"))
    assert linhas[1][0] == "'=1+1"
    assert "<script>" not in em_html([item], AGORA)


def test_linha_de_comando(tmp_path, capsys):
    fichas, saida = tmp_path / "fichas", tmp_path / "saida"
    assert main(["coletar", str(fichas)]) == 0
    assert main(["relatorio", str(fichas), "--saida", str(saida)]) == 0
    assert (saida / "inventario.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    assert main(["relatorio", str(tmp_path / "nada")]) == 2
