"""Regras de negócio das tarefas."""

from datetime import date, datetime
import re
import sqlite3

from .erros import Invalido, NaoEncontrado, SemPermissao


PAPEIS = ("admin", "editor", "leitor")
ESTADOS = ("a_fazer", "em_andamento", "concluida")
_PADRAO_DATA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

_SQL_TAREFA_VISIVEL = """
    SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo, t.estado,
           m.papel, p.arquivado
      FROM tarefas AS t
      JOIN membros AS m
        ON m.projeto_id = t.projeto_id
       AND m.usuario_id = ?
      JOIN projetos AS p
        ON p.id = t.projeto_id
     WHERE t.id = ?
"""


def _membro_do_projeto(con, ator_id, projeto_id):
    """Retorna (papel, arquivado) ou esconde o projeto de quem não é membro."""
    row = con.execute(
        """
        SELECT m.papel, p.arquivado
          FROM membros AS m
          JOIN projetos AS p ON p.id = m.projeto_id
         WHERE m.projeto_id = ? AND m.usuario_id = ?
        """,
        (projeto_id, ator_id),
    ).fetchone()
    if row is None:
        raise NaoEncontrado()
    return row[0], bool(row[1])


def _tarefa_visivel(con, ator_id, tarefa_id):
    """Retorna os dados da tarefa e do vínculo, ou NaoEncontrado."""
    row = con.execute(_SQL_TAREFA_VISIVEL, (ator_id, tarefa_id)).fetchone()
    if row is None:
        raise NaoEncontrado()
    return row


def _exigir_escrita(papel):
    if papel not in ("admin", "editor"):
        raise SemPermissao()


def _exigir_projeto_ativo(arquivado):
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")


def _validar_prazo(prazo):
    if (
        not isinstance(prazo, str)
        or _PADRAO_DATA.fullmatch(prazo) is None
        or _converter_data(prazo) is None
    ):
        raise Invalido("Prazo inválido.")


def _converter_data(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        try:
            return date.fromisoformat(valor)
        except ValueError:
            return None
    return None


def _tarefa_para_dict(row):
    return {
        "id": row[0],
        "projeto_id": row[1],
        "titulo": row[2],
        "responsavel_id": row[3],
        "prazo": row[4],
        "estado": row[5],
    }


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    with con:
        papel_ator, arquivado = _membro_do_projeto(con, ator_id, projeto_id)
        if papel_ator != "admin":
            raise SemPermissao()
        _exigir_projeto_ativo(arquivado)

        if papel not in PAPEIS:
            raise Invalido("Papel desconhecido.")

        usuario = con.execute(
            "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        if usuario is None:
            raise Invalido("Usuário inexistente.")

        try:
            con.execute(
                "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
                (projeto_id, usuario_id, papel),
            )
        except sqlite3.IntegrityError as exc:
            raise Invalido("Usuário já é membro do projeto.") from exc


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    with con:
        papel, arquivado = _membro_do_projeto(con, ator_id, projeto_id)
        _exigir_escrita(papel)
        _exigir_projeto_ativo(arquivado)

        if not isinstance(titulo, str) or not titulo.strip():
            raise Invalido("Título vazio.")
        _validar_prazo(prazo)

        responsavel = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, responsavel_id),
        ).fetchone()
        if responsavel is None:
            raise Invalido("Responsável não é membro do projeto.")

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
    row = _tarefa_visivel(con, ator_id, tarefa_id)
    return _tarefa_para_dict(row)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    with con:
        row = _tarefa_visivel(con, ator_id, tarefa_id)
        papel = row[6]
        arquivado = bool(row[7])

        _exigir_escrita(papel)
        _exigir_projeto_ativo(arquivado)

        estado_atual = row[5]
        responsavel_id = row[3]

        if novo_estado not in ESTADOS:
            raise Invalido("Estado desconhecido.")
        if novo_estado == estado_atual:
            raise Invalido("Estado novo é igual ao atual.")
        if justificativa is not None and not isinstance(justificativa, str):
            raise Invalido("Justificativa inválida.")

        if novo_estado == "concluida":
            if papel != "admin" and ator_id != responsavel_id:
                raise SemPermissao()

        if estado_atual == "concluida":
            if novo_estado != "em_andamento":
                raise Invalido("Tarefa concluída só pode ser reaberta.")
            if justificativa is None or not justificativa.strip():
                raise Invalido("Reabertura exige justificativa.")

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
    _membro_do_projeto(con, ator_id, projeto_id)

    hoje_data = _converter_data(hoje)
    if hoje_data is None:
        raise Invalido("Data de hoje inválida.")

    rows = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
          FROM tarefas
         WHERE projeto_id = ?
         ORDER BY id
        """,
        (projeto_id,),
    ).fetchall()

    resultado = []
    for row in rows:
        tarefa = _tarefa_para_dict(row)
        prazo_data = _converter_data(row[4])
        tarefa["atrasada"] = bool(
            prazo_data is not None
            and prazo_data < hoje_data
            and row[5] != "concluida"
        )
        resultado.append(tarefa)
    return resultado


def historico(con, ator_id, tarefa_id):
    _tarefa_visivel(con, ator_id, tarefa_id)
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


def arquivar_projeto(con, ator_id, projeto_id):
    with con:
        papel, arquivado = _membro_do_projeto(con, ator_id, projeto_id)
        if papel != "admin":
            raise SemPermissao()
        _exigir_projeto_ativo(arquivado)
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?", (projeto_id,)
        )