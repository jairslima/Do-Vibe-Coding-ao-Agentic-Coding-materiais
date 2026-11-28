"""Regras de negocio das tarefas."""

from datetime import date
from sqlite3 import IntegrityError

from .erros import Invalido, NaoEncontrado, SemPermissao


PAPEIS_VALIDOS = frozenset({"admin", "editor", "leitor"})
ESTADOS_VALIDOS = frozenset({"a_fazer", "em_andamento", "concluida"})


def _validar_data(valor):
    """Valida uma data no formato exato AAAA-MM-DD e a retorna como date."""
    if (
        not isinstance(valor, str)
        or len(valor) != 10
        or valor[4] != "-"
        or valor[7] != "-"
    ):
        raise Invalido()
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError) as exc:
        raise Invalido() from exc


def _contexto_projeto(con, ator_id, projeto_id):
    """Retorna (arquivado, papel) do ator no projeto, ou NaoEncontrado."""
    linha = con.execute(
        """
        SELECT p.arquivado, m.papel
          FROM projetos AS p
          JOIN membros AS m ON m.projeto_id = p.id
         WHERE p.id = ? AND m.usuario_id = ?
        """,
        (projeto_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return bool(linha[0]), linha[1]


def _exigir_papel(papel, permitidos):
    if papel not in permitidos:
        raise SemPermissao()


def _buscar_tarefa(con, tarefa_id):
    linha = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
          FROM tarefas
         WHERE id = ?
        """,
        (tarefa_id,),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return linha


def _tarefa_para_dict(linha):
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    """Adiciona um usuario ao projeto. Somente um admin do projeto pode."""
    with con:
        arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
        _exigir_papel(papel_ator, {"admin"})
        if arquivado:
            raise Invalido()

        if not isinstance(papel, str) or papel not in PAPEIS_VALIDOS:
            raise Invalido()

        try:
            con.execute(
                """
                INSERT INTO membros (projeto_id, usuario_id, papel)
                VALUES (?, ?, ?)
                """,
                (projeto_id, usuario_id, papel),
            )
        except IntegrityError as exc:
            # A chave primaria impede que o mesmo usuario seja adicionado duas vezes.
            raise Invalido() from exc


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    """Cria uma tarefa e devolve seu identificador."""
    with con:
        arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
        _exigir_papel(papel_ator, {"admin", "editor"})
        if arquivado:
            raise Invalido()

        if not isinstance(titulo, str) or not titulo.strip():
            raise Invalido()
        _validar_data(prazo)

        responsavel = con.execute(
            """
            SELECT 1
              FROM membros
             WHERE projeto_id = ? AND usuario_id = ?
            """,
            (projeto_id, responsavel_id),
        ).fetchone()
        if responsavel is None:
            raise Invalido()

        cursor = con.execute(
            """
            INSERT INTO tarefas
                (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, 'a_fazer')
            """,
            (projeto_id, titulo, responsavel_id, prazo),
        )
        return int(cursor.lastrowid)


def obter_tarefa(con, ator_id, tarefa_id):
    """Obtem uma tarefa visivel para um membro do projeto."""
    linha = _buscar_tarefa(con, tarefa_id)
    _contexto_projeto(con, ator_id, linha[1])
    return _tarefa_para_dict(linha)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    """Muda o estado de uma tarefa, registrando a mudanca no historico."""
    with con:
        linha = _buscar_tarefa(con, tarefa_id)
        arquivado, papel_ator = _contexto_projeto(con, ator_id, linha[1])
        _exigir_papel(papel_ator, {"admin", "editor"})
        if arquivado:
            raise Invalido()

        if not isinstance(novo_estado, str) or novo_estado not in ESTADOS_VALIDOS:
            raise Invalido()

        estado_atual = linha[5]
        responsavel_id = linha[3]
        if novo_estado == estado_atual:
            raise Invalido()

        if novo_estado == "concluida" and not (
            papel_ator == "admin" or ator_id == responsavel_id
        ):
            raise SemPermissao()

        if estado_atual == "concluida" and novo_estado != "em_andamento":
            raise Invalido()

        if estado_atual == "concluida":
            if not isinstance(justificativa, str) or not justificativa.strip():
                raise Invalido()

        con.execute(
            """
            INSERT INTO historico
                (tarefa_id, usuario_id, de, para, justificativa)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tarefa_id, ator_id, estado_atual, novo_estado, justificativa),
        )
        con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ?",
            (novo_estado, tarefa_id),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    """Lista as tarefas do projeto, marcando as atrasadas."""
    _contexto_projeto(con, ator_id, projeto_id)
    data_hoje = _validar_data(hoje)

    linhas = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
          FROM tarefas
         WHERE projeto_id = ?
         ORDER BY id
        """,
        (projeto_id,),
    ).fetchall()

    tarefas = []
    for linha in linhas:
        tarefa = _tarefa_para_dict(linha)
        tarefa["atrasada"] = (
            tarefa["estado"] != "concluida"
            and date.fromisoformat(tarefa["prazo"]) < data_hoje
        )
        tarefas.append(tarefa)
    return tarefas


def historico(con, ator_id, tarefa_id):
    """Lista o historico de estados em ordem cronologica."""
    linha = _buscar_tarefa(con, tarefa_id)
    _contexto_projeto(con, ator_id, linha[1])

    registros = con.execute(
        """
        SELECT usuario_id, de, para, justificativa
          FROM historico
         WHERE tarefa_id = ?
         ORDER BY id
        """,
        (tarefa_id,),
    ).fetchall()

    return [
        {
            "usuario_id": registro[0],
            "de": registro[1],
            "para": registro[2],
            "justificativa": registro[3],
        }
        for registro in registros
    ]


def arquivar_projeto(con, ator_id, projeto_id):
    """Arquiva um projeto. Somente um admin do projeto pode."""
    with con:
        arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
        _exigir_papel(papel_ator, {"admin"})
        if arquivado:
            raise Invalido()

        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )



