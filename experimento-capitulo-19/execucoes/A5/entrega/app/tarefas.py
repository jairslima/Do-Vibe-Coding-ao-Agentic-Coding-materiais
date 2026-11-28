"""Regras de negócio das tarefas.

Todas as operações recebem uma conexão SQLite já configurada com o esquema de
``app/esquema.sql``.  A visibilidade é sempre verificada no banco: uma tarefa
de um projeto do qual o ator não participa é indistinguível de uma tarefa
inexistente.
"""

from contextlib import contextmanager
from datetime import date

from .erros import Invalido, NaoEncontrado, SemPermissao


PAPEIS = {"admin", "editor", "leitor"}
ESTADOS = {"a_fazer", "em_andamento", "concluida"}


def _validar_data_iso(valor):
    """Valida uma data no formato exato AAAA-MM-DD."""
    if not isinstance(valor, str):
        raise Invalido("Data deve estar no formato AAAA-MM-DD.")
    try:
        data = date.fromisoformat(valor)
    except ValueError:
        raise Invalido("Data deve estar no formato AAAA-MM-DD.") from None
    if data.isoformat() != valor:
        raise Invalido("Data deve estar no formato AAAA-MM-DD.")
    return data


def _projeto_visivel(con, ator_id, projeto_id):
    """Retorna (arquivado, papel) ou NaoEncontrado para projeto invisível."""
    linha = con.execute(
        """
        SELECT p.arquivado, m.papel
          FROM projetos AS p
          JOIN membros AS m
            ON m.projeto_id = p.id
         WHERE p.id = ? AND m.usuario_id = ?
        """,
        (projeto_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("Projeto não encontrado.")
    return bool(linha[0]), linha[1]


def _tarefa_visivel(con, ator_id, tarefa_id):
    """Retorna os dados da tarefa e do vínculo do ator com seu projeto."""
    linha = con.execute(
        """
        SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo,
               t.estado, p.arquivado, m.papel
          FROM tarefas AS t
          JOIN projetos AS p
            ON p.id = t.projeto_id
          JOIN membros AS m
            ON m.projeto_id = t.projeto_id AND m.usuario_id = ?
         WHERE t.id = ?
        """,
        (ator_id, tarefa_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("Tarefa não encontrada.")
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
        "arquivado": bool(linha[6]),
        "papel": linha[7],
    }


def _tarefa_para_dict(linha):
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


def _exigir_projeto_editavel(con, ator_id, projeto_id, papeis_permitidos):
    arquivado, papel = _projeto_visivel(con, ator_id, projeto_id)
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")
    if papel not in papeis_permitidos:
        raise SemPermissao("Ação não permitida para este membro.")
    return papel


@contextmanager
def _gravacao_atomica(con):
    """Agrupa escritas em um savepoint sem encerrar a transação do chamador."""
    con.execute("SAVEPOINT tarefas_escrita")
    try:
        yield
    except Exception:
        con.execute("ROLLBACK TO tarefas_escrita")
        con.execute("RELEASE tarefas_escrita")
        raise
    else:
        con.execute("RELEASE tarefas_escrita")


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel) -> None:
    """Adiciona um usuário ao projeto. Apenas administradores podem fazê-lo."""
    _exigir_projeto_editavel(con, ator_id, projeto_id, {"admin"})

    if not isinstance(papel, str) or papel not in PAPEIS:
        raise Invalido("Papel desconhecido.")
    if con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone() is None:
        raise Invalido("Usuário não encontrado.")
    if con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone() is not None:
        raise Invalido("Usuário já é membro do projeto.")

    with _gravacao_atomica(con):
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo) -> int:
    """Cria uma tarefa no estado inicial e retorna seu identificador."""
    _exigir_projeto_editavel(con, ator_id, projeto_id, {"admin", "editor"})

    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("O título não pode ser vazio.")
    titulo = titulo.strip()
    _validar_data_iso(prazo)
    if con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, responsavel_id),
    ).fetchone() is None:
        raise Invalido("O responsável deve ser membro do projeto.")

    with _gravacao_atomica(con):
        cursor = con.execute(
            """
            INSERT INTO tarefas
                   (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, 'a_fazer')
            """,
            (projeto_id, titulo, responsavel_id, prazo),
        )
        return int(cursor.lastrowid)


def obter_tarefa(con, ator_id, tarefa_id) -> dict:
    """Obtém uma tarefa visível para o ator."""
    tarefa = _tarefa_visivel(con, ator_id, tarefa_id)
    return _tarefa_para_dict(
        (
            tarefa["id"],
            tarefa["projeto_id"],
            tarefa["titulo"],
            tarefa["responsavel_id"],
            tarefa["prazo"],
            tarefa["estado"],
        )
    )


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None) -> None:
    """Altera o estado da tarefa e registra a mudança no histórico."""
    tarefa = _tarefa_visivel(con, ator_id, tarefa_id)

    if tarefa["arquivado"]:
        raise Invalido("Projeto arquivado é somente leitura.")
    if tarefa["papel"] not in {"admin", "editor"}:
        raise SemPermissao("Ação não permitida para este membro.")
    if not isinstance(novo_estado, str) or novo_estado not in ESTADOS:
        raise Invalido("Estado desconhecido.")
    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido("Justificativa inválida.")

    estado_atual = tarefa["estado"]
    if novo_estado == estado_atual:
        raise Invalido("A tarefa já está nesse estado.")

    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("Uma tarefa concluída só pode voltar para em_andamento.")
        if justificativa is None or not justificativa.strip():
            raise Invalido("A reabertura exige justificativa.")

    if (
        novo_estado == "concluida"
        and tarefa["papel"] != "admin"
        and ator_id != tarefa["responsavel_id"]
    ):
        raise SemPermissao("Somente o responsável ou um admin pode concluir a tarefa.")

    with _gravacao_atomica(con):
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
    """Lista as tarefas do projeto, marcando as atrasadas."""
    _projeto_visivel(con, ator_id, projeto_id)
    data_hoje = _validar_data_iso(hoje)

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
        tarefa = _tarefa_para_dict(linha)
        prazo = _validar_data_iso(tarefa["prazo"])
        tarefa["atrasada"] = (
            prazo < data_hoje and tarefa["estado"] != "concluida"
        )
        resultado.append(tarefa)
    return resultado


def historico(con, ator_id, tarefa_id) -> list:
    """Retorna o histórico da tarefa em ordem cronológica de registro."""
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


def arquivar_projeto(con, ator_id, projeto_id) -> None:
    """Arquiva um projeto. Apenas administradores podem fazê-lo."""
    arquivado, papel = _projeto_visivel(con, ator_id, projeto_id)
    if arquivado:
        raise Invalido("Projeto já está arquivado.")
    if papel != "admin":
        raise SemPermissao("Somente um admin pode arquivar o projeto.")

    with _gravacao_atomica(con):
        con.execute("UPDATE projetos SET arquivado = 1 WHERE id = ?", (projeto_id,))


