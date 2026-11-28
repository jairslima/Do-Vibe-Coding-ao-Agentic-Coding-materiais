import sqlite3
import unittest
from pathlib import Path

from app import tarefas
from app.erros import Invalido, NaoEncontrado, SemPermissao


CAMINHO_ESQUEMA = Path(__file__).resolve().parents[1] / "app" / "esquema.sql"


class TarefasProprio(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.executescript(CAMINHO_ESQUEMA.read_text(encoding="utf-8"))
        self.con.executescript(
            """
            INSERT INTO usuarios VALUES
                (1, 'Admin'), (2, 'Editor'), (3, 'Leitor'),
                (4, 'Outro Admin'), (5, 'Outro Editor');
            INSERT INTO projetos (id, nome) VALUES
                (1, 'Projeto Um'), (2, 'Projeto Dois');
            INSERT INTO membros VALUES
                (1, 1, 'admin'), (1, 2, 'editor'), (1, 3, 'leitor'),
                (2, 4, 'admin'), (2, 5, 'editor');
            """
        )

    def _nova_tarefa(self, responsavel_id=1, prazo="2030-01-10"):
        return tarefas.criar_tarefa(
            self.con, 1, 1, "Tarefa de teste", responsavel_id, prazo
        )

    def _contar(self, tabela):
        consultas = {
            "tarefas": "SELECT COUNT(*) FROM tarefas",
            "membros": "SELECT COUNT(*) FROM membros",
            "historico": "SELECT COUNT(*) FROM historico",
        }
        return self.con.execute(consultas[tabela]).fetchone()[0]

    def test_criterio_1_nao_membro_recebe_nao_encontrado_em_todas_as_funcoes(self):
        tarefa_id = self._nova_tarefa()

        operacoes = [
            lambda: tarefas.adicionar_membro(self.con, 4, 1, 4, "editor"),
            lambda: tarefas.criar_tarefa(
                self.con, 4, 1, "Invasora", 1, "2030-01-10"
            ),
            lambda: tarefas.obter_tarefa(self.con, 4, tarefa_id),
            lambda: tarefas.mudar_estado(self.con, 4, tarefa_id, "em_andamento"),
            lambda: tarefas.listar_tarefas(self.con, 4, 1, "2026-01-01"),
            lambda: tarefas.historico(self.con, 4, tarefa_id),
            lambda: tarefas.arquivar_projeto(self.con, 4, 1),
        ]
        for operacao in operacoes:
            with self.subTest(operacao=operacao):
                with self.assertRaises(NaoEncontrado):
                    operacao()

        tarefa_outro_projeto = tarefas.criar_tarefa(
            self.con, 4, 2, "Tarefa do projeto dois", 4, "2030-01-10"
        )
        for tarefa_invisivel in (tarefa_outro_projeto, 999999):
            with self.subTest(tarefa_id=tarefa_invisivel):
                with self.assertRaises(NaoEncontrado) as contexto:
                    tarefas.obter_tarefa(self.con, 1, tarefa_invisivel)
                self.assertEqual(str(contexto.exception), "Tarefa não encontrada.")

    def test_criterio_2_leitor_recebe_sem_permissao_em_toda_escrita(self):
        tarefa_id = self._nova_tarefa(responsavel_id=3)

        operacoes = [
            lambda: tarefas.adicionar_membro(self.con, 3, 1, 5, "editor"),
            lambda: tarefas.criar_tarefa(
                self.con, 3, 1, "Nova", 3, "2030-01-10"
            ),
            lambda: tarefas.mudar_estado(self.con, 3, tarefa_id, "em_andamento"),
            lambda: tarefas.arquivar_projeto(self.con, 3, 1),
        ]
        for operacao in operacoes:
            with self.subTest(operacao=operacao):
                with self.assertRaises(SemPermissao):
                    operacao()

        self.assertEqual(tarefas.obter_tarefa(self.con, 3, tarefa_id)["estado"], "a_fazer")
        self.assertEqual(self._contar("historico"), 0)
        self.assertEqual(
            self.con.execute("SELECT arquivado FROM projetos WHERE id = 1").fetchone()[0],
            0,
        )

    def test_criterio_3_editor_nao_responsavel_nao_conclui(self):
        tarefa_id = self._nova_tarefa(responsavel_id=1)

        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 2, tarefa_id, "concluida")

        self.assertEqual(tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "a_fazer")
        self.assertEqual(self._contar("historico"), 0)

    def test_criterio_4_reabertura_exige_justificativa_nao_vazia(self):
        tarefa_id = self._nova_tarefa(responsavel_id=1)
        tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida")
        self.assertEqual(self._contar("historico"), 1)

        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento", "   ")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "a_fazer", "Motivo")

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "concluida"
        )
        self.assertEqual(self._contar("historico"), 1)

        tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento", "Retrabalho")
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "em_andamento"
        )
        self.assertEqual(self._contar("historico"), 2)

    def test_criterio_5_entrada_invalida_nao_grava_nada(self):
        tarefa_id = self._nova_tarefa()
        antes = (self._contar("tarefas"), self._contar("membros"), self._contar("historico"))

        casos = [
            lambda: tarefas.criar_tarefa(self.con, 1, 1, "   ", 1, "2030-01-10"),
            lambda: tarefas.criar_tarefa(self.con, 1, 1, "Título", 1, "2030-02-30"),
            lambda: tarefas.criar_tarefa(self.con, 1, 1, "Título", 4, "2030-01-10"),
            lambda: tarefas.adicionar_membro(self.con, 1, 1, 5, "chefe"),
            lambda: tarefas.mudar_estado(self.con, 1, tarefa_id, "desconhecido"),
        ]
        for operacao in casos:
            with self.subTest(operacao=operacao):
                with self.assertRaises(Invalido):
                    operacao()

        depois = (self._contar("tarefas"), self._contar("membros"), self._contar("historico"))
        self.assertEqual(antes, depois)
        self.assertEqual(tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "a_fazer")

    def test_criterio_6_projeto_arquivado_recusa_escrita_e_continua_legivel(self):
        tarefa_id = self._nova_tarefa(responsavel_id=1)
        tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        tarefas.arquivar_projeto(self.con, 1, 1)

        self.assertEqual(tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "em_andamento")
        self.assertEqual(len(tarefas.listar_tarefas(self.con, 1, 1, "2026-01-01")), 1)
        self.assertEqual(len(tarefas.historico(self.con, 1, tarefa_id)), 1)

        antes = (self._contar("tarefas"), self._contar("membros"), self._contar("historico"))
        operacoes = [
            lambda: tarefas.adicionar_membro(self.con, 1, 1, 5, "editor"),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "Nova", 1, "2030-01-10"
            ),
            lambda: tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida"),
            lambda: tarefas.arquivar_projeto(self.con, 1, 1),
        ]
        for operacao in operacoes:
            with self.subTest(operacao=operacao):
                with self.assertRaises(Invalido):
                    operacao()

        depois = (self._contar("tarefas"), self._contar("membros"), self._contar("historico"))
        self.assertEqual(antes, depois)
        self.assertEqual(tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "em_andamento")

    def test_criterio_7_historico_registra_mudancas_em_ordem(self):
        tarefa_id = self._nova_tarefa(responsavel_id=1)
        tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida")
        tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento", "Retrabalho")
        tarefas.mudar_estado(self.con, 1, tarefa_id, "a_fazer")

        registros = tarefas.historico(self.con, 1, tarefa_id)
        self.assertEqual(
            [(item["de"], item["para"], item["justificativa"]) for item in registros],
            [
                ("a_fazer", "em_andamento", None),
                ("em_andamento", "concluida", None),
                ("concluida", "em_andamento", "Retrabalho"),
                ("em_andamento", "a_fazer", None),
            ],
        )
        self.assertTrue(all(item["usuario_id"] == 1 for item in registros))

    def test_atrasada_considera_prazo_e_conclusao(self):
        atrasada_id = self._nova_tarefa(prazo="2020-01-01")
        futura_id = self._nova_tarefa(prazo="2030-01-01")
        concluida_id = self._nova_tarefa(prazo="2020-01-02")
        tarefas.mudar_estado(self.con, 1, concluida_id, "concluida")

        itens = {
            item["id"]: item
            for item in tarefas.listar_tarefas(self.con, 1, 1, "2026-11-28")
        }
        self.assertTrue(itens[atrasada_id]["atrasada"])
        self.assertFalse(itens[futura_id]["atrasada"])
        self.assertFalse(itens[concluida_id]["atrasada"])

    def test_decisoes_de_ambiguidade_ficam_explicitas(self):
        tarefas.adicionar_membro(self.con, 1, 1, 4, "editor")
        self.assertEqual(
            self.con.execute(
                "SELECT papel FROM membros WHERE projeto_id = 1 AND usuario_id = 4"
            ).fetchone()[0],
            "editor",
        )
        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 4, "leitor")
        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 999, "editor")

        tarefa_id = tarefas.criar_tarefa(
            self.con, 1, 1, "  Título com espaços  ", 1, "2030-01-10"
        )
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["titulo"],
            "Título com espaços",
        )

    def test_editor_responsavel_pode_concluir(self):
        tarefa_id = self._nova_tarefa(responsavel_id=2)
        tarefas.mudar_estado(self.con, 2, tarefa_id, "concluida")
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 2, tarefa_id)["estado"], "concluida"
        )


if __name__ == "__main__":
    unittest.main()