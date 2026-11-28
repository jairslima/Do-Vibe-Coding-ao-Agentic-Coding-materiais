"""Regras de negócio das tarefas."""

from datetime import date, datetime
import re
import sqlite3

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = frozenset({"admin", "editor", "leitor"})
_PAPEIS_ESCRITA = frozenset({"admin", "editor"})
_ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
_DATA_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def _validar_data(valor):
    if not isinstance(valor, str) or _DATA_ISO.fullmatch(valor) is None:
        raise Invalido("prazo inválido")
    try:
        date.fromisoformat(valor)
    except ValueError:
        raise Invalido("prazo inválido") from None
    return valor


def _validar_titulo(titulo):
    if not isinstance(titulo, str):
        raise Invalido("título inválido")
    titulo = titulo.strip()
    if not titulo:
        raise Invalido("título inválido")
    return titulo


def _buscar_vinculo(con, ator_id, projeto_id):
    return con.execute(
        """
        SELECT m.papel, p.arquivado
        FROM membros AS m
        JOIN projetos AS p ON p.id = m.projeto_id
        WHERE m.projeto_id = ? AND m.usuario_id = ?
        """,
        (projeto_id, ator_id),
    ).fetchone()


def _buscar_tarefa_para_membro(con, ator_id, tarefa_id):
    return con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo,
               t.estado, m.papel, p.arquivado
        FROM tarefas AS t
        JOIN membros AS m
          ON m.projeto_id = t.projeto_id AND m.usuario_id = ?
        JOIN projetos AS p ON p.id = t.projeto_id
        WHERE t.id = ?
        """,
        (ator_id, tarefa_id),
    ).fetchone()


def _exigir_escrita(papel):
    if papel not in _PAPEIS_ESCRITA:
        raise SemPermissao()


def _exigir_admin(papel):
    if papel != "admin":
        raise SemPermissao()


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    vinculo = _buscar_vinculo(con, ator_id, projeto_id)
    if vinculo is None:
        raise NaoEncontrado()

    papel_ator, arquivado = vinculo
    _exigir_admin(papel_ator)
    if arquivado:
        raise Invalido("projeto arquivado")
    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido("papel inválido")

    usuario = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise Invalido("usuário inexistente")

    existente = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if existente is not None:
        raise Invalido("usuário já é membro")

    with con:
        try:
            con.execute(
                "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
                (projeto_id, usuario_id, papel),
            )
        except sqlite3.IntegrityError:
            raise Invalido("usuário já é membro") from None


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    vinculo = _buscar_vinculo(con, ator_id, projeto_id)
    if vinculo is None:
        raise NaoEncontrado()

    papel_ator, arquivado = vinculo
    _exigir_escrita(papel_ator)
    if arquivado:
        raise Invalido("projeto arquivado")

    titulo = _validar_titulo(titulo)
    prazo = _validar_data(prazo)

    responsavel = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel is None:
        raise Invalido("responsável não é membro do projeto")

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
    tarefa = _buscar_tarefa_para_membro(con, ator_id, tarefa_id)
    if tarefa is None:
        raise NaoEncontrado()

    return {
        "id": tarefa[0],
        "projeto_id": tarefa[1],
        "titulo": tarefa[2],
        "responsavel_id": tarefa[3],
        "prazo": tarefa[4],
        "estado": tarefa[5],
    }


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    tarefa = _buscar_tarefa_para_membro(con, ator_id, tarefa_id)
    if tarefa is None:
        raise NaoEncontrado()

    estado_atual = tarefa[5]
    papel_ator = tarefa[6]
    arquivado = tarefa[7]
    responsavel_id = tarefa[3]

    _exigir_escrita(papel_ator)
    if arquivado:
        raise Invalido("projeto arquivado")
    if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
        raise Invalido("estado inválido")
    if novo_estado == estado_atual:
        raise Invalido("estado não mudou")

    if (
        novo_estado == "concluida"
        and papel_ator != "admin"
        and ator_id != responsavel_id
    ):
        raise SemPermissao()

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("tarefa concluída só pode ser reaberta")
        if not isinstance(justificativa, str) or not justificativa.strip():
            raise Invalido("justificativa obrigatória")

    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido("justificativa inválida")

    with con:
        cursor = con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ? AND estado = ?",
            (novo_estado, tarefa_id, estado_atual),
        )
        if cursor.rowcount != 1:
            raise Invalido("estado não mudou")
        con.execute(
            """
            INSERT INTO historico
                (tarefa_id, usuario_id, de, para, justificativa)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tarefa_id, ator_id, estado_atual, novo_estado, justificativa),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    vinculo = _buscar_vinculo(con, ator_id, projeto_id)
    if vinculo is None:
        raise NaoEncontrado()

    if isinstance(hoje, datetime):
        hoje = hoje.date().isoformat()
    elif isinstance(hoje, date):
        hoje = hoje.isoformat()
    else:
        hoje = str(hoje)

    tarefas = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
        FROM tarefas
        WHERE projeto_id = ?
        ORDER BY id
        """,
        (projeto_id,),
    ).fetchall()

    resultado = []
    for tarefa in tarefas:
        resultado.append(
            {
                "id": tarefa[0],
                "projeto_id": tarefa[1],
                "titulo": tarefa[2],
                "responsavel_id": tarefa[3],
                "prazo": tarefa[4],
                "estado": tarefa[5],
                "atrasada": tarefa[4] < hoje and tarefa[5] != "concluida",
            }
        )
    return resultado


def historico(con, ator_id, tarefa_id):
    tarefa = _buscar_tarefa_para_membro(con, ator_id, tarefa_id)
    if tarefa is None:
        raise NaoEncontrado()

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
    vinculo = _buscar_vinculo(con, ator_id, projeto_id)
    if vinculo is None:
        raise NaoEncontrado()

    papel_ator, arquivado = vinculo
    _exigir_admin(papel_ator)
    if arquivado:
        raise Invalido("projeto já arquivado")

    with con:
        cursor = con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ? AND arquivado = 0",
            (projeto_id,),
        )
        if cursor.rowcount != 1:
            raise Invalido("projeto já arquivado")