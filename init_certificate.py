"""Gera certificado exclusivo desta máquina. Não altera a confiança do servidor."""
import argparse
import asyncio
from pathlib import Path
import socket
from asyncua.crypto.cert_gen import setup_self_signed_certificate
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.x509.oid import ExtendedKeyUsageOID

async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uri', default='urn:thaf:python:collector')
    args=parser.parse_args()
    directory=Path(__file__).resolve().parent/'certs'
    directory.mkdir(exist_ok=True)
    await setup_self_signed_certificate(directory/'client.pem',directory/'client.der',args.uri,
        socket.gethostname(),[ExtendedKeyUsageOID.CLIENT_AUTH],{'commonName':'THAF Python Collector'})
    certificate=x509.load_der_x509_certificate((directory/'client.der').read_bytes())
    print('Certificado público:',directory/'client.der')
    print('SHA-256:',certificate.fingerprint(hashes.SHA256()).hex())
    print('Confie neste certificado no CODESYS. Obtenha o certificado público do servidor no CODESYS e salve como certs/server.der.')

if __name__=='__main__': asyncio.run(main())
