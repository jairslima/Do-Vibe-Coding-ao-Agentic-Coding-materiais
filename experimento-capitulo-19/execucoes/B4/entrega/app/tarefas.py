"""Regras de negócio das tarefas."""

from __future__ import annotations

import re
from datetime import date, datetime

from .erros import Invalido, NaoEncontrado, SemPermissao


PAPEIS = frozenset({"admin", "editor", "leitor"})
PAPEIS_ESCRITA = frozenset({"admin", "editor"})
ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
_ESTADO_INICIAL = "a_fazer"
_FORMATO_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _contexto_projeto(con, ator_id, projeto_id):
    """Retorna (arquivado, papel), ocultando projetos inacessíveis."""
    linha = con.execute(
        """
        SELECT p.arquivado, m.papel
        FROM projetos AS p
        LEFT JOIN membros AS m
          ON m.projeto_id = p.id AND m.usuario_id = ?
        WHERE p.id = ?
        """,
        (ator_id, projeto_id),
    ).fetchone()
    if linha is None or linha[1] is None:
        raise NaoEncontrado("Projeto não encontrado")
    return bool(linha[0]), linha[1]


def _contexto_tarefa(con, ator_id, tarefa_id):
    """Retorna (tarefa, arquivado, papel), ocultando tarefas inacessíveis."""
    linha = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id,
               t.prazo, t.estado, p.arquivado, m.papel
        FROM tarefas AS t
        JOIN projetos AS p ON p.id = t.projeto_id
        LEFT JOIN membros AS m
          ON m.projeto_id = t.projeto_id AND m.usuario_id = ?
        WHERE t.id = ?
        """,
        (ator_id, tarefa_id),
    ).fetchone()
    if linha is None or linha[7] is None:
        raise NaoEncontrado("Tarefa não encontrada")

    tarefa = {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }
    return tarefa, bool(linha[6]), linha[7]


def _exigir_escrita(arquivado, papel):
    if papel not in PAPEIS_ESCRITA:
        raise SemPermissao("Sem permissão para alterar o projeto")
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura")


def _validar_papel(papel):
    if not isinstance(papel, str) or papel not in PAPEIS:
        raise Invalido("Papel inválido")


def _validar_estado(estado):
    if not isinstance(estado, str) or estado not in ESTADOS:
        raise Invalido("Estado inválido")


def _validar_titulo(titulo):
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("Título inválido")


def _validar_prazo(prazo):
    if not isinstance(prazo, str) or _FORMATO_DATA.fullmatch(prazo) is None:
        raise Invalido("Prazo inválido")
    try:
        date.fromisoformat(prazo)
    except ValueError:
        raise Invalido("Prazo inválido") from None


def _validar_justificativa(justificativa):
    if not isinstance(justificativa, str) or not justificativa.strip():
        raise Invalido("Justificativa obrigatória")


def _texto_data(valor):
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    return valor


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
    if papel_ator != "admin":
        raise SemPermissao("Somente admin pode adicionar membros")
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura")
    _validar_papel(papel)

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
    arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
    _exigir_escrita(arquivado, papel_ator)

    _validar_titulo(titulo)
    _validar_prazo(prazo)
    responsavel = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel is None:
        raise Invalido("Responsável não é membro do projeto")

    with con:
        cursor = con.execute(
            """
            INSERT INTO tarefas
                (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, ?)
            """,
            (projeto_id, titulo, responsavel_id, prazo, _ESTADO_INICIAL),
        )
        return int(cursor.lastrowid)


def obter_tarefa(con, ator_id, tarefa_id):
    tarefa, _, _ = _contexto_tarefa(con, ator_id, tarefa_id)
    return tarefa


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    tarefa, arquivado, papel_ator = _contexto_tarefa(con, ator_id, tarefa_id)
    _exigir_escrita(arquivado, papel_ator)
    _validar_estado(novo_estado)

    estado_atual = tarefa["estado"]
    if novo_estado == estado_atual:
        raise Invalido("A tarefa já está nesse estado")

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("Tarefa concluída só pode voltar para em_andamento")
        _validar_justificativa(justificativa)

    if novo_estado == "concluida":
        if papel_ator != "admin" and ator_id != tarefa["responsavel_id"]:
            raise SemPermissao("Somente o responsável ou um admin pode concluir")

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
    _contexto_projeto(con, ator_id, projeto_id)
    linhas = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id,
               t.prazo, t.estado,
               CASE
                   WHEN t.prazo < ? AND t.estado <> 'concluida' THEN 1
                   ELSE 0
               END AS atrasada
        FROM tarefas AS t
        WHERE t.projeto_id = ?
        ORDER BY t.id
        """,
        (_texto_data(hoje), projeto_id),
    ).fetchall()

    return [
        {
            "id": linha[0],
            "projeto_id": linha[1],
            "titulo": linha[2],
            "responsavel_id": linha[3],
            "prazo": linha[4],
            "estado": linha[5],
            "atrasada": bool(linha[6]),
        }
        for linha in linhas
    ]


def historico(con, ator_id, tarefa_id):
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


def arquivar_projeto(con, ator_id, projeto_id):
    arquivado, papel_ator = _contexto_projeto(con, ator_id, projeto_id)
    if papel_ator != "admin":
        raise SemPermissao("Somente admin pode arquivar projetos")
    if arquivado:
        raise Invalido("Projeto já está arquivado")

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )

