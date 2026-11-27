"""Validadores do servidor e índices, inclusive para escritas fora do Python."""

from copy import deepcopy

from bson import ObjectId
from pymongo.errors import WriteError

from .conexao import fechar_conexao, obter_banco


TEXTO = {"bsonType": "string", "minLength": 1}
NUMERO = ["int", "long", "double", "decimal"]
MODULO = {
    "bsonType": "object",
    "required": ["ordem", "titulo", "aulas"],
    "properties": {
        "ordem": {"bsonType": "int", "minimum": 1},
        "titulo": TEXTO,
        "aulas": {"bsonType": "array", "items": TEXTO},
    },
}
CURSO = {
    "bsonType": "object",
    "required": ["titulo", "categoria", "carga_horaria", "preco", "vagas",
                 "tags", "instrutor", "modulos"],
    "properties": {
        "titulo": TEXTO,
        "categoria": TEXTO,
        "carga_horaria": {"bsonType": NUMERO, "minimum": 1},
        "preco": {"bsonType": NUMERO, "minimum": 0},
        "vagas": {"bsonType": "int", "minimum": 0},
        "tags": {"bsonType": "array", "items": TEXTO},
        "instrutor": {
            "bsonType": "object", "required": ["nome", "email"],
            "properties": {"nome": TEXTO, "email": TEXTO},
        },
        "modulos": {"bsonType": "array", "items": MODULO},
    },
}
ALUNO = {
    "bsonType": "object",
    "required": ["nome", "email", "data_cadastro"],
    "properties": {
        "nome": TEXTO, "email": TEXTO,
        "data_cadastro": {"bsonType": "date"},
    },
}
MATRICULA = {
    "bsonType": "object",
    "required": ["aluno_id", "curso_id", "data", "progresso", "concluida"],
    "properties": {
        "aluno_id": {"bsonType": "objectId"},
        "curso_id": {"bsonType": "objectId"},
        "data": {"bsonType": "date"},
        "progresso": {"bsonType": NUMERO, "minimum": 0, "maximum": 100},
        "concluida": {"bsonType": "bool"},
        "avaliacao": {"bsonType": "int", "minimum": 1, "maximum": 5},
    },
}


def preparar_banco(banco=None):
    banco = obter_banco() if banco is None else banco
    validadores = {
        "cursos": {"$jsonSchema": CURSO},
        "alunos": {"$jsonSchema": ALUNO},
        "matriculas": {"$and": [
            {"$jsonSchema": MATRICULA},
            {"$or": [
                {"progresso": 100, "concluida": True},
                {"progresso": {"$lt": 100}, "concluida": False,
                 "avaliacao": {"$exists": False}},
            ]},
        ]},
    }
    existentes = banco.list_collection_names()
    for nome, validador in validadores.items():
        opcoes = dict(validator=validador, validationLevel="strict", validationAction="error")
        if nome in existentes:
            banco.command("collMod", nome, **opcoes)
        else:
            banco.create_collection(nome, **opcoes)
    banco.alunos.create_index("email", unique=True, name="email_unico")
    banco.matriculas.create_index(
        [("aluno_id", 1), ("curso_id", 1)], unique=True, name="aluno_curso_unico"
    )
    banco.matriculas.create_index("curso_id")
    banco.cursos.create_index([("categoria", 1), ("preco", 1)])
    banco.cursos.create_index("tags")


def demonstrar_preco_negativo(banco=None):
    banco = obter_banco() if banco is None else banco
    curso = banco.cursos.find_one()
    if curso is None:
        raise ValueError("Execute a carga inicial antes da demonstração.")
    invalido = deepcopy(curso)
    invalido.update(_id=ObjectId(), preco=-10.0)
    try:
        banco.cursos.insert_one(invalido)
    except WriteError as erro:
        if erro.code != 121:
            raise
        return "OK: preço negativo rejeitado pelo MongoDB (código 121)."
    banco.cursos.delete_one({"_id": invalido["_id"]})
    raise AssertionError("O banco aceitou preço negativo; confira o validador.")


if __name__ == "__main__":
    try:
        preparar_banco()
        print(demonstrar_preco_negativo())
    finally:
        fechar_conexao()
