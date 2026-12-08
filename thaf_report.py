"""Relatório portátil: biblioteca padrão + tzdata no Windows. Sem conexão de rede."""
import csv
import math
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo('America/Sao_Paulo')


def boolean(value):
    text = str(value).strip().lower()
    if text in ('true', '1', '1.0'):
        return True
    if text in ('false', '0', '0.0'):
        return False
    raise ValueError('Estado booleano inválido')


def timestamp(value):
    text = str(value).strip()
    if not text:
        raise ValueError('Horário ausente')
    try:
        number = float(text)
    except ValueError:
        instant = datetime.fromisoformat(text.replace('Z', '+00:00'))
        if instant.tzinfo is None:
            raise ValueError('Horário sem fuso')
        return instant.astimezone(timezone.utc)
    if not math.isfinite(number):
        raise ValueError('Horário inválido')
    return datetime.fromtimestamp(number / 1000, timezone.utc)


def analyze(path, settings, expected_device=None):
    level_key = settings.get('level_attribute', 'nivel_pct')
    pump_key = settings.get('pump_attribute', 'bomba_ligada')
    quality = {'invalid': 0, 'duplicates': 0, 'conflicts': 0, 'gaps': 0}
    unique = {}
    devices = set()
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        required = {'ID', 'Timestamp', level_key, pump_key}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError('Colunas ausentes: ' + ', '.join(sorted(missing)))
        for row in reader:
            try:
                device = (row.get('ID') or '').strip()
                if not device or (expected_device and device != expected_device):
                    raise ValueError('Dispositivo inesperado')
                when = timestamp(row['Timestamp'])
                level = float(row[level_key])
                pump = boolean(row[pump_key])
                if not math.isfinite(level):
                    raise ValueError('Nível inválido')
                if settings.get('level_min') is not None and level < settings['level_min']:
                    raise ValueError('Nível abaixo da faixa')
                if settings.get('level_max') is not None and level > settings['level_max']:
                    raise ValueError('Nível acima da faixa')
                origin_text = row.get('origem', '').strip().lower()
                origin = origin_text if origin_text in ('real', 'simulado') else 'não identificada'
                item = (when, level, pump, origin)
                key = (device, when)
                devices.add(device)
                if key in unique:
                    quality['duplicates'] += 1
                    if unique[key] != item:
                        quality['conflicts'] += 1
                        unique[key] = None
                else:
                    unique[key] = item
            except (ValueError, TypeError, OverflowError, OSError):
                quality['invalid'] += 1
    if len(devices) > 1:
        raise ValueError('Selecione apenas um dispositivo para este relatório')
    rows = sorted(item for item in unique.values() if item is not None)
    gap = settings.get('max_gap_seconds', 600)
    quality['gaps'] = sum((b[0] - a[0]).total_seconds() > gap for a, b in zip(rows, rows[1:]))
    limit = settings.get('critical_limit')
    if limit is not None and (not math.isfinite(float(limit))):
        raise ValueError('Limite crítico inválido')
    return {
        'rows': rows, 'quality': quality, 'device': next(iter(devices), expected_device),
        'valid': len(rows), 'minimum': min((r[1] for r in rows), default=None),
        'maximum': max((r[1] for r in rows), default=None),
        'critical_readings': sum(r[1] < limit for r in rows) if limit is not None else None,
        'origins': sorted({r[3] for r in rows}),
    }


def render(result, settings, destination):
    def br(instant):
        return instant.astimezone(BRASILIA).strftime('%d/%m/%Y %H:%M:%S %z')
    safe = lambda value: escape(str(value))
    rows = result['rows']
    unit = safe(settings.get('level_unit') or 'unidade pendente')
    parts = [f"<p>Dispositivo: <strong>{safe(settings.get('name', 'THAF'))}</strong> · {safe(result['device'])}</p>",
             f"<p>Origem: <strong>{safe(', '.join(result['origins']) or 'sem dados')}</strong></p>",
             f"<p>Gerado em {br(datetime.now(timezone.utc))} · America/Sao_Paulo</p>"]
    if rows:
        parts.append(f'<p>Período observado: {br(rows[0][0])} a {br(rows[-1][0])}</p>')
        parts.append(f"<div class='cards'><article>Leituras válidas<strong>{result['valid']}</strong></article>"
                     f"<article>Nível mínimo<strong>{result['minimum']:g} {unit}</strong></article>"
                     f"<article>Nível máximo<strong>{result['maximum']:g} {unit}</strong></article></div>")
        parts.append(f"<p>Último estado registrado da bomba: <strong>{'ligada' if rows[-1][2] else 'desligada'}</strong> em {br(rows[-1][0])}.</p>")
        if result['critical_readings'] is not None:
            label = 'ilustrativo, somente demonstração simulada' if settings.get('illustrative') else 'configurado'
            parts.append(f"<p>Leituras abaixo do limite {label} de {settings['critical_limit']:g} {unit}: <strong>{result['critical_readings']}</strong>.</p>")
        else:
            parts.append('<p>Limite crítico real não confirmado; avaliação crítica não calculada.</p>')
        parts.append('<p>Leituras abaixo do limite não equivalem a ocorrências. Duração e episódios não foram calculados.</p>')
        parts.append('<h2>Leituras</h2><p>Exibição das últimas 500 leituras válidas.</p><table><thead><tr><th>Data e hora — Brasília</th><th>Nível</th><th>Bomba</th><th>Origem</th></tr></thead><tbody>')
        for when, level, pump, origin in rows[-500:]:
            parts.append(f"<tr><td>{br(when)}</td><td>{level:g} {unit}</td><td>{'ligada' if pump else 'desligada'}</td><td>{safe(origin)}</td></tr>")
        parts.append('</tbody></table><p>O resumo descreve apenas as amostras observadas; não permite concluir o estado entre leituras.</p>')
    else:
        parts.append('<p><strong>Período sem leituras válidas.</strong> Dados insuficientes para calcular indicadores.</p>')
    quality = result['quality']
    parts.append(f"<h2>Qualidade dos dados</h2><p>Linhas inválidas: {quality['invalid']}. Repetições: {quality['duplicates']}. Conflitos descartados: {quality['conflicts']}. Intervalos sem telemetria acima de {settings.get('max_gap_seconds',600)} segundos: {quality['gaps']}.</p>")
    document = '''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>THAF · Relatório</title><style>
body{margin:0;background:#eef3f6;color:#193442;font:16px/1.6 system-ui,sans-serif}main{max-width:1050px;margin:35px auto;padding:36px;background:white;border-radius:16px}header{border-bottom:4px solid #008b91;margin-bottom:24px}h1{font-size:32px}h2{margin-top:30px}.cards{display:flex;gap:16px;flex-wrap:wrap}article{flex:1;background:#e9f5f5;padding:20px;border-radius:10px}article strong{display:block;font-size:30px;color:#006b70}table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:10px;text-align:left;border-bottom:1px solid #d8e3e8}th{background:#e9f5f5}@media print{body{background:white}main{margin:0;padding:0}tr{break-inside:avoid}}</style><main><header><small>THAF · MONITORAMENTO DE RESERVATÓRIOS</small><h1>Relatório de telemetria</h1></header>'''
    document += '\n'.join(parts) + '</main></html>'
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(document, encoding='utf-8')
    return document


def generate(csv_file, destination, settings, expected_device=None):
    if settings.get('mode') == 'signals':
        return generate_signals(csv_file, destination, settings, expected_device)
    result = analyze(csv_file, settings, expected_device)
    if settings.get('illustrative') and any(origin != 'simulado' for origin in result['origins']):
        raise ValueError('Limite ilustrativo permitido apenas com dados identificados como simulados')
    render(result, settings, destination)
    return result


def generate_signals(csv_file, destination, settings, expected_device=None):
    """Sinais reais: não interpreta 'estado' como percentual nem inventa bomba ligada."""
    signals = settings['signals']
    unique, devices, invalid, duplicates = {}, set(), 0, 0
    with Path(csv_file).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        required = {'ID', 'Timestamp'} | set(signals)
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError('Colunas ausentes: ' + ', '.join(sorted(missing)))
        for row in reader:
            try:
                device = row['ID'].strip()
                if not device or (expected_device and device != expected_device):
                    raise ValueError('Dispositivo inesperado')
                when = timestamp(row['Timestamp'])
                data = {}
                for name, signal in signals.items():
                    value = float(row[name])
                    if not math.isfinite(value):
                        raise ValueError('Valor não finito')
                    data[name] = value
                origin = (row.get('origem') or 'não identificada').strip()
                devices.add(device)
                key = (device, when)
                if key in unique:
                    duplicates += 1
                    if unique[key] != (data, origin):
                        unique[key] = None
                else:
                    unique[key] = (data, origin)
            except (ValueError, TypeError, AttributeError, OverflowError, OSError):
                invalid += 1
    if len(devices)>1:
        raise ValueError('Selecione apenas um dispositivo')
    rows = sorted((key[1], *value) for key, value in unique.items() if value is not None)
    esc = lambda value: escape(str(value))
    br = lambda value: value.astimezone(BRASILIA).strftime('%d/%m/%Y %H:%M:%S %z')
    parts = [f"<h1>THAF · Telemetria do projeto CODESYS</h1><p>Dispositivo: {esc(settings.get('name','THAF'))}</p>",
             f"<p>Gerado em {br(datetime.now(timezone.utc))} · America/Sao_Paulo</p>",
             f"<p>Leituras válidas: <strong>{len(rows)}</strong>; linhas inválidas: {invalid}; repetições: {duplicates}.</p>"]
    if rows:
        parts += [f"<p>Período: {br(rows[0][0])} a {br(rows[-1][0])}</p>",
                  f"<p>Origem: {esc(', '.join(sorted({r[2] for r in rows})))}</p>",
                  '<table><tr><th>Sinal</th><th>Unidade</th><th>Mínimo</th><th>Máximo</th><th>Último valor</th></tr>']
        for name, signal in signals.items():
            values = [r[1][name] for r in rows]
            parts.append(f"<tr><td>{esc(name)}</td><td>{esc(signal.get('unit') or 'pendente')}</td><td>{min(values):g}</td><td>{max(values):g}</td><td>{values[-1]:g}</td></tr>")
        parts += ['</table>', '<p>Os indicadores descrevem as amostras recebidas. O código de estado não foi convertido em nível percentual. Não há sinal booleano confirmado de bomba ligada nem limite crítico validado.</p>']
        gaps = sum((b[0]-a[0]).total_seconds() > settings.get('max_gap_seconds',600) for a,b in zip(rows,rows[1:]))
        parts += [f'<p>Intervalos sem telemetria acima do limite configurado: {gaps}.</p>']
    else:
        parts.append('<p>Período sem dados válidos. Dados insuficientes para indicadores.</p>')
    parts.append('<h2>Últimas 500 leituras</h2><table><tr><th>Horário — Brasília</th>' + ''.join(f'<th>{esc(s)}</th>' for s in signals) + '<th>Origem</th></tr>')
    for when, values, origin in rows[-500:]:
        parts.append(f'<tr><td>{br(when)}</td>' + ''.join(f'<td>{values[name]:g}</td>' for name in signals) + f'<td>{esc(origin)}</td></tr>')
    parts.append('</table>')
    document = '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>THAF · Telemetria</title><style>body{font:16px/1.6 system-ui;background:#edf3f5;color:#193442}main{max-width:1100px;margin:30px auto;padding:30px;background:white}table{width:100%;border-collapse:collapse}td,th{padding:9px;text-align:left;border-bottom:1px solid #ccdce3}th{background:#e4f3f3}h1{color:#006d72}</style><main>' + '\n'.join(parts) + '</main></html>'
    target = Path(destination)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(document,encoding='utf-8')
    return {'valid':len(rows),'invalid':invalid,'duplicates':duplicates}
