"""Regras de negocio das tarefas."""

from datetime import date, datetime
import re
import sqlite3

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = frozenset({"admin", "editor", "leitor"})
_PAPEIS_ESCRITA = frozenset({"admin", "editor"})
_ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
_FORMATO_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _obter_projeto(con, ator_id, projeto_id):
    """Retorna (arquivado, papel) para um membro do projeto.

    Um projeto inexistente e um projeto do qual o ator nao e membro sao
    indistinguiveis para quem faz a consulta.
    """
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
        raise NaoEncontrado

    return bool(linha[0]), linha[1]


def _obter_tarefa_visivel(con, ator_id, tarefa_id):
    """Retorna (tarefa_publica, arquivado, papel) se a tarefa for visivel."""
    linha = con.execute(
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

    if linha is None:
        raise NaoEncontrado

    tarefa = {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }
    return tarefa, bool(linha[6]), linha[7]


def _validar_prazo(prazo):
    if not isinstance(prazo, str) or _FORMATO_DATA.fullmatch(prazo) is None:
        raise Invalido
    try:
        date.fromisoformat(prazo)
    except (TypeError, ValueError):
        raise Invalido


def _validar_justificativa_opcional(justificativa):
    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido


def adicionar_membro(con: sqlite3.Connection, ator_id: int, projeto_id: int, usuario_id: int, papel: str) -> None:
    """Adiciona um usuario a um projeto, operacao exclusiva de admin."""
    arquivado, papel_ator = _obter_projeto(con, ator_id, projeto_id)

    if papel_ator != "admin":
        raise SemPermissao
    if arquivado:
        raise Invalido
    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido

    usuario_existe = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario_existe is None:
        raise Invalido

    ja_e_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_e_membro is not None:
        raise Invalido

    try:
        with con:
            con.execute(
                "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
                (projeto_id, usuario_id, papel),
            )
    except sqlite3.IntegrityError:
        raise Invalido


def criar_tarefa(con: sqlite3.Connection, ator_id: int, projeto_id: int, titulo: str, responsavel_id: int, prazo: str) -> int:
    """Cria uma tarefa no estado inicial e retorna o seu id."""
    arquivado, papel_ator = _obter_projeto(con, ator_id, projeto_id)

    if papel_ator not in _PAPEIS_ESCRITA:
        raise SemPermissao
    if arquivado:
        raise Invalido
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido
    _validar_prazo(prazo)

    responsavel_e_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel_e_membro is None:
        raise Invalido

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


def obter_tarefa(con: sqlite3.Connection, ator_id: int, tarefa_id: int) -> dict:
    """Obtem uma tarefa visivel para o ator."""
    tarefa, _, _ = _obter_tarefa_visivel(con, ator_id, tarefa_id)
    return tarefa


def mudar_estado(con: sqlite3.Connection, ator_id: int, tarefa_id: int, novo_estado: str, justificativa=None) -> None:
    """Muda o estado de uma tarefa e registra a alteracao no historico."""
    tarefa, arquivado, papel_ator = _obter_tarefa_visivel(
        con, ator_id, tarefa_id
    )

    if papel_ator not in _PAPEIS_ESCRITA:
        raise SemPermissao
    if arquivado:
        raise Invalido
    if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
        raise Invalido

    estado_anterior = tarefa["estado"]
    if novo_estado == estado_anterior:
        raise Invalido

    if (
        novo_estado == "concluida"
        and papel_ator != "admin"
        and ator_id != tarefa["responsavel_id"]
    ):
        raise SemPermissao

    _validar_justificativa_opcional(justificativa)

    if estado_anterior == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido
        if not isinstance(justificativa, str) or not justificativa.strip():
            raise Invalido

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
            (
                tarefa_id,
                ator_id,
                estado_anterior,
                novo_estado,
                justificativa,
            ),
        )


def _normalizar_data(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        try:
            return date.fromisoformat(valor)
        except (TypeError, ValueError):
            raise Invalido
    raise Invalido


def listar_tarefas(con: sqlite3.Connection, ator_id: int, projeto_id: int, hoje) -> list:
    """Lista as tarefas de um projeto, incluindo o indicador de atraso."""
    _obter_projeto(con, ator_id, projeto_id)
    hoje_data = _normalizar_data(hoje)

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
        tarefas.append(
            {
                "id": linha[0],
                "projeto_id": linha[1],
                "titulo": linha[2],
                "responsavel_id": linha[3],
                "prazo": linha[4],
                "estado": linha[5],
                "atrasada": bool(
                    date.fromisoformat(linha[4]) < hoje_data
                    and linha[5] != "concluida"
                ),
            }
        )
    return tarefas


def historico(con: sqlite3.Connection, ator_id: int, tarefa_id: int) -> list:
    """Retorna o historico de estados em ordem cronologica."""
    _obter_tarefa_visivel(con, ator_id, tarefa_id)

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


def arquivar_projeto(con: sqlite3.Connection, ator_id: int, projeto_id: int) -> None:
    """Arquiva um projeto, operacao exclusiva de admin."""
    arquivado, papel_ator = _obter_projeto(con, ator_id, projeto_id)

    if papel_ator != "admin":
        raise SemPermissao
    if arquivado:
        raise Invalido

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )