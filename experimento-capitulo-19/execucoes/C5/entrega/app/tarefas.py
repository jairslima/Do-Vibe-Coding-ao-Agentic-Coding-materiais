"""Regras de negócio das tarefas."""

import re
from datetime import date

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = frozenset(("admin", "editor", "leitor"))
_ESTADOS = frozenset(("a_fazer", "em_andamento", "concluida"))
_FORMATO_DATA = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _validar_data(valor):
    if not isinstance(valor, str) or _FORMATO_DATA.fullmatch(valor) is None:
        raise Invalido("Data inválida.")
    try:
        date.fromisoformat(valor)
    except ValueError:
        raise Invalido("Data inválida.") from None
    return valor


def _projeto_para_ator(con, ator_id, projeto_id):
    linha = con.execute(
        "SELECT p.arquivado, m.papel "
        "FROM projetos AS p "
        "JOIN membros AS m ON m.projeto_id = p.id "
        "WHERE p.id = ? AND m.usuario_id = ?",
        (projeto_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return bool(linha[0]), linha[1]


def _tarefa_para_ator(con, ator_id, tarefa_id):
    linha = con.execute(
        "SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo, "
        "       t.estado, p.arquivado, m.papel "
        "FROM tarefas AS t "
        "JOIN projetos AS p ON p.id = t.projeto_id "
        "JOIN membros AS m ON m.projeto_id = t.projeto_id "
        "                  AND m.usuario_id = ? "
        "WHERE t.id = ?",
        (ator_id, tarefa_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return linha


def _exigir_editor(papel):
    if papel not in ("admin", "editor"):
        raise SemPermissao()


def _exigir_admin(papel):
    if papel != "admin":
        raise SemPermissao()


def _exigir_projeto_ativo(arquivado):
    if arquivado:
        raise Invalido("O projeto está arquivado.")


def _tarefa_para_dict(linha):
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    arquivado, papel_ator = _projeto_para_ator(con, ator_id, projeto_id)
    _exigir_admin(papel_ator)
    _exigir_projeto_ativo(arquivado)

    if papel not in _PAPEIS:
        raise Invalido("Papel desconhecido.")

    ja_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_membro is not None:
        raise Invalido("Usuário já é membro do projeto.")

    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    arquivado, papel = _projeto_para_ator(con, ator_id, projeto_id)
    _exigir_editor(papel)
    _exigir_projeto_ativo(arquivado)

    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("Título obrigatório.")
    _validar_data(prazo)

    responsavel = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel is None:
        raise Invalido("Responsável não é membro do projeto.")

    with con:
        cursor = con.execute(
            "INSERT INTO tarefas "
            "(projeto_id, titulo, responsavel_id, prazo, estado) "
            "VALUES (?, ?, ?, ?, 'a_fazer')",
            (projeto_id, titulo, responsavel_id, prazo),
        )
        return cursor.lastrowid


def obter_tarefa(con, ator_id, tarefa_id):
    linha = _tarefa_para_ator(con, ator_id, tarefa_id)
    return _tarefa_para_dict(linha)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    linha = _tarefa_para_ator(con, ator_id, tarefa_id)
    papel = linha[7]
    _exigir_editor(papel)
    _exigir_projeto_ativo(bool(linha[6]))

    if novo_estado not in _ESTADOS:
        raise Invalido("Estado desconhecido.")

    estado_anterior = linha[5]
    if novo_estado == estado_anterior:
        raise Invalido("A tarefa já está nesse estado.")

    if novo_estado == "concluida":
        if papel != "admin" and linha[3] != ator_id:
            raise SemPermissao()

    if estado_anterior == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("Tarefa concluída só pode ser reaberta.")
        if (
            not isinstance(justificativa, str)
            or not justificativa.strip()
        ):
            raise Invalido("Justificativa obrigatória para reabrir.")

    with con:
        con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ?",
            (novo_estado, tarefa_id),
        )
        con.execute(
            "INSERT INTO historico "
            "(tarefa_id, usuario_id, de, para, justificativa) "
            "VALUES (?, ?, ?, ?, ?)",
            (tarefa_id, ator_id, estado_anterior, novo_estado, justificativa),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _projeto_para_ator(con, ator_id, projeto_id)
    _validar_data(hoje)

    linhas = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado "
        "FROM tarefas WHERE projeto_id = ? ORDER BY id",
        (projeto_id,),
    ).fetchall()

    resultado = []
    for linha in linhas:
        tarefa = _tarefa_para_dict(linha)
        tarefa["atrasada"] = linha[4] < hoje and linha[5] != "concluida"
        resultado.append(tarefa)
    return resultado


def historico(con, ator_id, tarefa_id):
    _tarefa_para_ator(con, ator_id, tarefa_id)

    linhas = con.execute(
        "SELECT usuario_id, de, para, justificativa "
        "FROM historico WHERE tarefa_id = ? ORDER BY id",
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
    arquivado, papel = _projeto_para_ator(con, ator_id, projeto_id)
    _exigir_admin(papel)
    _exigir_projeto_ativo(arquivado)

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )
