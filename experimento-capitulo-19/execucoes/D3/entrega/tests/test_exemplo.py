import sqlite3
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
