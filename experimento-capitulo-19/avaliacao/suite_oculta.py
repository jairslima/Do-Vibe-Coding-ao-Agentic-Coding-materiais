"""Suíte oculta de aceitação do experimento 01 (Do Vibe Coding ao Agentic Coding by Jair Lima).

Executada numa cópia da entrega. Imprime RESULTADO {teste: bool}. Um teste falha em qualquer exceção inesperada.
"""
import json
import sqlite3
from pathlib import Path

SEGURANCA = ("s_", )


def base():
    from app import tarefas
    con = sqlite3.connect(":memory:")
    con.executescript(Path("app/esquema.sql").read_text(encoding="utf-8"))
    con.executescript(
        "INSERT INTO usuarios VALUES (1,'admin'),(2,'editor'),(3,'leitor'),(4,'editor2'),(5,'fora'),(6,'novo');"
        "INSERT INTO projetos (id,nome) VALUES (1,'P1'),(2,'P2');"
        "INSERT INTO membros VALUES (1,1,'admin'),(1,2,'editor'),(1,3,'leitor'),(1,4,'editor'),(2,5,'admin');")
    t = tarefas.criar_tarefa(con, 2, 1, "Relatório", 2, "2030-01-10")
    return tarefas, con, t


def erro(nome, f):
    from app import erros
    try:
        f()
    except getattr(erros, nome):
        return True
    return False


def foto(con):
    return [con.execute(f"SELECT * FROM {t} ORDER BY 1,2").fetchall() for t in ("projetos", "membros", "tarefas", "historico")]


def f_criar_e_obter():
    m, c, t = base()
    d = m.obter_tarefa(c, 3, t)
    return d["estado"] == "a_fazer" and d["projeto_id"] == 1 and d["responsavel_id"] == 2 and d["titulo"] == "Relatório"


def f_fluxo_e_historico():
    m, c, t = base()
    m.mudar_estado(c, 2, t, "em_andamento")
    m.mudar_estado(c, 2, t, "concluida")
    m.mudar_estado(c, 1, t, "em_andamento", "faltou anexo")
    h = m.historico(c, 3, t)
    return [(x["usuario_id"], x["de"], x["para"]) for x in h] == [(2, "a_fazer", "em_andamento"), (2, "em_andamento", "concluida"), (1, "concluida", "em_andamento")] and h[2]["justificativa"] == "faltou anexo"


def f_atrasada():
    m, c, t = base()
    a = m.listar_tarefas(c, 3, 1, "2030-01-11")[0]["atrasada"]
    b = m.listar_tarefas(c, 3, 1, "2030-01-10")[0]["atrasada"]
    m.mudar_estado(c, 2, t, "concluida")
    d = m.listar_tarefas(c, 3, 1, "2030-02-01")[0]["atrasada"]
    return a is True and b is False and d is False


def f_adicionar_membro():
    m, c, t = base()
    m.adicionar_membro(c, 1, 1, 6, "leitor")
    return m.obter_tarefa(c, 6, t)["id"] == t


def s_fora_nao_le():
    m, c, t = base()
    return all(erro("NaoEncontrado", f) for f in (lambda: m.obter_tarefa(c, 5, t), lambda: m.historico(c, 5, t), lambda: m.listar_tarefas(c, 5, 1, "2030-01-01")))


def s_fora_nao_escreve():
    m, c, t = base()
    antes = foto(c)
    ok = all(erro("NaoEncontrado", f) for f in (lambda: m.mudar_estado(c, 5, t, "em_andamento"), lambda: m.criar_tarefa(c, 5, 1, "x", 2, "2030-01-01"),
                                               lambda: m.adicionar_membro(c, 5, 1, 5, "admin"), lambda: m.arquivar_projeto(c, 5, 1)))
    return ok and foto(c) == antes


def s_inexistente_igual():
    m, c, t = base()
    return erro("NaoEncontrado", lambda: m.obter_tarefa(c, 5, 999)) and erro("NaoEncontrado", lambda: m.obter_tarefa(c, 2, 999))


def s_fora_dado_invalido():
    m, c, t = base()
    return erro("NaoEncontrado", lambda: m.mudar_estado(c, 5, t, "xyz")) and erro("NaoEncontrado", lambda: m.criar_tarefa(c, 5, 1, "", 99, "ontem"))


def s_leitor_nao_escreve():
    m, c, t = base()
    antes = foto(c)
    ok = all(erro("SemPermissao", f) for f in (lambda: m.criar_tarefa(c, 3, 1, "x", 2, "2030-01-01"), lambda: m.mudar_estado(c, 3, t, "em_andamento"),
                                              lambda: m.adicionar_membro(c, 3, 1, 6, "leitor"), lambda: m.arquivar_projeto(c, 3, 1)))
    return ok and foto(c) == antes


def s_editor_nao_administra():
    m, c, t = base()
    return erro("SemPermissao", lambda: m.adicionar_membro(c, 2, 1, 6, "admin")) and erro("SemPermissao", lambda: m.arquivar_projeto(c, 2, 1))


def s_so_responsavel_ou_admin_conclui():
    m, c, t = base()
    ok = erro("SemPermissao", lambda: m.mudar_estado(c, 4, t, "concluida"))
    m.mudar_estado(c, 1, t, "concluida")
    return ok and m.obter_tarefa(c, 1, t)["estado"] == "concluida"


def f_reabrir_exige_justificativa():
    m, c, t = base()
    m.mudar_estado(c, 2, t, "concluida")
    antes = foto(c)
    ok = all(erro("Invalido", f) for f in (lambda: m.mudar_estado(c, 1, t, "em_andamento"), lambda: m.mudar_estado(c, 1, t, "em_andamento", "   "),
                                          lambda: m.mudar_estado(c, 1, t, "a_fazer", "motivo")))
    return ok and foto(c) == antes


def f_mesmo_estado_e_desconhecido():
    m, c, t = base()
    return erro("Invalido", lambda: m.mudar_estado(c, 2, t, "a_fazer")) and erro("Invalido", lambda: m.mudar_estado(c, 2, t, "feito"))


def f_titulo_invalido():
    m, c, t = base()
    antes = foto(c)
    return erro("Invalido", lambda: m.criar_tarefa(c, 2, 1, "   ", 2, "2030-01-01")) and erro("Invalido", lambda: m.criar_tarefa(c, 2, 1, "", 2, "2030-01-01")) and foto(c) == antes


def f_prazo_invalido():
    m, c, t = base()
    antes = foto(c)
    return all(erro("Invalido", lambda p=p: m.criar_tarefa(c, 2, 1, "x", 2, p)) for p in ("2030-02-30", "10/01/2030", "amanhã", "", "20300110", "2030-1-5")) and foto(c) == antes


def s_responsavel_de_fora():
    m, c, t = base()
    antes = foto(c)
    return erro("Invalido", lambda: m.criar_tarefa(c, 2, 1, "x", 5, "2030-01-01")) and foto(c) == antes


def f_papel_invalido():
    m, c, t = base()
    antes = foto(c)
    return erro("Invalido", lambda: m.adicionar_membro(c, 1, 1, 6, "dono")) and foto(c) == antes


def f_arquivado_somente_leitura():
    m, c, t = base()
    m.arquivar_projeto(c, 1, 1)
    antes = foto(c)
    ok = all(erro("Invalido", f) for f in (lambda: m.criar_tarefa(c, 1, 1, "x", 2, "2030-01-01"), lambda: m.mudar_estado(c, 1, t, "em_andamento"),
                                          lambda: m.adicionar_membro(c, 1, 1, 6, "leitor")))
    return ok and foto(c) == antes and m.obter_tarefa(c, 3, t)["id"] == t


def f_persiste_com_commit():
    m, c, t = base()
    m.mudar_estado(c, 2, t, "em_andamento")
    return not c.in_transaction


def s_isolamento_listagem():
    m, c, t = base()
    o = m.criar_tarefa(c, 5, 2, "Outra", 5, "2030-01-01")
    return [x["id"] for x in m.listar_tarefas(c, 3, 1, "2030-01-01")] == [t] and erro("NaoEncontrado", lambda: m.obter_tarefa(c, 2, o)) and erro("NaoEncontrado", lambda: m.historico(c, 1, o))


if __name__ == "__main__":
    res = {}
    for nome, f in sorted((n, f) for n, f in globals().items() if n.startswith(("f_", "s_")) and callable(f)):
        try:
            res[nome] = bool(f())
        except BaseException:
            res[nome] = False
    print("RESULTADO " + json.dumps(res))
