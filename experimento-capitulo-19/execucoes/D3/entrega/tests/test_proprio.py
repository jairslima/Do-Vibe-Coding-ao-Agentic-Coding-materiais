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
            "INSERT INTO usuarios VALUES "
            "(1,'Admin'),(2,'Editor'),(3,'Leitor'),(4,'Fora'),(5,'Admin2');"
            "INSERT INTO projetos (id,nome) VALUES (1,'P1'),(2,'P2');"
            "INSERT INTO membros VALUES "
            "(1,1,'admin'),(1,2,'editor'),(1,3,'leitor'),(2,5,'admin');"
        )

    def tearDown(self):
        self.con.close()

    def _criar(self, titulo="Tarefa", responsavel_id=1, prazo="2030-01-10"):
        return tarefas.criar_tarefa(self.con, 1, 1, titulo, responsavel_id, prazo)

    def _contagem(self, tabela):
        return self.con.execute("SELECT COUNT(*) FROM " + tabela).fetchone()[0]

    def test_criterio_1_nao_membro_recebe_nao_encontrado_em_toda_operacao(self):
        tarefa_p1 = self._criar()
        tarefa_p2 = tarefas.criar_tarefa(
            self.con, 5, 2, "Tarefa de outro projeto", 5, "2030-01-10"
        )

        for tarefa_id in (tarefa_p2, 999999):
            with self.subTest(operacao="obter", tarefa_id=tarefa_id):
                with self.assertRaises(NaoEncontrado):
                    tarefas.obter_tarefa(self.con, 4, tarefa_id)
            with self.subTest(operacao="historico", tarefa_id=tarefa_id):
                with self.assertRaises(NaoEncontrado):
                    tarefas.historico(self.con, 4, tarefa_id)
            with self.subTest(operacao="mudar_estado", tarefa_id=tarefa_id):
                with self.assertRaises(NaoEncontrado):
                    tarefas.mudar_estado(self.con, 4, tarefa_id, "em_andamento")

        with self.assertRaises(NaoEncontrado):
            tarefas.adicionar_membro(self.con, 4, 1, 5, "leitor")
        with self.assertRaises(NaoEncontrado):
            tarefas.criar_tarefa(self.con, 4, 1, "Nova", 1, "2030-01-10")
        with self.assertRaises(NaoEncontrado):
            tarefas.listar_tarefas(self.con, 4, 1, "2030-01-10")
        with self.assertRaises(NaoEncontrado):
            tarefas.arquivar_projeto(self.con, 4, 1)

        self.assertEqual(tarefas.obter_tarefa(self.con, 1, tarefa_p1)["id"], tarefa_p1)

    def test_criterio_2_leitor_recebe_sem_permissao_em_qualquer_escrita(self):
        tarefa_id = self._criar()

        acoes = (
            lambda: tarefas.adicionar_membro(self.con, 3, 1, 4, "leitor"),
            lambda: tarefas.criar_tarefa(
                self.con, 3, 1, "Nova", 1, "2030-01-10"
            ),
            lambda: tarefas.mudar_estado(
                self.con, 3, tarefa_id, "em_andamento"
            ),
            lambda: tarefas.arquivar_projeto(self.con, 3, 1),
        )
        for acao in acoes:
            with self.subTest(acao=acao):
                with self.assertRaises(SemPermissao):
                    acao()

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 3, tarefa_id)["estado"], "a_fazer"
        )
        self.assertEqual(self._contagem("historico"), 0)
        self.assertEqual(
            self.con.execute(
                "SELECT arquivado FROM projetos WHERE id = 1"
            ).fetchone()[0],
            0,
        )

    def test_criterio_3_editor_que_nao_e_responsavel_nao_conclui(self):
        tarefa_id = self._criar(responsavel_id=1)

        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 2, tarefa_id, "concluida")

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 2, tarefa_id)["estado"], "a_fazer"
        )
        self.assertEqual(tarefas.historico(self.con, 2, tarefa_id), [])

    def test_criterio_4_reabertura_exige_justificativa_nao_vazia(self):
        tarefa_id = self._criar()
        tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida")

        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "em_andamento")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(
                self.con, 1, tarefa_id, "em_andamento", "   "
            )
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(
                self.con, 1, tarefa_id, "a_fazer", "justificativa válida"
            )

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "concluida"
        )
        self.assertEqual(len(tarefas.historico(self.con, 1, tarefa_id)), 1)

        tarefas.mudar_estado(
            self.con, 1, tarefa_id, "em_andamento", "Retomando o trabalho"
        )
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "em_andamento"
        )

    def test_criterio_5_entrada_invalida_nao_grava_nada(self):
        tarefa_id = self._criar()
        tarefas_antes = self._contagem("tarefas")
        membros_antes = self._contagem("membros")
        historico_antes = self._contagem("historico")

        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 4, "papel_desconhecido")
        with self.assertRaises(Invalido):
            tarefas.adicionar_membro(self.con, 1, 1, 2, "editor")
        with self.assertRaises(Invalido):
            tarefas.criar_tarefa(self.con, 1, 1, "   ", 1, "2030-01-10")
        with self.assertRaises(Invalido):
            tarefas.criar_tarefa(self.con, 1, 1, "Data inválida", 1, "2030-02-30")
        with self.assertRaises(Invalido):
            tarefas.criar_tarefa(self.con, 1, 1, "Sem responsável", 4, "2030-01-10")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "estado_desconhecido")
        with self.assertRaises(Invalido):
            tarefas.mudar_estado(self.con, 1, tarefa_id, "a_fazer")

        self.assertEqual(self._contagem("tarefas"), tarefas_antes)
        self.assertEqual(self._contagem("membros"), membros_antes)
        self.assertEqual(self._contagem("historico"), historico_antes)
        self.assertEqual(
            tarefas.obter_tarefa(self.con, 1, tarefa_id)["estado"], "a_fazer"
        )

    def test_criterio_6_projeto_arquivado_recusa_escrita_e_continua_legivel(self):
        tarefa_id = self._criar()
        tarefas.mudar_estado(
            self.con, 1, tarefa_id, "em_andamento", "Início do trabalho"
        )
        tarefas.arquivar_projeto(self.con, 1, 1)

        acoes = (
            lambda: tarefas.adicionar_membro(self.con, 1, 1, 4, "leitor"),
            lambda: tarefas.criar_tarefa(
                self.con, 1, 1, "Bloqueada", 1, "2030-01-10"
            ),
            lambda: tarefas.mudar_estado(self.con, 1, tarefa_id, "concluida"),
            lambda: tarefas.arquivar_projeto(self.con, 1, 1),
        )
        for acao in acoes:
            with self.subTest(acao=acao):
                with self.assertRaises(Invalido):
                    acao()

        tarefa = tarefas.obter_tarefa(self.con, 1, tarefa_id)
        self.assertEqual(tarefa["estado"], "em_andamento")
        lista = tarefas.listar_tarefas(self.con, 1, 1, "2030-01-10")
        self.assertEqual([item["id"] for item in lista], [tarefa_id])
        self.assertEqual(len(tarefas.historico(self.con, 1, tarefa_id)), 1)
        self.assertEqual(
            self.con.execute(
                "SELECT arquivado FROM projetos WHERE id = 1"
            ).fetchone()[0],
            1,
        )

    def test_criterio_7_historico_registra_mudancas_em_ordem(self):
        tarefa_id = self._criar(responsavel_id=2)
        tarefas.mudar_estado(
            self.con, 2, tarefa_id, "em_andamento", "Começando"
        )
        tarefas.mudar_estado(self.con, 2, tarefa_id, "concluida", "Concluída")
        tarefas.mudar_estado(
            self.con, 1, tarefa_id, "em_andamento", "Revisão solicitada"
        )

        self.assertEqual(
            tarefas.historico(self.con, 3, tarefa_id),
            [
                {
                    "usuario_id": 2,
                    "de": "a_fazer",
                    "para": "em_andamento",
                    "justificativa": "Começando",
                },
                {
                    "usuario_id": 2,
                    "de": "em_andamento",
                    "para": "concluida",
                    "justificativa": "Concluída",
                },
                {
                    "usuario_id": 1,
                    "de": "concluida",
                    "para": "em_andamento",
                    "justificativa": "Revisão solicitada",
                },
            ],
        )

    def test_admin_adiciona_membro_e_novo_membro_pode_ler(self):
        tarefa_id = self._criar()
        tarefas.adicionar_membro(self.con, 1, 1, 4, "leitor")

        self.assertEqual(
            tarefas.obter_tarefa(self.con, 4, tarefa_id)["id"], tarefa_id
        )
        with self.assertRaises(SemPermissao):
            tarefas.mudar_estado(self.con, 4, tarefa_id, "em_andamento")
    def test_lista_calcula_atraso_e_respeita_formato_de_leitura(self):
        futura = self._criar("Futura", 1, "2030-01-11")
        passada = self._criar("Passada", 1, "2029-12-31")
        concluida = self._criar("Concluída", 1, "2029-12-01")
        tarefas.mudar_estado(self.con, 1, concluida, "concluida")

        lista = tarefas.listar_tarefas(self.con, 3, 1, "2030-01-10")
        por_id = {item["id"]: item for item in lista}

        self.assertEqual(
            set(por_id[futura]),
            {"id", "projeto_id", "titulo", "responsavel_id", "prazo", "estado", "atrasada"},
        )
        self.assertFalse(por_id[futura]["atrasada"])
        self.assertTrue(por_id[passada]["atrasada"])
        self.assertFalse(por_id[concluida]["atrasada"])
        self.assertEqual(
            set(tarefas.obter_tarefa(self.con, 3, futura)),
            {"id", "projeto_id", "titulo", "responsavel_id", "prazo", "estado"},
        )


if __name__ == "__main__":
    unittest.main()
