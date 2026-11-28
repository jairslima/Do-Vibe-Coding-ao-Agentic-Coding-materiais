"""Regras de negocio das tarefas."""

from __future__ import annotations

import datetime as _datetime
import re

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = frozenset({"admin", "editor", "leitor"})
_ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
_DATA_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def _data_iso(valor, nome):
    """Valida e normaliza uma data no formato estrito AAAA-MM-DD."""
    if isinstance(valor, _datetime.datetime):
        raise Invalido(f"{nome} invalido")

    if isinstance(valor, _datetime.date):
        return valor.isoformat()

    if not isinstance(valor, str) or not _DATA_ISO.fullmatch(valor):
        raise Invalido(f"{nome} invalido")

    try:
        return _datetime.date.fromisoformat(valor).isoformat()
    except ValueError as exc:
        raise Invalido(f"{nome} invalido") from exc


def _contexto_membro(con, ator_id, projeto_id):
    """Retorna (papel, arquivado) ou NaoEncontrado para projeto invisivel."""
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


def _contexto_tarefa(con, ator_id, tarefa_id):
    """Retorna a tarefa e o contexto do ator, sem revelar tarefas alheias."""
    linha = con.execute(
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

    if linha is None:
        raise NaoEncontrado()

    tarefa = {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }
    return tarefa, linha[6], bool(linha[7])




def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel) -> None:
    """Adiciona um usuario ao projeto. Somente admin pode executar."""
    papel_ator, arquivado = _contexto_membro(con, ator_id, projeto_id)

    if papel_ator != "admin":
        raise SemPermissao()

    if arquivado:
        raise Invalido("projeto arquivado")

    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido("papel invalido")

    if con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone() is None:
        raise Invalido("usuario inexistente")

    if con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone() is not None:
        raise Invalido("usuario ja e membro")

    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo) -> int:
    """Cria uma tarefa no estado inicial e retorna seu identificador."""
    papel_ator, arquivado = _contexto_membro(con, ator_id, projeto_id)

    if papel_ator not in {"admin", "editor"}:
        raise SemPermissao()

    if arquivado:
        raise Invalido("projeto arquivado")

    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("titulo invalido")
    titulo = titulo.strip()

    prazo = _data_iso(prazo, "prazo")

    if con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone() is None:
        raise Invalido("responsavel nao e membro do projeto")

    with con:
        cursor = con.execute(
            """
            INSERT INTO tarefas
                (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, 'a_fazer')
            """,
            (projeto_id, titulo, responsavel_id, prazo),
        )
        return cursor.lastrowid


def obter_tarefa(con, ator_id, tarefa_id) -> dict:
    """Obtem uma tarefa visivel para o ator."""
    tarefa, _papel, _arquivado = _contexto_tarefa(con, ator_id, tarefa_id)
    return tarefa


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None) -> None:
    """Muda o estado de uma tarefa e registra a mudanca no historico."""
    tarefa, papel_ator, arquivado = _contexto_tarefa(con, ator_id, tarefa_id)

    if papel_ator not in {"admin", "editor"}:
        raise SemPermissao()

    if arquivado:
        raise Invalido("projeto arquivado")

    if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
        raise Invalido("estado invalido")

    estado_atual = tarefa["estado"]
    if novo_estado == estado_atual:
        raise Invalido("estado nao mudou")

    if novo_estado == "concluida":
        if papel_ator != "admin" and tarefa["responsavel_id"] != ator_id:
            raise SemPermissao()

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("transicao invalida")
        if not isinstance(justificativa, str) or not justificativa.strip():
            raise Invalido("justificativa obrigatoria")

    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido("justificativa invalida")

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


def listar_tarefas(con, ator_id, projeto_id, hoje) -> list:
    """Lista tarefas visiveis do projeto e marca as atrasadas."""
    _papel, _arquivado = _contexto_membro(con, ator_id, projeto_id)
    hoje = _data_iso(hoje, "hoje")

    linhas = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
        FROM tarefas
        WHERE projeto_id = ?
        ORDER BY id
        """,
        (projeto_id,),
    ).fetchall()

    return [
        {
            "id": linha[0],
            "projeto_id": linha[1],
            "titulo": linha[2],
            "responsavel_id": linha[3],
            "prazo": linha[4],
            "estado": linha[5],
            "atrasada": linha[5] != "concluida" and linha[4] < hoje,
        }
        for linha in linhas
    ]


def historico(con, ator_id, tarefa_id) -> list:
    """Retorna o historico da tarefa em ordem cronologica."""
    _contexto_tarefa(con, ator_id, tarefa_id)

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
    """Arquiva um projeto. Somente admin pode executar."""
    papel_ator, arquivado = _contexto_membro(con, ator_id, projeto_id)

    if papel_ator != "admin":
        raise SemPermissao()

    if arquivado:
        raise Invalido("projeto ja arquivado")

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )

