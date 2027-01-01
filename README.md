# Inventário de máquinas

[![Testes](https://github.com/Parreira87/inventario-maquinas/actions/workflows/testes.yml/badge.svg)](https://github.com/Parreira87/inventario-maquinas/actions/workflows/testes.yml)

Coleta os dados de cada computador e gera um relatório único, com alertas do que precisa de atenção.

*Collects hardware and OS data from each computer and builds a single report with end-of-support, disk and memory alerts.*

![Print do projeto](docs/print.png)

## Que problema resolve

Planilhas de inventário preenchidas à mão ficam desatualizadas. Sem dados confiáveis, é difícil justificar uma compra ou saber quais máquinas estão com sistema sem suporte. Aqui cada computador gera a própria ficha e o relatório aponta as prioridades.

## Teste em um minuto

Precisa de Python 3.10 ou mais novo e do Git.

```bash
pip install git+https://github.com/Parreira87/inventario-maquinas
git clone https://github.com/Parreira87/inventario-maquinas
cd inventario-maquinas
inventario-maquinas relatorio exemplos/fichas
```

Abra `relatorio/inventario.html`. As máquinas do exemplo são fictícias.

## Uso

Em cada computador, grave a ficha em uma pasta, que pode ser compartilhada na rede:

```bash
inventario-maquinas coletar fichas
```

Depois, em um deles, gere o relatório em HTML e CSV:

```bash
inventario-maquinas relatorio fichas --memoria-minima 8 --disco-livre 10
```

## O que é coletado

Nome da máquina, sistema, processador, memória, discos, IPs, fabricante, modelo e número de série. Nenhum dado de usuário é lido e nada é enviado pela internet.

## Alertas

- Sistema com suporte encerrado, conforme as datas em [`regras.py`](src/inventario/regras.py)
- Disco com menos de 10% livre
- Menos de 8 GB de memória
- Máquina sem coleta há mais de 45 dias

## Decisões técnicas

- **Um arquivo por máquina.** Não há servidor nem conflito de gravação, e vale sempre a coleta mais nova.
- **Campo que o sistema não informa fica vazio.** A coleta não falha por causa de um dado opcional.
- **Regras separadas da coleta.** Elas podem ser testadas sem depender do computador.
- **CSV seguro para o Excel.** Textos que começam com `=` são neutralizados, para não virarem fórmula.

## Limites

No Linux, o número de série só aparece para o administrador. As datas de fim de suporte cobrem os sistemas mais comuns e não consideram suporte estendido pago.

## Desenvolvimento

```bash
pip install -e ".[dev]"
ruff check . && mypy && pytest
```

## Licença

[MIT](LICENSE). Pode usar, alterar e distribuir, inclusive em projetos comerciais.
