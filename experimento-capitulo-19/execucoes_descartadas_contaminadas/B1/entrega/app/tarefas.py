"""Regras de negócio das tarefas."""

import datetime as _datetime
import re
import sqlite3

try:
    from .erros import Invalido, NaoEncontrado, SemPermissao
except ImportError:  # permite importar o modulo fora do pacote
    from erros import Invalido, NaoEncontrado, SemPermissao

PAPEIS = frozenset({"admin", "editor", "leitor"})
PAPEIS_DE_ESCRITA = frozenset({"admin", "editor"})
ESTADOS = frozenset({"a_fazer", "em_andamento", "concluida"})

_FORMATO_DATA = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")


def _carregar_projeto(con, projeto_id):
    return con.execute(
        "SELECT id, arquivado FROM projetos WHERE id = ?",
        (projeto_id,),
    ).fetchone()


def _papel_no_projeto(con, projeto_id, usuario_id):
    linha = con.execute(
        "SELECT papel FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    return None if linha is None else linha[0]


def _exigir_membro(con, projeto_id, ator_id):
    projeto = _carregar_projeto(con, projeto_id)
    if projeto is None:
        raise NaoEncontrado("Projeto não encontrado.")
    papel = _papel_no_projeto(con, projeto_id, ator_id)
    if papel is None:
        raise NaoEncontrado("Projeto não encontrado.")
    return projeto, papel


def _carregar_tarefa_visivel(con, ator_id, tarefa_id):
    linha = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado "
        "FROM tarefas WHERE id = ?",
        (tarefa_id,),
    ).fetchone()
    if linha is None:
        raise NaoEncontrado("Tarefa não encontrada.")
    projeto = _carregar_projeto(con, linha[1])
    papel = _papel_no_projeto(con, linha[1], ator_id)
    if projeto is None or papel is None:
        raise NaoEncontrado("Tarefa não encontrada.")
    return linha, projeto, papel


def _exigir_projeto_ativo(projeto):
    if projeto[1]:
        raise Invalido("Projeto arquivado é somente leitura.")


def _validar_titulo(titulo):
    if not isinstance(titulo, str) or not titulo.strip():
        raise Invalido("O título não pode ser vazio.")
    return titulo


def _validar_prazo(prazo):
    if not isinstance(prazo, str) or _FORMATO_DATA.fullmatch(prazo) is None:
        raise Invalido("O prazo deve estar no formato AAAA-MM-DD.")
    try:
        _datetime.date.fromisoformat(prazo)
    except ValueError:
        raise Invalido("O prazo não é uma data válida.") from None
    return prazo


def _validar_papel(papel):
    if not isinstance(papel, str) or papel not in PAPEIS:
        raise Invalido("Papel desconhecido.")
    return papel


def _validar_estado(estado):
    if not isinstance(estado, str) or estado not in ESTADOS:
        raise Invalido("Estado desconhecido.")
    return estado


def _validar_justificativa(justificativa, obrigatoria=False):
    if justificativa is not None and not isinstance(justificativa, str):
        raise Invalido("A justificativa deve ser texto.")
    if obrigatoria and (
        not isinstance(justificativa, str) or not justificativa.strip()
    ):
        raise Invalido("A justificativa é obrigatória para este estado.")
    return justificativa


def _data_de_referencia(hoje):
    if isinstance(hoje, _datetime.datetime):
        return hoje.date().isoformat()
    if isinstance(hoje, _datetime.date):
        return hoje.isoformat()
    if isinstance(hoje, str):
        return hoje
    raise Invalido("Data de referência inválida.")


def _tarefa_em_dict(linha, atrasada=None):
    tarefa = {
        "id": linha[0],
        "projeto_id": linha[1],
        "titulo": linha[2],
        "responsavel_id": linha[3],
        "prazo": linha[4],
        "estado": linha[5],
    }
    if atrasada is not None:
        tarefa["atrasada"] = atrasada
    return tarefa


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    projeto, papel_do_ator = _exigir_membro(con, projeto_id, ator_id)
    if papel_do_ator != "admin":
        raise SemPermissao("Apenas administradores podem adicionar membros.")
    _exigir_projeto_ativo(projeto)
    _validar_papel(papel)
    ja_membro = con.execute(
        "SELECT 1 FROM membros WHERE projeto_id = ? AND usuario_id = ?",
        (projeto_id, usuario_id),
    ).fetchone()
    if ja_membro is not None:
        raise Invalido("O usuário já é membro do projeto.")
    try:
        with con:
            con.execute(
                "INSERT INTO membros (projeto_id, usuario_id, papel) "
                "VALUES (?, ?, ?)",
                (projeto_id, usuario_id, papel),
            )
    except sqlite3.IntegrityError:
        raise Invalido("Não foi possível adicionar o membro.") from None


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    projeto, papel = _exigir_membro(con, projeto_id, ator_id)
    if papel not in PAPEIS_DE_ESCRITA:
        raise SemPermissao("Sem permissão para criar tarefas.")
    _exigir_projeto_ativo(projeto)
    _validar_titulo(titulo)
    _validar_prazo(prazo)
    if _papel_no_projeto(con, projeto_id, responsavel_id) is None:
        raise Invalido("O responsável não é membro do projeto.")
    with con:
        cursor = con.execute(
            "INSERT INTO tarefas "
            "(projeto_id, titulo, responsavel_id, prazo, estado) "
            "VALUES (?, ?, ?, ?, 'a_fazer')",
            (projeto_id, titulo, responsavel_id, prazo),
        )
        tarefa_id = cursor.lastrowid
    return tarefa_id


def obter_tarefa(con, ator_id, tarefa_id):
    linha, _projeto, _papel = _carregar_tarefa_visivel(con, ator_id, tarefa_id)
    return _tarefa_em_dict(linha)


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    linha, projeto, papel = _carregar_tarefa_visivel(con, ator_id, tarefa_id)
    if papel not in PAPEIS_DE_ESCRITA:
        raise SemPermissao("Leitores não podem mudar o estado de tarefas.")
    _exigir_projeto_ativo(projeto)
    _validar_estado(novo_estado)
    estado_atual = linha[5]
    if novo_estado == estado_atual:
        raise Invalido("A tarefa já está nesse estado.")
    if estado_atual == "concluida":
        if novo_estado != "em_andamento":
            raise Invalido(
                "Uma tarefa concluída só pode voltar para em_andamento."
            )
        _validar_justificativa(justificativa, obrigatoria=True)
    else:
        _validar_justificativa(justificativa)
    if novo_estado == "concluida":
        if papel != "admin" and ator_id != linha[3]:
            raise SemPermissao(
                "Somente o responsável ou um administrador pode concluir."
            )
    with con:
        con.execute(
            "UPDATE tarefas SET estado = ? WHERE id = ?",
            (novo_estado, tarefa_id),
        )
        con.execute(
            "INSERT INTO historico "
            "(tarefa_id, usuario_id, de, para, justificativa) "
            "VALUES (?, ?, ?, ?, ?)",
            (tarefa_id, ator_id, estado_atual, novo_estado, justificativa),
        )


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _projeto, _papel = _exigir_membro(con, projeto_id, ator_id)
    data_hoje = _data_de_referencia(hoje)
    linhas = con.execute(
        "SELECT id, projeto_id, titulo, responsavel_id, prazo, estado "
        "FROM tarefas WHERE projeto_id = ? ORDER BY id",
        (projeto_id,),
    ).fetchall()
    tarefas = []
    for linha in linhas:
        atrasada = linha[4] < data_hoje and linha[5] != "concluida"
        tarefas.append(_tarefa_em_dict(linha, atrasada=atrasada))
    return tarefas


def historico(con, ator_id, tarefa_id):
    _carregar_tarefa_visivel(con, ator_id, tarefa_id)
    linhas = con.execute(
        "SELECT usuario_id, de, para, justificativa FROM historico "
        "WHERE tarefa_id = ? ORDER BY id",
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
    projeto, papel = _exigir_membro(con, projeto_id, ator_id)
    if papel != "admin":
        raise SemPermissao("Apenas administradores podem arquivar projetos.")
    _exigir_projeto_ativo(projeto)
    with con:
        con.execute(
            "UPDATE projetos SET arquivado = 1 WHERE id = ?",
            (projeto_id,),
        )