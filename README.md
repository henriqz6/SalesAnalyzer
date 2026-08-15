# SalesAnalyzer

Projeto simples de análise de vendas executado pelo terminal. Ele importa arquivos CSV, valida os dados, armazena as vendas no SQLite e gera indicadores.

Foi criado para demonstrar conhecimentos úteis em vagas de estágio: Python, SQL, tratamento de arquivos, validação, organização de código e testes.

## Funcionalidades

- Importação de vendas em CSV.
- Verificação das colunas obrigatórias.
- Validação de datas, quantidades, preços e textos.
- Relatório separado para linhas inválidas.
- Controle de registros duplicados pelo código da venda.
- Armazenamento em SQLite.
- Faturamento e ticket médio.
- Quantidade de clientes e unidades vendidas.
- Filtros por período e categoria.
- Ranking dos produtos por faturamento.
- Faturamento mensal.
- Exportação de relatório por categoria.

## Tecnologias

- Python 3.10 ou superior.
- SQLite.
- Bibliotecas padrão: `csv`, `sqlite3`, `argparse`, `decimal` e `unittest`.
- Nenhuma biblioteca externa.

## Executar a demonstração

No Windows:

1. Instale o Python.
2. Extraia o projeto.
3. Execute `EXECUTAR_DEMO_WINDOWS.bat`.

No Linux ou macOS:

```bash
chmod +x scripts/*.sh
./scripts/demo.sh
```

A demonstração importa `data/sample_sales.csv`, cria `data/sales.db` e mostra o resumo e os cinco produtos com maior faturamento.

## Comandos

Preparar o banco:

```bash
python sales_analyzer.py init
```

Importar um arquivo:

```bash
python sales_analyzer.py import data/sample_sales.csv
```

Exibir resumo:

```bash
python sales_analyzer.py summary
```

Filtrar:

```bash
python sales_analyzer.py summary --start 2026-08-01 --end 2026-08-31
python sales_analyzer.py summary --category Acessórios
```

Produtos mais vendidos:

```bash
python sales_analyzer.py top-products --limit 5
```

Faturamento mensal:

```bash
python sales_analyzer.py monthly
```

Exportar relatório:

```bash
python sales_analyzer.py export --output reports/categories.csv
```

Para usar outro banco, coloque `--db` antes do comando:

```bash
python sales_analyzer.py --db data/teste.db summary
```

## Formato do CSV

| Coluna | Exemplo | Regra |
|---|---|---|
| `sale_id` | V001 | Código único |
| `date` | 2026-08-14 | Formato AAAA-MM-DD |
| `customer` | Ana | Obrigatório |
| `product` | Mouse | Obrigatório |
| `category` | Acessórios | Obrigatório |
| `quantity` | 2 | Inteiro maior que zero |
| `unit_price` | 89.90 | Valor maior que zero |

## Testes

Windows:

```text
TESTAR_NO_WINDOWS.bat
```

Linux ou macOS:

```bash
./scripts/test.sh
```

Os testes cobrem importação, dados inválidos, duplicidade, cálculos, filtros, ranking e exportação.

## Estrutura

```text
SalesAnalyzer/
├── data/sample_sales.csv
├── tests/test_sales_analyzer.py
├── sales_analyzer.py
├── scripts/
└── README.md
```

## Como explicar em uma entrevista

- O CSV é validado antes de chegar ao banco.
- Valores monetários são convertidos para centavos para evitar erros de ponto flutuante.
- O banco possui restrições e índices.
- O código da venda impede importações duplicadas.
- Consultas SQL calculam os indicadores.
- Os testes usam banco em memória e não alteram os dados reais.

## Licença

MIT.
