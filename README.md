# 💰 Análise de Títulos Financeiros

Data app desenvolvido em **Python + Streamlit** para análise de títulos **quitados** e **em aberto** do setor financeiro, a partir de relatórios exportados do ERP **Consinco (TOTVS)**, com um **simulador tributário** para medir o impacto dos impostos no caixa.

A aplicação transforma relatórios com milhares de linhas em indicadores e gráficos interativos, respondendo as perguntas recorrentes do contas a pagar:

- **Olhando para trás:** quanto foi pago no período, quais fornecedores concentram o desembolso, em quais dias ele se acumula e onde estão os juros.
- **Olhando para frente:** quanto está vencido, quanto vence nos próximos dias e como o desembolso progride até o fim do período.
- **Olhando para o imposto:** quanto da venda vira tributo, e como o resultado muda entre o regime atual e a Reforma.

> ⚠️ Ferramenta de análise e simulação gerencial. Não emite nota, não apura tributo oficial e não substitui o contador. As alíquotas são parâmetros editáveis, não orientação tributária.

---

## ✨ Funcionalidades

### 📂 Importação de dados
- Seletor de análise na barra lateral: **Títulos Quitados**, **Títulos Abertos** ou **Simulador Tributário**
- Upload com arrastar e soltar, aceitando **XLSX**, **CSV** e **TXT** (PDF em desenvolvimento)
- Detecção automática de codificação (`UTF-8`, `CP1252`, `Latin-1`) e separador em arquivos de texto
- Aviso quando o relatório importado não corresponde à análise escolhida
- Filtros por **período**, **empresa** e **espécie**, aplicados a todos os indicadores e gráficos
- Exportação em CSV e XLSX, com proteção contra injeção de fórmulas

### 📊 Títulos Quitados

**Aba Cartões** — totais gerais do período:

| Indicador | Indicador |
|---|---|
| Total Geral Original | Total Geral Abatimento |
| Total Geral Multa | Total Geral Compensação |
| Total Geral Juros | Total Geral Pago |
| Total Geral Desconto | Total Geral Líquido |

Além da quantidade de títulos e do valor líquido médio por título.

**Aba Métricas**
- Evolução dos gastos no tempo, com granularidade automática (mensal ou semanal, conforme o intervalo da base)
- Top 10 pessoas por gasto
- Tabela hierárquica de concentração por semana e dia (ou mês e semana)
- Top 10 pessoas por juros pagos
- Top 10 espécies de título
- Comparativo entre as empresas do grupo

Seletores permitem trocar o valor analisado (Líquido, Pago, Original etc.) e a data de referência (Quitação, Emissão, Vencimento ou Movimento).

### 📋 Títulos em Aberto

**Aba Resumo**
- Composição da carteira: Original, Em Aberto, Desconto e Líquido
- Títulos com pagamento parcial
- Vencidos × a vencer, em valor e quantidade
- Desembolso dos próximos 7 dias
- Valor médio por título e maior título, com alerta quando um único título concentra mais de 10% da carteira

**Aba Vencimentos**
- **Progressão do desembolso:** barras com o valor de cada dia de vencimento e linha com o total acumulado, com os dias vencidos destacados e uma marcação na data do relatório
- Distribuição por faixa de prazo (vencido, vence hoje, 1 a 7, 8 a 15, 16 a 30 e acima de 30 dias)
- Concentração por dia da semana do vencimento

### 🧮 Simulador Tributário

Análise que **não** parte de arquivo: o operador informa o faturamento e as alíquotas na própria tela.

- **Modo alíquota única:** informa-se só a carga total, para a pergunta rápida "se a carga for X%, quanto sobra?"
- **Modo por imposto:** cada tributo do regime é ligável e tem alíquota editável, a partir dos valores de `config/tax_rates.yaml`
- **Por dentro × por fora:** o regime atual (ICMS, PIS/COFINS) tem o tributo contido no preço; a Reforma (IBS, CBS) soma o tributo ao valor líquido. A tela mostra a equivalência entre os dois, para a comparação entre regimes não enganar
- **Exclusão do ICMS da base do PIS/COFINS** como opção, habilitada apenas nos regimes cujos tributos declaram essa regra
- Indicadores: total de tributos, receita líquida, carga efetiva e imposto contido em cada R$ 100 vendidos
- Gráfico de cascata do faturamento bruto até a receita líquida, e detalhe por tributo
- **Cenários salvos:** nomeia-se a simulação e ela fica guardada no banco, com os parâmetros e os resultados, para ser reaberta e comparada depois

### 🗂️ Aba Dados
Disponível nas análises de arquivo: a base tratada, com busca e ordenação.

---

## 🛠️ Tecnologias

| Biblioteca | Uso |
|---|---|
| [Streamlit](https://streamlit.io/) | Interface web |
| [pandas](https://pandas.pydata.org/) | Leitura, tratamento e agregação dos dados |
| [NumPy](https://numpy.org/) | Operações numéricas |
| [Plotly](https://plotly.com/python/) | Gráficos interativos |
| [SQLAlchemy](https://www.sqlalchemy.org/) | Acesso ao banco, sem SQL montado à mão |
| [psycopg](https://www.psycopg.org/) | Driver do PostgreSQL |
| [PyYAML](https://pyyaml.org/) | Leitura dos parâmetros tributários |
| [openpyxl](https://openpyxl.readthedocs.io/) | Leitura e escrita de arquivos XLSX |
| [pytest](https://docs.pytest.org/) | Testes automatizados |
| [Ruff](https://docs.astral.sh/ruff/) | Lint e formatação |
| [pdfplumber](https://github.com/jsvine/pdfplumber) | Extração de tabelas em PDF (em desenvolvimento) |

---

## 🏗️ Arquitetura

O projeto é dividido em duas partes:

**Núcleo compartilhado (`src/core/`)** — o que vale para qualquer relatório: leitura de arquivos, tratamento, filtros, rankings, agregações temporais, gráficos, componentes de interface, exportação e acesso ao banco.

**Módulos de análise (`src/analises/`)** — uma pasta por análise, com o layout do seu relatório, os cálculos e as telas.

A ligação entre as duas partes é o objeto **`Layout`**, que descreve um relatório: como renomear suas colunas para o vocabulário padronizado, quais são as datas, os valores e as colunas obrigatórias, e qual data serve de referência para filtros e gráficos. O núcleo recebe essas regras por parâmetro e não conhece nenhuma análise em particular — adicionar um novo relatório é declarar um layout, não duplicar código.

O `app.py` também não conhece análise nenhuma: ele lê o **registro** (`src/analises/registro.py`), onde cada análise declara suas fontes, abas e preparo, e monta a tela a partir dessa declaração.

**Regra de ouro:** a interface nunca calcula e nunca acessa o banco diretamente. Cálculo em módulos de Python puro, persistência em camada própria, ambos cobertos por teste. É o que permite que o motor sirva a qualquer interface futura.

```
titulos_financeiro_app/
│
├── app.py                          # Monta a tela a partir do registro
├── requirements.txt
├── README.md
│
├── .streamlit/
│   ├── config.toml                 # Tema e configurações do Streamlit
│   └── secrets.example.toml        # Modelo de credenciais e banco
│
├── config/
│   ├── settings.py                 # Vocabulário de colunas e parâmetros gerais
│   └── tax_rates.yaml              # Alíquotas por regime (editáveis na tela)
│
├── scripts/
│   └── diagnosticar_excel.py       # Apoio na inspeção de layout de planilha
│
├── src/
│   ├── core/                       # NÚCLEO COMPARTILHADO
│   │   ├── layout.py               #   Descrição de um relatório
│   │   ├── exportacao.py           #   CSV e XLSX, com proteção de fórmulas
│   │   ├── extraction/             #   Leitura por extensão (XLSX, CSV, TXT, PDF)
│   │   ├── processing/             #   Tratamento, validação e filtros
│   │   ├── analytics/              #   Agregações temporais e rankings
│   │   ├── visualization/          #   Gráficos
│   │   ├── persistencia/           #   Base declarativa e sessão (sem Streamlit)
│   │   └── ui/                     #   Login, barra lateral e componentes
│   │
│   └── analises/
│       ├── registro.py             #   Análises disponíveis: fontes e abas
│       ├── quitados/               #   Layout, indicadores e abas
│       ├── abertos/                #   Layout, preparo, indicadores e abas
│       ├── tributario/
│       │   ├── modelos.py          #     Tributo, Regime, Opções, Resultado
│       │   ├── motor/              #     Python puro: apuração, cascata, parâmetros
│       │   ├── persistencia/       #     Tabela e repositório dos cenários
│       │   └── tab_simulador.py    #     Tela (só exibe)
│       └── pre_conciliacao/        #   Layout e preparo (em desenvolvimento)
│
├── assets/
├── data/                           # Não versionada (banco SQLite local)
└── tests/                          # 131 testes
```

Fluxo das análises de arquivo:

```
Análise escolhida → Upload → Leitura → Tratamento (pelo layout)
    → Validação → Preparo → Filtros → Indicadores e Gráficos
```

Fluxo do simulador:

```
Faturamento e alíquotas na tela → Motor (Decimal) → Indicadores e cascata
    → Cenário salvo no banco → Reaberto e comparado depois
```

---

## 🗄️ Banco de dados

O banco guarda **cenários de simulação** — parâmetros e resultados agregados. Não guarda relatório bruto, fornecedor nem documento.

Qual banco é usado depende dos secrets:

| Ambiente | Seção `[banco]` nos secrets | Banco |
|---|---|---|
| Desenvolvimento local | ausente | SQLite em `data/analises.db` |
| Publicado | presente | PostgreSQL gerenciado |

Essa separação é proposital: sem ela, um teste local gravaria no mesmo histórico que os gestores enxergam em produção.

**Por que não SQLite no Streamlit Cloud:** o disco do contêiner é recriado a cada deploy ou reinício, e um arquivo de banco publicado lá perde os dados sem avisar. Quando a aplicação detecta armazenamento não persistente, a tela avisa em vez de fingir que salvou.

**Valores monetários** são gravados como texto e lidos de volta como `Decimal`. O SQLite não tem tipo decimal nativo, e gravar dinheiro em ponto flutuante devolveria `26249.999999999996` — jogando fora, justamente na ida ao banco, a precisão que o motor mantém.

---

## 🚀 Instalação e execução

**Pré-requisito:** Python 3.12 ou superior. Desenvolvido em 3.15; o Streamlit Cloud roda 3.14.

### 1. Clonar o repositório

```bash
git clone https://github.com/oneriodev/titulos_financeiro_app.git
cd titulos_financeiro_app
```

### 2. Criar e ativar o ambiente virtual

**Linux / macOS**
```bash
python3 -m venv venv
source venv/bin/activate
```

> No Ubuntu/Debian/Mint, caso o `venv` não esteja disponível: `sudo apt install python3-venv`

**Windows (PowerShell)**
```powershell
python -m venv venv
venv\Scripts\Activate.ps1
```

### 3. Instalar as dependências

```bash
pip install -r requirements.txt
```

### 4. Configurar o acesso

O login é obrigatório, e as credenciais ficam fora do código. Copie o modelo e substitua os valores:

```bash
cp .streamlit/secrets.example.toml .streamlit/secrets.toml
```

Para gerar o hash de uma senha:

```bash
python -c "import getpass, hashlib; print(hashlib.sha256(getpass.getpass('Senha: ').encode()).hexdigest())"
```

> O `getpass` lê a senha depois do comando, sem eco. Nunca escreva a senha dentro da linha de comando: o shell grava o histórico em texto puro.

Deixe a seção `[banco]` comentada para usar o SQLite local.

### 5. Executar

```bash
streamlit run app.py
```

A aplicação abre no navegador em `http://localhost:8501`.

---

## 🧪 Testes

```bash
python -m pytest tests/ -q
```

São **131 testes**, cobrindo limpeza de dados, filtros, indicadores de Quitados e Abertos, data de corte, o motor tributário, a persistência dos cenários, a escolha do banco e o controle de acesso.

Os testes usam **apenas dados sintéticos criados no próprio teste** e um arquivo de banco temporário, descartado ao fim de cada caso. Nenhum teste encosta no banco da aplicação nem depende de `secrets.toml`.

```bash
ruff check .
```

---

## 📋 Formato esperado dos dados

Os nomes das colunas de cada relatório ficam no layout da sua análise (`src/analises/<analise>/layout.py`) e são convertidos para um vocabulário padronizado logo após a leitura. Para adaptar a aplicação a outro layout do Consinco, basta declarar um novo layout.

**Títulos quitados**

| Tipo | Colunas |
|---|---|
| Identificação | `Pessoa`, `Espécie`, `Nro Empresa` |
| Datas | `Dt. Emissão`, `Vencimento Programado`, `Dt. Movimento`, `Dt. Quitação` |
| Valores | `Vlr Original`, `Vlr Multa`, `Vlr Juros`, `Vlr Desconto`, `Vlr Abatimento`, `Vlr Compensação`, `Vlr Pago`, `Vlr Liquido` |

Relação validada entre as colunas:

```
Vlr Liquido = Vlr Pago + Vlr Juros − Vlr Desconto − Vlr Compensação
```

**Títulos em aberto**

| Tipo | Colunas |
|---|---|
| Identificação | `Pessoa`, `Espécie`, `Empr.` |
| Datas | `Dt. Emissão`, `Dt. Movimento`, `Vencimento Programado` |
| Valores | `Vlr Original`, `Valor Aberto`, `Desconto`, `Valor Líquido`, `Multa`, `Juros`, `Taxa Adm.` |
| Apoio | `Dias de Atraso` |

Relação validada entre as colunas:

```
Valor Líquido = Valor Aberto − Desconto
```

### Data de referência dos títulos em aberto

O relatório não informa a data em que foi extraído, e sem ela não é possível separar o que está vencido do que ainda vai vencer. A aplicação deduz essa data a partir dos próprios títulos atrasados:

```
data de extração = Vencimento Programado + Dias de Atraso
```

Em alguns títulos o Consinco calcula o atraso a partir de outra referência (como o vencimento original de um título reprogramado), o que empurra o resultado para depois da data real. Por isso a aplicação usa a **menor** data obtida. Sem nenhum título atrasado no arquivo, usa-se a data atual.

---

## 🧾 Parâmetros tributários

As alíquotas ficam em `config/tax_rates.yaml`, com data de atualização e fonte declaradas, e podem ser editadas na própria tela do simulador. **Nenhuma alíquota é fixada no código.**

Cada tributo declara seu modo de incidência (`dentro` ou `fora`) e se a sua base admite a exclusão do ICMS — as regras da apuração vêm desses atributos, não de condicionais por nome de imposto.

Os valores de IBS e CBS no arquivo são **provisórios** e estão marcados como tal: confirme as alíquotas e o cronograma vigentes com a legislação e com o contador da empresa antes de usar os números em decisão.

---

## 🔒 Privacidade e segurança

Relatórios financeiros contêm informações sensíveis da empresa e de fornecedores. Por isso:

- Planilhas, CSVs, TXTs e PDFs **não são versionados**, em nenhuma pasta do projeto, nem fictícios (ver `.gitignore`)
- Arquivos de banco (`*.db`, `*.sqlite3`) e a pasta `data/` também não são versionados
- O upload é processado **em memória**, sem gravação em disco
- Nenhuma base de dados real ou fictícia acompanha este repositório
- Segredos apenas em `st.secrets`, inclusive a URL do banco; nada de credencial no código
- Senhas guardadas apenas como hash; o hash não fica na sessão do navegador
- Consultas sempre parametrizadas pelo SQLAlchemy, nunca SQL montado com texto do usuário
- Mensagens de erro na tela não expõem valor, nome, caminho de arquivo nem detalhe de conexão
- Exportações com proteção contra injeção de fórmulas — e atenção ao compartilhar o arquivo gerado

---

## 👤 Autor

**Onerio**
Gestão Financeira · Análise de dados aplicada ao varejo