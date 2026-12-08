(* Transcrição de referência do editor CODESYS_LEVELUP.project.
   NÃO substitui uma exportação PLCopenXML do projeto.
   Valores de inicialização NÃO são telemetria real.
   Parte de implementação Ladder observada sem redes visíveis. *)
PROGRAM PLC_PRG
VAR
    // MOTOR DA BOMBA
    corrente : REAL := 3.75; // A - Operação nominal em 220V
    vibracao : REAL := 1.45; // mm/s
    rotacao : INT := 3480; // RPM
    temperatura : REAL := 52.5; // °C
    estado : INT := 5; // 1: Crítico, 3: Encher, 5: 50%, 7: 70%, 9: Crítico
    // ENCANAMENTO
    pressao : REAL; // bar
    vazao : REAL; // L — falta confirmar base de tempo
END_VAR
