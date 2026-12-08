"""Coleta somente leitura, fila persistente e API HTTPS da WEGnology."""
import argparse
import asyncio
import csv
import getpass
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import sqlite3
import sys
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent


class ConfigError(Exception):
    pass


class CommunicationError(Exception):
    pass


class PermanentAPIError(Exception):
    pass


def load_config(path):
    config = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not 1 <= config.get('interval_seconds', 30) <= 86400:
        raise ConfigError('interval_seconds deve estar entre 1 e 86400')
    return config


def local_path(value):
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def secret(config, name, required=True):
    env_name = config[name]
    value = os.environ.get(env_name)
    # Arquivo opcional, local e ignorado pelo Git. Nunca registrar seu conteúdo.
    local = ROOT / 'secrets.local.json'
    if not value and local.exists():
        value = json.loads(local.read_text(encoding='utf-8')).get(env_name)
    if required and not value:
        raise ConfigError(f'Configure {env_name} localmente com o comando setup')
    return value


async def opc_client(config):
    from asyncua import Client, ua
    from asyncua.crypto.security_policies import SecurityPolicyBasic256Sha256
    opc = config['opcua']
    if opc.get('security') != 'Basic256Sha256' or opc.get('mode') != 'SignAndEncrypt':
        raise ConfigError('Esta implementação exige Basic256Sha256 / SignAndEncrypt; não reduz a segurança automaticamente')
    client = Client(opc['endpoint'], timeout=config.get('timeout_seconds', 10))
    client.application_uri = opc['application_uri']
    await client.set_security(SecurityPolicyBasic256Sha256,
                              local_path(opc['certificate']), local_path(opc['private_key']),
                              server_certificate=local_path(opc['server_certificate']))
    client.set_user(secret(opc, 'username_env'))
    client.set_password(secret(opc, 'password_env'))
    return client


async def discover(config, output):
    from asyncua import ua
    client = await opc_client(config)
    result = []
    async with client:
        namespaces = await client.get_namespace_array()
        seen = set()

        async def walk(node, path, depth):
            key = node.nodeid.to_string()
            if key in seen or depth > 12 or len(seen) > 5000:
                return
            seen.add(key)
            for child in await node.get_children():
                try:
                    name = (await child.read_browse_name()).Name
                    child_path = path + [name]
                    kind = await child.read_node_class()
                    if kind == ua.NodeClass.Variable and child.nodeid.NamespaceIndex > 0:
                        data = await child.read_data_value(raise_on_bad_status=False)
                        value = data.Value.Value if data.Value else None
                        uri = namespaces[child.nodeid.NamespaceIndex]
                        result.append({'path': '/'.join(child_path), 'node_id': child.nodeid.to_string(),
                                       'namespace_uri': uri, 'identifier': child.nodeid.Identifier,
                                       'identifier_type': child.nodeid.NodeIdType.name,
                                       'data_type': str(await child.read_data_type_as_variant_type()),
                                       'value': value, 'status': data.StatusCode.name,
                                       'unit': None})
                    if kind == ua.NodeClass.Object and child.nodeid.NamespaceIndex > 0:
                        await walk(child, child_path, depth + 1)
                except (ua.UaStatusCodeError, AttributeError):
                    continue
        await walk(client.nodes.objects, ['Objects'], 0)
    target = local_path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({'namespaces': namespaces, 'variables': result}, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    print(f'Descoberta concluída: {len(result)} variáveis; confira {output}. Unidades ainda precisam de confirmação.')


def validate_value(value, variable):
    kind = variable['type']
    if kind == 'boolean':
        if type(value) is not bool:
            raise ValueError('Booleano inválido')
    elif kind == 'number':
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError('Número inválido')
        for bound, compare in [('min', lambda x, y: x < y), ('max', lambda x, y: x > y)]:
            if variable.get(bound) is not None and compare(value, variable[bound]):
                raise ValueError('Número fora da faixa configurada')
    elif kind == 'string':
        if not isinstance(value, str):
            raise ValueError('Texto inválido')
    else:
        raise ConfigError('Tipo de atributo desconhecido')
    return value


async def read_sample(config):
    from asyncua import ua
    variables = config.get('variables', [])
    if not variables:
        raise ConfigError('Mapeamento vazio: execute discover e confirme as variáveis reais antes de coletar')
    client = await opc_client(config)
    async with client:
        nodes = []
        for var in variables:
            namespace = await client.get_namespace_index(var.get('namespace_uri', config['opcua']['namespace_uri']))
            identifier = var['identifier']
            node_type = ua.NodeIdType.String if isinstance(identifier, str) else ua.NodeIdType.Numeric
            nodes.append(client.get_node(ua.NodeId(identifier, namespace, node_type)))
        # Timestamp de coleta compartilhado. Os SourceTimestamps são preservados no arquivo local.
        when = datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
        values = await client.read_attributes(nodes, ua.AttributeIds.Value)
        data, source_times = {}, {}
        for var, value in zip(variables, values):
            if not value.StatusCode.is_good():
                raise ValueError(f"Qualidade OPC UA inválida em {var['attribute']}")
            data[var['attribute']] = validate_value(value.Value.Value, var)
            source_times[var['attribute']] = value.SourceTimestamp.isoformat() if value.SourceTimestamp else None
    # Atributo de proveniência deve existir no dispositivo de teste.
    data['origem'] = 'real'
    return {'time': when, 'data': data}, source_times


class Outbox:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS samples (id TEXT PRIMARY KEY, app TEXT, device TEXT, payload TEXT, sources TEXT, sent INTEGER DEFAULT 0)')
        self.db.commit()

    def add(self, app, device, payload, sources=None):
        encoded = json.dumps(payload, sort_keys=True, allow_nan=False)
        key = hashlib.sha256((app + device + encoded).encode()).hexdigest()
        self.db.execute('INSERT OR IGNORE INTO samples(id,app,device,payload,sources) VALUES(?,?,?,?,?)',
                        (key, app, device, encoded, json.dumps(sources or {})))
        self.db.commit()
        return key

    def pending(self):
        return self.db.execute('SELECT id,app,device,payload FROM samples WHERE sent=0 ORDER BY rowid').fetchall()

    def mark_sent(self, key):
        self.db.execute('UPDATE samples SET sent=1 WHERE id=?', (key,))
        self.db.commit()

    def close(self):
        self.db.close()


def request_api(app, device, token, payload=None, timeout=10):
    if not app.isalnum() or not device.isalnum():
        raise ConfigError('Application ID e Device ID inválidos')
    url = f'https://api.app.wnology.io/applications/{app}/devices/{device}/state'
    if payload is None:
        url += '?limit=100&sortDirection=desc'
    body = json.dumps(payload, allow_nan=False).encode() if payload is not None else None
    request = Request(url, data=body, headers={'Authorization': 'Bearer ' + token,
                      'Content-Type': 'application/json', 'Accept': 'application/json'})
    try:
        with urlopen(request, timeout=timeout) as response:
            result = response.read()
            return json.loads(result) if result else {}
    except HTTPError as exc:
        if exc.code in (408, 425, 429) or exc.code >= 500:
            error = CommunicationError(f'API temporariamente indisponível: HTTP {exc.code}')
            try:
                error.retry_after = min(3600, max(0, float(exc.headers.get('Retry-After', '0'))))
            except ValueError:
                error.retry_after = 0
            raise error from None
        raise PermanentAPIError(f'API recusou a requisição: HTTP {exc.code}; confira token, escopo e atributos') from None
    except (URLError, TimeoutError, ConnectionError):
        raise CommunicationError('Falha de comunicação HTTPS; amostra permanece na fila') from None


def flush(outbox, token, timeout=10, sender=request_api, sleeper=time.sleep):
    sent = 0
    for key, app, device, encoded in outbox.pending():
        payload = json.loads(encoded)
        for attempt in range(5):
            try:
                sender(app, device, token, payload, timeout)
                outbox.mark_sent(key)
                sent += 1
                sleeper(1)  # Limita esta instância a no máximo um envio por segundo.
                break
            except CommunicationError as exc:
                if attempt == 4:
                    raise
                sleeper(max(min(60, 2 ** attempt), getattr(exc, 'retry_after', 0)))
    return sent


def write_history_csv(outbox, destination):
    records = outbox.db.execute('SELECT device,payload FROM samples ORDER BY rowid').fetchall()
    attributes = sorted({key for _, raw in records for key in json.loads(raw)['data']})
    target = local_path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=['ID', 'Timestamp'] + attributes)
        writer.writeheader()
        for device, raw in records:
            payload = json.loads(raw)
            when = datetime.fromisoformat(payload['time'].replace('Z', '+00:00'))
            values = {key: int(value) if type(value) is bool else value for key, value in payload['data'].items()}
            writer.writerow({'ID': device, 'Timestamp': int(when.timestamp() * 1000), **values})


def setup_secrets(config):
    target = ROOT / 'secrets.local.json'
    values = json.loads(target.read_text()) if target.exists() else {}
    names = [config['opcua']['username_env'], config['opcua']['password_env'], config['wegnology']['token_env']]
    for name in names:
        entry = getpass.getpass(f'{name} (entrada oculta; Enter mantém o valor atual): ')
        if entry:
            values[name] = entry
    target.write_text(json.dumps(values), encoding='utf-8')
    print('Configuração local salva e ignorada pelo Git. Proteja o acesso à sua conta do Windows.')


async def run(args, config):
    if args.command == 'discover':
        await discover(config, args.output)
    elif args.command in ('diagnose', 'collect'):
        token = secret(config['wegnology'], 'token_env') if args.send else None
        box = Outbox(ROOT / 'data' / 'outbox.sqlite')
        try:
            delay = 1
            while True:
                try:
                    if args.command == 'collect' and args.send and box.pending():
                        await asyncio.to_thread(flush, box, token, config.get('timeout_seconds', 10))
                    payload, sources = await read_sample(config)
                    print(json.dumps(payload, ensure_ascii=False))
                    if args.command == 'collect':
                        weg = config['wegnology']
                        box.add(weg['application_id'], weg['device_id'], payload, sources)
                        write_history_csv(box, 'data/telemetria.csv')
                        if args.send:
                            print(f'Envios confirmados: {await asyncio.to_thread(flush, box, token, config.get("timeout_seconds",10))}')
                    delay = 1
                except (ConfigError, PermanentAPIError, ValueError):
                    raise
                except Exception as exc:
                    print(f'Falha de comunicação OPC UA/API ({type(exc).__name__}); dados pendentes preservados.', file=sys.stderr)
                    if not args.continuous:
                        raise CommunicationError('Diagnóstico/leitura não concluído') from None
                    await asyncio.sleep(delay)
                    delay = min(60, delay * 2)
                    continue
                if not args.continuous:
                    break
                await asyncio.sleep(config.get('interval_seconds', 30))
        finally:
            box.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=str(ROOT / 'config.local.json'))
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('setup')
    discover_parser = sub.add_parser('discover')
    discover_parser.add_argument('--output', default='data/discovery.json')
    for name in ('diagnose', 'collect'):
        command = sub.add_parser(name)
        command.add_argument('--send', action='store_true')
        command.add_argument('--continuous', action='store_true')
    report = sub.add_parser('report')
    report.add_argument('--input', default='data/telemetria.csv')
    report.add_argument('--output', default='data/result.html')
    args = parser.parse_args()
    logging.getLogger('asyncua').setLevel(logging.CRITICAL)
    try:
        config = load_config(args.config)
        if args.command == 'setup':
            setup_secrets(config)
        elif args.command == 'report':
            from thaf_report import generate
            result = generate(local_path(args.input), local_path(args.output), config['report'], config['wegnology']['device_id'])
            print(f"Relatório gerado: {args.output}; {result['valid']} leituras válidas")
        else:
            asyncio.run(run(args, config))
    except KeyboardInterrupt:
        print('Encerrado; fila local preservada.')
    except Exception as exc:
        # Não imprimir repr/traceback de bibliotecas: pode conter URLs, headers ou credenciais.
        safe = isinstance(exc, (ConfigError, CommunicationError, PermanentAPIError, ValueError, FileNotFoundError))
        print(str(exc) if safe else f'Operação falhou ({type(exc).__name__}). Confira conexão, certificados e configuração.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
