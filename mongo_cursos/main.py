"""Execute com python -m mongo_cursos.main a partir da raiz do projeto."""

import json

from pymongo.errors import PyMongoError

from .conexao import fechar_conexao, obter_banco
from .relatorios import avaliacoes_por_curso, cursos_por_categoria, matriculas_por_curso
from .repositorio import (adicionar_modulo, atualizar_progresso, avaliar, buscar_cursos,
                          matricular_aluno, remover_aluno)
from .validacao import demonstrar_preco_negativo, preparar_banco


def exibir(documentos):
    print(json.dumps(documentos, ensure_ascii=False, indent=2, default=str))


def main():
    try:
        banco = obter_banco()
        preparar_banco(banco)
        while True:
            print("""\nAPRENDA+ | Catálogo de cursos
1 - Buscar cursos                 2 - Listar alunos
3 - Listar matrículas             4 - Matricular aluno
5 - Atualizar progresso           6 - Avaliar curso
7 - Relatório por categoria       8 - Relatório de matrículas
9 - Relatório de avaliações      10 - Adicionar módulo
11 - Remover aluno               12 - Demonstrar preço negativo
0 - Sair""")
            try:
                opcao = input("Opção: ").strip()
                if opcao == "0":
                    break
                if opcao == "1":
                    categoria = input("Categoria (Enter = todas): ").strip() or None
                    preco = input("Preço máximo (Enter = sem limite): ").strip()
                    tag = input("Tag (Enter = todas): ").strip() or None
                    exibir(buscar_cursos(categoria, float(preco.replace(",", ".")) if preco else None, tag))
                elif opcao == "2":
                    exibir(list(banco.alunos.find({}, {"versao_matriculas": 0}).sort("nome", 1)))
                elif opcao == "3":
                    exibir(list(banco.matriculas.find().sort("data", 1)))
                elif opcao == "4":
                    aluno_id = input("ID do aluno: ").strip()
                    curso_id = input("ID do curso: ").strip()
                    print("Matrícula criada:", matricular_aluno(aluno_id, curso_id))
                elif opcao == "5":
                    matricula_id = input("ID da matrícula: ").strip()
                    progresso = float(input("Progresso (0 a 100): ").replace(",", "."))
                    atualizar_progresso(matricula_id, progresso)
                    print("Progresso atualizado.")
                elif opcao == "6":
                    matricula_id = input("ID da matrícula: ").strip()
                    avaliar(matricula_id, int(input("Nota (1 a 5): ")))
                    print("Avaliação registrada.")
                elif opcao in ("7", "8", "9"):
                    exibir({"7": cursos_por_categoria, "8": matriculas_por_curso,
                            "9": avaliacoes_por_curso}[opcao]())
                elif opcao == "10":
                    curso_id = input("ID do curso: ").strip()
                    ordem = int(input("Ordem: "))
                    titulo = input("Título: ").strip()
                    aulas = [a.strip() for a in input("Aulas separadas por ponto e vírgula: ").split(";")
                             if a.strip()]
                    adicionar_modulo(curso_id, {"ordem": ordem, "titulo": titulo, "aulas": aulas})
                    print("Módulo adicionado.")
                elif opcao == "11":
                    aluno_id = input("ID do aluno a remover: ").strip()
                    if input("Excluir aluno e suas matrículas? Digite SIM: ").strip() == "SIM":
                        print("Aluno removido. Matrículas removidas:", remover_aluno(aluno_id))
                elif opcao == "12":
                    print(demonstrar_preco_negativo())
                else:
                    print("Opção inválida.")
            except (ValueError, PyMongoError) as erro:
                print("Não foi possível concluir:", erro)
    except (ValueError, PyMongoError) as erro:
        print("Falha ao conectar/preparar o banco:", erro)
        print("Confira o .env e inicie o MongoDB em replica set (veja README).")
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nEncerrando.")
    finally:
        fechar_conexao()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
