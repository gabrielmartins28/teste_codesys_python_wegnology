"""Gera demonstração determinística e notebook portátil com o mesmo motor de relatório."""
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from thaf_report import generate

ROOT = Path(__file__).resolve().parent
SETTINGS = {'name':'CX-TESTE-01 — demonstração', 'level_attribute':'nivel_pct',
            'pump_attribute':'bomba_ligada','level_unit':'%','level_min':0,'level_max':100,
            'critical_limit':20,'illustrative':True,'max_gap_seconds':600}
SIGNALS = {
    'corrente': {'unit':'A','plc_type':'REAL'},
    'vibracao': {'unit':'mm/s','plc_type':'REAL'},
    'rotacao': {'unit':'RPM','plc_type':'INT'},
    'temperatura': {'unit':'°C','plc_type':'REAL'},
    'estado': {'unit':None,'plc_type':'INT'},
    'pressao': {'unit':'bar','plc_type':'REAL'},
    'vazao': {'unit':None,'plc_type':'REAL'},
}

def main():
    examples = ROOT/'examples'
    examples.mkdir(exist_ok=True)
    with (examples/'telemetria.csv').open('w',encoding='utf-8',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['ID','Timestamp','nivel_pct','bomba_ligada','origem'])
        for minute,level,pump in [(0,45,0),(5,26,0),(10,18,1),(15,22,1),(20,35,0)]:
            stamp = datetime.fromisoformat(f'2026-12-08T09:{minute:02}:00-03:00')
            writer.writerow(['CX-TESTE-01',int(stamp.timestamp()*1000),level,pump,'simulado'])
    result = generate(examples/'telemetria.csv',examples/'result.html',SETTINGS)
    assert (result['valid'],result['minimum'],result['maximum'],result['critical_readings'])==(5,18,45,1)
    (examples/'config.simulado.json').write_text(json.dumps({'report':SETTINGS},indent=2,ensure_ascii=False),encoding='utf-8')
    setup = '''import json, os
from pathlib import Path
from IPython.display import HTML, display
input_dir = Path(os.environ.get('INPUT_DIR', '.'))
output_dir = Path(os.environ.get('OUTPUT_DIR', '.'))
context_path = input_dir / 'context.json'
context = json.loads(context_path.read_text()) if context_path.exists() else {}
settings = context.get('report', {})
csv_path = input_dir / 'telemetria.csv'
if not csv_path.exists():
    raise FileNotFoundError('telemetria.csv ausente. Configure Inputs → Device Data.')
'''
    finish = '''
# Seleciona o relatório pelos sinais realmente presentes no CSV.
with csv_path.open(encoding='utf-8-sig', newline='') as stream:
    headers = set(csv.DictReader(stream).fieldnames or [])
if set(SIGNALS).issubset(headers):
    settings = {'name':'THAF — CODESYS_LEVELUP', 'mode':'signals', 'signals':SIGNALS, **settings}
else:
    # Sem limite ilustrativo automático na nuvem: os dados legados não trazem origem.
    settings = {'name':'CX-TESTE-01', 'level_min':0, 'level_max':100, 'critical_limit':None, **settings}
destination = output_dir / 'thaf-relatorio.html' if 'OUTPUT_DIR' in os.environ else output_dir / 'result.html'
summary = generate(csv_path, destination, settings)
display(HTML(destination.read_text(encoding='utf-8')))
print('Leituras válidas:', summary['valid'])
'''
    source = (ROOT/'thaf_report.py').read_text(encoding='utf-8')
    cells = [
        {'cell_type':'markdown','id':'intro','metadata':{},'source':[
            '# THAF · Relatório de telemetria\n',
            'Adaptação do notebook piloto existente. Identifica origem, valida qualidade e preserva horários UTC.\n',
            'Aceita Device Data em `INPUT_DIR/telemetria.csv`. Relatório real de sinais ou demonstração de reservatório, conforme colunas disponíveis.']},
    ]
    for ident,code in [('setup',setup),('motor',source),('report',f'SIGNALS = {SIGNALS!r}\n'+finish)]:
        cells.append({'cell_type':'code','id':ident,'metadata':{},'execution_count':None,'outputs':[], 'source':code.splitlines(keepends=True)})
    nb={'cells':cells,'metadata':{'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},'language_info':{'name':'python'}},'nbformat':4,'nbformat_minor':5}
    (ROOT/'notebooks/THAF_Relatorio_Piloto_Reservatorio.ipynb').write_text(json.dumps(nb,indent=2,ensure_ascii=False),encoding='utf-8')
    print('Demonstração validada: 5 leituras; mínimo 18%; máximo 45%; 1 leitura crítica; bomba desligada às 09:20.')

if __name__ == '__main__': main()
