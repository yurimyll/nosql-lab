# Aprenda+ | Catálogo de cursos com MongoDB

Projeto da atividade de MongoDB. O pacote `mongo_cursos` implementa conexão,
modelagem, validação, carga inicial, CRUD, matrícula, avaliação, relatórios e menu.
Os nomes e e-mails da carga são fictícios.

## 1. Como executar

Requisitos: Python 3.10 ou superior; MongoDB com suporte a transações
(replica set, como o MongoDB Atlas ou o ambiente Docker abaixo).
Execute os comandos na pasta `nosql-lab`, onde está este README.

```bash
python -m venv .venv
```

Ative o ambiente:

```bash
# Linux/macOS
source .venv/bin/activate

# Windows PowerShell (alternativa ao comando acima)
.venv\Scripts\Activate.ps1
```

Instale e configure:

```bash
python -m pip install -r requirements.txt
```

Copie `.env.example` para `.env` e ajuste `MONGO_URI` e `MONGO_DB`.
No Linux/macOS: `cp .env.example .env`. No PowerShell:
`Copy-Item .env.example .env`. Variáveis já definidas no ambiente têm prioridade.
O arquivo `.env` é ignorado pelo Git.

### Opção A: MongoDB local com Docker

Com Docker e Docker Compose instalados e iniciados:

```bash
docker compose up -d --wait
```

O healthcheck inicia automaticamente o replica set `rs0` e aguarda o primário.
O MongoDB fica disponível apenas em `127.0.0.1:27017`; os dados persistem em volume.
Use os valores de `.env.example`:

```dotenv
MONGO_URI=mongodb://localhost:27017/?replicaSet=rs0&directConnection=true
MONGO_DB=aprenda_mais
```

Para parar preservando os dados: `docker compose down`.
O ambiente local é destinado à demonstração acadêmica.

### Opção B: MongoDB Atlas

Crie um cluster, um usuário de banco com permissão `readWrite` no banco do projeto
e permita o seu IP na configuração de rede. Copie a URI de conexão Python para
`MONGO_URI` e defina `MONGO_DB=aprenda_mais`. Substitua usuário e senha pelos seus
valores, usando percent-encoding se a senha contiver caracteres especiais.
O Atlas já fornece a topologia necessária para as transações.

### Carga e demonstração

```bash
python -m mongo_cursos.seed
python -m mongo_cursos.seed
python -m mongo_cursos.main
```

Em banco vazio, a primeira carga imprime:

```text
Novos documentos: {'cursos': 30, 'alunos': 10, 'matriculas': 30}
OK: preço negativo rejeitado pelo MongoDB (código 121).
```

A segunda imprime zero novos documentos em todas as coleções. A carga não apaga
dados existentes nem sobrescreve progresso, notas, módulos, preços ou vagas já
alterados. Use um banco vazio para reproduzir exatamente as quantidades iniciais.
Se houver dados manuais conflitantes com os e-mails ou IDs da carga, a transação
é abortada e o erro deve ser corrigido antes de repetir a execução.

Para demonstrar separadamente a rejeição do preço negativo:

```bash
python -m mongo_cursos.validacao
```

Um curso válido é copiado com novo `_id` e `preco=-10.0`. O MongoDB deve rejeitar
o `insert_one` com código **121**, sem criar documento. Outros erros são propagados
para não serem confundidos com rejeição por validação.

## 2. Estrutura

```text
nosql-lab/
  mongo_cursos/
    __init__.py
    conexao.py       # obter_banco(), MONGO_URI, MONGO_DB, MongoClient
    validacao.py     # $jsonSchema, índices, demonstração de rejeição
    seed.py          # random, insert_many e idempotência
    repositorio.py   # CRUD, matrícula, avaliação e transações
    relatorios.py    # três pipelines de agregação
    main.py          # menu de terminal
  tests/
    test_integracao.py
  .env.example
  .gitignore
  compose.yaml
  pytest.ini
  requirements.txt
  requirements-dev.txt
  README.md
```

## 3. Modelagem: embutir ou referenciar

### Coleção `cursos`

Cada documento tem `titulo`, `categoria`, `carga_horaria`, `preco`, `vagas`, `tags`,
`instrutor` e `modulos`. A carga também mostra atributos opcionais como
`certificado` e `pre_requisitos`.

O **instrutor fica embutido**, conforme o enunciado: nome e e-mail são pequenos e
normalmente aparecem junto do curso. A leitura da página obtém essas informações
sem consultar outra coleção. A contrapartida é repetir o instrutor em vários
cursos: uma alteração global de e-mail exigiria atualizar as cópias. Em um sistema
com perfil de instrutor independente e alterações frequentes, uma referência
seria uma alternativa a avaliar.

Os **módulos ficam embutidos** porque pertencem ao curso, têm quantidade limitada
no cenário e são lidos junto com sua estrutura. Cada módulo possui `ordem`,
`titulo` e um array `aulas`. O array é criado em ordem crescente; o CRUD acrescenta
módulos com `$push`, `$each` e `$sort` e impede repetir a mesma ordem. Assim, o curso
é obtido com uma leitura e uma alteração de módulo ocorre atomicamente no documento.

O documento BSON deve permanecer abaixo de **16 MiB** (limite usualmente chamado
de 16 MB). Vídeos, PDFs e outros arquivos grandes devem ficar em armazenamento
de arquivos; no documento caberiam seus links. Se a quantidade de módulos/aulas
crescesse sem limite ou seus conteúdos se tornassem grandes, seria necessário
separá-los em outra coleção e paginar as leituras. A validação permite atributos
extras, mas exige e tipa os campos essenciais.

`vagas` representa **vagas ainda disponíveis**, não a capacidade total. Cada
matrícula reduz esse valor em 1; a exclusão da matrícula durante a remoção de um
aluno devolve a vaga. A conclusão, isoladamente, não libera uma vaga nesta regra.
O preço usa número com duas casas na carga acadêmica; um sistema financeiro real
pode preferir `Decimal128` ou centavos inteiros para cálculos monetários exatos.

### Coleção `alunos`

Contém `nome`, `email` e `data_cadastro` (data BSON em UTC). O aluno é uma entidade
independente, compartilhada por várias matrículas. Referenciá-lo evita copiar seu
perfil em cada curso. Um índice único em `email` impede duplicatas. Os e-mails da
carga já são minúsculos; o índice usa igualdade exata, sem normalização automática.
`versao_matriculas` é um contador interno usado para coordenar transações
concorrentes de matrícula e remoção do mesmo aluno.

### Coleção `matriculas`

Cada documento referencia `aluno_id` e `curso_id` como `ObjectId` e registra `data`,
`progresso`, `concluida` e, após avaliação, `avaliacao`. A matrícula representa uma
relação muitos-para-muitos com dados próprios e evolução independente. Mantê-la
separada permite buscar o histórico de um aluno e gerar relatórios sem carregar
todos os participantes de um curso. Um índice composto único em
`(aluno_id, curso_id)` impede a mesma inscrição duas vezes, inclusive fora do menu.

O MongoDB não cria chaves estrangeiras entre coleções. A aplicação verifica as
referências e usa transações para reservar a vaga e inserir a matrícula juntas.
Uma atualização condicional exige `vagas > 0`; se alguma etapa falhar, tudo é
desfeito. A remoção do aluno, das suas matrículas e a devolução de vagas também
ocorrem em uma transação. As escritas no aluno coordenam uma remoção simultânea
com uma nova matrícula. Escritas manuais que contornem o repositório ainda podem
criar referências órfãs, pois JSON Schema não verifica outra coleção.

### Resposta: quando embutir matrículas no curso seria um erro?

Seria um erro quando um curso pudesse acumular milhares de matrículas e continuar
crescendo, especialmente com atualizações frequentes de progresso. O array não
teria tamanho limitado, poderia ultrapassar 16 MiB e concentraria muitas escritas
no mesmo documento. Também encareceria a página do curso com dados que não são
necessários à exibição do catálogo. Consultar todos os cursos de um aluno exigiria
procurar dentro de arrays de vários cursos. Uma coleção própria permite crescimento,
índices, paginação e atualização independente das matrículas.

## 4. Validação e qualidade

`preparar_banco()` cria as três coleções ou atualiza seus validadores com
`collMod`, mantendo `validationLevel="strict"` e `validationAction="error"`.
Isso exige um usuário com as permissões de criação/modificação de coleções e
índices. Ao aplicar sobre banco preexistente, o MongoDB não saneia retroativamente
documentos inválidos: esta atividade deve começar em banco vazio ou consistente.

Os validadores exigem:

- Curso: campos essenciais, `preco >= 0`, `vagas` inteiro não negativo, `modulos`
  como array e estrutura dos módulos e do instrutor.
- Aluno: nome, e-mail e data de cadastro.
- Matrícula: referências, data, progresso entre 0 e 100, `concluida` booleano e
  avaliação inteira entre 1 e 5 quando presente. Uma condição adicional permite
  `concluida=true` somente com progresso 100 e impede avaliação antes da conclusão.

O CRUD valida entradas e IDs. Ao reduzir o progresso de uma matrícula concluída,
marca `concluida=false` e remove sua avaliação para manter a consistência. Uma
matrícula concluída pode aguardar avaliação: o menu permite registrá-la depois.

Além dos índices únicos, existem índices em `cursos(categoria, preco)`,
`cursos(tags)` e `matriculas(curso_id)` para filtros e relatórios. Não há coleção
extra para guardar o estado da carga: IDs determinísticos e consulta aos pares
existentes garantem a idempotência, com geração por `random.Random(42)`.
As inserções de cursos, alunos e matrículas usam `insert_many`. Somente novas
matrículas consomem vagas e toda a carga roda em uma transação.

## 5. CRUD e menu

| Função | Comportamento |
| --- | --- |
| `buscar_cursos(categoria=None, preco_max=None, tag=None)` | Combina filtros opcionais e usa projeção `{"modulos": 0}`. |
| `adicionar_modulo(curso_id, modulo)` | Acrescenta com `$push`, mantém ordem e rejeita ordem repetida. |
| `atualizar_progresso(matricula_id, progresso)` | Usa `$set` e marca conclusão ao atingir 100. |
| `remover_aluno(aluno_id)` | Exclui aluno e matrículas e restitui vagas em transação. |
| `matricular_aluno(aluno_id, curso_id)` | Confere referências, duplicação e vagas, e inscreve atomicamente. |
| `avaliar(matricula_id, nota)` | Registra nota inteira de 1 a 5 somente após conclusão. |

Essas funções aceitam opcionalmente `banco=` para testes; sem ele utilizam
`obter_banco()`. IDs podem ser `ObjectId` ou sua representação hexadecimal.

O menu lista os IDs dos alunos, cursos e matrículas para facilitar as operações.
As opções 1 a 6 permitem consultar, inscrever, atualizar e avaliar; 7 a 9 exibem
relatórios; 10 adiciona módulos; 11 remove aluno; 12 demonstra a validação.
A busca por categoria e tag usa igualdade exata, incluindo acentos e maiúsculas.
Exemplo de categoria: `Dados`; exemplo de tag: `python`.

## 6. Três relatórios

O enunciado pede três relatórios, mas não especifica suas métricas. Foram adotados:

1. **Cursos por categoria:** quantidade de cursos, preço médio e vagas disponíveis,
   com `$group`, `$sum` e `$avg`.
2. **Matrículas por curso:** total de matrículas, total de conclusões e progresso
   médio, ordenados por quantidade de matrículas.
3. **Avaliações por curso:** quantidade de avaliações e média das notas, ordenadas
   por média e depois quantidade. Somente notas existentes entram na média.

Os dois últimos usam `$lookup` com agregação na coleção de matrículas e também
mostram cursos sem matrículas. Para curso sem avaliação, a média é `null`, pois
zero seria uma nota inválida. O resumo dentro do `$lookup` evita embutir uma lista
inteira de matrículas no resultado do relatório.

## 7. Roteiro de apresentação

1. Rode `seed` duas vezes e compare os novos documentos: 30/10/30 e depois 0/0/0.
2. Observe a rejeição de preço negativo com código 121.
3. Abra o menu; na opção 1 busque categoria `Dados`, preço máximo `500` e tag `python`.
   O resultado não inclui módulos.
4. Nas opções 2 e 3 consulte os IDs. Escolha um aluno e um curso para os quais não
   exista matrícula e use a opção 4. Repita o par para observar a rejeição.
5. Tente avaliar a nova matrícula antes de concluí-la. Depois altere seu progresso
   para 100 na opção 5 e atribua uma nota de 1 a 5 na opção 6.
6. Exiba os três relatórios nas opções 7, 8 e 9.
7. Opcionalmente, adicione um módulo com ordem 20 e remova um aluno; a exclusão
   remove suas matrículas e devolve as vagas correspondentes.

## 8. Testes de integração

Os testes usam MongoDB real, incluindo validação de servidor e concorrência na
última vaga. Instale as dependências de desenvolvimento:

```bash
python -m pip install -r requirements-dev.txt
```

Com o replica set local em execução, no Linux/macOS:

```bash
MONGO_TEST_URI='mongodb://localhost:27017/?replicaSet=rs0&directConnection=true' python -m pytest -q
```

No PowerShell:

```powershell
$env:MONGO_TEST_URI = 'mongodb://localhost:27017/?replicaSet=rs0&directConnection=true'
python -m pytest -q
```

Cada teste cria e remove apenas um banco com prefixo `aprenda_teste_` e UUID
aleatório. O usuário de teste precisa de permissão para esses bancos. Sem
`MONGO_TEST_URI`, os testes ficam explicitamente ignorados, não simulam sucesso.
Use uma instância de desenvolvimento.

## 9. Repositório e entrega

Link para entrega: [github.com/yurimyll/nosql-lab](https://github.com/yurimyll/nosql-lab).

Para obter o projeto:

```bash
git clone https://github.com/yurimyll/nosql-lab.git
cd nosql-lab
```

Depois siga a seção 1 para instalar as dependências, configurar o `.env`,
iniciar o MongoDB e executar a carga e o menu. O repositório contém o código,
as respostas de modelagem neste README e os testes de integração.

## Referências

- [Documentação do PyMongo](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/).
- [Transações com PyMongo](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/transactions/).
- [Índices únicos e validação de esquema](https://www.mongodb.com/docs/manual/tutorial/unique-indexes-schema-validation/).
- [Limite do documento BSON](https://www.mongodb.com/docs/manual/core/document/).
