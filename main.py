from fastapi import FastAPI, HTTPException
from fastapi import FastAPI
from pydantic import BaseModel, EmailStr, Field
import pymysql

app = FastAPI(
    title="API de Ciência de Dados",
    description="API construída pela turma durante a Aula 1.",
    version="1.0.0",
)

def conectar():
    # Em um sistema real, a senha ficaria numa variável de ambiente,
    # nunca escrita no código.
    return pymysql.connect(
        host="localhost",
        port=3306,
        user="root",
        password="ceub123456",
        database="escola",
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )

class NovoAluno(BaseModel):
    nome: str = Field(min_length=2, max_length=100)
    email: EmailStr
    curso_id: int = Field(gt=0)
    ano_ingresso: int = Field(ge=2000, le=2099)

@app.get("/saude")
def saude():
    try:
        with conectar() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute("SELECT DATABASE() AS banco, VERSION() AS versao")
                info = cursor.fetchone()
    except pymysql.err.OperationalError:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível conectar ao banco de dados",
        )

    return {
        "status": "ok",
        "banco": info["banco"],
        "versao": info["versao"],
    }
    
@app.get("/")
def inicio():
    return {"mensagem": "Minha primeira API!"}


@app.get("/sobre")
def sobre():
    return {
        "disciplina": "Programação para Ciência de Dados",
        "aula": 1,
        "versao_api": "1.0.0",
    }


@app.get("/alunos")
def listar_alunos(curso: str | None = None, ano: int | None = None):
    sql = """
        SELECT a.id, a.nome, a.email, a.ano_ingresso, c.sigla AS curso
        FROM alunos a
        JOIN cursos c ON c.id = a.curso_id
    """

    condicoes = []
    parametros = []

    if curso:
        condicoes.append("c.sigla = %s")
        parametros.append(curso)
    if ano:
        condicoes.append("a.ano_ingresso = %s")
        parametros.append(ano)

    if condicoes:
        sql += " WHERE " + " AND ".join(condicoes)
    sql += " ORDER BY a.id"
    with conectar() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(sql, parametros)
            alunos = cursor.fetchall()

    return {
        "total": len(alunos),
        "alunos": alunos,
    }

@app.get("/alunos/{aluno_id}")
def consultar_aluno(aluno_id: int):
    sql = """
        SELECT a.id, a.nome, a.email, a.ano_ingresso, c.sigla AS curso
        FROM alunos a
        JOIN cursos c ON c.id = a.curso_id
        WHERE a.id = %s
    """

    with conectar() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(sql, (aluno_id,))
            aluno = cursor.fetchone()

    if aluno is None:
        raise HTTPException(
            status_code=404,
            detail="Aluno não encontrado",
        )

    return aluno

@app.get("/alunos/{aluno_id}/notas")
def notas_do_aluno(aluno_id: int):
    with conectar() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute("SELECT nome FROM alunos WHERE id = %s", (aluno_id,))
            aluno = cursor.fetchone()

            if aluno is None:
                raise HTTPException(
                    status_code=404,
                    detail="Aluno não encontrado",
                )

            cursor.execute(
                """
                SELECT d.nome AS disciplina, n.nota
                FROM notas n
                JOIN disciplinas d ON d.id = n.disciplina_id
                WHERE n.aluno_id = %s
                ORDER BY d.nome
                """,
                (aluno_id,),
            )
            notas = cursor.fetchall()

    media = None
    if notas:
        media = round(sum(n["nota"] for n in notas) / len(notas), 2)

    return {
        "aluno": aluno["nome"],
        "quantidade": len(notas),
        "media": media,
        "notas": notas,
    }

@app.get("/indicadores")
def indicadores():
    sql = """
        SELECT
            COUNT(*)                                   AS quantidade_notas,
            COUNT(DISTINCT aluno_id)                   AS alunos_avaliados,
            ROUND(AVG(nota), 2)                        AS media_das_notas,
            MAX(nota)                                  AS maior_nota,
            MIN(nota)                                  AS menor_nota,
            SUM(CASE WHEN nota >= 7 THEN 1 ELSE 0 END) AS aprovacoes
        FROM notas
    """
    with conectar() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(sql)
            resultado = cursor.fetchone()

    return resultado

@app.get("/indicadores/disciplinas")
def indicadores_por_disciplina():
    sql = """
        SELECT
            d.nome                                       AS disciplina,
            COUNT(*)                                     AS quantidade_notas,
            ROUND(AVG(n.nota), 2)                        AS media,
            SUM(CASE WHEN n.nota >= 7 THEN 1 ELSE 0 END) AS aprovacoes
        FROM notas n
        JOIN disciplinas d ON d.id = n.disciplina_id
        GROUP BY d.id, d.nome
        ORDER BY media DESC
    """

    with conectar() as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(sql)
            disciplinas = cursor.fetchall()

    return {"disciplinas": disciplinas}

@app.post("/alunos", status_code=201)
def cadastrar_aluno(novo_aluno: NovoAluno):
    sql = """
        INSERT INTO alunos (nome, email, curso_id, ano_ingresso)
        VALUES (%s, %s, %s, %s)
    """
    
    valores = (
        novo_aluno.nome,
        novo_aluno.email,
        novo_aluno.curso_id,
        novo_aluno.ano_ingresso,
    )

    try:
        with conectar() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(sql, valores)
                novo_id = cursor.lastrowid
            conexao.commit()
    except pymysql.err.IntegrityError as erro:
        codigo = erro.args[0]
        if codigo == 1062:
            raise HTTPException(
                status_code=409,
                detail="Já existe um aluno com este e-mail",
            )
        if codigo == 1452:
            raise HTTPException(
                status_code=422,
                detail="Curso não encontrado",
            )
        raise

    return {
        "mensagem": "Aluno cadastrado com sucesso",
        "id": novo_id,
    }

class AtualizacaoAluno(BaseModel):
    """Mesmas regras do NovoAluno, mas todos os campos são opcionais."""
    nome: str | None = Field(default=None, min_length=2, max_length=100)
    email: EmailStr | None = None
    curso_id: int | None = Field(default=None, gt=0)
    ano_ingresso: int | None = Field(default=None, ge=2000, le=2099)


def executar_atualizacao(aluno_id: int, campos: dict):
    """Monta o UPDATE só com os campos recebidos e trata os erros do banco.

    Os nomes das colunas vêm do modelo Pydantic (nunca do usuário) e os
    valores vão como %s, então não há risco de SQL injection.
    """
    set_sql = ", ".join(f"{coluna} = %s" for coluna in campos)
    sql = f"UPDATE alunos SET {set_sql} WHERE id = %s"
    valores = (*campos.values(), aluno_id)

    try:
        with conectar() as conexao:
            with conexao.cursor() as cursor:
                # 1) O aluno existe?
                cursor.execute("SELECT id FROM alunos WHERE id = %s", (aluno_id,))
                if cursor.fetchone() is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Aluno não encontrado",
                    )

                # 2) Atualiza
                cursor.execute(sql, valores)
            conexao.commit()
    except pymysql.err.IntegrityError as erro:
        codigo = erro.args[0]
        if codigo == 1062:
            raise HTTPException(
                status_code=409,
                detail="Já existe outro aluno com este e-mail",
            )
        if codigo == 1452:
            raise HTTPException(
                status_code=422,
                detail="Curso não encontrado",
            )
        raise

    # 3) Devolve o aluno já atualizado (reaproveita o GET /alunos/{id})
    return consultar_aluno(aluno_id)


@app.put("/alunos/{aluno_id}")
def atualizar_aluno(aluno_id: int, aluno: NovoAluno):
    """Substitui TODOS os dados do aluno (todos os campos obrigatórios)."""
    return executar_atualizacao(aluno_id, aluno.model_dump())


@app.patch("/alunos/{aluno_id}")
def atualizar_aluno_parcial(aluno_id: int, aluno: AtualizacaoAluno):
    """Atualiza só os campos enviados no corpo da requisição."""
    campos = aluno.model_dump(exclude_unset=True)

    if not campos:
        raise HTTPException(
            status_code=400,
            detail="Envie ao menos um campo para atualizar",
        )
    if any(valor is None for valor in campos.values()):
        raise HTTPException(
            status_code=422,
            detail="Os campos não podem ser nulos",
        )

    return executar_atualizacao(aluno_id, campos)
