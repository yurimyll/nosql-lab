"""CRUD e regras de negócio. Operações entre coleções usam transações."""

from datetime import datetime, timezone
from math import isfinite

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .conexao import obter_banco


def _banco(banco):
    return obter_banco() if banco is None else banco


def _id(valor):
    if not isinstance(valor, (str, ObjectId)) or not ObjectId.is_valid(valor):
        raise ValueError("ID inválido: use um ObjectId com 24 caracteres hexadecimais.")
    return ObjectId(valor)


def _numero(valor, minimo, maximo=None):
    if (type(valor) not in (int, float) or not isfinite(valor)
            or valor < minimo or (maximo is not None and valor > maximo)):
        raise ValueError(f"Número inválido: mínimo {minimo}" +
                         (f", máximo {maximo}." if maximo is not None else "."))


def buscar_cursos(categoria=None, preco_max=None, tag=None, *, banco=None):
    filtro = {}
    if categoria:
        filtro["categoria"] = categoria
    if preco_max is not None:
        _numero(preco_max, 0)
        filtro["preco"] = {"$lte": preco_max}
    if tag:
        filtro["tags"] = tag
    return list(_banco(banco).cursos.find(filtro, {"modulos": 0}).sort("titulo", 1))


def adicionar_modulo(curso_id, modulo, *, banco=None):
    if (not isinstance(modulo, dict) or type(modulo.get("ordem")) is not int
            or modulo["ordem"] < 1 or not isinstance(modulo.get("titulo"), str)
            or not modulo["titulo"].strip() or not isinstance(modulo.get("aulas"), list)
            or not all(isinstance(a, str) and a.strip() for a in modulo["aulas"])):
        raise ValueError("Módulo exige ordem inteira positiva, título e lista de aulas.")
    resultado = _banco(banco).cursos.update_one(
        {"_id": _id(curso_id), "modulos.ordem": {"$ne": modulo["ordem"]}},
        {"$push": {"modulos": {"$each": [modulo], "$sort": {"ordem": 1}}}},
    )
    if not resultado.matched_count:
        raise ValueError("Curso inexistente ou ordem de módulo já utilizada.")
    return resultado.modified_count


def atualizar_progresso(matricula_id, progresso, *, banco=None):
    _numero(progresso, 0, 100)
    atualizacao = {"$set": {"progresso": progresso, "concluida": progresso == 100}}
    if progresso < 100:
        atualizacao["$unset"] = {"avaliacao": ""}
    resultado = _banco(banco).matriculas.update_one(
        {"_id": _id(matricula_id)}, atualizacao
    )
    if not resultado.matched_count:
        raise ValueError("Matrícula não encontrada.")
    return resultado.modified_count


def matricular_aluno(aluno_id, curso_id, *, banco=None):
    banco = _banco(banco)
    aluno_id, curso_id = _id(aluno_id), _id(curso_id)
    matricula = {"_id": ObjectId(), "aluno_id": aluno_id, "curso_id": curso_id,
                 "data": datetime.now(timezone.utc), "progresso": 0, "concluida": False}

    def operacao(sessao):
        # Esta escrita também impede corrida com a remoção do mesmo aluno.
        aluno = banco.alunos.find_one_and_update(
            {"_id": aluno_id}, {"$inc": {"versao_matriculas": 1}}, session=sessao
        )
        if aluno is None:
            raise ValueError("Aluno não encontrado.")
        if banco.matriculas.find_one(
            {"aluno_id": aluno_id, "curso_id": curso_id}, session=sessao
        ):
            raise ValueError("Aluno já matriculado neste curso.")
        curso = banco.cursos.find_one_and_update(
            {"_id": curso_id, "vagas": {"$gt": 0}}, {"$inc": {"vagas": -1}},
            session=sessao, return_document=ReturnDocument.AFTER,
        )
        if curso is None:
            raise ValueError("Curso inexistente ou sem vagas.")
        banco.matriculas.insert_one(matricula.copy(), session=sessao)
        return matricula["_id"]

    try:
        with banco.client.start_session() as sessao:
            return sessao.with_transaction(operacao)
    except DuplicateKeyError as erro:
        raise ValueError("Aluno já matriculado neste curso.") from erro


def avaliar(matricula_id, nota, *, banco=None):
    if type(nota) is not int or not 1 <= nota <= 5:
        raise ValueError("A nota deve ser um número inteiro de 1 a 5.")
    resultado = _banco(banco).matriculas.update_one(
        {"_id": _id(matricula_id), "concluida": True, "progresso": 100},
        {"$set": {"avaliacao": nota}},
    )
    if not resultado.matched_count:
        raise ValueError("Matrícula inexistente ou ainda não concluída.")
    return resultado.modified_count


def remover_aluno(aluno_id, *, banco=None):
    banco = _banco(banco)
    aluno_id = _id(aluno_id)

    def operacao(sessao):
        if not banco.alunos.delete_one({"_id": aluno_id}, session=sessao).deleted_count:
            raise ValueError("Aluno não encontrado.")
        matriculas = list(banco.matriculas.find({"aluno_id": aluno_id}, session=sessao))
        for matricula in matriculas:
            banco.cursos.update_one(
                {"_id": matricula["curso_id"]}, {"$inc": {"vagas": 1}}, session=sessao
            )
        return banco.matriculas.delete_many({"aluno_id": aluno_id}, session=sessao).deleted_count

    with banco.client.start_session() as sessao:
        return sessao.with_transaction(operacao)
