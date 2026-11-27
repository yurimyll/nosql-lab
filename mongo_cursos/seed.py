"""Carga sintética reproduzível e idempotente; não apaga nem sobrescreve dados."""

import hashlib
import random
from datetime import datetime, timedelta, timezone

from bson import ObjectId

from .conexao import fechar_conexao, obter_banco
from .validacao import demonstrar_preco_negativo, preparar_banco


def _id_estavel(chave):
    return ObjectId(hashlib.sha256(chave.encode()).hexdigest()[:24])


def gerar_dados():
    rng = random.Random(42)
    catalogo = {
        "Dados": ["Python para Análise de Dados", "SQL Essencial", "Power BI",
                  "Estatística Aplicada", "Machine Learning", "Excel para Dados"],
        "Programação": ["Lógica de Programação", "Java Essencial", "APIs com Python",
                        "JavaScript Moderno", "Desenvolvimento Web", "Git e GitHub"],
        "Design": ["Design Gráfico", "UX Research", "UI Design", "Figma Essencial",
                   "Tipografia", "Identidade Visual"],
        "Negócios": ["Empreendedorismo", "Gestão de Projetos", "Finanças Pessoais",
                     "Marketing Digital", "Vendas Consultivas", "Liderança"],
        "Idiomas": ["Inglês Básico", "Espanhol Básico", "Francês Básico",
                    "Inglês para Viagens", "Conversação em Espanhol", "Italiano Básico"],
    }
    nomes = ["Ana Lima", "Bruno Souza", "Carla Reis", "Diego Alves", "Elisa Costa",
             "Felipe Santos", "Gabriela Dias", "Hugo Ribeiro", "Isabela Melo", "João Rocha"]
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    cursos = []
    for categoria, titulos in catalogo.items():
        for titulo in titulos:
            numero = len(cursos)
            instrutor = numero % 5
            curso = {
                "_id": _id_estavel(f"curso:{numero}"), "titulo": titulo,
                "categoria": categoria, "carga_horaria": rng.choice([12, 20, 30, 40, 60]),
                "preco": round(rng.uniform(49, 499), 2), "vagas": rng.randint(10, 40),
                "tags": [categoria.lower(), rng.choice(["iniciante", "intermediario"])],
                "instrutor": {"nome": nomes[instrutor],
                              "email": f"instrutor{instrutor+1}@aprendamais.example"},
                "modulos": [{"ordem": ordem, "titulo": f"Módulo {ordem} de {titulo}",
                             "aulas": [f"Conceitos - parte {ordem}", f"Prática - parte {ordem}"]}
                            for ordem in range(1, rng.randint(3, 6) + 1)],
            }
            if numero == 0:
                curso["tags"] += ["python", "pandas"]
            # Campos opcionais mostram a flexibilidade do modelo de documentos.
            if numero % 2 == 0:
                curso["certificado"] = True
            if numero % 3 == 0:
                curso["pre_requisitos"] = ["Conhecimentos básicos de informática"]
            cursos.append(curso)
    alunos = [{"_id": _id_estavel(f"aluno:{i}"), "nome": nome,
               "email": f"aluno{i+1}@email.example", "data_cadastro": base + timedelta(days=i)}
              for i, nome in enumerate(nomes)]
    matriculas = []
    for i, curso in enumerate(cursos):
        progresso = 100 if i % 3 == 0 else rng.choice([0, 20, 40, 60, 80])
        matricula = {
            "_id": _id_estavel(f"matricula:{i}"), "aluno_id": alunos[i % 10]["_id"],
            "curso_id": curso["_id"], "data": base + timedelta(days=20+i),
            "progresso": progresso, "concluida": progresso == 100,
        }
        if progresso == 100:
            matricula["avaliacao"] = rng.randint(1, 5)
        matriculas.append(matricula)
    return cursos, alunos, matriculas


def popular_banco(banco=None):
    banco = obter_banco() if banco is None else banco
    preparar_banco(banco)

    def operacao(sessao):
        cursos, alunos, matriculas = gerar_dados()
        inseridos = {}
        for nome, documentos in [("cursos", cursos), ("alunos", alunos)]:
            existentes = {d["_id"] for d in banco[nome].find(
                {"_id": {"$in": [d["_id"] for d in documentos]}}, {"_id": 1}, session=sessao
            )}
            novos = [d for d in documentos if d["_id"] not in existentes]
            if novos:
                banco[nome].insert_many(novos, session=sessao)
            inseridos[nome] = len(novos)
        novas_matriculas = []
        for matricula in matriculas:
            # O par, além do ID estável, evita conflito com matrícula feita pelo menu.
            if banco.matriculas.find_one(
                {"aluno_id": matricula["aluno_id"], "curso_id": matricula["curso_id"]},
                session=sessao,
            ):
                continue
            aluno = banco.alunos.update_one(
                {"_id": matricula["aluno_id"]}, {"$inc": {"versao_matriculas": 1}}, session=sessao
            )
            curso = banco.cursos.update_one(
                {"_id": matricula["curso_id"], "vagas": {"$gt": 0}},
                {"$inc": {"vagas": -1}}, session=sessao,
            )
            if not aluno.matched_count or not curso.matched_count:
                raise ValueError("Não foi possível reservar vaga para a carga inicial.")
            novas_matriculas.append(matricula)
        if novas_matriculas:
            banco.matriculas.insert_many(novas_matriculas, session=sessao)
        inseridos["matriculas"] = len(novas_matriculas)
        return inseridos

    with banco.client.start_session() as sessao:
        return sessao.with_transaction(operacao)


if __name__ == "__main__":
    try:
        print("Novos documentos:", popular_banco())
        print(demonstrar_preco_negativo())
    finally:
        fechar_conexao()
