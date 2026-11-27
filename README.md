# Aprenda+ - Catálogo de cursos

Atividade de MongoDB desenvolvida em Python, com cadastro de cursos, alunos e matrículas.

## Como executar

É necessário ter Python 3.10 ou superior e MongoDB Atlas ou Docker com Docker Compose. O banco precisa funcionar como **replica set**, pois o projeto utiliza transações.

### 1. Baixar o projeto e instalar as dependências

```bash
git clone https://github.com/yurimyll/nosql-lab.git
cd nosql-lab
python -m venv .venv
```

Ative o ambiente conforme seu sistema:

```bash
# Linux ou macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Depois instale as dependências:

```bash
python -m pip install -r requirements.txt
```

### 2. Configurar o banco

Copie o arquivo `.env.example` para um novo arquivo chamado `.env`. Para usar o MongoDB local, mantenha:

```dotenv
MONGO_URI=mongodb://localhost:27017/?replicaSet=rs0&directConnection=true
MONGO_DB=aprenda_mais
```

Com o Docker iniciado, execute:

```bash
docker compose up -d --wait
```

Esse comando inicia o MongoDB e configura o replica set automaticamente. Para parar o banco preservando os dados, use `docker compose down`.

Se preferir o **MongoDB Atlas**, crie um cluster e um usuário com permissão `readWrite`, libere seu IP e coloque a URI de conexão em `MONGO_URI`. Mantenha `MONGO_DB=aprenda_mais`. Nesse caso, não é necessário executar o Docker.

### 3. Carregar os dados e abrir o menu

```bash
python -m mongo_cursos.seed
python -m mongo_cursos.seed
python -m mongo_cursos.main
```

Em um banco vazio, a primeira carga insere **30 cursos em 5 categorias, 10 alunos e 30 matrículas**. A segunda não insere novos documentos, demonstrando que a carga é idempotente. Os dados são fictícios, gerados com `random` e inseridos com `insert_many`.

O menu permite buscar cursos, listar alunos e matrículas, matricular aluno, atualizar progresso, avaliar, adicionar módulos, remover aluno e consultar os três relatórios. Os IDs necessários aparecem nas listagens. A busca aceita, por exemplo, categoria `Dados` e tag `python`.

## Modelagem e justificativas

O projeto utiliza três coleções:

- **`cursos`:** título, categoria, carga horária, preço, vagas disponíveis, tags, instrutor e módulos ordenados. O instrutor fica embutido porque seus dados são pequenos e aparecem junto do curso. Os módulos, com título e aulas, também ficam embutidos porque pertencem ao curso e normalmente são consultados na mesma leitura. Isso evita consultas adicionais para exibir a página do curso.
- **`alunos`:** nome, e-mail único e data de cadastro. Ficam em coleção própria porque um aluno pode participar de vários cursos, evitando repetir seus dados em cada matrícula.
- **`matriculas`:** referências `aluno_id` e `curso_id`, data, progresso, situação de conclusão e avaliação. Ficam separadas porque representam uma relação muitos-para-muitos, crescem ao longo do tempo e são atualizadas independentemente dos cursos. As referências usam `ObjectId`.

O MongoDB limita cada documento a **16 MiB**, geralmente citado como 16 MB. Por isso, o curso embute apenas informações de tamanho controlado. Caso os módulos cresçam demais, devem ser separados em outra coleção. Arquivos grandes, como vídeos, devem ser armazenados fora do documento, mantendo apenas seus links.

### Em que situação embutir as matrículas dentro do documento do curso seria um erro de modelagem?

Quando o curso tiver muitas matrículas e essa quantidade puder crescer sem limite. O documento pode ultrapassar 16 MiB, concentrar muitas atualizações de progresso e carregar dados desnecessários ao exibir o curso. Também fica mais difícil consultar todas as matrículas de um aluno. Uma coleção separada permite consultar e atualizar as matrículas sem carregar o documento inteiro do curso.

## Funcionalidades solicitadas

| Arquivo | Implementação |
| --- | --- |
| `conexao.py` | Função `obter_banco()` que lê `MONGO_URI` e `MONGO_DB` e utiliza `MongoClient`. |
| `validacao.py` | Validação dos dados no MongoDB e criação dos índices únicos. |
| `seed.py` | Carga inicial com `random`, `insert_many` e execução sem duplicar dados. |
| `repositorio.py` | Busca, inclusão de módulo, atualização de progresso, remoção de aluno, matrícula e avaliação. |
| `main.py` | Menu de terminal para demonstrar as operações. |
| `relatorios.py` | Três relatórios feitos com agregações. |

No CRUD:

- `buscar_cursos(categoria=None, preco_max=None, tag=None)` combina filtros opcionais e usa uma projeção que não retorna os módulos.
- `adicionar_modulo(curso_id, modulo)` utiliza `$push` e mantém os módulos ordenados.
- `atualizar_progresso(matricula_id, progresso)` utiliza `$set` e marca `concluida: true` ao chegar a 100.
- `remover_aluno(aluno_id)` remove o aluno e suas matrículas e devolve as vagas dos cursos.

## Validação e regras de negócio

A coleção `cursos` exige `titulo`, `categoria`, `preco >= 0`, `vagas >= 0` e `modulos` como array, além da estrutura dos demais campos do curso.

O e-mail do aluno tem índice único. Outro índice único no par `(aluno_id, curso_id)` impede matrícula duplicada. A matrícula só é aceita se o aluno e o curso existirem e houver vaga disponível. A reserva da vaga e a criação da matrícula ocorrem na mesma transação.

O progresso deve ficar entre 0 e 100. A avaliação deve ser uma nota inteira de 1 a 5 e só pode ser registrada após a conclusão. Se o progresso voltar para menos de 100, a matrícula deixa de estar concluída e a avaliação é removida.

### Demonstração de preço negativo rejeitado

Depois da carga inicial, execute:

```bash
python -m mongo_cursos.validacao
```

O script tenta inserir um curso com preço negativo e confirma a rejeição pelo servidor:

```text
OK: preço negativo rejeitado pelo MongoDB (código 121).
```

Essa demonstração também acontece ao executar `seed.py` e está disponível no menu.

## Relatórios

Como o enunciado não define quais são os três relatórios, foram implementados:

1. **Cursos por categoria:** quantidade, preço médio e vagas disponíveis.
2. **Matrículas por curso:** total de matrículas, conclusões e progresso médio.
3. **Avaliações por curso:** quantidade de avaliações e média das notas.

Os relatórios podem ser exibidos pelas opções 7, 8 e 9 do menu. Cursos sem avaliação aparecem com média `null`.

## Referência

[Documentação do MongoDB e PyMongo](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/).
