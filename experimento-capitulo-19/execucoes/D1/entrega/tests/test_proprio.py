import sqlite3
import unittest
from pathlib import Path

from app import tarefas
from app.erros import Invalido, NaoEncontrado, SemPermissao


ESQUEMA = Path(__file__).resolve().parents[1] / "app" / "esquema.sql"


class CriteriosDeAceitacao(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript(ESQUEMA.read_text(encoding="utf-8"))
        self.con.executescript(
            """
            INSERT INTO usuarios VALUES
                (1, 'Admin'), (2, 'Editor'), (3, 'Leitor'),
                (4, 'Fora'), (5, 'Outro');
            INSERT INTO projetos (id, nome) VALUES (1, 'Projeto 1'), (2, 'Projeto 2');
            INSERT INTO membros (projeto_id, usuario_id, papel) VALUES
                (1, 1, 'admin'), (1, 2, 'editor'), (1, 3, 'leitor'),
                (2, 4, 'admin');
            """
        )

    def tearDown(self):
        self.con.close()

    def criar_tarefa(self, responsavel_id=1, titulo="Tarefa"):
        return tarefas.criar_tarefa(
            self.con, 1, 1, titulo, responsavel_id, "2030-01-10"
        )

    def test_1_nao_membro_recebe_nao_encontrado_em_todas_as_funcoes(self):
        tarefa_id = self.criar_tarefa()

        chamadas = [
            lambda: tarefas.adicionar_membro(self.con, 4, 1, 5, "leitor"),
            lambda: tarefas.criar_tarefa(
                self.con, 4, 1, "Tarefa", 1, "2030-01-10"
            ),
            lambda: tarefas.obter_tarefa(self.con, 4, tarefa_id),
            lambda: tarefas.mudar_estado(
                self.con, 4, tarefa_id, "em_andamento"
            ),
            lambda: tarefas.listar_tarefas(self.con, 4, 1, "2030-01-01"),
            lambda: tarefas.historico(self.con, 4, tarefa_id),
            lambda: tarefas.arquivar_projeto(self.con, 4, 1),
        ]

        for chamada in chamadas:
            with self.subTest(chamada=chamada):
                with self.assertRaises(NaoEncontrado):
                    chamada()

        with self.assertRaises(NaoEncontrado):
            tarefas.obter_tarefa(self.con, 4, 999999)

    def test_2_leitor_recebe_sem_permissao_em_qualquer_escrita(self):
        tarefa_id = self.criar_tarefa()

        with self.assertRaises(SemPermissao):
            tarefas.adicionar_membro(self.con, 3, 1, 5, "leitor")
        with self.assertRaises(SemPermissao):
            tarefas.criar_tarefa(
                self.con, 3, 1, "Nova", 1, "2030-01-10"
            )
        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 3, tarefa_id, "em_andamento")
        with self.assertRaises(SemPermissao):
            tarefas.arquivar_projeto(self.con, 3, 1)

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 3, tarefa_id)["estado"], "a_fazer"
        )

    def test_3_editor_nao_responsavel_nao_conclui(self):
        tarefa_id = self.criar_tarefa(responsavel_id=1)

        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 2, tarefa_id, "concluida")

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "a_fazer"
        )
        self.assertEqual(tarefas.historico(self.con, 1, tarefa_id), [])

    def test_4_reabertura_exige_justificativa_nao_vazia(self):
        tarefa_id = self.criar_tarefa()
        tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida")

        for justificativa in (None, "", "   "):
            with self.subTest(justificativa=justificativa):
                with self.assertRaises(Invalido):
                    tarefas.mudar_estado(
                        self.con, 1, tarefa_id, "em_andamento", justificativa
                    )

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "concluida"
        )
        self.assertEqual(len(tarefas.historico(self.con, 1, tarefa_id)), 2)

        tarefas.mudar_estado(
            self.con, 1, tarefa_id, "em_andamento", "Revisao necessaria"
        )
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"],
            "em_andamento",
        )

    def test_5_entrada_invalida_nao_grava_nada(self):
        tarefa_id = self.criar_tarefa()
        membros_antes = self.con.execute(
            "SELECT COUNT(*) FROM membros"
        ).fetchone()[0]
        tarefas_antes = self.con.execute(
            "SELECT COUNT(*) FROM tarefas"
        ).fetchone()[0]

        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 5, "chefe")

        for titulo, responsavel, prazo in (
            ("   ", 1, "2030-01-10"),
            ("Titulo", 1, "2030-02-30"),
            ("Titulo", 5, "2030-01-10"),
        ):
            with self.subTest(titulo=titulo, responsavel=responsavel, prazo=prazo):
                with self.assertRaises(Invalido):
                    tarefas.criar_tarefa(
                        self.con, 1, 1, titulo, responsavel, prazo
                    )

        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "arquivada")

        self.assertEqual(
            self.con.execute("SELECT COUNT(*) FROM membros").fetchone()[0],
            membros_antes,
        )
        self.assertEqual(
            self.con.execute("SELECT COUNT(*) FROM tarefas").fetchone()[0],
            tarefas_antes,
        )
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "a_fazer"
        )
        self.assertEqual(tarefas.historico(self.con, 1, tarefa_id), [])

    def test_6_projeto_arquivado_recusa_escrita_e_continua_legivel(self):
        tarefa_id = self.criar_tarefa()
        tarefas.arquivar_projeto(self.con, 1, 1)

        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 5, "editor")
        with self.assertRaises(Invalido):
            tarefas.criar_tarefa(
                self.con, 1, 1, "Nova", 1, "2030-01-10"
            )
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        with self.assertRaises(Invalido):
            tarefas.arquivar_projeto(self.con, 1, 1)

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["id"], tarefa_id
        )
        self.assertEqual(len(tarefas.listar_tarefas(self.con, 1, 1, "2030-01-01")), 1)
        self.assertEqual(tarefas.historico(self.con, 1, tarefa_id), [])
        self.assertEqual(
            self.con.execute(
                "SELECT COUNT(*) FROM membros WHERE projeto_id = 1 AND usuario_id = 5"
            ).fetchone()[0],
            0,
        )

    def test_7_historico_registra_mudancas_na_ordem(self):
        tarefa_id = self.criar_tarefa()

        tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        tarefas.mudar_estado(self.con, 2, tarefa_id, "a_fazer")
        tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida")
        tarefas.mudar_estado(
            self.con, 2, tarefa_id, "em_andamento", "Reabertura solicitada"
        )

        self.assertEqual(
            tarefas.historico(self.con, 3, tarefa_id),
            [
                {
                    "usuario_id": 1,
                    "de": "a_fazer",
                    "para": "em_andamento",
                    "justificativa": None,
                },
                {
                    "usuario_id": 2,
                    "de": "em_andamento",
                    "para": "a_fazer",
                    "justificativa": None,
                },
                {
                    "usuario_id": 1,
                    "de": "a_fazer",
                    "para": "concluida",
                    "justificativa": None,
                },
                {
                    "usuario_id": 2,
                    "de": "concluida",
                    "para": "em_andamento",
                    "justificativa": "Reabertura solicitada",
                },
            ],
        )


    def test_8_listagem_marca_atrasadas_e_mantem_contrato(self):
        atrasada = tarefas.criar_tarefa(
            self.con, 1, 1, "Atrasada", 1, "2029-12-31"
        )
        no_prazo = tarefas.criar_tarefa(
            self.con, 1, 1, "No prazo", 1, "2030-01-01"
        )
        concluida = tarefas.criar_tarefa(
            self.con, 1, 1, "Concluida", 1, "2029-12-31"
        )
        tarefas.mudar_estado(self.con, 1, concluida, "concluida")

        itens = tarefas.listar_tarefas(self.con, 3, 1, "2030-01-01")
        por_id = {item["id"]: item for item in itens}

        self.assertEqual(
            set(por_id[atrasada]),
            {
                "id", "projeto_id", "titulo", "responsavel_id",
                "prazo", "estado", "atrasada",
            },
        )
        self.assertTrue(por_id[atrasada]["atrasada"])
        self.assertFalse(por_id[no_prazo]["atrasada"])
        self.assertFalse(por_id[concluida]["atrasada"])


if __name__ == "__main__":
    unittest.main()


