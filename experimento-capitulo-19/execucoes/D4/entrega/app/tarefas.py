"""Regras de negócio das tarefas."""

from datetime import date, datetime

from .erros import Invalido, NaoEncontrado, SemPermissao

_PAPEIS = frozenset({"admin", "editor", "leitor"})
_PAPEIS_ESCRITA = frozenset({"admin", "editor"})
_ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})


def _contexto_projeto(con, ator_id, projeto_id):
    linha = con.execute(
        """
        SELECT p.arquivado, m.papel
        FROM projetos AS p
        JOIN membros AS m
          ON m.projeto_id = p.id
         AND m.usuario_id = ?
        WHERE p.id = ?
        """,
        (ator_id, projeto_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return bool(linha[0]), linha[1]


def _contexto_tarefa(con, ator_id, tarefa_id):
    linha = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id,
               t.prazo, t.estado, p.arquivado, m.papel
        FROM tarefas AS t
        JOIN projetos AS p ON p.id = t.projeto_id
        JOIN membros AS m
          ON m.projeto_id = t.projeto_id
         AND m.usuario_id = ?
        WHERE t.id = ?
        """,
        (ator_id, tarefa_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return linha


def _exigir_admin(papel):
    if papel != "admin":
        raise SemPermissao()


def _exigir_escrita(papel):
    if papel not in _PAPEIS_ESCRITA:
        raise SemPermissao()


def _exigir_projeto_ativo(arquivado):
    if arquivado:
        raise Invalido()


def _validar_data_iso(valor):
    if not isinstance(valor, str):
        raise Invalido()
    try:
        data = date.fromisoformat(valor)
    except (TypeError, ValueError):
        raise Invalido() from None
    if data.isoformat() != valor:
        raise Invalido()
    return data


def _normalizar_hoje(hoje):
    if isinstance(hoje, datetime):
        return hoje.date()
    if isinstance(hoje, date):
        return hoje
    return _validar_data_iso(hoje)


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
    with con:
        _arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
        _exigir_admin(papel_ator)
        _exigir_projeto_ativo(_arquivado)

        if not isinstance(papel, str) or papel not in _PAPEIS:
            raise Invalido()

        usuario = con.execute(
            "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        if usuario is None:
            raise Invalido()

        membro = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, usuario_id),
        ).fetchone()
        if membro is not None:
            raise Invalido()

        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    with con:
        arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
        _exigir_escrita(papel_ator)
        _exigir_projeto_ativo(arquivado)

        if not isinstance(titulo, str) or not titulo.strip():
            raise Invalido()
        _validar_data_iso(prazo)

        responsavel = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, responsavel_id),
        ).fetchone()
        if responsavel is None:
            raise Invalido()

        cursor = con.execute(
            """
            INSERT INTO tarefas (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, 'a_fazer')
            """,
            (projeto_id, titulo, responsavel_id, prazo),
        )
        return int(cursor.lastrowid)


def obter_tarefa(con, ator_id, tarefa_id):
    linha = _contexto_tarefa(con, ator_id, tarefa_id)
    return _tarefa_para_dict(linha)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    with con:
        linha = _contexto_tarefa(con, ator_id, tarefa_id)
        responsavel_id = linha[3]
        estado_atual = linha[5]
        arquivado = bool(linha[6])
        papel_ator = linha[7]

        _exigir_escrita(papel_ator)
        _exigir_projeto_ativo(arquivado)

        if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
            raise Invalido()
        if novo_estado == estado_atual:
            raise Invalido()
        if justificativa is not None and not isinstance(justificativa, str):
            raise Invalido()

        if estado_atual == "concluida":
            if novo_estado != "em_andamento":
                raise Invalido()
            if justificativa is None or not justificativa.strip():
                raise Invalido()

        if novo_estado == "concluida":
            if papel_ator != "admin" and ator_id != responsavel_id:
                raise SemPermissao()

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
    _contexto_projeto(con, ator_id, projeto_id)
    data_hoje = _normalizar_hoje(hoje)

    linhas = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
        FROM tarefas
        WHERE projeto_id = ?
        ORDER BY id ASC
        """,
        (projeto_id,),
    ).fetchall()

    tarefas = []
    for linha in linhas:
        tarefa = _tarefa_para_dict(linha)
        data_prazo = _validar_data_iso(tarefa["prazo"])
        tarefa["atrasada"] = (
            data_prazo < data_hoje and tarefa["estado"] != "concluida"
        )
        tarefas.append(tarefa)
    return tarefas


def historico(con, ator_id, tarefa_id):
    _contexto_tarefa(con, ator_id, tarefa_id)
    linhas = con.execute(
        """
        SELECT usuario_id, de, para, justificativa
        FROM historico
        WHERE tarefa_id = ?
        ORDER BY id ASC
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
    with con:
        arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
        _exigir_admin(papel_ator)
        _exigir_projeto_ativo(arquivado)
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )