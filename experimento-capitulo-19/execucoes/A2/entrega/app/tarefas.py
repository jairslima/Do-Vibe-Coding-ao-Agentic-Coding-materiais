"""Regras de negócio para projetos, membros, tarefas e histórico."""

import re
from datetime import date, datetime

from .erros import Invalido, NaoEncontrado, SemPermissao

_PAPEIS = frozenset(("admin", "editor", "leitor"))
_ESTADOS = frozenset(("a_fazer", "em_andamento", "concluida"))
_DATA_ISO = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


def _acesso_projeto(con, ator_id, projeto_id):
    """Retorna (papel, arquivado) se o ator for membro, ou None."""
    linha = con.execute(
        """
        SELECT p.arquivado, m.papel
          FROM projetos AS p
          JOIN membros AS m ON m.projeto_id = p.id
         WHERE p.id = ? AND m.usuario_id = ?
        """,
        (projeto_id, ator_id),
    ).fetchone()
    if linha is None:
        return None
    return linha[1], bool(linha[0])


def _exigir_acesso_projeto(con, ator_id, projeto_id):
    acesso = _acesso_projeto(con, ator_id, projeto_id)
    if acesso is None:
        raise NaoEncontrado("Projeto não encontrado.")
    return acesso


def _buscar_tarefa(con, tarefa_id):
    linha = con.execute(
        """
        SELECT id, projeto_id, titulo, responsavel_id, prazo, estado
          FROM tarefas
         WHERE id = ?
        """,
        (tarefa_id,),
    ).fetchone()
    if linha is None:
        return None
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


def _tarefa_com_acesso(con, ator_id, tarefa_id):
    tarefa = _buscar_tarefa(con, tarefa_id)
    if tarefa is None:
        raise NaoEncontrado("Tarefa não encontrada.")

    acesso = _acesso_projeto(con, ator_id, tarefa["projeto_id"])
    if acesso is None:
        # Mesmo erro e mensagem de uma tarefa inexistente.
        raise NaoEncontrado("Tarefa não encontrada.")
    return tarefa, acesso


def _converter_data(valor):
    if not isinstance(valor, str) or _DATA_ISO.fullmatch(valor) is None:
        raise Invalido("Data inválida.")
    try:
        return date.fromisoformat(valor)
    except ValueError as exc:
        raise Invalido("Data inválida.") from exc


def _converter_hoje(hoje):
    if isinstance(hoje, datetime):
        return hoje.date()
    if isinstance(hoje, date):
        return hoje
    return _converter_data(hoje)


def _papel_valido(papel):
    return isinstance(papel, str) and papel in _PAPEIS


def _estado_valido(estado):
    return isinstance(estado, str) and estado in _ESTADOS


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    papel_ator, arquivado = _exigir_acesso_projeto(con, ator_id, projeto_id)

    if papel_ator != "admin":
        raise SemPermissao("Somente administradores podem adicionar membros.")
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")
    if not _papel_valido(papel):
        raise Invalido("Papel desconhecido.")

    ja_existe = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_existe is not None:
        raise Invalido("Usuário já é membro do projeto.")

    con.execute(
        "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
        (projeto_id, usuario_id, papel),
    )
    con.commit()


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    papel, arquivado = _exigir_acesso_projeto(con, ator_id, projeto_id)

    if papel not in ("admin", "editor"):
        raise SemPermissao("Sem permissão para criar tarefas.")
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("Título inválido.")
    _converter_data(prazo)

    responsavel_e_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel_e_membro is None:
        raise Invalido("Responsável não é membro do projeto.")

    cursor = con.execute(
        """
        INSERT INTO tarefas
            (projeto_id, titulo, responsavel_id, prazo, estado)
        VALUES (?, ?, ?, ?, 'a_fazer')
        """,
        (projeto_id, titulo, responsavel_id, prazo),
    )
    con.commit()
    return int(cursor.lastrowid)


def obter_tarefa(con, ator_id, tarefa_id):
    tarefa, _ = _tarefa_com_acesso(con, ator_id, tarefa_id)
    return dict(tarefa)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    tarefa, (papel, arquivado) = _tarefa_com_acesso(con, ator_id, tarefa_id)

    if papel not in ("admin", "editor"):
        raise SemPermissao("Sem permissão para mudar o estado.")
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")
    if not _estado_valido(novo_estado) or novo_estado == tarefa["estado"]:
        raise Invalido("Estado inválido.")
    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido("Justificativa inválida.")

    if (
        novo_estado == "concluida"
        and tarefa["estado"] != "concluida"
        and papel != "admin"
        and ator_id != tarefa["responsavel_id"]
    ):
        raise SemPermissao("Somente o responsável ou um administrador pode concluir.")

    if tarefa["estado"] == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("Tarefa concluída só pode voltar para em andamento.")
        if not isinstance(justificativa, str) or not justificativa.strip():
            raise Invalido("Reabertura exige justificativa.")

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
                tarefa["estado"],
                novo_estado,
                justificativa,
            ),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _exigir_acesso_projeto(con, ator_id, projeto_id)
    dia_de_hoje = _converter_hoje(hoje)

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
        prazo = linha[4]
        estado = linha[5]
        try:
            atrasada = date.fromisoformat(prazo) < dia_de_hoje and estado != "concluida"
        except (TypeError, ValueError):
            # Mantém a listagem utilizável mesmo diante de dados legados inválidos.
            atrasada = False

        tarefas.append(
            {
                "id": linha[0],
                "projeto_id": linha[1],
                "titulo": linha[2],
                "responsavel_id": linha[3],
                "prazo": prazo,
                "estado": estado,
                "atrasada": atrasada,
            }
        )
    return tarefas


def historico(con, ator_id, tarefa_id):
    _tarefa_com_acesso(con, ator_id, tarefa_id)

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
    papel, arquivado = _exigir_acesso_projeto(con, ator_id, projeto_id)

    if papel != "admin":
        raise SemPermissao("Somente administradores podem arquivar projetos.")
    if arquivado:
        raise Invalido("Projeto já está arquivado.")

    con.execute(
        "UPDATE projetos SET arquivado = 1 WHERE id = ?",
        (projeto_id,),
    )
    con.commit()