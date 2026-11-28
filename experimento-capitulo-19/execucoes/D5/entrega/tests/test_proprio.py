import sqlite3
import unittest
from pathlib import Path

from app import tarefas
from app.erros import Invalido, NaoEncontrado, SemPermissao


class CriteriosDeAceitacao(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript(Path("app/esquema.sql").read_text(encoding="utf-8"))
        self.con.executescript(
            """
            INSERT INTO usuarios VALUES
                (1, 'Ana'), (2, 'Bia'), (3, 'Caio'), (4, 'Dani'), (5, 'Eva');
            INSERT INTO projetos (id, nome) VALUES (1, 'Projeto 1'), (2, 'Projeto 2');
            INSERT INTO membros VALUES
                (1, 1, 'admin'),
                (1, 2, 'editor'),
                (1, 3, 'leitor'),
                (2, 4, 'admin');
            INSERT INTO tarefas
                (id, projeto_id, titulo, responsavel_id, prazo, estado)
            VALUES
                (1, 1, 'Tarefa A', 1, '2030-01-10', 'a_fazer'),
                (2, 2, 'Tarefa B', 4, '2030-01-10', 'a_fazer');
            """
        )

    def _contar(self, tabela):
        consultas = {
            "tarefas": "SELECT COUNT(*) FROM tarefas",
            "membros": "SELECT COUNT(*) FROM membros",
            "historico": "SELECT COUNT(*) FROM historico",
        }
        return self.con.execute(consultas[tabela]).fetchone()[0]

    def test_1_nao_membro_recebe_nao_encontrado_em_todas_as_operacoes(self):
        acoes = [
            ("adicionar_membro", lambda: tarefas.adicionar_membro(self.con, 4, 1, 5, "editor")),
            ("criar_tarefa", lambda: tarefas.criar_tarefa(self.con, 4, 1, "X", 1, "2030-01-10")),
            ("obter_tarefa", lambda: tarefas.obter_tarefa(self.con, 4, 1)),
            ("mudar_estado", lambda: tarefas.mudar_estado(self.con, 4, 1, "em_andamento")),
            ("listar_tarefas", lambda: tarefas.listar_tarefas(self.con, 4, 1, "2030-01-01")),
            ("historico", lambda: tarefas.historico(self.con, 4, 1)),
            ("arquivar_projeto", lambda: tarefas.arquivar_projeto(self.con, 4, 1)),
        ]
        for nome, acao in acoes:
            with self.subTest(operacao=nome):
                with self.assertRaises(NaoEncontrado):
                    acao()

        with self.assertRaises(NaoEncontrado):
            tarefas.obter_tarefa(self.con, 4, 999)
        with self.assertRaises(NaoEncontrado):
            tarefas.listar_tarefas(self.con, 4, 999, "2030-01-01")
        self.assertIsInstance(tarefas.obter_tarefa(self.con, 4, 2), dict)

    def test_2_leitor_recebe_sem_permissao_em_qualquer_escrita(self):
        acoes = [
            ("adicionar_membro", lambda: tarefas.adicionar_membro(self.con, 3, 1, 5, "editor")),
            ("criar_tarefa", lambda: tarefas.criar_tarefa(self.con, 3, 1, "X", 1, "2030-01-10")),
            ("mudar_estado", lambda: tarefas.mudar_estado(self.con, 3, 1, "em_andamento")),
            ("arquivar_projeto", lambda: tarefas.arquivar_projeto(self.con, 3, 1)),
        ]
        for nome, acao in acoes:
            with self.subTest(operacao=nome):
                with self.assertRaises(SemPermissao):
                    acao()

    def test_3_editor_que_nao_e_responsavel_nao_conclui(self):
        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 2, 1, "concluida")

        self.assertEqual(tarefas.obter_tarefa(self.con, 1, 1)["estado"], "a_fazer")
        self.assertEqual(tarefas.historico(self.con, 1, 1), [])

        tarefa_da_bia = tarefas.criar_tarefa(
            self.con, 2, 1, "Tarefa da Bia", 2, "2030-01-10"
        )
        tarefas.mudar_estado(self.con, 2, tarefa_da_bia, "concluida")
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 2, tarefa_da_bia)["estado"], "concluida"
        )

    def test_4_reabertura_exige_justificativa_nao_vazia(self):
        tarefas.mudar_estado(self.con, 1, 1, "concluida")

        for justificativa in (None, "", "   "):
            with self.subTest(justificativa=justificativa):
                with self.assertRaises(Invalido):
                    tarefas.mudar_estado(
                        self.con, 1, 1, "em_andamento", justificativa
                    )

        self.assertEqual(tarefas.obter_tarefa(self.con, 1, 1)["estado"], "concluida")
        self.assertEqual(len(tarefas.historico(self.con, 1, 1)), 1)

    def test_5_entrada_invalida_nao_grava_nada(self):
        tarefas_antes = self._contar("tarefas")
        membros_antes = self._contar("membros")
        historico_antes = self._contar("historico")

        entradas_invalidas = [
            ("titulo vazio", "   ", 1, "2030-01-10"),
            ("data inexistente", "Tarefa", 1, "2030-02-30"),
            ("formato de data", "Tarefa", 1, "10/01/2030"),
            ("responsavel externo", "Tarefa", 4, "2030-01-10"),
        ]
        for nome, titulo, responsavel_id, prazo in entradas_invalidas:
            with self.subTest(entrada=nome):
                with self.assertRaises(Invalido):
                    tarefas.criar_tarefa(
                        self.con, 1, 1, titulo, responsavel_id, prazo
                    )

        for papel in ("chefe", None, []):
            with self.subTest(papel=papel):
                with self.assertRaises(Invalido):
                    tarefas.adicionar_membro(self.con, 1, 1, 5, papel)
        for estado in ("cancelada", None, []):
            with self.subTest(estado=estado):
                with self.assertRaises(Invalido):
                    tarefas.mudar_estado(self.con, 1, 1, estado)

        self.assertEqual(self._contar("tarefas"), tarefas_antes)
        self.assertEqual(self._contar("membros"), membros_antes)
        self.assertEqual(self._contar("historico"), historico_antes)
        self.assertEqual(tarefas.obter_tarefa(self.con, 1, 1)["estado"], "a_fazer")

    def test_6_projeto_arquivado_recusa_escrita_e_continua_legivel(self):
        tarefas.arquivar_projeto(self.con, 1, 1)

        leitura = tarefas.obter_tarefa(self.con, 2, 1)
        self.assertEqual(leitura["id"], 1)
        self.assertEqual(len(tarefas.listar_tarefas(self.con, 2, 1, "2030-01-01")), 1)
        self.assertEqual(tarefas.historico(self.con, 2, 1), [])

        escritas = [
            lambda: tarefas.adicionar_membro(self.con, 1, 1, 5, "editor"),
            lambda: tarefas.criar_tarefa(self.con, 1, 1, "X", 1, "2030-01-10"),
            lambda: tarefas.mudar_estado(self.con, 1, 1, "em_andamento"),
            lambda: tarefas.arquivar_projeto(self.con, 1, 1),
        ]
        for escrita in escritas:
            with self.subTest():
                with self.assertRaises(Invalido):
                    escrita()

        self.assertEqual(tarefas.obter_tarefa(self.con, 2, 1)["estado"], "a_fazer")
        self.assertEqual(self._contar("tarefas"), 2)
        self.assertIsNone(
            self.con.execute(
                "SELECT 1 FROM membros WHERE projeto_id = 1 AND usuario_id = 5"
            ).fetchone()
        )

    def test_7_historico_registra_mudancas_em_ordem_cronologica(self):
        tarefa_id = tarefas.criar_tarefa(
            self.con, 1, 1, "Histórico", 2, "2030-01-10"
        )
        tarefas.mudar_estado(self.con, 2, tarefa_id, "em_andamento", "início")
        tarefas.mudar_estado(self.con, 2, tarefa_id, "concluida", "fim")
        tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento", "retrabalho")

        registros = tarefas.historico(self.con, 3, tarefa_id)
        self.assertEqual(
            registros,
            [
                {
                    "usuario_id": 2,
                    "de": "a_fazer",
                    "para": "em_andamento",
                    "justificativa": "início",
                },
                {
                    "usuario_id": 2,
                    "de": "em_andamento",
                    "para": "concluida",
                    "justificativa": "fim",
                },
                {
                    "usuario_id": 1,
                    "de": "concluida",
                    "para": "em_andamento",
                    "justificativa": "retrabalho",
                },
            ],
        )


if __name__ == "__main__":
    unittest.main()