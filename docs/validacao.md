# Registro de validação — 08/12/2026

## Testes locais

Comando executado na pasta do projeto:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Resultado: **11 testes passaram**. Cobertura: cinco amostras conhecidas; ordem cronológica; duplicata idêntica; duplicata conflitante; período vazio; valor inválido/não finito; coluna ausente; recusa de limite ilustrativo em dados reais; timestamp sem fuso; intervalo sem dados; falha temporária e reenvio; fila preservada ao reabrir banco e ausência de reenvio de amostra local já confirmada.

Notebook executado com nbclient no ambiente `.venv` e pasta `examples`. Resultado: execução concluída, saída em `notebooks/executado-simulado.ipynb`. O teste local não comprova execução na nuvem.

`build_demo.py`: 5 leituras, mínimo 18%, máximo 45%, uma leitura abaixo do limite ilustrativo 20%; último estado desligada às 09h20 America/Sao_Paulo. Resultado validado por asserção e testes.

## CODESYS e OPC UA

Projeto correto confirmado pelo usuário: `CODESYS_LEVELUP.project`. O editor foi ampliado e os painéis restaurados após a tela branca. Foram observadas sete declarações do PLC_PRG; ver mapeamento e transcrição. O gateway do projeto estava sem seleção; foi cadastrado/selecionado Gateway-2, localhost:1217, e localizado SN-402374 / 02C3. Nenhum valor de processo foi escrito e nenhum download foi realizado.

Consulta GetEndpoints: servidor CODESYS responde na porta 4840 com Basic256Sha256/SignAndEncrypt e autenticação UserName. A conexão com o certificado próprio THAF foi rejeitada com BadSecurityChecksFailed antes da autenticação. Existe aviso da biblioteca sobre serial não positivo no certificado emitido pelo servidor; trata-se de certificado existente do runtime e não foi modificado.

A leitura bem-sucedida de Motor_1/Motor_2/M1/M2/M3/Tempo_1 via um cliente antigo foi descartada após o usuário informar que a pasta pertencia a outro projeto. Ela não conta como teste real do THAF. Migração dos dados/certificados desse projeto foi bloqueada pela revisão automática e não foi executada.

Pendentes: confiança do certificado THAF, autenticação, confirmação do programa publicado no runtime, descoberta dos NodeIds corretos, comparação online, leitura real do THAF e reinício real do coletor em conexão com o CLP. O teste de reinício já executado foi o da fila SQLite com transporte simulado.

## WEGnology

Acesso autenticado confirmado à aplicação THAF existente. Dispositivo CX-TESTE-01 e notebook original localizados; cópia original preservada. Sete atributos Number do projeto foram criados com descrições de tipo/unidade, mais origem String; nivel_pct e bomba_ligada foram mantidos.

O usuário aprovou expressamente a substituição do notebook existente após a plataforma exibir aviso de sobrescrita. Upload da nova versão concluído. Execução manual, outputs e workflow devem ter seus resultados finais registrados abaixo quando concluídos.

Pendentes até a conclusão dos testes: token API local, envio HTTPS real, comparação com histórico, comportamento de timestamp repetido na plataforma e relatório real. Nenhuma amostra simulada foi transmitida como se fosse leitura do CODESYS.
