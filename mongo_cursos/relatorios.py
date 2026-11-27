"""Três relatórios implementados com pipelines de agregação."""

from .conexao import obter_banco


def cursos_por_categoria(*, banco=None):
    banco = obter_banco() if banco is None else banco
    return list(banco.cursos.aggregate([
        {"$group": {"_id": "$categoria", "quantidade": {"$sum": 1},
                     "preco_medio": {"$avg": "$preco"}, "vagas_disponiveis": {"$sum": "$vagas"}}},
        {"$project": {"_id": 0, "categoria": "$_id", "quantidade": 1,
                       "preco_medio": {"$round": ["$preco_medio", 2]}, "vagas_disponiveis": 1}},
        {"$sort": {"categoria": 1}},
    ]))


def _por_curso(banco, campos, ordenacao):
    return list(banco.cursos.aggregate([
        {"$lookup": {"from": "matriculas", "let": {"curso": "$_id"}, "pipeline": [
            {"$match": {"$expr": {"$eq": ["$curso_id", "$$curso"]}}},
            {"$group": {"_id": None, **campos}},
        ], "as": "resumo"}},
        {"$set": {"resumo": {"$arrayElemAt": ["$resumo", 0]}}},
        {"$project": {"_id": 0, "curso_id": "$_id", "titulo": 1,
                       **{campo: {"$ifNull": [f"$resumo.{campo}", 0]}
                          for campo in campos if campo != "media_avaliacoes"},
                       **({"media_avaliacoes": {"$round": ["$resumo.media_avaliacoes", 2]}}
                          if "media_avaliacoes" in campos else {})}},
        {"$sort": ordenacao},
    ]))


def matriculas_por_curso(*, banco=None):
    banco = obter_banco() if banco is None else banco
    return _por_curso(banco, {
        "matriculas": {"$sum": 1},
        "concluidas": {"$sum": {"$cond": ["$concluida", 1, 0]}},
        "progresso_medio": {"$avg": "$progresso"},
    }, {"matriculas": -1, "titulo": 1})


def avaliacoes_por_curso(*, banco=None):
    banco = obter_banco() if banco is None else banco
    return _por_curso(banco, {
        "avaliacoes": {"$sum": {"$cond": [{"$isNumber": "$avaliacao"}, 1, 0]}},
        "media_avaliacoes": {"$avg": "$avaliacao"},
    }, {"media_avaliacoes": -1, "avaliacoes": -1, "titulo": 1})
