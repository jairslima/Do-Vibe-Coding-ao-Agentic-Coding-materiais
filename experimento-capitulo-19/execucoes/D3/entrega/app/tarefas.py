"""Regras de negócio das tarefas."""

from datetime import date

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = {"admin", "editor", "leitor"}
_ESTADOS = {"a_fazer", "em_andamento", "concluida"}
_PAPEIS_ESCRITA = {"admin", "editor"}


def _data_iso_valida(valor):
    """Aceita somente uma data textual no formato exato AAAA-MM-DD."""
    if not isinstance(valor, str):
        return False
    if len(valor) != 10 or valor[4] != "-" or valor[7] != "-":
        return False
    if not (valor[:4].isdigit() and valor[5:7].isdigit() and valor[8:].isdigit()):
        return False
    try:
        date.fromisoformat(valor)
    except ValueError:
        return False
    return True


def _normalizar_hoje(valor):
    if type(valor) is date:
        return valor.isoformat()
    if _data_iso_valida(valor):
        return valor
    raise Invalido()


def _contexto_projeto(con, ator_id, projeto_id):
    """Retorna o papel do ator e se o projeto está arquivado.

    Projeto inexistente e projeto do qual o ator não é membro são
    indistinguíveis para quem chama.
    """
    linha = con.execute(
        "SELECT m.papel, p.arquivado "
        "FROM projetos AS p "
        "JOIN membros AS m ON m.projeto_id = p.id "
        "WHERE p.id = ? AND m.usuario_id = ?",
        (projeto_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return linha[0], bool(linha[1])


def _contexto_tarefa(con, ator_id, tarefa_id):
    """Carrega a tarefa apenas se o ator for membro do projeto dela."""
    linha = con.execute(
        "SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo, "
        "t.estado, m.papel, p.arquivado "
        "FROM tarefas AS t "
        "JOIN projetos AS p ON p.id = t.projeto_id "
        "JOIN membros AS m ON m.projeto_id = t.projeto_id "
        "WHERE t.id = ? AND m.usuario_id = ?",
        (tarefa_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
        "papel": linha[6],
        "arquivado": bool(linha[7]),
    }


def _exigir_papel(papel, permitidos):
    if papel not in permitidos:
        raise SemPermissao()


def _exigir_projeto_ativo(arquivado):
    if arquivado:
        raise Invalido()


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)
    _exigir_papel(papel_ator, {"admin"})
    _exigir_projeto_ativo(arquivado)

    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido()

    usuario_existe = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario_existe is None:
        raise Invalido()

    ja_e_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_e_membro is not None:
        raise Invalido()

    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)
    _exigir_papel(papel_ator, _PAPEIS_ESCRITA)
    _exigir_projeto_ativo(arquivado)

    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido()
    if not _data_iso_valida(prazo):
        raise Invalido()

    responsavel_e_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel_e_membro is None:
        raise Invalido()

    with con:
        cursor = con.execute(
            "INSERT INTO tarefas "
            "(projeto_id, titulo, responsavel_id, prazo, estado) "
            "VALUES (?, ?, ?, ?, 'a_fazer')",
            (projeto_id, titulo, responsavel_id, prazo),
        )
        tarefa_id = cursor.lastrowid
    return tarefa_id


def obter_tarefa(con, ator_id, tarefa_id):
    linha = con.execute(
        "SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo, t.estado "
        "FROM tarefas AS t "
        "JOIN membros AS m ON m.projeto_id = t.projeto_id "
        "WHERE t.id = ? AND m.usuario_id = ?",
        (tarefa_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    tarefa = _contexto_tarefa(con, ator_id, tarefa_id)
    _exigir_papel(tarefa["papel"], _PAPEIS_ESCRITA)
    _exigir_projeto_ativo(tarefa["arquivado"])

    if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
        raise Invalido()
    if novo_estado == tarefa["estado"]:
        raise Invalido()
    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido()

    if novo_estado == "concluida":
        if tarefa["papel"] != "admin" and tarefa["responsavel_id"] != ator_id:
            raise SemPermissao()

    if tarefa["estado"] == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido()
        if not justificativa or not justificativa.strip():
            raise Invalido()

    with con:
        con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ?",
            (novo_estado, tarefa_id),
        )
        con.execute(
            "INSERT INTO historico "
            "(tarefa_id, usuario_id, de, para, justificativa) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                tarefa_id,
                ator_id,
                tarefa["estado"],
                novo_estado,
                justificativa,
            ),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _contexto_projeto(con, ator_id, projeto_id)
    hoje_iso = _normalizar_hoje(hoje)

    linhas = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado "
        "FROM tarefas WHERE projeto_id = ? ORDER BY id",
        (projeto_id,),
    ).fetchall()

    resultado = []
    for linha in linhas:
        resultado.append(
            {
                "id": linha[0],
                "projeto_id": linha[1],
                "titulo": linha[2],
                "responsavel_id": linha[3],
                "prazo": linha[4],
                "estado": linha[5],
                "atrasada": linha[4] < hoje_iso and linha[5] != "concluida",
            }
        )
    return resultado


def historico(con, ator_id, tarefa_id):
    _contexto_tarefa(con, ator_id, tarefa_id)
    linhas = con.execute(
        "SELECT usuario_id, de, para, justificativa "
        "FROM historico WHERE tarefa_id = ? ORDER BY id",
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
    papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)
    _exigir_papel(papel_ator, {"admin"})
    _exigir_projeto_ativo(arquivado)

    with con:
        con.execute("UPDATE projetos SET arquivado = 1 WHERE id = ?", (projeto_id,))
