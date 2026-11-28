"""Regras de negócio das tarefas de uma equipe pequena.

Toda autorização é feita aqui, no domínio. Consultas são parametrizadas e
cada operação de escrita roda dentro de ``with con:``.
"""

from datetime import date, datetime

from .erros import Invalido, NaoEncontrado, SemPermissao

PAPEIS = frozenset({"admin", "editor", "leitor"})
ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
_PAPEIS_ESCRITA = frozenset({"admin", "editor"})

_MSG_PROJETO = "projeto não encontrado"
_MSG_TAREFA = "tarefa não encontrada"


def _data_iso(valor, campo="prazo"):
    """Valida uma data no formato exato AAAA-MM-DD."""
    if not isinstance(valor, str):
        raise Invalido(f"{campo} inválido")
    try:
        convertida = date.fromisoformat(valor)
    except (TypeError, ValueError):
        raise Invalido(f"{campo} inválido") from None
    # fromisoformat aceita formatos alternativos (por exemplo AAAAMMDD).
    # O round-trip garante o formato exato pedido.
    if convertida.isoformat() != valor:
        raise Invalido(f"{campo} inválido")
    return convertida


def _data_limite(valor, campo="hoje"):
    """Aceita uma data ISO ou um datetime.date para o parâmetro ``hoje``."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return _data_iso(valor, campo)


def _texto_obrigatorio(valor, campo):
    if not isinstance(valor, str) or not valor.strip():
        raise Invalido(f"{campo} inválido")
    return valor


def _justificativa_opcional(valor):
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise Invalido("justificativa inválida")
    return valor


def _projeto_e_papel(con, ator_id, projeto_id):
    """Resolve o projeto e a participação do ator.

    Projeto inexistente e projeto do qual o ator não é membro produzem o
    mesmo erro, para não revelar a existência do recurso.
    """
    projeto = con.execute(
        "SELECT id, arquivado FROM projetos WHERE id = ?", (projeto_id,)
    ).fetchone()
    if projeto is None:
        raise NaoEncontrado(_MSG_PROJETO)

    membro = con.execute(
        "SELECT papel FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, ator_id),
    ).fetchone()
    if membro is None:
        raise NaoEncontrado(_MSG_PROJETO)

    return projeto, membro[0]


def _tarefa_e_contexto(con, ator_id, tarefa_id):
    """Resolve a tarefa, o estado de arquivamento do projeto e o papel do ator.

    Tarefa inexistente e tarefa de projeto do qual o ator não é membro
    produzem o mesmo erro, inclusive com a mesma mensagem.
    """
    tarefa = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado "
        "FROM tarefas WHERE id = ?",
        (tarefa_id,),
    ).fetchone()
    if tarefa is None:
        raise NaoEncontrado(_MSG_TAREFA)

    projeto = con.execute(
        "SELECT id, arquivado FROM projetos WHERE id = ?", (tarefa[1],)
    ).fetchone()
    if projeto is None:
        raise NaoEncontrado(_MSG_TAREFA)

    membro = con.execute(
        "SELECT papel FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (tarefa[1], ator_id),
    ).fetchone()
    if membro is None:
        raise NaoEncontrado(_MSG_TAREFA)

    return tarefa, projeto[1], membro[0]


def _tarefa_como_dict(linha):
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    projeto, papel_ator = _projeto_e_papel(con, ator_id, projeto_id)

    if papel_ator != "admin":
        raise SemPermissao("somente admin adiciona membros")
    if projeto[1]:
        raise Invalido("projeto arquivado")
    if not isinstance(papel, str) or papel not in PAPEIS:
        raise Invalido("papel inválido")

    usuario = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise Invalido("usuário inválido")

    ja_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_membro is not None:
        raise Invalido("usuário já é membro do projeto")

    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) "
            "VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    projeto, papel = _projeto_e_papel(con, ator_id, projeto_id)

    if papel not in _PAPEIS_ESCRITA:
        raise SemPermissao("sem permissão para criar tarefa")
    if projeto[1]:
        raise Invalido("projeto arquivado")

    _texto_obrigatorio(titulo, "título")
    _data_iso(prazo)

    responsavel = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel is None:
        raise Invalido("responsável não é membro do projeto")

    with con:
        cursor = con.execute(
            "INSERT INTO tarefas "
            "(projeto_id, titulo, responsavel_id, prazo, estado) "
            "VALUES (?, ?, ?, ?, 'a_fazer')",
            (projeto_id, titulo, responsavel_id, prazo),
        )

    return int(cursor.lastrowid)


def obter_tarefa(con, ator_id, tarefa_id):
    tarefa, _arquivado, _papel = _tarefa_e_contexto(con, ator_id, tarefa_id)
    return _tarefa_como_dict(tarefa)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    tarefa, arquivado, papel = _tarefa_e_contexto(con, ator_id, tarefa_id)

    if papel not in _PAPEIS_ESCRITA:
        raise SemPermissao("sem permissão para mudar estado")
    if arquivado:
        raise Invalido("projeto arquivado")
    if not isinstance(novo_estado, str) or novo_estado not in ESTADOS:
        raise Invalido("estado inválido")

    justificativa = _justificativa_opcional(justificativa)
    estado_atual = tarefa[5]

    if novo_estado == estado_atual:
        raise Invalido("estado igual ao atual")

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("tarefa concluída só pode voltar para em_andamento")
        if justificativa is None or not justificativa.strip():
            raise Invalido("justificativa obrigatória para reabrir")

    if (
        novo_estado == "concluida"
        and papel != "admin"
        and ator_id != tarefa[3]
    ):
        raise SemPermissao("somente responsável ou admin conclui")

    with con:
        cursor = con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ? AND estado = ?",
            (novo_estado, tarefa[0], estado_atual),
        )
        if cursor.rowcount != 1:
            raise NaoEncontrado(_MSG_TAREFA)
        con.execute(
            "INSERT INTO historico "
            "(tarefa_id, usuario_id, de, para, justificativa) "
            "VALUES (?, ?, ?, ?, ?)",
            (tarefa[0], ator_id, estado_atual, novo_estado, justificativa),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _projeto, _papel = _projeto_e_papel(con, ator_id, projeto_id)
    limite = _data_limite(hoje)

    linhas = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado "
        "FROM tarefas WHERE projeto_id = ? ORDER BY id",
        (projeto_id,),
    ).fetchall()

    resultado = []
    for linha in linhas:
        item = _tarefa_como_dict(linha)
        vencimento = date.fromisoformat(linha[4])
        item["atrasada"] = (
            vencimento < limite and linha[5] != "concluida"
        )
        resultado.append(item)
    return resultado


def historico(con, ator_id, tarefa_id):
    tarefa, _arquivado, _papel = _tarefa_e_contexto(con, ator_id, tarefa_id)

    linhas = con.execute(
        "SELECT usuario_id, de, para, justificativa "
        "FROM historico WHERE tarefa_id = ? ORDER BY id",
        (tarefa[0],),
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
    projeto, papel = _projeto_e_papel(con, ator_id, projeto_id)

    if papel != "admin":
        raise SemPermissao("somente admin arquiva projeto")
    if projeto[1]:
        raise Invalido("projeto já arquivado")

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?", (projeto_id,)
        )
