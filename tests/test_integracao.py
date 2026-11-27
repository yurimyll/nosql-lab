"""Testes com MongoDB real; usam e removem somente bancos com nome aleatório."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest
from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, WriteError

from mongo_cursos.relatorios import (avaliacoes_por_curso, cursos_por_categoria,
                                    matriculas_por_curso)
from mongo_cursos.repositorio import (adicionar_modulo, atualizar_progresso, avaliar,
                                     buscar_cursos, matricular_aluno, remover_aluno)
from mongo_cursos.seed import gerar_dados, popular_banco
from mongo_cursos.validacao import demonstrar_preco_negativo, preparar_banco


@pytest.fixture
def banco():
    uri = os.getenv("MONGO_TEST_URI")
    if not uri:
        pytest.skip("Defina MONGO_TEST_URI para executar contra um replica set real.")
    cliente = MongoClient(uri, serverSelectionTimeoutMS=5000)
    nome = "aprenda_teste_" + uuid.uuid4().hex
    db = cliente[nome]
    try:
        cliente.admin.command("ping")
        assert cliente.admin.command("hello").get("setName"), "O teste exige replica set."
        preparar_banco(db)
        yield db
    finally:
        cliente.drop_database(nome)
        cliente.close()


def test_seed_idempotente_e_preserva_edicoes(banco):
    assert popular_banco(banco) == {"cursos": 30, "alunos": 10, "matriculas": 30}
    antes = {d["_id"]: d["vagas"] for d in banco.cursos.find()}
    matricula = banco.matriculas.find_one()
    atualizar_progresso(matricula["_id"], 45, banco=banco)
    assert popular_banco(banco) == {"cursos": 0, "alunos": 0, "matriculas": 0}
    assert len(banco.cursos.distinct("categoria")) == 5
    assert {d["_id"]: d["vagas"] for d in banco.cursos.find()} == antes
    assert banco.matriculas.find_one({"_id": matricula["_id"]})["progresso"] == 45
    assert banco.matriculas.count_documents({}) == 30
    assert banco.alunos.count_documents({}) == 10


def test_validacao_e_indices(banco):
    popular_banco(banco)
    assert "121" in demonstrar_preco_negativo(banco)
    assert banco.cursos.count_documents({}) == 30
    curso = banco.cursos.find_one()
    for alteracao in ({"preco": -1}, {"vagas": -1}, {"modulos": "errado"}):
        invalido = deepcopy(curso)
        invalido.update(_id=ObjectId(), **alteracao)
        with pytest.raises(WriteError) as erro:
            banco.cursos.insert_one(invalido)
        assert erro.value.code == 121
    incompleto = deepcopy(curso)
    incompleto["_id"] = ObjectId()
    del incompleto["titulo"]
    with pytest.raises(WriteError):
        banco.cursos.insert_one(incompleto)
    aluno = banco.alunos.find_one()
    aluno["_id"] = ObjectId()
    with pytest.raises(DuplicateKeyError):
        banco.alunos.insert_one(aluno)
    matricula = banco.matriculas.find_one()
    matricula["_id"] = ObjectId()
    with pytest.raises(DuplicateKeyError):
        banco.matriculas.insert_one(matricula)
    with pytest.raises(WriteError):
        banco.matriculas.update_one({"_id": banco.matriculas.find_one()["_id"]},
                                   {"$set": {"progresso": 101}})


def test_busca_e_modulos(banco):
    popular_banco(banco)
    cursos = buscar_cursos("Dados", 500, "python", banco=banco)
    assert len(cursos) == 1
    assert "modulos" not in cursos[0]
    assert buscar_cursos(preco_max=0, banco=banco) == []
    curso_id = cursos[0]["_id"]
    modulo = {"ordem": 20, "titulo": "Projeto final", "aulas": ["Entrega"]}
    assert adicionar_modulo(str(curso_id), modulo, banco=banco) == 1
    assert banco.cursos.find_one({"_id": curso_id})["modulos"][-1] == modulo
    with pytest.raises(ValueError):
        adicionar_modulo(curso_id, modulo, banco=banco)


def test_matricula_vagas_duplicacao_e_referencias(banco):
    popular_banco(banco)
    cursos, alunos, _ = gerar_dados()
    curso_id, aluno_id = cursos[0]["_id"], alunos[1]["_id"]
    vagas = banco.cursos.find_one({"_id": curso_id})["vagas"]
    nova = matricular_aluno(str(aluno_id), str(curso_id), banco=banco)
    assert banco.matriculas.find_one({"_id": nova})["progresso"] == 0
    assert banco.cursos.find_one({"_id": curso_id})["vagas"] == vagas - 1
    with pytest.raises(ValueError):
        matricular_aluno(aluno_id, curso_id, banco=banco)
    assert banco.cursos.find_one({"_id": curso_id})["vagas"] == vagas - 1
    with pytest.raises(ValueError):
        matricular_aluno(ObjectId(), curso_id, banco=banco)
    assert banco.cursos.find_one({"_id": curso_id})["vagas"] == vagas - 1
    banco.cursos.update_one({"_id": curso_id}, {"$set": {"vagas": 0}})
    with pytest.raises(ValueError):
        matricular_aluno(alunos[2]["_id"], curso_id, banco=banco)
    assert banco.matriculas.count_documents({"curso_id": curso_id}) == 2


def test_progresso_avaliacao_e_regressao(banco):
    popular_banco(banco)
    matricula = banco.matriculas.find_one({"concluida": False})
    mid = matricula["_id"]
    with pytest.raises(ValueError):
        avaliar(mid, 5, banco=banco)
    for invalido in (-1, 101, float("nan"), True):
        with pytest.raises(ValueError):
            atualizar_progresso(mid, invalido, banco=banco)
    atualizar_progresso(mid, 100, banco=banco)
    assert banco.matriculas.find_one({"_id": mid})["concluida"] is True
    for nota in (0, 6, 2.5, True):
        with pytest.raises(ValueError):
            avaliar(mid, nota, banco=banco)
    avaliar(mid, 5, banco=banco)
    assert banco.matriculas.find_one({"_id": mid})["avaliacao"] == 5
    atualizar_progresso(mid, 20, banco=banco)
    alterada = banco.matriculas.find_one({"_id": mid})
    assert alterada["concluida"] is False and "avaliacao" not in alterada


def test_remocao_em_cascata_devolve_vagas(banco):
    popular_banco(banco)
    aluno_id = banco.alunos.find_one()["_id"]
    matriculas = list(banco.matriculas.find({"aluno_id": aluno_id}))
    vagas = {m["curso_id"]: banco.cursos.find_one({"_id": m["curso_id"]})["vagas"]
             for m in matriculas}
    assert remover_aluno(aluno_id, banco=banco) == len(matriculas)
    assert banco.alunos.find_one({"_id": aluno_id}) is None
    assert banco.matriculas.count_documents({"aluno_id": aluno_id}) == 0
    for cid, quantidade in vagas.items():
        assert banco.cursos.find_one({"_id": cid})["vagas"] == quantidade + 1


def test_relatorios_com_e_sem_matriculas(banco):
    popular_banco(banco)
    categorias = cursos_por_categoria(banco=banco)
    assert len(categorias) == 5 and all(c["quantidade"] == 6 for c in categorias)
    matriculas = matriculas_por_curso(banco=banco)
    assert sum(c["matriculas"] for c in matriculas) == 30
    assert sum(c["concluidas"] for c in matriculas) == 10
    avaliacoes = avaliacoes_por_curso(banco=banco)
    assert sum(c["avaliacoes"] for c in avaliacoes) == 10
    for curso in avaliacoes:
        assert (1 <= curso["media_avaliacoes"] <= 5) if curso["avaliacoes"] else curso["media_avaliacoes"] is None
    sem_matriculas = deepcopy(banco.cursos.find_one())
    sem_matriculas["_id"] = ObjectId()
    banco.cursos.insert_one(sem_matriculas)
    sem = next(c for c in matriculas_por_curso(banco=banco) if c["curso_id"] == sem_matriculas["_id"])
    assert sem["matriculas"] == 0 and sem["progresso_medio"] == 0
    sem = next(c for c in avaliacoes_por_curso(banco=banco) if c["curso_id"] == sem_matriculas["_id"])
    assert sem["avaliacoes"] == 0 and sem["media_avaliacoes"] is None


def test_concorrencia_ultima_vaga(banco):
    popular_banco(banco)
    cursos, alunos, _ = gerar_dados()
    cid = cursos[0]["_id"]
    banco.cursos.update_one({"_id": cid}, {"$set": {"vagas": 1}})

    def tentar(aluno):
        try:
            matricular_aluno(aluno["_id"], cid, banco=banco)
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=4) as executor:
        resultados = list(executor.map(tentar, alunos[1:5]))
    assert resultados.count(True) == 1
    assert banco.cursos.find_one({"_id": cid})["vagas"] == 0
    assert banco.matriculas.count_documents({"curso_id": cid}) == 2
