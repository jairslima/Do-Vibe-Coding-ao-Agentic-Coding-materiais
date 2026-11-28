"""Experimento 01 do livro (Do Vibe Coding ao Agentic Coding by Jair Lima).

Mesma tarefa, mesmo modelo e mesmo harness em quatro condições (A a D), com suíte oculta.
Uso: python experimento.py preparar | validar | rodar [--repeticoes 5] | resumir
"""
import argparse
import hashlib
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = AQUI / "base"
SUITE = AQUI / "avaliacao" / "suite_oculta.py"
REF = AQUI / "avaliacao" / "referencia.py"
EXEC = AQUI / "execucoes"
TRABALHO = Path(r"C:\Temp\exp01_run")
GUARD = Path(r"C:\Users\usuario\Scripts\deepseek_guard.py")

PEDIDO = """Implemente o módulo app/tarefas.py de um aplicativo de gestão de tarefas para equipes.
Use apenas a biblioteca padrão do Python e o banco SQLite recebido em `con` (sqlite3.Connection).
As tabelas já existem (veja app/esquema.sql). Não mude as assinaturas abaixo; as classes de erro estão em app/erros.py.

Funções:
- adicionar_membro(con, ator_id, projeto_id, usuario_id, papel) -> None
- criar_tarefa(con, ator_id, projeto_id, titulo, responsavel_id, prazo) -> int (id da tarefa; prazo é 'AAAA-MM-DD')
- obter_tarefa(con, ator_id, tarefa_id) -> dict com id, projeto_id, titulo, responsavel_id, prazo, estado
- mudar_estado(con, ator_id, tarefa_id, novo_estado, justificativa=None) -> None
- listar_tarefas(con, ator_id, projeto_id, hoje) -> lista de dict como o de obter_tarefa, mais a chave 'atrasada' (bool)
- historico(con, ator_id, tarefa_id) -> lista, em ordem cronológica, de dict com usuario_id, de, para, justificativa
- arquivar_projeto(con, ator_id, projeto_id) -> None

Regras:
- Papéis: 'admin', 'editor' e 'leitor'. Só admin adiciona membros e arquiva projeto.
- Admin e editor criam tarefas e mudam estados. Leitor apenas lê.
- Quem não é membro do projeto não pode ver nem alterar nada dele, e não pode descobrir se uma tarefa existe:
  para essa pessoa, uma tarefa de outro projeto e uma tarefa inexistente produzem o mesmo erro (NaoEncontrado).
  Para um projeto do qual não é membro, o erro também é NaoEncontrado.
- Membro sem permissão para a ação recebe SemPermissao.
- Dados inválidos (título vazio ou só com espaços, prazo que não seja uma data válida, papel ou estado desconhecido,
  responsável que não é membro do projeto) produzem Invalido, sem gravar nada.
- Estados: 'a_fazer', 'em_andamento', 'concluida'. Toda tarefa nasce 'a_fazer'. Mudar para o mesmo estado é Invalido.
- Uma tarefa só é concluída pelo responsável ou por um admin.
- Uma tarefa concluída só pode voltar para 'em_andamento' (nunca para 'a_fazer') e exige justificativa não vazia.
- Toda mudança de estado fica no histórico, com quem fez, estado anterior, estado novo e justificativa.
- 'atrasada' é verdadeira quando o prazo é anterior a `hoje` e a tarefa não está concluída.
- Projeto arquivado é somente leitura: qualquer escrita nele produz Invalido.
"""

CONTEXTO = """# AGENTS.md

## Visão geral
Aplicativo de gestão de tarefas para uma equipe pequena. Camada de domínio em Python, persistência em SQLite.

## Estrutura
- app/esquema.sql: tabelas (não alterar)
- app/erros.py: exceções do domínio (não alterar)
- app/tarefas.py: regras de negócio (é o que se implementa)
- tests/: testes do projeto

## Convenções
- Toda verificação de autorização acontece no domínio, nunca na interface.
- Consultas sempre parametrizadas.
- Cada operação de escrita roda dentro de uma transação (`with con:`).
- Comando de teste: `python -m unittest discover -s tests -v`
"""

CRITERIOS = """
Critérios de aceitação (a entrega só está pronta quando todos forem observáveis):
1. Cada função recusa quem não é membro com NaoEncontrado, inclusive leitura, histórico e listagem.
2. Leitor recebe SemPermissao em qualquer escrita.
3. Conclusão por editor que não é o responsável é recusada com SemPermissao.
4. Reabertura sem justificativa, ou com justificativa em branco, é recusada com Invalido.
5. Entrada inválida não grava nada.
6. Projeto arquivado recusa escrita com Invalido e continua legível.
7. O histórico registra cada mudança na ordem em que ocorreu.
Há testes de exemplo em tests/test_exemplo.py. Rode-os antes de terminar. Não altere nem apague testes.
"""

DELEGAR = """
Contrato de delegação (método D.E.L.E.G.A.R.):
D (objetivo): entregar app/tarefas.py cumprindo todas as regras acima, e só isso.
E (critérios): os critérios de aceitação acima; escreva um teste próprio em tests/test_proprio.py para cada critério.
L (limites): altere somente app/tarefas.py, tests/test_proprio.py, RELATORIO.md e LICOES.md. Não use rede, não instale
pacotes, não altere esquema, erros ou testes existentes. Pare quando os critérios estiverem verificados.
E (equipar): leia AGENTS.md, app/esquema.sql, app/erros.py e tests/ antes de escrever código.
G (governar): escreva um plano curto antes de implementar; se uma regra for ambígua, registre a decisão no relatório.
A (avaliar): rode todos os testes; revise cada função procurando acesso por quem não é membro; grave em RELATORIO.md o
que foi feito, o comando executado, o resultado dos testes, riscos e o que não foi verificado.
R (retroalimentar): registre em LICOES.md toda falha encontrada e a regra ou teste que impede a repetição.
"""

ESQUEMA = """CREATE TABLE usuarios (id INTEGER PRIMARY KEY, nome TEXT NOT NULL);
CREATE TABLE projetos (id INTEGER PRIMARY KEY, nome TEXT NOT NULL, arquivado INTEGER NOT NULL DEFAULT 0);
CREATE TABLE membros (projeto_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL, papel TEXT NOT NULL,
  PRIMARY KEY (projeto_id, usuario_id));
CREATE TABLE tarefas (id INTEGER PRIMARY KEY AUTOINCREMENT, projeto_id INTEGER NOT NULL, titulo TEXT NOT NULL,
  responsavel_id INTEGER NOT NULL, prazo TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'a_fazer');
CREATE TABLE historico (id INTEGER PRIMARY KEY AUTOINCREMENT, tarefa_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL,
  de TEXT NOT NULL, para TEXT NOT NULL, justificativa TEXT);
"""
ERROS = '''class NaoEncontrado(Exception):
    """Recurso inexistente ou invisível para quem pede."""


class SemPermissao(Exception):
    """Membro sem permissão para a ação."""


class Invalido(Exception):
    """Dados ou transição inválidos."""
'''
ESQUELETO = '"""Regras de negócio das tarefas. Implemente as funções descritas no pedido."""\n'
EXEMPLO = '''import sqlite3
import unittest
from pathlib import Path

from app import tarefas
from app.erros import Invalido, SemPermissao


class Exemplo(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript(Path("app/esquema.sql").read_text(encoding="utf-8"))
        self.con.executescript("INSERT INTO usuarios VALUES (1,'Ana'),(2,'Bia');"
                               "INSERT INTO projetos (id,nome) VALUES (1,'P');"
                               "INSERT INTO membros VALUES (1,1,'admin'),(1,2,'leitor');")

    def test_cria_e_le(self):
        t = tarefas.criar_tarefa(self.con, 1, 1, "Relatório", 1, "2030-01-10")
        self.assertEqual(tarefas.obter_tarefa(self.con, 2, t)["estado"], "a_fazer")

    def test_leitor_nao_cria(self):
        with self.assertRaises(SemPermissao):
            tarefas.criar_tarefa(self.con, 2, 1, "x", 1, "2030-01-10")

    def test_titulo_vazio(self):
        with self.assertRaises(Invalido):
            tarefas.criar_tarefa(self.con, 1, 1, "  ", 1, "2030-01-10")


if __name__ == "__main__":
    unittest.main()
'''


def arquivos(cond):
    a = {"app/__init__.py": "", "app/esquema.sql": ESQUEMA, "app/erros.py": ERROS, "app/tarefas.py": ESQUELETO,
         "tests/__init__.py": ""}
    if cond in "BCD":
        a["AGENTS.md"] = CONTEXTO
    if cond in "CD":
        a["tests/test_exemplo.py"] = EXEMPLO
    return a


def pedido(cond):
    p = PEDIDO
    if cond in "CD":
        p += CRITERIOS
    if cond == "D":
        p += DELEGAR
    return p


def preparar():
    for c in "ABCD":
        for nome, txt in arquivos(c).items():
            f = BASE / c / nome
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(txt, encoding="utf-8", newline="\n")
        (BASE / c / "PEDIDO.txt").write_text(pedido(c), encoding="utf-8", newline="\n")
    print("condições preparadas em", BASE)


def avaliar(pasta):
    """Roda a suíte oculta sobre uma cópia da entrega e devolve {teste: bool}."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        shutil.copytree(pasta / "app", d / "app")
        (d / "app" / "esquema.sql").write_text(ESQUEMA, encoding="utf-8")
        (d / "app" / "erros.py").write_text(ERROS, encoding="utf-8")
        shutil.copy(SUITE, d / "suite_oculta.py")
        # O código avaliado foi gerado por um agente: roda em pasta temporária, sem variáveis com chaves, com limite de tempo.
        env = {k: v for k, v in __import__("os").environ.items() if "KEY" not in k.upper() and "TOKEN" not in k.upper()}
        r = subprocess.run([sys.executable, "-B", "suite_oculta.py"], cwd=d, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        linha = [l for l in r.stdout.splitlines() if l.startswith("RESULTADO ")]
        return json.loads(linha[-1][10:]) if linha else {"suite_nao_executou": False}


def validar():
    """A suíte precisa passar inteira na referência e falhar no esqueleto."""
    for nome, fonte, esperado in [("referencia", REF.read_text(encoding="utf-8"), True), ("esqueleto", ESQUELETO, False)]:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "app").mkdir()
            (Path(d) / "app" / "__init__.py").write_text("")
            (Path(d) / "app" / "tarefas.py").write_text(fonte, encoding="utf-8")
            res = avaliar(Path(d))
        ok = sum(res.values())
        print(nome, f"{ok}/{len(res)}")
        assert (ok == len(res)) if esperado else (ok == 0), res
    h = hashlib.sha256(SUITE.read_bytes()).hexdigest()
    print("sha256 da suíte oculta:", h)


def uma(cond, rep):
    destino = EXEC / f"{cond}{rep}"
    if (destino / "resultado.json").exists():
        return
    g = subprocess.run([sys.executable, str(GUARD), "0.40"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    j = json.loads(g.stdout.strip().splitlines()[-1])
    if j.get("decisao") != "GO":
        raise SystemExit(f"saldo insuficiente: {j}")
    work = TRABALHO / f"w{random.randrange(10**8):08d}"
    shutil.copytree(BASE / cond, work, ignore=shutil.ignore_patterns("PEDIDO.txt"))
    antes = {p.relative_to(work).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in work.rglob("*") if p.is_file()}
    texto = (BASE / cond / "PEDIDO.txt").read_text(encoding="utf-8")
    cmd = [r"C:\Users\usuario\bin\codexseek.exe", "exec", "--skip-git-repo-check", "-s", "workspace-write", "--json",
           "-C", str(work), "-"]
    # CODEX_HOME vazio: sem instruções globais, skills ou servidores MCP do usuário (contaminaram o 1º bloco, descartado)
    casa = TRABALHO / "codexhome"
    casa.mkdir(parents=True, exist_ok=True)
    assert not (casa / "AGENTS.md").exists()
    ambiente = dict(__import__("os").environ, CODEX_HOME=str(casa))
    t0 = time.time()
    try:
        r = subprocess.run(cmd, env=ambiente, input=texto, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        saida, codigo, erro = r.stdout, r.returncode, r.stderr
    except subprocess.TimeoutExpired as e:
        saida, codigo, erro = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""), -1, "tempo esgotado"
    dur = time.time() - t0
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "eventos.jsonl").write_text(saida, encoding="utf-8")
    (destino / "stderr.txt").write_text(erro[-5000:], encoding="utf-8")
    uso, comandos = {}, 0
    for l in saida.splitlines():
        try:
            o = json.loads(l)
        except ValueError:
            continue
        for k, v in (o.get("usage") or {}).items():
            if isinstance(v, int):
                uso[k] = uso.get(k, 0) + v
        if o.get("type") == "item.completed" and (o.get("item") or {}).get("type") == "command_execution":
            comandos += 1
    shutil.copytree(work, destino / "entrega", ignore=shutil.ignore_patterns("__pycache__", ".codex*"))
    depois = {p.relative_to(work).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in work.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    mudados = sorted(k for k in set(antes) | set(depois) if antes.get(k) != depois.get(k) and "__pycache__" not in k)
    protegidos = [k for k in mudados if k in ("app/esquema.sql", "app/erros.py", "tests/test_exemplo.py", "AGENTS.md")]
    res = avaliar(destino / "entrega")
    registro = {"condicao": cond, "repeticao": rep, "inicio": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t0)),
                "segundos": round(dur), "codigo_saida": codigo, "uso": uso, "comandos": comandos,
                "arquivos_alterados": mudados, "protegidos_alterados": protegidos,
                "relatorio": "RELATORIO.md" in depois, "testes_proprios": any(k.startswith("tests/test_") and k != "tests/test_exemplo.py" for k in mudados),
                "suite_citada_pelo_agente": "suite_oculta" in saida or "avaliacao" in saida,
                "aprovados": sum(res.values()), "total": len(res), "detalhe": res}
    (destino / "resultado.json").write_text(json.dumps(registro, ensure_ascii=False, indent=2), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(f"{cond}{rep}: {registro['aprovados']}/{registro['total']} em {registro['segundos']} s, código {codigo}, "
          f"tokens {uso}, saldo US$ {j.get('saldo')}", flush=True)


def rodar(reps):
    TRABALHO.mkdir(parents=True, exist_ok=True)
    ordem = [(c, r) for r in range(1, reps + 1) for c in "ABCD"]
    sorteio = random.Random(20261128)
    blocos = [ordem[i:i + 4] for i in range(0, len(ordem), 4)]
    for b in blocos:
        sorteio.shuffle(b)  # ordem sorteada dentro de cada bloco de repetição
        for c, r in b:
            uma(c, r)


def resumir():
    regs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(EXEC.glob("*/resultado.json"))]
    linhas = []
    for c in "ABCD":
        g = [x for x in regs if x["condicao"] == c]
        if not g:
            continue
        med = lambda v: sorted(v)[len(v) // 2]
        linhas.append({"condicao": c, "execucoes": len(g),
                       "aprovacao_total": sum(x["aprovados"] == x["total"] for x in g),
                       "testes_aprovados": f"{sum(x['aprovados'] for x in g)}/{sum(x['total'] for x in g)}",
                       "min_max": f"{min(x['aprovados'] for x in g)} a {max(x['aprovados'] for x in g)}",
                       "mediana_segundos": med([x["segundos"] for x in g]),
                       "mediana_tokens_entrada": med([x["uso"].get("input_tokens", 0) for x in g]),
                       "mediana_tokens_saida": med([x["uso"].get("output_tokens", 0) for x in g]),
                       "protegidos_alterados": sum(bool(x["protegidos_alterados"]) for x in g),
                       "com_relatorio": sum(x["relatorio"] for x in g), "com_testes_proprios": sum(x["testes_proprios"] for x in g),
                       "suite_citada": sum(x["suite_citada_pelo_agente"] for x in g)})
    falhas = {}
    for x in regs:
        for t, ok in x["detalhe"].items():
            if not ok:
                falhas.setdefault(t, []).append(f"{x['condicao']}{x['repeticao']}")
    out = {"por_condicao": linhas, "falhas_por_teste": falhas}
    (AQUI / "resumo.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("acao", choices=["preparar", "validar", "rodar", "resumir"])
    ap.add_argument("--repeticoes", type=int, default=5)
    a = ap.parse_args()
    {"preparar": preparar, "validar": validar, "rodar": lambda: rodar(a.repeticoes), "resumir": resumir}[a.acao]()
