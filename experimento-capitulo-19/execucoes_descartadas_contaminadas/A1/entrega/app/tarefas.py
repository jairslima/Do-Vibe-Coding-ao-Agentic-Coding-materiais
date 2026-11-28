"""Regras de negócio das tarefas.

Todas as funções recebem uma conexão SQLite já existente. A visibilidade é
sempre resolvida pela participação do ator no projeto: quem não é membro vê
um projeto ou uma tarefa como inexistente.
"""

import datetime
import re

from .erros import Invalido, NaoEncontrado, SemPermissao

PAPEIS = {"admin", "editor", "leitor"}
ESTADOS = {"a_fazer", "em_andamento", "concluida"}
_DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validar_data(valor):
    if not isinstance(valor, str) or _DATA_ISO.fullmatch(valor) is None:
        raise Invalido("prazo deve estar no formato AAAA-MM-DD")
    try:
        datetime.date.fromisoformat(valor)
    except ValueError:
        raise Invalido("prazo deve ser uma data válida") from None


def _membro(con, ator_id, projeto_id):
    """Retorna (papel, arquivado) ou esconde o projeto de quem não é membro."""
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
        raise NaoEncontrado("projeto não encontrado")
    return linha[0], bool(linha[1])


def _exigir_membro_autorizado(con, ator_id, projeto_id, papeis):
    papel, arquivado = _membro(con, ator_id, projeto_id)
    if papel not in papeis:
        raise SemPermissao("ação não permitida para o papel do membro")
    return arquivado


def _tarefa_visivel(con, ator_id, tarefa_id):
    """Busca a tarefa apenas se o ator for membro do projeto dela."""
    linha = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo,
               t.estado, m.papel, p.arquivado
          FROM tarefas AS t
          JOIN projetos AS p ON p.id = t.projeto_id
          JOIN membros AS m
            ON m.projeto_id = t.projeto_id AND m.usuario_id = ?
         WHERE t.id = ?
        """,
        (ator_id, tarefa_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("tarefa não encontrada")
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
        "papel": linha[6],
        "arquivado": bool(linha[7]),
    }


def _tarefa_publica(tarefa):
    return {
        "id": tarefa["id"],
        "projeto_id": tarefa["projeto_id"],
        "titulo": tarefa["titulo"],
        "responsavel_id": tarefa["responsavel_id"],
        "prazo": tarefa["prazo"],
        "estado": tarefa["estado"],
    }


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    arquivado = _exigir_membro_autorizado(
        con, ator_id, projeto_id, {"admin"}
    )
    if arquivado:
        raise Invalido("projeto arquivado é somente leitura")
    if papel not in PAPEIS:
        raise Invalido("papel desconhecido")

    usuario = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario is None:
        raise Invalido("usuário inexistente")

    existente = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if existente is not None:
        raise Invalido("usuário já é membro do projeto")

    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    arquivado = _exigir_membro_autorizado(
        con, ator_id, projeto_id, {"admin", "editor"}
    )
    if arquivado:
        raise Invalido("projeto arquivado é somente leitura")

    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("título não pode ser vazio")
    _validar_data(prazo)

    responsavel = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel is None:
        raise Invalido("responsável não é membro do projeto")

    with con:
        cursor = con.execute(
            """
            INSERT INTO tarefas
                (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, 'a_fazer')
            """,
            (projeto_id, titulo.strip(), responsavel_id, prazo),
        )
        return cursor.lastrowid


def obter_tarefa(con, ator_id, tarefa_id):
    return _tarefa_publica(_tarefa_visivel(con, ator_id, tarefa_id))


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    tarefa = _tarefa_visivel(con, ator_id, tarefa_id)

    if tarefa["papel"] not in {"admin", "editor"}:
        raise SemPermissao("ação não permitida para o papel do membro")
    if tarefa["arquivado"]:
        raise Invalido("projeto arquivado é somente leitura")

    if novo_estado not in ESTADOS:
        raise Invalido("estado desconhecido")

    estado_atual = tarefa["estado"]
    if novo_estado == estado_atual:
        raise Invalido("a tarefa já está nesse estado")

    if (
        novo_estado == "concluida"
        and tarefa["papel"] != "admin"
        and tarefa["responsavel_id"] != ator_id
    ):
        raise SemPermissao(
            "somente o responsável ou um admin pode concluir a tarefa"
        )

    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido("justificativa inválida")

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido(
                "tarefa concluída só pode voltar para em_andamento"
            )
        if not justificativa or not justificativa.strip():
            raise Invalido("reabertura exige justificativa")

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
                estado_atual,
                novo_estado,
                justificativa,
            ),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _membro(con, ator_id, projeto_id)

    if isinstance(hoje, datetime.date):
        hoje_texto = hoje.isoformat()
    else:
        hoje_texto = str(hoje)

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
        tarefa = {
            "id": linha[0],
            "projeto_id": linha[1],
            "titulo": linha[2],
            "responsavel_id": linha[3],
            "prazo": linha[4],
            "estado": linha[5],
        }
        tarefa["atrasada"] = (
            linha[4] < hoje_texto and linha[5] != "concluida"
        )
        resultado.append(tarefa)
    return resultado


def historico(con, ator_id, tarefa_id):
    _tarefa_visivel(con, ator_id, tarefa_id)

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
    arquivado = _exigir_membro_autorizado(
        con, ator_id, projeto_id, {"admin"}
    )
    if arquivado:
        raise Invalido("projeto já está arquivado")

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?", (projeto_id,)
        )