"""Regras de negócio das tarefas."""

from __future__ import annotations

import datetime as _datetime
import re
import sqlite3

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = frozenset({"admin", "editor", "leitor"})
_PAPEIS_ESCRITA = frozenset({"admin", "editor"})
_ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
_DATA_ISO = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _validar_data(valor, campo="prazo"):
    if not isinstance(valor, str) or _DATA_ISO.fullmatch(valor) is None:
        raise Invalido(f"{campo} deve estar no formato AAAA-MM-DD")
    try:
        return _datetime.date.fromisoformat(valor)
    except ValueError as exc:
        raise Invalido(f"{campo} inválido") from exc


def _data_de_hoje(valor):
    if isinstance(valor, _datetime.datetime):
        return valor.date()
    if isinstance(valor, _datetime.date):
        return valor
    return _validar_data(valor, "hoje")


def _contexto_projeto(con, ator_id, projeto_id):
    """Retorna o papel do ator e o estado de arquivamento do projeto."""
    linha = con.execute(
        """
        SELECT m.papel, p.arquivado
        FROM projetos AS p
        JOIN membros AS m ON m.projeto_id = p.id
        WHERE p.id = ? AND m.usuario_id = ?
        """,
        (projeto_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("Projeto não encontrado")
    return linha[0], bool(linha[1])


def _contexto_tarefa(con, ator_id, tarefa_id):
    """Retorna dados da tarefa visível para o ator."""
    linha = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo,
               t.estado, m.papel, p.arquivado
        FROM tarefas AS t
        JOIN projetos AS p ON p.id = t.projeto_id
        JOIN membros AS m ON m.projeto_id = t.projeto_id
        WHERE t.id = ? AND m.usuario_id = ?
        """,
        (tarefa_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("Tarefa não encontrada")
    return linha


def _exigir_escrita(papel, arquivado):
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura")
    if papel not in _PAPEIS_ESCRITA:
        raise SemPermissao("Usuário sem permissão para alterar o projeto")


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel) -> None:
    with con:
        papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)
        if arquivado:
            raise Invalido("Projeto arquivado é somente leitura")
        if papel_ator != "admin":
            raise SemPermissao("Somente administradores podem adicionar membros")
        if not isinstance(papel, str) or papel not in _PAPEIS:
            raise Invalido("Papel inválido")

        usuario = con.execute(
            "SELECT 1 FROM usuarios WHERE id = ?",
            (usuario_id,),
        ).fetchone()
        if usuario is None:
            raise Invalido("Usuário inválido")

        existente = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, usuario_id),
        ).fetchone()
        if existente is not None:
            raise Invalido("Usuário já é membro do projeto")

        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo) -> int:
    with con:
        papel, arquivado = _contexto_projeto(con, ator_id, projeto_id)
        _exigir_escrita(papel, arquivado)

        if not isinstance(titulo, str) or not titulo.strip():
            raise Invalido("Título inválido")
        _validar_data(prazo)

        responsavel = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, responsavel_id),
        ).fetchone()
        if responsavel is None:
            raise Invalido("Responsável não é membro do projeto")

        cursor = con.execute(
            """
            INSERT INTO tarefas (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, 'a_fazer')
            """,
            (projeto_id, titulo, responsavel_id, prazo),
        )
        return cursor.lastrowid


def obter_tarefa(con, ator_id, tarefa_id) -> dict:
    linha = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo, t.estado
        FROM tarefas AS t
        JOIN membros AS m ON m.projeto_id = t.projeto_id
        WHERE t.id = ? AND m.usuario_id = ?
        """,
        (tarefa_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("Tarefa não encontrada")
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None) -> None:
    with con:
        linha = _contexto_tarefa(con, ator_id, tarefa_id)
        estado_atual = linha[5]
        responsavel_id = linha[3]
        papel = linha[6]
        arquivado = bool(linha[7])

        _exigir_escrita(papel, arquivado)

        if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
            raise Invalido("Estado inválido")
        if novo_estado == estado_atual:
            raise Invalido("A tarefa já está nesse estado")
        if justificativa is not None and not isinstance(justificativa, str):
            raise Invalido("Justificativa inválida")

        if estado_atual == "concluida":
            if novo_estado != "em_andamento":
                raise Invalido("Tarefa concluída só pode voltar para em_andamento")
            if not justificativa or not justificativa.strip():
                raise Invalido("Justificativa é obrigatória ao reabrir a tarefa")

        if (
            novo_estado == "concluida"
            and papel != "admin"
            and ator_id != responsavel_id
        ):
            raise SemPermissao("Somente o responsável ou um administrador pode concluir")

        con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ? AND estado = ?",
            (novo_estado, tarefa_id, estado_atual),
        )
        con.execute(
            """
            INSERT INTO historico (tarefa_id, usuario_id, de, para, justificativa)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tarefa_id, ator_id, estado_atual, novo_estado, justificativa),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje) -> list[dict]:
    _contexto_projeto(con, ator_id, projeto_id)
    hoje_data = _data_de_hoje(hoje)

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
        prazo_data = _validar_data(linha[4])
        resultado.append(
            {
                "id": linha[0],
                "projeto_id": linha[1],
                "titulo": linha[2],
                "responsavel_id": linha[3],
                "prazo": linha[4],
                "estado": linha[5],
                "atrasada": prazo_data < hoje_data and linha[5] != "concluida",
            }
        )
    return resultado


def historico(con, ator_id, tarefa_id) -> list[dict]:
    visivel = con.execute(
        """
        SELECT 1
        FROM tarefas AS t
        JOIN membros AS m ON m.projeto_id = t.projeto_id
        WHERE t.id = ? AND m.usuario_id = ?
        """,
        (tarefa_id, ator_id),
    ).fetchone()
    if visivel is None:
        raise NaoEncontrado("Tarefa não encontrada")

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


def arquivar_projeto(con, ator_id, projeto_id) -> None:
    with con:
        papel, arquivado = _contexto_projeto(con, ator_id, projeto_id)
        if arquivado:
            raise Invalido("Projeto já está arquivado")
        if papel != "admin":
            raise SemPermissao("Somente administradores podem arquivar projetos")

        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )
