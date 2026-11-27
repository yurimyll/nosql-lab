"""Uma conexão compartilhada, configurada por variáveis de ambiente."""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient


@lru_cache(maxsize=1)
def obter_banco():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    uri = os.getenv("MONGO_URI")
    nome = os.getenv("MONGO_DB")
    if not uri or not nome:
        raise ValueError("Defina MONGO_URI e MONGO_DB no ambiente ou no arquivo .env.")
    cliente = MongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    try:
        cliente.admin.command("ping")
    except Exception:
        cliente.close()
        raise
    return cliente[nome]


def fechar_conexao():
    if obter_banco.cache_info().currsize:
        obter_banco().client.close()
        obter_banco.cache_clear()
