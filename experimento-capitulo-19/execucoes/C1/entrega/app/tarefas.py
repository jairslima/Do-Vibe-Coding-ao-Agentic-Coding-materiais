"""Regras de negócio das tarefas."""

from datetime import date, datetime

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = {"admin", "editor", "leitor"}
_PAPEIS_DE_ESCRITA = {"admin", "editor"}
_ESTADOS = {"a_fazer", "em_andamento", "concluida"}


def _validar_papel(papel):
    if not isinstance(papel, str) or papel not in _PAPEIS:
        raise Invalido("Papel desconhecido.")


def _validar_estado(estado):
    if not isinstance(estado, str) or estado not in _ESTADOS:
        raise Invalido("Estado desconhecido.")


def _validar_titulo(titulo):
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("O título não pode ser vazio.")


def _validar_prazo(prazo):
    if not isinstance(prazo, str):
        raise Invalido("O prazo deve estar no formato AAAA-MM-DD.")
    try:
        data = date.fromisoformat(prazo)
    except ValueError:
        raise Invalido("O prazo deve ser uma data válida.") from None
    if data.isoformat() != prazo:
        raise Invalido("O prazo deve estar no formato AAAA-MM-DD.")


def _normalizar_hoje(hoje):
    if isinstance(hoje, datetime):
        return hoje.date().isoformat()
    if isinstance(hoje, date):
        return hoje.isoformat()
    if isinstance(hoje, str):
        _validar_prazo(hoje)
        return hoje
    raise Invalido("A data de referência deve ser uma data válida.")


def _contexto_projeto(con, ator_id, projeto_id):
    """Retorna o papel do ator e o estado do projeto, ou oculta o projeto."""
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


def _tarefa_autorizada(con, ator_id, tarefa_id):
    """Retorna a tarefa, o papel do ator e o estado do projeto.

    A junção com membros faz com que uma tarefa existente em outro projeto e
    uma tarefa inexistente sejam indistinguíveis para quem não é membro.
    """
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


def _exigir_escrita(papel):
    if papel not in _PAPEIS_DE_ESCRITA:
        raise SemPermissao()


def _exigir_projeto_ativo(arquivado):
    if arquivado:
        raise Invalido("Projeto arquivado é somente leitura.")


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    with con:
        papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)
        if papel_ator != "admin":
            raise SemPermissao()
        _exigir_projeto_ativo(arquivado)
        _validar_papel(papel)

        usuario = con.execute(
            "SELECT 1 FROM usuarios WHERE id = ?",
            (usuario_id,),
        ).fetchone()
        if usuario is None:
            raise Invalido("Usuário inexistente.")

        membro = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, usuario_id),
        ).fetchone()
        if membro is not None:
            raise Invalido("Usuário já é membro do projeto.")

        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    with con:
        papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)
        _exigir_escrita(papel_ator)
        _exigir_projeto_ativo(arquivado)
        _validar_titulo(titulo)
        _validar_prazo(prazo)

        responsavel = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, responsavel_id),
        ).fetchone()
        if responsavel is None:
            raise Invalido("O responsável deve ser membro do projeto.")

        cursor = con.execute(
            """
            INSERT INTO tarefas
                (projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES (?, ?, ?, ?, 'a_fazer')
            """,
            (projeto_id, titulo, responsavel_id, prazo),
        )
        tarefa_id = cursor.lastrowid

    return int(tarefa_id)


def obter_tarefa(con, ator_id, tarefa_id):
    tarefa, _, _ = _tarefa_autorizada(con, ator_id, tarefa_id)
    return tarefa


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    with con:
        tarefa, papel_ator, arquivado = _tarefa_autorizada(
            con, ator_id, tarefa_id
        )
        _exigir_escrita(papel_ator)
        _exigir_projeto_ativo(arquivado)
        _validar_estado(novo_estado)

        estado_atual = tarefa["estado"]
        if novo_estado == estado_atual:
            raise Invalido("A tarefa já está nesse estado.")

        if estado_atual == "concluida":
            if novo_estado != "em_andamento":
                raise Invalido("Uma tarefa concluída só pode ser reaberta.")
            if not isinstance(justificativa, str) or not justificativa.strip():
                raise Invalido("A reabertura exige justificativa.")

        if novo_estado == "concluida":
            if papel_ator != "admin" and ator_id != tarefa["responsavel_id"]:
                raise SemPermissao()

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
    _contexto_projeto(con, ator_id, projeto_id)
    data_hoje = _normalizar_hoje(hoje)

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
            "atrasada": (
                linha[5] != "concluida" and linha[4] < data_hoje
            ),
        }
        resultado.append(tarefa)
    return resultado


def historico(con, ator_id, tarefa_id):
    _tarefa_autorizada(con, ator_id, tarefa_id)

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
    with con:
        papel_ator, arquivado = _contexto_projeto(con, ator_id, projeto_id)
        if papel_ator != "admin":
            raise SemPermissao()
        _exigir_projeto_ativo(arquivado)
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )
