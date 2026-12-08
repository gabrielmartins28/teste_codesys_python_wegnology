# THAF — CODESYS, Python e WEGnology

Integração com coleta OPC UA somente leitura, envio HTTPS com fila SQLite persistente e relatório Jupyter/HTML. O notebook piloto original está preservado em `notebooks/original.ipynb`.

## Estado da validação

- Python 3.14.3 no Windows; dependências instaladas no ambiente isolado e registradas em `requirements.lock.txt`.
- 11 testes automatizados aprovados; notebook executado localmente com dados simulados.
- As declarações do projeto correto `CODESYS_LEVELUP.project` foram lidas no editor: sete sinais de motor/encanamento. Veja `docs/mapeamento.csv`.
- NodeIds e leituras desse programa ainda precisam de confirmação no runtime. Uma leitura anterior de sinais Motor_1/Motor_2 de outra aplicação foi descartada; ela não valida o THAF.
- O cliente THAF com certificado próprio recebe `BadSecurityChecksFailed` antes da autenticação. Não foi reduzida a política OPC UA nem reaproveitado certificado de outro projeto.
- Nenhuma coleta contínua deve ser iniciada antes de confirmar uma leitura ponta a ponta.

## Instalação no Windows

No PowerShell, dentro da pasta do projeto:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe prepare_config.py
.\.venv\Scripts\python.exe init_certificate.py
.\.venv\Scripts\python.exe thaf.py setup
```

`setup` pede usuário OPC UA, senha OPC UA e token WEGnology com entrada oculta. Salva somente em `secrets.local.json`, ignorado pelo Git. Como alternativa, configure `OPCUA_USERNAME`, `OPCUA_PASSWORD` e `WEGNOLOGY_TOKEN` no ambiente do processo. Não coloque segredos em `config.example.json`. Proteja os arquivos privados com sua conta do Windows. Cada colega gera sua própria chave; não copie certificados privados entre computadores.

`prepare_config.py` configura a aplicação existente e o dispositivo CX-TESTE-01. Edite `config.local.json` quando usar outra conta/máquina. `config.example.json` contém IDs fictícios e nenhum mapeamento inventado.

## Diagnóstico OPC UA

1. Confirme que o programa publicado no runtime é o mesmo aberto no editor. No projeto observado, os sinais são corrente, vibracao, rotacao, temperatura, estado, pressao e vazao. Não considere valores de inicialização do editor como leituras reais.
2. Confira Device → Seleção de controladores. Gateway local TCP/IP `localhost:1217`; selecione o controlador correto antes de qualquer operação online. A configuração de comunicação foi recuperada para Gateway-2 / SN-402374 durante a sessão.
3. Confie no certificado público `certs/client.der` no gerenciador de certificados do CODESYS: Exibição → Tela de segurança → Devices, selecione o controlador, atualize a lista e examine os certificados rejeitados. Confirme o nome THAF Python Collector e a impressão SHA-256 mostrada por `init_certificate.py`. A chave `certs/client.pem` nunca deve sair da máquina.
4. Exporte o certificado público do servidor pelo CODESYS e salve como `certs/server.der`; compare sua impressão com o servidor selecionado. O cliente usa esse certificado explicitamente para a conexão. Não desative validação nem troque para conexão sem criptografia.
5. Confirme a publicação dos sinais em Configuração de símbolos. Se o runtime estiver executando outro programa, a sincronização/download deve ser feita pelo responsável; este coletor não altera programas, não chama métodos do CLP e não escreve valores.

```powershell
.\.venv\Scripts\python.exe thaf.py discover
```

Confira `data/discovery.json`. Para cada variável confirmada, adicione em `config.local.json`:

```json
{"name":"corrente", "namespace_uri":"URI_CONFIRMADA_PELO_DISCOVER", "identifier":"IDENTIFICADOR_CONFIRMADO", "attribute":"corrente", "type":"number", "unit":"A"}
```

O namespace é resolvido pela URI em cada sessão; não copie o índice numérico de outra máquina. Identificadores numéricos também são aceitos. As unidades devem vir do projeto/documentação, nunca de inferência do valor. `vazao` permanece com unidade pendente: o comentário apenas informa L e não informa base de tempo.

```powershell
.\.venv\Scripts\python.exe thaf.py diagnose
.\.venv\Scripts\python.exe thaf.py collect
```

Compare a leitura com o monitor online do CODESYS. `diagnose` não grava amostras; `collect` grava na fila e em `data/telemetria.csv`. Sem `--send`, não há transmissão à nuvem. O timestamp é o horário UTC de coleta do conjunto; SourceTimestamps individuais ficam no SQLite.

## WEGnology

Aplicação: [THAF - Piloto de Reservatório](https://console.app.wnology.io/applications/6b172731b5843e4e284d4cbb).
Dispositivo: CX-TESTE-01, ID `6b1727483699cfd8b1f4e7a9`.

Os atributos reais são Number: corrente, vibracao, rotacao, temperatura, estado, pressao e vazao. Atributo String: origem (`real` ou `simulado`). Os atributos de demonstração nivel_pct e bomba_ligada são preservados. O programa observado não expõe nível percentual nem estado booleano da bomba; esses indicadores não são inventados no relatório real.

Use um Application API Token limitado ao dispositivo e às operações `device.sendState` e `device.getState`. Se o console não permitir esse recorte, peça ao responsável o menor escopo disponível. Configure o token localmente com `setup`; não o cole no chat nem o inclua no Git.

Após validar as leituras e os atributos:

```powershell
.\.venv\Scripts\python.exe thaf.py collect --send
```

Confira no histórico da WEGnology o timestamp e cada valor. Só então:

```powershell
.\.venv\Scripts\python.exe thaf.py collect --send --continuous
```

O envio usa `POST https://api.app.wnology.io/applications/{app}/devices/{device}/state`, Bearer token e JSON `{"time":"...Z","data":{...}}`. Timeout padrão de 10 s, cinco tentativas por envio com espera crescente, tratamento de HTTP 429/5xx e preservação do timestamp. A fila permanece após encerramento/reinício e um payload idêntico não é inserido duas vezes localmente. Entrega é **pelo menos uma vez**: uma resposta perdida após aceitação do servidor pode causar reenvio. O comportamento de repetição na plataforma ainda precisa de teste real e não é assumido como garantia de idempotência. O limite local de um envio por segundo não substitui as quotas da conta; ajuste o intervalo conforme a documentação/uso da aplicação. Não rode duas instâncias sobre a mesma fila.

## Relatório e simulação

```powershell
.\.venv\Scripts\python.exe build_demo.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe thaf.py report
```

Abra `examples/result.html` para a demonstração de cinco leituras: mínimo 18%, máximo 45%, uma leitura abaixo de 20%, bomba desligada às 09:20. Somente esse exemplo usa limite ilustrativo. O comando `report` usa a configuração real e o CSV local; sem dados reais, não produz um relatório real fictício.

Notebook: `notebooks/THAF_Relatorio_Piloto_Reservatorio.ipynb`. Contém o mesmo motor de relatório, sem depender de arquivos Python externos na nuvem. Usa `INPUT_DIR/telemetria.csv`, ou o arquivo local quando INPUT_DIR não existe. A saída customizada na nuvem é `OUTPUT_DIR/thaf-relatorio.html`; localmente é `result.html`. A WEGnology também reserva os nomes autogerados result.html/result.pdf para versões renderizadas do notebook.

Configuração no notebook existente:

- **Inputs → Device Data:** query `id === "6b1727483699cfd8b1f4e7a9"`; Return all attributes; Time Range de 24 hours para rotina; File Name Template `telemetria.csv`.
- **Outputs → Custom File:** Notebook Output File Name `thaf-relatorio.html`; Directory Template `/thaf/piloto`; File Name Template `result.html`; Private Application File.
- PDF opcional: Outputs → Autogenerated File → `result.pdf`; pasta privada `/thaf/piloto`; nome `result.pdf`. A geração depende da imagem de execução e deve ser conferida no log; não é dependência do HTML.
- Execute manualmente e acompanhe o log antes de agendar. Para consultar os dados legados simulados do dia 7/12/2026, use uma Query Time que inclua esse período ou um Time Range maior. Dados antigos sem `origem` aparecem como não identificados; não são rotulados como reais automaticamente.
- Contexto opcional `report`: altera nome/limites/seleção de relatório; não contém credenciais. Limites ilustrativos são aceitos somente para amostras marcadas simulado.
- Após validação manual: Workflow com Timer Trigger diário às 08:00 em America/Sao_Paulo (11:00 UTC para esse fuso), ligado ao Notebook: Execute com este notebook. Não habilite outro timer duplicado. Nenhum envio de e-mail é configurado.

Formato CSV oficial: `ID`, `Timestamp` em milissegundos Unix, uma coluna por atributo; booleanos `0`/`1`, células sem reporte vazias. O relatório ordena horários, verifica finitude, campos, duplicatas e conflitos, e informa intervalos sem dados. Não calcula duração de episódios ou ocorrências críticas sem regras validadas.

## Reprodução e publicação

- **Local:** runtime CODESYS, ambiente virtual, configuração privada, certificados, coletor e fila SQLite. O coletor precisa permanecer em execução para enviar novas leituras.
- **Nuvem:** aplicação/dispositivo/atributos, histórico, notebook e seus inputs/outputs; workflow somente após validação.
- O projeto CODESYS binário não foi publicado porque não foi possível auditar credenciais embutidas. Exporte uma cópia portátil sem credenciais, preferencialmente PLCopenXML ou projectarchive, e adicione em `codesys/`. `docs/PLC_PRG_observado.st` é apenas a transcrição de referência.
- Exportação da WEGnology: Application → Import / Export; selecione dispositivo e notebook, sem credenciais/tokens. Ao importar em outra aplicação, atualize Device ID nas consultas, token, Application ID e referências do notebook no workflow. Não inclua Access Keys ou API Tokens em exemplos públicos.

Fontes oficiais consultadas:
[API Device](https://docs.app.wnology.io/rest-api/device/),
[Notebook Inputs](https://docs.app.wnology.io/notebooks/inputs/),
[Notebook Outputs](https://docs.app.wnology.io/notebooks/outputs/).
