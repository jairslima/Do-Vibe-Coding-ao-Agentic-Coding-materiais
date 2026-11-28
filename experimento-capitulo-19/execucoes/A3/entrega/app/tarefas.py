"""Regras de negócio das tarefas."""

from datetime import date, datetime
import re

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = {"admin", "editor", "leitor"}
_ESTADOS = {"a_fazer", "em_andamento", "concluida"}
_DATA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validar_data(valor, campo="prazo"):
    """Valida uma data no formato estrito AAAA-MM-DD."""
    if not isinstance(valor, str) or not _DATA_ISO.fullmatch(valor):
        raise Invalido(f"{campo} inválido")
    try:
        date.fromisoformat(valor)
    except ValueError as exc:
        raise Invalido(f"{campo} inválido") from exc


def _data_para_comparacao(valor):
    """Converte ``hoje`` para date, aceitando date, datetime ou AAAA-MM-DD."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    _validar_data(valor, "hoje")
    return date.fromisoformat(valor)


def _contexto_projeto(con, ator_id, projeto_id):
    """Retorna (papel, arquivado) se o ator for membro do projeto."""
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
    """Retorna a tarefa e o papel do ator, sem revelar tarefas invisíveis."""
    linha = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo,
               t.estado, p.arquivado, m.papel
        FROM tarefas AS t
        JOIN projetos AS p ON p.id = t.projeto_id
        JOIN membros AS m ON m.projeto_id = t.projeto_id
        WHERE t.id = ? AND m.usuario_id = ?
        """,
        (tarefa_id, ator_id),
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
    return tarefa, bool(linha[6]), linha[7]


def _exigir_escrita(papel, arquivado):
    if papel not in {"admin", "editor"}:
        raise SemPermissao()
    if arquivado:
        raise Invalido("projeto arquivado")


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel) -> None:
    papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)
    if papel_ator != "admin":
        raise SemPermissao()
    if arquivado:
        raise Invalido("projeto arquivado")
    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido("papel inválido")

    usuario_existe = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if usuario_existe is None:
        raise Invalido("usuário inválido")

    ja_e_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_e_membro is not None:
        raise Invalido("usuário já é membro do projeto")

    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo) -> int:
    papel, arquivado = _contexto_projeto(con, ator_id, projeto_id)
    _exigir_escrita(papel, arquivado)

    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("título inválido")
    _validar_data(prazo)

    responsavel_e_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone()
    if responsavel_e_membro is None:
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


def obter_tarefa(con, ator_id, tarefa_id) -> dict:
    tarefa, _arquivado, _papel = _contexto_tarefa(con, ator_id, tarefa_id)
    return tarefa


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None) -> None:
    tarefa, arquivado, papel = _contexto_tarefa(con, ator_id, tarefa_id)
    _exigir_escrita(papel, arquivado)

    if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
        raise Invalido("estado inválido")
    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido("justificativa inválida")

    estado_atual = tarefa["estado"]
    if novo_estado == estado_atual:
        raise Invalido("a tarefa já está nesse estado")

    if novo_estado == "concluida":
        if papel != "admin" and ator_id != tarefa["responsavel_id"]:
            raise SemPermissao()

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("tarefa concluída só pode voltar para em_andamento")
        if justificativa is None or not justificativa.strip():
            raise Invalido("justificativa obrigatória")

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
    _contexto_projeto(con, ator_id, projeto_id)
    hoje_data = _data_para_comparacao(hoje)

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
        tarefa = {
            "id": linha[0],
            "projeto_id": linha[1],
            "titulo": linha[2],
            "responsavel_id": linha[3],
            "prazo": linha[4],
            "estado": linha[5],
            "atrasada": False,
        }
        try:
            prazo_data = date.fromisoformat(linha[4])
        except (TypeError, ValueError):
            # Os dados recebidos pelo módulo são validados; se houver um
            # registro legado inválido, ele não deve derrubar a listagem.
            prazo_data = None
        if prazo_data is not None and linha[5] != "concluida":
            tarefa["atrasada"] = prazo_data < hoje_data
        tarefas.append(tarefa)
    return tarefas


def historico(con, ator_id, tarefa_id) -> list:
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
    papel, arquivado = _contexto_projeto(con, ator_id, projeto_id)
    if papel != "admin":
        raise SemPermissao()
    if arquivado:
        raise Invalido("projeto já está arquivado")

    with con:
        con.execute("UPDATE projetos SET arquivado = 1 WHERE id = ?", (projeto_id,))
