"""Regras de negócio das tarefas."""

from datetime import date, datetime

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = frozenset({"admin", "editor", "leitor"})
_PAPEIS_ESCRITA = frozenset({"admin", "editor"})
_ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})


def _acesso_projeto(con, ator_id, projeto_id):
    """Retorna (papel, arquivado) ou esconde o projeto de quem não é membro."""
    linha = con.execute(
        """
        SELECT m.papel, p.arquivado
        FROM membros AS m
        JOIN projetos AS p ON p.id = m.projeto_id
        WHERE m.projeto_id = ? AND m.usuario_id = ?
        """,
        (projeto_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return linha[0], bool(linha[1])


def _acesso_tarefa(con, ator_id, tarefa_id):
    """Retorna os dados da tarefa somente quando o ator é membro do projeto."""
    linha = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id,
               t.prazo, t.estado, m.papel, p.arquivado
        FROM tarefas AS t
        JOIN membros AS m
          ON m.projeto_id = t.projeto_id AND m.usuario_id = ?
        JOIN projetos AS p ON p.id = t.projeto_id
        WHERE t.id = ?
        """,
        (ator_id, tarefa_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return linha


def _exigir_permissao(papel, permitidos):
    if papel not in permitidos:
        raise SemPermissao()


def _exigir_projeto_ativo(arquivado):
    if arquivado:
        raise Invalido()


def _validar_data(valor):
    if not isinstance(valor, str) or len(valor) != 10:
        raise Invalido()
    try:
        return date.fromisoformat(valor)
    except ValueError as exc:
        raise Invalido() from exc


def _data_de_hoje(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return _validar_data(valor)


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
    papel_ator, arquivado = _acesso_projeto(con, ator_id, projeto_id)
    _exigir_permissao(papel_ator, {"admin"})
    _exigir_projeto_ativo(arquivado)

    if papel not in _PAPEIS:
        raise Invalido()

    usuario = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise Invalido()

    with con:
        con.execute(
            """
            INSERT INTO membros (projeto_id, usuario_id, papel)
            VALUES (?, ?, ?)
            ON CONFLICT (projeto_id, usuario_id)
            DO UPDATE SET papel = excluded.papel
            """,
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    papel_ator, arquivado = _acesso_projeto(con, ator_id, projeto_id)
    _exigir_permissao(papel_ator, _PAPEIS_ESCRITA)
    _exigir_projeto_ativo(arquivado)

    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido()
    _validar_data(prazo)

    responsavel = con.execute(
        """
        SELECT 1 FROM membros
        WHERE projeto_id = ? AND usuario_id = ?
        """,
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel is None:
        raise Invalido()

    with con:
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
    linha = _acesso_tarefa(con, ator_id, tarefa_id)
    return _tarefa_para_dict(linha)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    linha = _acesso_tarefa(con, ator_id, tarefa_id)
    papel_ator = linha[6]
    _exigir_permissao(papel_ator, _PAPEIS_ESCRITA)
    _exigir_projeto_ativo(bool(linha[7]))

    if novo_estado not in _ESTADOS:
        raise Invalido()

    estado_atual = linha[5]
    if novo_estado == estado_atual:
        raise Invalido()

    if estado_atual == "concluida":
        if novo_estado == "a_fazer":
            raise Invalido()
        if not isinstance(justificativa, str) or not justificativa.strip():
            raise Invalido()

    if (
        novo_estado == "concluida"
        and papel_ator != "admin"
        and linha[3] != ator_id
    ):
        raise SemPermissao()

    with con:
        con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ?",
            (novo_estado, tarefa_id),
        )
        con.execute(
            """
            INSERT INTO historico
                (tarefa_id, usuario_id, de, para, justificativa)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tarefa_id, ator_id, estado_atual, novo_estado, justificativa),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _acesso_projeto(con, ator_id, projeto_id)
    data_hoje = _data_de_hoje(hoje)

    linhas = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
        FROM tarefas
        WHERE projeto_id = ?
        ORDER BY id
        """,
        (projeto_id,),
    ).fetchall()

    resultado = []
    for linha in linhas:
        tarefa = _tarefa_para_dict(linha)
        tarefa["atrasada"] = (
            tarefa["estado"] != "concluida"
            and _validar_data(tarefa["prazo"]) < data_hoje
        )
        resultado.append(tarefa)
    return resultado


def historico(con, ator_id, tarefa_id):
    _acesso_tarefa(con, ator_id, tarefa_id)

    linhas = con.execute(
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
            "usuario_id": linha[0],
            "de": linha[1],
            "para": linha[2],
            "justificativa": linha[3],
        }
        for linha in linhas
    ]


def arquivar_projeto(con, ator_id, projeto_id):
    papel_ator, arquivado = _acesso_projeto(con, ator_id, projeto_id)
    _exigir_permissao(papel_ator, {"admin"})
    _exigir_projeto_ativo(arquivado)

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )