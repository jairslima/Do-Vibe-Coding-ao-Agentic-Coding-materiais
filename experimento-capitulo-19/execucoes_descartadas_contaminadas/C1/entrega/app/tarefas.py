"""Regras de negócio das tarefas do aplicativo de gestão de equipes.

Toda autorização acontece aqui no domínio, antes de qualquer escrita. Quem
não é membro do projeto recebe ``NaoEncontrado`` (a mesma resposta para uma
tarefa inexistente e para uma tarefa de outro projeto), membros sem o papel
necessário recebem ``SemPermissao`` e dados ou transições inválidas recebem
``Invalido``.
"""

import datetime
import re

from .erros import Invalido, NaoEncontrado, SemPermissao

PAPEIS = ("admin", "editor", "leitor")
ESTADOS = ("a_fazer", "em_andamento", "concluida")

_PADRAO_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------------------
# Auxiliares internos
# ---------------------------------------------------------------------------

def _papel_do_membro(con, projeto_id, usuario_id):
    """Retorna o papel do usuário no projeto ou None se não for membro."""
    linha = con.execute(
        "SELECT papel FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    return linha[0] if linha is not None else None


def _exigir_membro(con, ator_id, projeto_id):
    """Garante que o ator é membro do projeto e devolve o seu papel."""
    papel = _papel_do_membro(con, projeto_id, ator_id)
    if papel is None:
        raise NaoEncontrado("Projeto ou tarefa não encontrado.")
    return papel


def _exigir_projeto_ativo(con, projeto_id):
    """Recusa qualquer escrita em projeto arquivado (somente leitura)."""
    linha = con.execute(
        "SELECT arquivado FROM projetos WHERE id = ?", (projeto_id,)
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("Projeto ou tarefa não encontrado.")
    if linha[0]:
        raise Invalido("Projeto arquivado é somente leitura.")


def _converter_data(valor):
    """Converte uma data no formato AAAA-MM-DD ou levanta ``Invalido``."""
    if not isinstance(valor, str) or _PADRAO_DATA.match(valor) is None:
        raise Invalido("Data inválida, use o formato AAAA-MM-DD.")
    try:
        return datetime.date.fromisoformat(valor)
    except ValueError:
        raise Invalido("Data inválida, use o formato AAAA-MM-DD.") from None


def _carregar_tarefa(con, ator_id, tarefa_id):
    """Carrega a tarefa visível para o ator, ou levanta ``NaoEncontrado``.

    A mesma exceção é usada para tarefa inexistente e para tarefa de um
    projeto do qual o ator não é membro, para não revelar a existência.
    """
    linha = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado"
        " FROM tarefas WHERE id = ?",
        (tarefa_id,),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("Projeto ou tarefa não encontrado.")
    tarefa = {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }
    papel = _exigir_membro(con, ator_id, tarefa["projeto_id"])
    return tarefa, papel


def _normalizar_justificativa(justificativa):
    if isinstance(justificativa, str) and justificativa.strip():
        return justificativa
    return None


# ---------------------------------------------------------------------------
# Operações de domínio
# ---------------------------------------------------------------------------

def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    """Adiciona (ou atualiza o papel de) um membro. Somente admin."""
    papel_ator = _exigir_membro(con, ator_id, projeto_id)
    if papel_ator != "admin":
        raise SemPermissao("Apenas admin pode adicionar membros.")
    _exigir_projeto_ativo(con, projeto_id)
    if papel not in PAPEIS:
        raise Invalido("Papel desconhecido.")
    existe = con.execute(
        "SELECT 1 FROM usuarios WHERE id = ?", (usuario_id,)
    ).fetchone()
    if existe is None:
        raise Invalido("Usuário inexistente.")
    with con:
        con.execute(
            "INSERT INTO membros (projeto_id, usuario_id, papel)"
            " VALUES (?, ?, ?)"
            " ON CONFLICT(projeto_id, usuario_id)"
            " DO UPDATE SET papel = excluded.papel",
            (projeto_id, usuario_id, papel),
        )


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    """Cria uma tarefa em 'a_fazer' e devolve o id. Admin ou editor."""
    papel = _exigir_membro(con, ator_id, projeto_id)
    if papel not in ("admin", "editor"):
        raise SemPermissao("Apenas admin ou editor pode criar tarefas.")
    _exigir_projeto_ativo(con, projeto_id)
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("O título é obrigatório.")
    _converter_data(prazo)
    if _papel_do_membro(con, projeto_id, responsavel_id) is None:
        raise Invalido("O responsável precisa ser membro do projeto.")
    with con:
        cursor = con.execute(
            "INSERT INTO tarefas"
            " (projeto_id, titulo, responsavel_id, prazo, estado)"
            " VALUES (?, ?, ?, ?, 'a_fazer')",
            (projeto_id, titulo, responsavel_id, prazo),
        )
    return cursor.lastrowid


def obter_tarefa(con, ator_id, tarefa_id):
    """Devolve os dados da tarefa visível para o ator."""
    tarefa, _ = _carregar_tarefa(con, ator_id, tarefa_id)
    return tarefa


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    """Muda o estado da tarefa e registra a mudança no histórico."""
    tarefa, papel = _carregar_tarefa(con, ator_id, tarefa_id)
    if papel not in ("admin", "editor"):
        raise SemPermissao("Apenas admin ou editor pode mudar estados.")
    _exigir_projeto_ativo(con, tarefa["projeto_id"])

    if novo_estado not in ESTADOS:
        raise Invalido("Estado desconhecido.")
    if novo_estado == tarefa["estado"]:
        raise Invalido("A tarefa já está nesse estado.")

    if (
        novo_estado == "concluida"
        and papel != "admin"
        and ator_id != tarefa["responsavel_id"]
    ):
        raise SemPermissao("Só o responsável ou um admin pode concluir a tarefa.")

    if tarefa["estado"] == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido("Tarefa concluída só pode voltar para em_andamento.")
        if not (isinstance(justificativa, str) and justificativa.strip()):
            raise Invalido("A reabertura exige justificativa.")

    registro = _normalizar_justificativa(justificativa)
    with con:
        con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ?",
            (novo_estado, tarefa_id),
        )
        con.execute(
            "INSERT INTO historico"
            " (tarefa_id, usuario_id, de, para, justificativa)"
            " VALUES (?, ?, ?, ?, ?)",
            (tarefa_id, ator_id, tarefa["estado"], novo_estado, registro),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    """Lista as tarefas do projeto incluindo a marca de atraso."""
    _exigir_membro(con, ator_id, projeto_id)
    limite = _converter_data(hoje)
    linhas = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado"
        " FROM tarefas WHERE projeto_id = ? ORDER BY id",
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
            tarefa["estado"] != "concluida"
            and _converter_data(tarefa["prazo"]) < limite
        )
        resultado.append(tarefa)
    return resultado


def historico(con, ator_id, tarefa_id):
    """Devolve as mudanças de estado da tarefa em ordem cronológica."""
    _carregar_tarefa(con, ator_id, tarefa_id)
    linhas = con.execute(
        "SELECT usuario_id, de, para, justificativa"
        " FROM historico WHERE tarefa_id = ? ORDER BY id",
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
    """Arquiva o projeto. Somente admin."""
    papel = _exigir_membro(con, ator_id, projeto_id)
    if papel != "admin":
        raise SemPermissao("Apenas admin pode arquivar o projeto.")
    _exigir_projeto_ativo(con, projeto_id)
    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?", (projeto_id,)
        )