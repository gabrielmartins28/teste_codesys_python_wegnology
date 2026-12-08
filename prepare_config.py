"""Configura nomes e tipos observados no editor; NodeIds devem ser confirmados por discover."""
import json
from pathlib import Path
from build_demo import SIGNALS

root = Path(__file__).resolve().parent
cfg = json.loads((root/'config.example.json').read_text())
cfg['wegnology'].update(application_id='6b172731b5843e4e284d4cbb', device_id='6b1727483699cfd8b1f4e7a9')
cfg['opcua']['namespace_uri']='CODESYSSPV3/3S/IecVarAccess'
cfg['report'].update(name='THAF — CODESYS_LEVELUP',mode='signals',signals=SIGNALS)
cfg['mapping_status']='PENDENTE: nomes e tipos lidos no editor; confirmar identificadores por discover antes de coletar'
cfg['variables']=[]
target=root/'config.local.json'
if not target.exists():
    target.write_text(json.dumps(cfg,indent=2,ensure_ascii=False),encoding='utf-8')
    print('Configuração THAF local criada. Mapeamento OPC UA permanece vazio até descoberta real.')
else:
    print('Configuração local existente preservada.')
