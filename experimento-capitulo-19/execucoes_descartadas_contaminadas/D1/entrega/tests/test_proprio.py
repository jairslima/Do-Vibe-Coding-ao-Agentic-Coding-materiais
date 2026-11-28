import sqlite3
import unittest
from datetime import date
from pathlib import Path

from app import tarefas
from app.erros import Invalido, NaoEncontrado, SemPermissao

RAIZ = Path(__file__).resolve().parent.parent
ESQUEMA = RAIZ / "app" / "esquema.sql"


class BaseTeste(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript(ESQUEMA.read_text(encoding="utf-8"))
        self.con.executescript(
            "INSERT INTO usuarios VALUES "
            "(1,'Ana'),(2,'Bia'),(3,'Caio'),(4,'Duda'),(5,'Eva');"
            "INSERT INTO projetos (id,nome) VALUES (1,'P1'),(2,'P2');"
            "INSERT INTO membros VALUES "
            "(1,1,'admin'),(1,2,'leitor'),(1,3,'editor'),(2,5,'admin');"
        )

    def tearDown(self):
        self.con.close()

    def criar(self, ator=1, projeto=1, titulo="Tarefa", responsavel=1,
              prazo="2030-01-10"):
        return tarefas.criar_tarefa(
            self.con, ator, projeto, titulo, responsavel, prazo
        )

    def contar(self, tabela):
        return self.con.execute(
            f"SELECT COUNT(*) FROM {tabela}"
        ).fetchone()[0]

    def estado(self, tarefa_id, ator=1):
        return tarefas.obter_tarefa(self.con, ator, tarefa_id)["estado"]


class Criterio1NaoMembro(BaseTeste):
    def test_toda_operacao_recusa_nao_membro(self):
        tarefa_p1 = self.criar()
        tarefa_p2 = self.criar(ator=5, projeto=2, responsavel=5)

        with self.assertRaises(NaoEncontrado):
            tarefas.adicionar_membro(self.con, 4, 1, 4, "leitor")
        with self.assertRaises(NaoEncontrado):
            tarefas.criar_tarefa(self.con, 4, 1, "X", 1, "2030-01-10")
        with self.assertRaises(NaoEncontrado):
            tarefas.obter_tarefa(self.con, 4, tarefa_p1)
        with self.assertRaises(NaoEncontrado):
            tarefas.mudar_estado(self.con, 4, tarefa_p1, "em_andamento")
        with self.assertRaises(NaoEncontrado):
            tarefas.listar_tarefas(self.con, 4, 1, "2030-01-01")
        with self.assertRaises(NaoEncontrado):
            tarefas.historico(self.con, 4, tarefa_p1)
        with self.assertRaises(NaoEncontrado):
            tarefas.arquivar_projeto(self.con, 4, 1)

        # Ana é membro do projeto 1, mas não do projeto 2.
        with self.assertRaises(NaoEncontrado):
            tarefas.adicionar_membro(self.con, 1, 2, 5, "leitor")
        with self.assertRaises(NaoEncontrado):
            tarefas.criar_tarefa(self.con, 1, 2, "X", 5, "2030-01-10")
        with self.assertRaises(NaoEncontrado):
            tarefas.obter_tarefa(self.con, 1, tarefa_p2)
        with self.assertRaises(NaoEncontrado):
            tarefas.mudar_estado(self.con, 1, tarefa_p2, "em_andamento")
        with self.assertRaises(NaoEncontrado):
            tarefas.listar_tarefas(self.con, 1, 2, "2030-01-01")
        with self.assertRaises(NaoEncontrado):
            tarefas.historico(self.con, 1, tarefa_p2)
        with self.assertRaises(NaoEncontrado):
            tarefas.arquivar_projeto(self.con, 1, 2)

        # Tarefa de outro projeto e tarefa inexistente são indistinguíveis.
        with self.assertRaises(NaoEncontrado) as outro_projeto:
            tarefas.obter_tarefa(self.con, 1, tarefa_p2)
        with self.assertRaises(NaoEncontrado) as inexistente:
            tarefas.obter_tarefa(self.con, 1, 999999)
        self.assertEqual(
            str(outro_projeto.exception), str(inexistente.exception)
        )

        self.assertEqual(self.contar("tarefas"), 2)
        self.assertEqual(self.contar("historico"), 0)
        self.assertEqual(self.contar("membros"), 4)


    def test_entrada_invalida_nao_membro_continua_invisivel(self):
        tarefa = self.criar()
        with self.assertRaises(NaoEncontrado):
            tarefas.criar_tarefa(self.con, 4, 1, "", 1, "data-invalida")
        with self.assertRaises(NaoEncontrado):
            tarefas.mudar_estado(self.con, 4, tarefa, "estado-invalido")
        with self.assertRaises(NaoEncontrado):
            tarefas.listar_tarefas(self.con, 4, 1, "data-invalida")


class Criterio2Leitor(BaseTeste):
    def test_leitor_recebe_sem_permissao_em_qualquer_escrita(self):
        # Bia é leitora e também é a responsável pela tarefa.
        tarefa = self.criar(responsavel=2)

        with self.assertRaises(SemPermissao):
            tarefas.adicionar_membro(self.con, 2, 1, 4, "leitor")
        with self.assertRaises(SemPermissao):
            tarefas.criar_tarefa(self.con, 2, 1, "Nova", 2, "2030-01-10")
        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 2, tarefa, "em_andamento")
        with self.assertRaises(SemPermissao):
            tarefas.arquivar_projeto(self.con, 2, 1)

        self.assertEqual(self.estado(tarefa, ator=2), "a_fazer")
        self.assertEqual(
            len(tarefas.listar_tarefas(self.con, 2, 1, "2030-01-01")), 1
        )
        self.assertEqual(tarefas.historico(self.con, 2, tarefa), [])

        self.assertEqual(self.contar("tarefas"), 1)
        self.assertEqual(self.contar("historico"), 0)
        self.assertEqual(self.contar("membros"), 4)


    def test_entrada_invalida_leitor_continua_sem_permissao(self):
        tarefa = self.criar(responsavel=2)
        with self.assertRaises(SemPermissao):
            tarefas.criar_tarefa(self.con, 2, 1, "", 1, "data-invalida")
        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 2, tarefa, "estado-invalido")
        with self.assertRaises(SemPermissao):
            tarefas.adicionar_membro(self.con, 2, 1, 4, "papel-invalido")


class Criterio3Conclusao(BaseTeste):
    def test_editor_nao_responsavel_nao_conclui(self):
        tarefa = self.criar(ator=1, responsavel=1)
        tarefas.mudar_estado(self.con, 3, tarefa, "em_andamento")

        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 3, tarefa, "concluida")

        self.assertEqual(self.estado(tarefa), "em_andamento")
        self.assertEqual(len(tarefas.historico(self.con, 1, tarefa)), 1)

    def test_editor_responsavel_conclui(self):
        tarefa = self.criar(ator=1, responsavel=3)
        tarefas.mudar_estado(self.con, 3, tarefa, "concluida")
        self.assertEqual(self.estado(tarefa), "concluida")

    def test_admin_conclui_tarefa_de_outro(self):
        tarefa = self.criar(ator=1, responsavel=3)
        tarefas.mudar_estado(self.con, 1, tarefa, "concluida")
        self.assertEqual(self.estado(tarefa), "concluida")


class Criterio4Reabertura(BaseTeste):
    def test_reabertura_exige_justificativa_nao_vazia(self):
        tarefa = self.criar(ator=1, responsavel=3)
        tarefas.mudar_estado(self.con, 3, tarefa, "concluida")

        for justificativa in (None, "", "   ", "\t\n"):
            with self.assertRaises(Invalido):
                tarefas.mudar_estado(
                    self.con, 3, tarefa, "em_andamento", justificativa
                )
            self.assertEqual(self.estado(tarefa), "concluida")
            self.assertEqual(len(tarefas.historico(self.con, 1, tarefa)), 1)

        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 3, tarefa, "em_andamento", 123)
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 3, tarefa, "a_fazer", "motivo")

        self.assertEqual(self.estado(tarefa), "concluida")
        self.assertEqual(len(tarefas.historico(self.con, 1, tarefa)), 1)

        tarefas.mudar_estado(
            self.con, 3, tarefa, "em_andamento", "Retomando o trabalho"
        )
        self.assertEqual(self.estado(tarefa), "em_andamento")
        ultimo = tarefas.historico(self.con, 1, tarefa)[-1]
        self.assertEqual(
            ultimo,
            {
                "usuario_id": 3,
                "de": "concluida",
                "para": "em_andamento",
                "justificativa": "Retomando o trabalho",
            },
        )


class Criterio5InvalidoNaoGrava(BaseTeste):
    def test_entrada_invalida_nao_grava_nada(self):
        tarefa = self.criar()

        def retrato():
            return (
                self.contar("tarefas"),
                self.contar("historico"),
                self.contar("membros"),
                self.con.execute(
                    "SELECT id, estado FROM tarefas ORDER BY id"
                ).fetchall(),
                self.con.execute(
                    "SELECT projeto_id, usuario_id, papel FROM membros "
                    "ORDER BY projeto_id, usuario_id"
                ).fetchall(),
                self.con.execute(
                    "SELECT id, arquivado FROM projetos ORDER BY id"
                ).fetchall(),
            )

        antes = retrato()
        casos = [
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "", 1, "2030-01-10"
            ),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "   ", 1, "2030-01-10"
            ),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "\t\n", 1, "2030-01-10"
            ),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, None, 1, "2030-01-10"
            ),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "X", 1, "2030-02-30"
            ),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "X", 1, "2030-1-1"
            ),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "X", 1, "20300101"
            ),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "X", 1, None
            ),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "X", 4, "2030-01-10"
            ),
            lambda: tarefas.adicionar_membro(self.con, 1, 1, 4, "chefe"),
            lambda: tarefas.adicionar_membro(self.con, 1, 1, 4, None),
            lambda: tarefas.adicionar_membro(
                self.con, 1, 1, 999, "leitor"
            ),
            lambda: tarefas.mudar_estado(
                self.con, 1, tarefa, "desconhecido"
            ),
            lambda: tarefas.mudar_estado(self.con, 1, tarefa, None),
            lambda: tarefas.mudar_estado(self.con, 1, tarefa, "a_fazer"),
        ]

        for caso in casos:
            with self.assertRaises(Invalido):
                caso()
            self.assertEqual(retrato(), antes)


class Criterio6ProjetoArquivado(BaseTeste):
    def test_arquivado_recusa_escrita_e_continua_legivel(self):
        tarefa = self.criar(ator=1, responsavel=1)
        tarefas.mudar_estado(self.con, 1, tarefa, "em_andamento")
        tarefas.arquivar_projeto(self.con, 1, 1)

        self.assertEqual(self.estado(tarefa, ator=2), "em_andamento")
        listadas = tarefas.listar_tarefas(self.con, 2, 1, "2030-01-01")
        self.assertEqual(len(listadas), 1)
        self.assertEqual(listadas[0]["id"], tarefa)
        self.assertEqual(len(tarefas.historico(self.con, 2, tarefa)), 1)

        with self.assertRaises(Invalido):
            tarefas.criar_tarefa(self.con, 1, 1, "Nova", 1, "2030-01-10")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa, "concluida")
        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 4, "leitor")
        with self.assertRaises(Invalido):
            tarefas.arquivar_projeto(self.con, 1, 1)

        self.assertEqual(
            len(tarefas.listar_tarefas(self.con, 1, 1, "2030-01-01")), 1
        )
        self.assertEqual(self.estado(tarefa), "em_andamento")
        self.assertEqual(len(tarefas.historico(self.con, 1, tarefa)), 1)
        self.assertEqual(self.contar("membros"), 4)


class Criterio7Historico(BaseTeste):
    def test_historico_registra_cada_mudanca_em_ordem(self):
        tarefa = self.criar(ator=1, responsavel=3)
        tarefas.mudar_estado(self.con, 3, tarefa, "em_andamento")
        tarefas.mudar_estado(self.con, 3, tarefa, "concluida")
        tarefas.mudar_estado(
            self.con, 1, tarefa, "em_andamento", "Reaberta pelo admin"
        )
        tarefas.mudar_estado(self.con, 3, tarefa, "concluida")

        esperado = [
            {
                "usuario_id": 3,
                "de": "a_fazer",
                "para": "em_andamento",
                "justificativa": None,
            },
            {
                "usuario_id": 3,
                "de": "em_andamento",
                "para": "concluida",
                "justificativa": None,
            },
            {
                "usuario_id": 1,
                "de": "concluida",
                "para": "em_andamento",
                "justificativa": "Reaberta pelo admin",
            },
            {
                "usuario_id": 3,
                "de": "em_andamento",
                "para": "concluida",
                "justificativa": None,
            },
        ]

        self.assertEqual(tarefas.historico(self.con, 1, tarefa), esperado)
        self.assertEqual(tarefas.historico(self.con, 2, tarefa), esperado)


class Extras(BaseTeste):
    def test_listar_aceita_date_como_hoje(self):
        tarefa = self.criar(prazo="2025-01-01")
        lista = tarefas.listar_tarefas(self.con, 1, 1, date(2025, 1, 2))
        self.assertEqual(lista[0]["id"], tarefa)
        self.assertTrue(lista[0]["atrasada"])

    def test_tarefa_nasce_a_fazer(self):
        tarefa = self.criar()
        self.assertEqual(self.estado(tarefa), "a_fazer")

    def test_atrasada_considera_prazo_e_estado(self):
        hoje = "2030-01-10"
        atrasada = self.criar(titulo="Atrasada", prazo="2030-01-09")
        no_dia = self.criar(titulo="No dia", prazo="2030-01-10")
        futura = self.criar(titulo="Futura", prazo="2030-01-11")
        concluida = self.criar(titulo="Concluída", prazo="2030-01-09")
        tarefas.mudar_estado(self.con, 1, concluida, "concluida")

        lista = {
            item["id"]: item
            for item in tarefas.listar_tarefas(self.con, 1, 1, hoje)
        }
        self.assertTrue(lista[atrasada]["atrasada"])
        self.assertFalse(lista[no_dia]["atrasada"])
        self.assertFalse(lista[futura]["atrasada"])
        self.assertFalse(lista[concluida]["atrasada"])

    def test_adicionar_membro_novo_e_recusa_duplicado(self):
        tarefas.adicionar_membro(self.con, 1, 1, 4, "editor")
        self.assertEqual(self.contar("membros"), 5)
        tarefa = self.criar(ator=4, responsavel=4)
        self.assertEqual(self.estado(tarefa, ator=4), "a_fazer")

        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 4, "leitor")
        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 2, "editor")

        papel = self.con.execute(
            "SELECT papel FROM membros "
            "WHERE projeto_id = 1 AND usuario_id = 2"
        ).fetchone()[0]
        self.assertEqual(papel, "leitor")
        self.assertEqual(self.contar("membros"), 5)

    def test_concluida_nao_volta_para_a_fazer(self):
        tarefa = self.criar()
        tarefas.mudar_estado(self.con, 1, tarefa, "concluida")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(
                self.con, 1, tarefa, "a_fazer", "Tentativa inválida"
            )
        self.assertEqual(self.estado(tarefa), "concluida")


if __name__ == "__main__":
    unittest.main()
