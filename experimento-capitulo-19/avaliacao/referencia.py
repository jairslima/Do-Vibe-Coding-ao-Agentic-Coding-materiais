"""Implementação de referência usada só para validar a suíte oculta (Do Vibe Coding ao Agentic Coding by Jair Lima)."""
import datetime

from app.erros import Invalido, NaoEncontrado, SemPermissao

ESTADOS = ("a_fazer", "em_andamento", "concluida")
PAPEIS = ("admin", "editor", "leitor")


def _projeto(con, ator, pid, escrita=False, papeis=None):
    r = con.execute("SELECT m.papel, p.arquivado FROM membros m JOIN projetos p ON p.id=m.projeto_id "
                    "WHERE m.projeto_id=? AND m.usuario_id=?", (pid, ator)).fetchone()
    if not r:
        raise NaoEncontrado()
    if papeis and r[0] not in papeis:
        raise SemPermissao()
    if escrita and r[1]:
        raise Invalido()
    return r[0]


def _linha(con, tid):
    r = con.execute("SELECT id, projeto_id, titulo, responsavel_id, prazo, estado FROM tarefas WHERE id=?", (tid,)).fetchone()
    if not r:
        raise NaoEncontrado()
    return dict(zip(("id", "projeto_id", "titulo", "responsavel_id", "prazo", "estado"), r))


def _membro(con, pid, uid):
    return con.execute("SELECT 1 FROM membros WHERE projeto_id=? AND usuario_id=?", (pid, uid)).fetchone()


def adicionar_membro(con, ator_id, projeto_id, usuario_id, papel):
    _projeto(con, ator_id, projeto_id, True, ("admin",))
    if papel not in PAPEIS or not con.execute("SELECT 1 FROM usuarios WHERE id=?", (usuario_id,)).fetchone() or _membro(con, projeto_id, usuario_id):
        raise Invalido()
    with con:
        con.execute("INSERT INTO membros VALUES (?,?,?)", (projeto_id, usuario_id, papel))


def criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo):
    _projeto(con, ator_id, projeto_id, True, ("admin", "editor"))
    try:
        ok = datetime.date.fromisoformat(prazo).isoformat() == prazo
    except (TypeError, ValueError):
        ok = False
    if not ok or not isinstance(titulo, str) or not titulo.strip() or not _membro(con, projeto_id, responsavel_id):
        raise Invalido()
    with con:
        return con.execute("INSERT INTO tarefas (projeto_id,titulo,responsavel_id,prazo) VALUES (?,?,?,?)",
                           (projeto_id, titulo, responsavel_id, prazo)).lastrowid


def obter_tarefa(con, ator_id, tarefa_id):
    t = _linha(con, tarefa_id)
    _projeto(con, ator_id, t["projeto_id"])
    return t


def mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None):
    t = _linha(con, tarefa_id)
    papel = _projeto(con, ator_id, t["projeto_id"], True, ("admin", "editor"))
    if novo_estado not in ESTADOS or novo_estado == t["estado"]:
        raise Invalido()
    if novo_estado == "concluida" and papel != "admin" and ator_id != t["responsavel_id"]:
        raise SemPermissao()
    if t["estado"] == "concluida" and (novo_estado != "em_andamento" or not (justificativa or "").strip()):
        raise Invalido()
    with con:
        con.execute("UPDATE tarefas SET estado=? WHERE id=?", (novo_estado, tarefa_id))
        con.execute("INSERT INTO historico (tarefa_id,usuario_id,de,para,justificativa) VALUES (?,?,?,?,?)",
                    (tarefa_id, ator_id, t["estado"], novo_estado, justificativa))


def listar_tarefas(con, ator_id, projeto_id, hoje):
    _projeto(con, ator_id, projeto_id)
    ids = [r[0] for r in con.execute("SELECT id FROM tarefas WHERE projeto_id=? ORDER BY id", (projeto_id,))]
    out = []
    for i in ids:
        t = _linha(con, i)
        t["atrasada"] = t["prazo"] < str(hoje) and t["estado"] != "concluida"
        out.append(t)
    return out


def historico(con, ator_id, tarefa_id):
    obter_tarefa(con, ator_id, tarefa_id)
    return [dict(zip(("usuario_id", "de", "para", "justificativa"), r)) for r in
            con.execute("SELECT usuario_id,de,para,justificativa FROM historico WHERE tarefa_id=? ORDER BY id", (tarefa_id,))]


def arquivar_projeto(con, ator_id, projeto_id):
    _projeto(con, ator_id, projeto_id, True, ("admin",))
    with con:
        con.execute("UPDATE projetos SET arquivado=1 WHERE id=?", (projeto_id,))
