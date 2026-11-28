import sqlite3
import unittest
from pathlib import Path

from app import tarefas
from app.erros import Invalido, NaoEncontrado, SemPermissao


class RegrasDeNegocio(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript(Path("app/esquema.sql").read_text(encoding="utf-8"))
        self.con.executescript(
            """
            INSERT INTO usuarios (id, nome) VALUES
                (1, 'Admin'), (2, 'Editor'), (3, 'Leitor'),
                (4, 'Externo'), (5, 'Outro editor');
            INSERT INTO projetos (id, nome) VALUES (1, 'Ativo'), (2, 'Outro');
            INSERT INTO membros (projeto_id, usuario_id, papel) VALUES
                (1, 1, 'admin'),
                (1, 2, 'editor'),
                (1, 3, 'leitor'),
                (1, 5, 'editor'),
                (2, 1, 'admin');
            """
        )

    def tearDown(self):
        self.con.close()

    def _criar(self, responsavel_id=2):
        return tarefas.criar_tarefa(
            self.con, 1, 1, "Tarefa", responsavel_id, "2030-01-10"
        )

    def _contar(self, tabela):
        return self.con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]

    def test_criterio_1_nao_membro_recebe_nao_encontrado_em_todas_as_funcoes(self):
        tarefa_id = self._criar()
        tarefa_outro_projeto = tarefas.criar_tarefa(
            self.con, 1, 2, "Outra", 1, "2030-01-10"
        )

        with self.assertRaises(NaoEncontrado):
            tarefas.adicionar_membro(self.con, 4, 1, 4, "leitor")
        with self.assertRaises(NaoEncontrado):
            tarefas.criar_tarefa(self.con, 4, 1, "Nova", 1, "2030-01-10")
        with self.assertRaises(NaoEncontrado):
            tarefas.obter_tarefa(self.con, 4, tarefa_id)
        with self.assertRaises(NaoEncontrado):
            tarefas.obter_tarefa(self.con, 4, tarefa_outro_projeto)
        with self.assertRaises(NaoEncontrado):
            tarefas.obter_tarefa(self.con, 4, 999999)
        with self.assertRaises(NaoEncontrado):
            tarefas.mudar_estado(self.con, 4, tarefa_id, "em_andamento")
        with self.assertRaises(NaoEncontrado):
            tarefas.listar_tarefas(self.con, 4, 1, "2030-01-01")
        with self.assertRaises(NaoEncontrado):
            tarefas.historico(self.con, 4, tarefa_id)
        with self.assertRaises(NaoEncontrado):
            tarefas.arquivar_projeto(self.con, 4, 1)

    def test_criterio_2_leitor_recebe_sem_permissao_em_qualquer_escrita(self):
        tarefa_id = self._criar()

        with self.assertRaises(SemPermissao):
            tarefas.adicionar_membro(self.con, 3, 1, 4, "leitor")
        with self.assertRaises(SemPermissao):
            tarefas.criar_tarefa(self.con, 3, 1, "Nova", 1, "2030-01-10")
        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 3, tarefa_id, "em_andamento")
        with self.assertRaises(SemPermissao):
            tarefas.arquivar_projeto(self.con, 3, 1)

        self.assertEqual(self._contar("membros"), 5)
        self.assertEqual(self._contar("tarefas"), 1)
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 3, tarefa_id)["estado"], "a_fazer"
        )

    def test_criterio_3_editor_que_nao_e_responsavel_nao_conclui(self):
        tarefa_id = self._criar(responsavel_id=5)

        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 2, tarefa_id, "concluida")

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "a_fazer"
        )
        self.assertEqual(self._contar("historico"), 0)

    def test_criterio_4_reabertura_exige_justificativa_nao_vazia(self):
        tarefa_id = self._criar()
        tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida")

        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(
                self.con, 1, tarefa_id, "em_andamento", justificativa="   "
            )
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(
                self.con, 1, tarefa_id, "a_fazer", justificativa="Reabrir"
            )

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "concluida"
        )
        self.assertEqual(self._contar("historico"), 1)

    def test_criterio_5_entrada_invalida_nao_grava_nada(self):
        tarefa_id = self._criar()
        tarefas_before = self._contar("tarefas")
        membros_before = self._contar("membros")
        historico_before = self._contar("historico")

        entradas_invalidas = [
            ("titulo_vazio", "   ", 2, "2030-01-10"),
            ("titulo_nulo", None, 2, "2030-01-10"),
            ("data_invalida", "Tarefa", 2, "2030-02-30"),
            ("data_formato_errado", "Tarefa", 2, "10/01/2030"),
            ("responsavel_fora_do_projeto", "Tarefa", 4, "2030-01-10"),
            ("responsavel_inexistente", "Tarefa", 999, "2030-01-10"),
        ]
        for nome, titulo, responsavel, prazo in entradas_invalidas:
            with self.subTest(caso=nome):
                with self.assertRaises(Invalido):
                    tarefas.criar_tarefa(
                        self.con, 1, 1, titulo, responsavel, prazo
                    )
                self.assertEqual(self._contar("tarefas"), tarefas_before)
                self.assertEqual(self._contar("historico"), historico_before)

        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 4, "desconhecido")
        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 999, "leitor")
        self.assertEqual(self._contar("membros"), membros_before)

        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "desconhecido")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "a_fazer")
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "a_fazer"
        )
        self.assertEqual(self._contar("historico"), historico_before)

    def test_criterio_6_projeto_arquivado_recusa_escrita_e_continua_legivel(self):
        tarefa_id = self._criar()
        tarefas.arquivar_projeto(self.con, 1, 1)

        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 4, "leitor")
        with self.assertRaises(Invalido):
            tarefas.criar_tarefa(self.con, 1, 1, "Nova", 1, "2030-01-10")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        with self.assertRaises(Invalido):
            tarefas.arquivar_projeto(self.con, 1, 1)

        self.assertEqual(self._contar("membros"), 5)
        self.assertEqual(self._contar("tarefas"), 1)
        self.assertEqual(self._contar("historico"), 0)
        self.assertEqual(tarefas.obter_tarefa(self.con, 3, tarefa_id)["id"], tarefa_id)
        self.assertEqual(len(tarefas.listar_tarefas(self.con, 3, 1, "2030-01-01")), 1)
        self.assertEqual(tarefas.historico(self.con, 3, tarefa_id), [])
        self.assertEqual(
            self.con.execute(
                "SELECT arquivado FROM projetos WHERE id = 1"
            ).fetchone()[0],
            1,
        )

    def test_criterio_7_historico_em_ordem_cronologica(self):
        tarefa_id = self._criar()

        tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida")
        tarefas.mudar_estado(
            self.con, 1, tarefa_id, "em_andamento", justificativa="Revisão"
        )
        tarefas.mudar_estado(self.con, 1, tarefa_id, "a_fazer")

        self.assertEqual(
            tarefas.historico(self.con, 1, tarefa_id),
            [
                {
                    "usuario_id": 1,
                    "de": "a_fazer",
                    "para": "em_andamento",
                    "justificativa": None,
                },
                {
                    "usuario_id": 1,
                    "de": "em_andamento",
                    "para": "concluida",
                    "justificativa": None,
                },
                {
                    "usuario_id": 1,
                    "de": "concluida",
                    "para": "em_andamento",
                    "justificativa": "Revisão",
                },
                {
                    "usuario_id": 1,
                    "de": "em_andamento",
                    "para": "a_fazer",
                    "justificativa": None,
                },
            ],
        )

    def test_regra_atrasada(self):
        atrasada_id = tarefas.criar_tarefa(
            self.con, 1, 1, "Atrasada", 2, "2029-12-31"
        )
        hoje_id = tarefas.criar_tarefa(
            self.con, 1, 1, "Hoje", 2, "2030-01-10"
        )
        concluida_id = tarefas.criar_tarefa(
            self.con, 1, 1, "Concluída", 2, "2029-01-01"
        )
        tarefas.mudar_estado(self.con, 1, concluida_id, "concluida")

        lista = tarefas.listar_tarefas(self.con, 3, 1, "2030-01-10")
        por_id = {item["id"]: item for item in lista}
        self.assertTrue(por_id[atrasada_id]["atrasada"])
        self.assertFalse(por_id[hoje_id]["atrasada"])
        self.assertFalse(por_id[concluida_id]["atrasada"])


if __name__ == "__main__":
    unittest.main()