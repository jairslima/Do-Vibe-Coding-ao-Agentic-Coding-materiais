"""Regras de negócio das tarefas."""

import re
from datetime import date, datetime

from .erros import Invalido, NaoEncontrado, SemPermissao


PAPEIS = frozenset({"admin", "editor", "leitor"})
ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
PAPEIS_DE_ESCRITA = frozenset({"admin", "editor"})
_FORMATO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")


def _validar_papel(papel):
    if not isinstance(papel, str) or papel not in PAPEIS:
        raise Invalido()


def _validar_estado(estado):
    if not isinstance(estado, str) or estado not in ESTADOS:
        raise Invalido()


def _validar_titulo(titulo):
    if not isinstance(titulo, str):
        raise Invalido()
    titulo = titulo.strip()
    if not titulo:
        raise Invalido()
    return titulo


def _validar_prazo(prazo):
    if not isinstance(prazo, str) or _FORMATO_DATA.fullmatch(prazo) is None:
        raise Invalido()
    try:
        date.fromisoformat(prazo)
    except (TypeError, ValueError):
        raise Invalido()
    return prazo


def _normalizar_justificativa(justificativa, obrigatoria):
    if justificativa is None:
        if obrigatoria:
            raise Invalido()
        return None
    if not isinstance(justificativa, str):
        raise Invalido()
    justificativa = justificativa.strip()
    if obrigatoria and not justificativa:
        raise Invalido()
    return justificativa or None


def _data_de_referencia(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return date.fromisoformat(_validar_prazo(valor))


def _contexto_projeto(con, ator_id, projeto_id):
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


def _tarefa_visivel(con, ator_id, tarefa_id):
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


def _responsavel_e_membro(con, projeto_id, responsavel_id):
    linha = con.execute(
        """
        SELECT 1
        FROM membros
        WHERE projeto_id = ? AND usuario_id = ?
        """,
        (projeto_id, responsavel_id),
    ).fetchone()
    return linha is not None


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)

    if papel_ator != "admin":
        raise SemPermissao()
    if arquivado:
        raise Invalido()

    _validar_papel(papel)

    ja_e_membro = con.execute(
        """
        SELECT 1
        FROM membros
        WHERE projeto_id = ? AND usuario_id = ?
        """,
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_e_membro is not None:
        raise Invalido()

    with con:
        con.execute(
            """
            INSERT INTO membros (projeto_id, usuario_id, papel)
            VALUES (?, ?, ?)
            """,
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)

    if papel_ator not in PAPEIS_DE_ESCRITA:
        raise SemPermissao()
    if arquivado:
        raise Invalido()

    titulo = _validar_titulo(titulo)
    prazo = _validar_prazo(prazo)

    if not _responsavel_e_membro(con, projeto_id, responsavel_id):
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
        return cursor.lastrowid


def obter_tarefa(con, ator_id, tarefa_id):
    tarefa, _papel_ator, _arquivado = _tarefa_visivel(con, ator_id, tarefa_id)
    return tarefa


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    tarefa, papel_ator, arquivado = _tarefa_visivel(con, ator_id, tarefa_id)

    if papel_ator not in PAPEIS_DE_ESCRITA:
        raise SemPermissao()
    if arquivado:
        raise Invalido()

    _validar_estado(novo_estado)
    estado_atual = tarefa["estado"]
    if novo_estado == estado_atual:
        raise Invalido()

    if novo_estado == "concluida":
        if (
            papel_ator != "admin"
            and ator_id != tarefa["responsavel_id"]
        ):
            raise SemPermissao()

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido()
        justificativa = _normalizar_justificativa(
            justificativa, obrigatoria=True
        )
    else:
        justificativa = _normalizar_justificativa(
            justificativa, obrigatoria=False
        )

    with con:
        cursor = con.execute(
            """
            UPDATE tarefas
            SET estado = ?
            WHERE id = ? AND estado = ?
            """,
            (novo_estado, tarefa_id, estado_atual),
        )
        if cursor.rowcount != 1:
            raise Invalido()
        con.execute(
            """
            INSERT INTO historico
                (tarefa_id, usuario_id, de, para, justificativa)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tarefa_id, ator_id, estado_atual, novo_estado, justificativa),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _papel_ator, _arquivado = _contexto_projeto(con, ator_id, projeto_id)
    hoje = _data_de_referencia(hoje)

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
        prazo = date.fromisoformat(linha[4])
        tarefas.append(
            {
                "id": linha[0],
                "projeto_id": linha[1],
                "titulo": linha[2],
                "responsavel_id": linha[3],
                "prazo": linha[4],
                "estado": linha[5],
                "atrasada": prazo < hoje and linha[5] != "concluida",
            }
        )
    return tarefas


def historico(con, ator_id, tarefa_id):
    tarefa = con.execute(
        """
        SELECT 1
        FROM tarefas AS t
        JOIN membros AS m
          ON m.projeto_id = t.projeto_id AND m.usuario_id = ?
        WHERE t.id = ?
        """,
        (ator_id, tarefa_id),
    ).fetchone()
    if tarefa is None:
        raise NaoEncontrado()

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
    papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)

    if papel_ator != "admin":
        raise SemPermissao()
    if arquivado:
        raise Invalido()

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )