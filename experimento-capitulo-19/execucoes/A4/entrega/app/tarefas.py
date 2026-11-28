"""Regras de negócio para gestão de tarefas por equipes."""

from __future__ import annotations

import re
import sqlite3
from datetime import date

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = {"admin", "editor", "leitor"}
_ESTADOS = {"a_fazer", "em_andamento", "concluida"}
_ESTADO_INICIAL = "a_fazer"
_ESTADO_CONCLUIDA = "concluida"
_DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validar_data(valor: object) -> str:
    """Valida uma data no formato estrito AAAA-MM-DD."""
    if not isinstance(valor, str) or _DATA_ISO.fullmatch(valor) is None:
        raise Invalido("Data inválida.")
    try:
        date.fromisoformat(valor)
    except ValueError as exc:
        raise Invalido("Data inválida.") from exc
    return valor


def _validar_titulo(titulo: object) -> str:
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("Título inválido.")
    return titulo


def _validar_papel(papel: object) -> str:
    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido("Papel desconhecido.")
    return papel


def _validar_estado(estado: object) -> str:
    if not isinstance(estado, str) or estado not in _ESTADOS:
        raise Invalido("Estado desconhecido.")
    return estado


def _validar_justificativa_opcional(justificativa: object) -> str | None:
    if justificativa is None:
        return None
    if not isinstance(justificativa, str):
        raise Invalido("Justificativa inválida.")
    return justificativa


def _validar_justificativa_obrigatoria(justificativa: object) -> str:
    if not isinstance(justificativa, str) or not justificativa.strip():
        raise Invalido("Justificativa obrigatória.")
    return justificativa


def _buscar_membro(con: sqlite3.Connection, projeto_id: int, usuario_id: int):
    """Retorna (arquivado, papel) somente se o usuário for membro do projeto."""
    return con.execute(
        """
        SELECT p.arquivado, m.papel
          FROM projetos AS p
          JOIN membros AS m ON m.projeto_id = p.id
         WHERE p.id = ? AND m.usuario_id = ?
        """,
        (projeto_id, usuario_id),
    ).fetchone()


def _exigir_membro(con: sqlite3.Connection, projeto_id: int, usuario_id: int):
    membro = _buscar_membro(con, projeto_id, usuario_id)
    if membro is None:
        # Projeto inexistente e projeto invisível produzem o mesmo erro.
        raise NaoEncontrado("Projeto não encontrado.")
    arquivado, papel = membro
    return bool(arquivado), papel


def _exigir_papel(con: sqlite3.Connection, projeto_id: int, usuario_id: int, papeis: set[str]):
    arquivado, papel = _exigir_membro(con, projeto_id, usuario_id)
    if papel not in papeis:
        raise SemPermissao("Usuário sem permissão para esta ação.")
    return arquivado, papel


def _buscar_tarefa_visivel(
    con: sqlite3.Connection, tarefa_id: int, usuario_id: int
):
    """Busca a tarefa junto da membresia, ocultando tarefas inacessíveis."""
    return con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo, t.estado,
               p.arquivado, m.papel
          FROM tarefas AS t
          JOIN projetos AS p ON p.id = t.projeto_id
          JOIN membros AS m ON m.projeto_id = t.projeto_id
         WHERE t.id = ? AND m.usuario_id = ?
        """,
        (tarefa_id, usuario_id),
    ).fetchone()


def _exigir_tarefa_visivel(
    con: sqlite3.Connection, tarefa_id: int, usuario_id: int
):
    tarefa = _buscar_tarefa_visivel(con, tarefa_id, usuario_id)
    if tarefa is None:
        # Não revela a existência de tarefas de projetos alheios.
        raise NaoEncontrado("Tarefa não encontrada.")
    return tarefa


def _tarefa_para_dict(tarefa) -> dict:
    return {
        "id": tarefa[0],
        "projeto_id": tarefa[1],
        "titulo": tarefa[2],
        "responsavel_id": tarefa[3],
        "prazo": tarefa[4],
        "estado": tarefa[5],
    }


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel) -> None:
    """Adiciona um usuário ao projeto. Apenas administradores podem fazê-lo."""
    arquivado, _ = _exigir_papel(con, projeto_id, ator_id, {"admin"})
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")

    papel = _validar_papel(papel)

    usuario = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise Invalido("Usuário inexistente.")

    existente = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if existente is not None:
        raise Invalido("Usuário já é membro do projeto.")

    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo) -> int:
    """Cria uma tarefa e retorna seu identificador."""
    arquivado, _ = _exigir_papel(con, projeto_id, ator_id, {"admin", "editor"})
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")

    titulo = _validar_titulo(titulo)
    prazo = _validar_data(prazo)

    responsavel = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel is None:
        raise Invalido("Responsável não é membro do projeto.")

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


def obter_tarefa(con, ator_id, tarefa_id) -> dict:
    """Retorna os dados de uma tarefa visível para o ator."""
    tarefa = _exigir_tarefa_visivel(con, tarefa_id, ator_id)
    return _tarefa_para_dict(tarefa)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None) -> None:
    """Muda o estado de uma tarefa e registra a alteração no histórico."""
    tarefa = _exigir_tarefa_visivel(con, tarefa_id, ator_id)

    projeto_id = tarefa[1]
    responsavel_id = tarefa[3]
    estado_atual = tarefa[5]
    arquivado = tarefa[6]
    papel = tarefa[7]

    if papel not in {"admin", "editor"}:
        raise SemPermissao("Usuário sem permissão para esta ação.")
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")
    novo_estado = _validar_estado(novo_estado)
    if novo_estado == estado_atual:
        raise Invalido("A tarefa já está neste estado.")

    if estado_atual == _ESTADO_CONCLUIDA and novo_estado == "a_fazer":
        raise Invalido("Tarefa concluída não pode voltar para a_fazer.")

    if (
        estado_atual == _ESTADO_CONCLUIDA
        and novo_estado == "em_andamento"
    ):
        justificativa = _validar_justificativa_obrigatoria(justificativa)
    else:
        justificativa = _validar_justificativa_opcional(justificativa)

    if novo_estado == _ESTADO_CONCLUIDA:
        if papel != "admin" and ator_id != responsavel_id:
            raise SemPermissao("Somente o responsável ou um admin pode concluir a tarefa.")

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


def listar_tarefas(con, ator_id, projeto_id, hoje) -> list[dict]:
    """Lista as tarefas visíveis de um projeto e indica as atrasadas."""
    _exigir_membro(con, projeto_id, ator_id)
    hoje = _validar_data(hoje)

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
            tarefa["prazo"] < hoje and tarefa["estado"] != _ESTADO_CONCLUIDA
        )
        tarefas.append(tarefa)
    return tarefas


def historico(con, ator_id, tarefa_id) -> list[dict]:
    """Retorna o histórico de uma tarefa em ordem cronológica."""
    _exigir_tarefa_visivel(con, tarefa_id, ator_id)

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
    """Arquiva um projeto. Apenas administradores podem fazê-lo."""
    arquivado, _ = _exigir_papel(con, projeto_id, ator_id, {"admin"})
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )