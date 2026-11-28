'''Regras de negócio para tarefas de projetos.

A autorização é sempre verificada aqui, antes de qualquer escrita. As consultas
usam parâmetros e cada operação de escrita é executada dentro de ``with con``.
'''

from datetime import date, datetime
import re

from app.erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = frozenset({"admin", "editor", "leitor"})
_PAPEIS_ESCRITA = frozenset({"admin", "editor"})
_ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})
_FORMATO_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _membro_e_projeto(con, ator_id, projeto_id, mensagem):
    """Retorna (projeto_arquivado, papel) quando o ator é membro."""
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
        raise NaoEncontrado(mensagem)
    return bool(linha[0]), linha[1]


def _exigir_papel(papel, permitidos):
    if papel not in permitidos:
        raise SemPermissao("Membro sem permissão para esta ação.")


def _exigir_projeto_aberto(arquivado):
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")


def _tarefa_para_dict(linha):
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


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
        raise NaoEncontrado("Tarefa não encontrada.")
    return _tarefa_para_dict(linha)


def _acesso_a_tarefa(con, ator_id, tarefa):
    # A mesma mensagem é usada para tarefa inexistente e projeto invisível.
    return _membro_e_projeto(
        con, ator_id, tarefa["projeto_id"], "Tarefa não encontrada."
    )


def _validar_titulo(titulo):
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("O título não pode ser vazio.")
    return titulo.strip()


def _validar_prazo(prazo):
    if not isinstance(prazo, str) or _FORMATO_DATA.fullmatch(prazo) is None:
        raise Invalido("O prazo deve estar no formato AAAA-MM-DD.")
    try:
        date.fromisoformat(prazo)
    except ValueError as exc:
        raise Invalido("O prazo deve ser uma data válida.") from exc
    return prazo


def _validar_papel(papel):
    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido("Papel desconhecido.")


def _validar_estado(estado):
    if not isinstance(estado, str) or estado not in _ESTADOS:
        raise Invalido("Estado desconhecido.")


def _usuario_existe(con, usuario_id):
    return (
        con.execute(
            "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        is not None
    )


def _responsavel_e_membro(con, projeto_id, responsavel_id):
    return (
        con.execute(
            """
            SELECT 1
            FROM membros
            WHERE projeto_id = ? AND usuario_id = ?
            """,
            (projeto_id, responsavel_id),
        ).fetchone()
        is not None
    )


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    arquivado, papel_ator = _membro_e_projeto(
        con, ator_id, projeto_id, "Projeto não encontrado."
    )
    _exigir_papel(papel_ator, frozenset({"admin"}))
    _exigir_projeto_aberto(arquivado)
    _validar_papel(papel)

    if not _usuario_existe(con, usuario_id):
        raise Invalido("Usuário inexistente.")
    if _responsavel_e_membro(con, projeto_id, usuario_id):
        raise Invalido("Usuário já é membro do projeto.")

    with con:
        con.execute(
            """
            INSERT INTO membros (projeto_id, usuario_id, papel)
            VALUES (?, ?, ?)
            """,
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    arquivado, papel_ator = _membro_e_projeto(
        con, ator_id, projeto_id, "Projeto não encontrado."
    )
    _exigir_papel(papel_ator, _PAPEIS_ESCRITA)
    _exigir_projeto_aberto(arquivado)

    titulo = _validar_titulo(titulo)
    prazo = _validar_prazo(prazo)
    if not _responsavel_e_membro(con, projeto_id, responsavel_id):
        raise Invalido("O responsável não é membro do projeto.")

    with con:
        cursor = con.execute(
            """
            INSERT INTO tarefas
                (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, 'a_fazer')
            """,
            (projeto_id, titulo, responsavel_id, prazo),
        )
        tarefa_id = cursor.lastrowid

    return tarefa_id


def obter_tarefa(con, ator_id, tarefa_id):
    tarefa = _buscar_tarefa(con, tarefa_id)
    _acesso_a_tarefa(con, ator_id, tarefa)
    return tarefa


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    tarefa = _buscar_tarefa(con, tarefa_id)
    arquivado, papel_ator = _acesso_a_tarefa(con, ator_id, tarefa)
    _exigir_papel(papel_ator, _PAPEIS_ESCRITA)
    _exigir_projeto_aberto(arquivado)
    _validar_estado(novo_estado)

    estado_anterior = tarefa["estado"]
    if novo_estado == estado_anterior:
        raise Invalido("A tarefa já está neste estado.")

    reabertura = estado_anterior == "concluida"
    if reabertura:
        if novo_estado != "em_andamento":
            raise Invalido("Uma tarefa concluída só pode voltar para em_andamento.")
        if not isinstance(justificativa, str) or not justificativa.strip():
            raise Invalido("A reabertura exige justificativa não vazia.")

    if (
        novo_estado == "concluida"
        and papel_ator != "admin"
        and tarefa["responsavel_id"] != ator_id
    ):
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
            (
                tarefa_id,
                ator_id,
                estado_anterior,
                novo_estado,
                justificativa,
            ),
        )


def _prazo_anterior_a(prazo, hoje):
    try:
        if isinstance(hoje, datetime):
            hoje = hoje.date()
        if not isinstance(hoje, date):
            hoje = date.fromisoformat(hoje)
        return date.fromisoformat(prazo) < hoje
    except (TypeError, ValueError):
        # ``hoje`` válido é esperado; o fallback mantém prazo ISO comparável.
        return prazo < str(hoje)


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _membro_e_projeto(con, ator_id, projeto_id, "Projeto não encontrado.")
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
            tarefa["estado"] != "concluida"
            and _prazo_anterior_a(tarefa["prazo"], hoje)
        )
        tarefas.append(tarefa)
    return tarefas


def historico(con, ator_id, tarefa_id):
    tarefa = _buscar_tarefa(con, tarefa_id)
    _acesso_a_tarefa(con, ator_id, tarefa)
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
    arquivado, papel_ator = _membro_e_projeto(
        con, ator_id, projeto_id, "Projeto não encontrado."
    )
    _exigir_papel(papel_ator, frozenset({"admin"}))
    _exigir_projeto_aberto(arquivado)

    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )