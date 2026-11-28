"""Regras de negócio das tarefas."""

from __future__ import annotations

import re
import sqlite3
from datetime import date, datetime

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = frozenset({"admin", "editor", "leitor"})
_ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
_DATA_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _validar_data(valor: object) -> date:
    """Valida uma data no formato exato AAAA-MM-DD."""
    if not isinstance(valor, str) or _DATA_ISO.fullmatch(valor) is None:
        raise Invalido()
    try:
        return date.fromisoformat(valor)
    except (TypeError, ValueError):
        raise Invalido() from None


def _validar_hoje(valor: object) -> date:
    """Valida `hoje`, aceitando uma data ISO ou um objeto date."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return _validar_data(valor)


def _acesso_projeto(con: sqlite3.Connection, ator_id: int, projeto_id: int):
    """Retorna (arquivado, papel) apenas se o ator for membro do projeto."""
    row = con.execute(
        """
        SELECT p.arquivado, m.papel
          FROM projetos AS p
          JOIN membros AS m ON m.projeto_id = p.id
         WHERE p.id = ? AND m.usuario_id = ?
        """,
        (projeto_id, ator_id),
    ).fetchone()
    if row is None:
        # Projeto inexistente e projeto invisível são indistinguíveis.
        raise NaoEncontrado()
    return row


def _acesso_tarefa(con: sqlite3.Connection, ator_id: int, tarefa_id: int):
    """Retorna os dados da tarefa se o ator puder vê-la."""
    row = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id,
               t.prazo, t.estado, p.arquivado, m.papel
          FROM tarefas AS t
          JOIN projetos AS p ON p.id = t.projeto_id
          JOIN membros AS m
            ON m.projeto_id = t.projeto_id AND m.usuario_id = ?
         WHERE t.id = ?
        """,
        (ator_id, tarefa_id),
    ).fetchone()
    if row is None:
        # Tarefa inexistente e tarefa de outro projeto são indistinguíveis.
        raise NaoEncontrado()
    return row


def _tarefa_para_dict(row) -> dict:
    return {
        "id": row[0],
        "projeto_id": row[1],
        "titulo": row[2],
        "responsavel_id": row[3],
        "prazo": row[4],
        "estado": row[5],
    }


def _exigir_editor(papel: str) -> None:
    if papel not in {"admin", "editor"}:
        raise SemPermissao()


def _exigir_admin(papel: str) -> None:
    if papel != "admin":
        raise SemPermissao()


def adicionar_membro(
    con: sqlite3.Connection,
    ator_id: int,
    projeto_id: int,
    usuario_id: int,
    papel: str,
) -> None:
    arquivado, papel_ator = _acesso_projeto(con, ator_id, projeto_id)
    _exigir_admin(papel_ator)

    if arquivado:
        raise Invalido()
    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido()

    ja_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_membro is not None:
        raise Invalido()

    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(
    con: sqlite3.Connection,
    ator_id: int,
    projeto_id: int,
    titulo: str,
    responsavel_id: int,
    prazo: str,
) -> int:
    arquivado, papel_ator = _acesso_projeto(con, ator_id, projeto_id)
    _exigir_editor(papel_ator)

    if arquivado:
        raise Invalido()
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido()
    _validar_data(prazo)

    responsavel_e_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel_e_membro is None:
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


def obter_tarefa(
    con: sqlite3.Connection, ator_id: int, tarefa_id: int
) -> dict:
    return _tarefa_para_dict(_acesso_tarefa(con, ator_id, tarefa_id))


def mudar_estado(
    con: sqlite3.Connection,
    ator_id: int,
    tarefa_id: int,
    novo_estado: str,
    justificativa: str | None = None,
) -> None:
    row = _acesso_tarefa(con, ator_id, tarefa_id)
    arquivado, papel_ator = row[6], row[7]
    _exigir_editor(papel_ator)

    if arquivado:
        raise Invalido()
    if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
        raise Invalido()
    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido()

    estado_atual = row[5]
    if novo_estado == estado_atual:
        raise Invalido()

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido()
        if justificativa is None or not justificativa.strip():
            raise Invalido()

    if novo_estado == "concluida":
        if papel_ator != "admin" and ator_id != row[3]:
            raise SemPermissao()

    with con:
        cursor = con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ?",
            (novo_estado, tarefa_id),
        )
        if cursor.rowcount != 1:
            # Protege contra alteração concorrente entre a leitura e a escrita.
            raise NaoEncontrado()
        con.execute(
            """
            INSERT INTO historico
                (tarefa_id, usuario_id, de, para, justificativa)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                tarefa_id,
                ator_id,
                estado_atual,
                novo_estado,
                justificativa,
            ),
        )


def listar_tarefas(
    con: sqlite3.Connection,
    ator_id: int,
    projeto_id: int,
    hoje: str,
) -> list[dict]:
    _acesso_projeto(con, ator_id, projeto_id)
    data_hoje = _validar_hoje(hoje)

    rows = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
          FROM tarefas
         WHERE projeto_id = ?
         ORDER BY id
        """,
        (projeto_id,),
    ).fetchall()

    tarefas = []
    for row in rows:
        tarefa = _tarefa_para_dict(row)
        prazo = date.fromisoformat(tarefa["prazo"])
        tarefa["atrasada"] = prazo < data_hoje and tarefa["estado"] != "concluida"
        tarefas.append(tarefa)
    return tarefas


def historico(
    con: sqlite3.Connection, ator_id: int, tarefa_id: int
) -> list[dict]:
    _acesso_tarefa(con, ator_id, tarefa_id)

    rows = con.execute(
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
            "usuario_id": row[0],
            "de": row[1],
            "para": row[2],
            "justificativa": row[3],
        }
        for row in rows
    ]


def arquivar_projeto(
    con: sqlite3.Connection, ator_id: int, projeto_id: int
) -> None:
    arquivado, papel_ator = _acesso_projeto(con, ator_id, projeto_id)
    _exigir_admin(papel_ator)

    if arquivado:
        raise Invalido()

    with con:
        cursor = con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )
        if cursor.rowcount != 1:
            raise NaoEncontrado()
