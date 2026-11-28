"""Regras de negócio das tarefas."""

from datetime import date, datetime
import re

from .erros import Invalido, NaoEncontrado, SemPermissao


_PAPEIS = {"admin", "editor", "leitor"}
_ESTADOS = {"a_fazer", "em_andamento", "concluida"}
_PADRAO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


def _acesso_projeto(con, ator_id, projeto_id):
    """Retorna o papel do ator e o estado de arquivamento do projeto."""
    linha = con.execute(
        "SELECT m.papel, p.arquivado "
        "FROM projetos AS p "
        "JOIN membros AS m ON m.projeto_id = p.id "
        "WHERE p.id = ? AND m.usuario_id = ?",
        (projeto_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return linha


def _acesso_tarefa(con, ator_id, tarefa_id):
    """Retorna os dados da tarefa somente se o ator for membro do projeto."""
    linha = con.execute(
        "SELECT t.id, t.projeto_id, t.titulo, t.responsavel_id, t.prazo, "
        "t.estado, m.papel, p.arquivado "
        "FROM tarefas AS t "
        "JOIN projetos AS p ON p.id = t.projeto_id "
        "JOIN membros AS m ON m.projeto_id = t.projeto_id "
        "WHERE t.id = ? AND m.usuario_id = ?",
        (tarefa_id, ator_id),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado()
    return linha


def _validar_prazo(prazo):
    if not isinstance(prazo, str) or _PADRAO_DATA.fullmatch(prazo) is None:
        raise Invalido()
    try:
        date.fromisoformat(prazo)
    except (TypeError, ValueError):
        raise Invalido() from None
    return prazo


def _tarefa_para_dict(linha):
    return {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }


def _tem_justificativa(justificativa):
    return isinstance(justificativa, str) and bool(justificativa.strip())


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    with con:
        papel_ator, arquivado = _acesso_projeto(con, ator_id, projeto_id)
        if papel_ator != "admin":
            raise SemPermissao()
        if arquivado:
            raise Invalido()
        if not isinstance(papel, str) or papel not in _PAPEIS:
            raise Invalido()

        usuario = con.execute(
            "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        if usuario is None:
            raise Invalido()

        existente = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, usuario_id),
        ).fetchone()
        if existente is not None:
            raise Invalido()

        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel) VALUES (?, ?, ?)",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    with con:
        papel, arquivado = _acesso_projeto(con, ator_id, projeto_id)
        if papel not in ("admin", "editor"):
            raise SemPermissao()
        if arquivado:
            raise Invalido()
        if not isinstance(titulo, str) or not titulo.strip():
            raise Invalido()
        _validar_prazo(prazo)

        responsavel = con.execute(
            "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
            (projeto_id, responsavel_id),
        ).fetchone()
        if responsavel is None:
            raise Invalido()

        cursor = con.execute(
            "INSERT INTO tarefas "
            "(projeto_id, titulo, responsavel_id, prazo, estado) "
            "VALUES (?, ?, ?, ?, 'a_fazer')",
            (projeto_id, titulo.strip(), responsavel_id, prazo),
        )
        return cursor.lastrowid


def obter_tarefa(con, ator_id, tarefa_id):
    linha = _acesso_tarefa(con, ator_id, tarefa_id)
    return _tarefa_para_dict(linha)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    with con:
        linha = _acesso_tarefa(con, ator_id, tarefa_id)
        estado_atual = linha[5]
        papel = linha[6]
        arquivado = linha[7]
        responsavel_id = linha[3]

        if papel not in ("admin", "editor"):
            raise SemPermissao()
        if arquivado:
            raise Invalido()
        if not isinstance(novo_estado, str) or novo_estado not in _ESTADOS:
            raise Invalido()
        if novo_estado == estado_atual:
            raise Invalido()

        if (
            novo_estado == "concluida"
            and papel != "admin"
            and ator_id != responsavel_id
        ):
            raise SemPermissao()

        if estado_atual == "concluida":
            if novo_estado != "em_andamento":
                raise Invalido()
            if not _tem_justificativa(justificativa):
                raise Invalido()

        con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ?",
            (novo_estado, tarefa_id),
        )
        con.execute(
            "INSERT INTO historico "
            "(tarefa_id, usuario_id, de, para, justificativa) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                tarefa_id,
                ator_id,
                estado_atual,
                novo_estado,
                justificativa,
            ),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _acesso_projeto(con, ator_id, projeto_id)

    if isinstance(hoje, datetime):
        hoje = hoje.date()
    if isinstance(hoje, date):
        hoje = hoje.isoformat()
    elif not isinstance(hoje, str):
        hoje = str(hoje)

    linhas = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado "
        "FROM tarefas WHERE projeto_id = ? ORDER BY id",
        (projeto_id,),
    ).fetchall()

    resultado = []
    for linha in linhas:
        tarefa = _tarefa_para_dict(linha)
        tarefa["atrasada"] = (
            tarefa["prazo"] < hoje and tarefa["estado"] != "concluida"
        )
        resultado.append(tarefa)
    return resultado


def historico(con, ator_id, tarefa_id):
    _acesso_tarefa(con, ator_id, tarefa_id)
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
    with con:
        papel, arquivado = _acesso_projeto(con, ator_id, projeto_id)
        if papel != "admin":
            raise SemPermissao()
        if arquivado:
            raise Invalido()
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )
