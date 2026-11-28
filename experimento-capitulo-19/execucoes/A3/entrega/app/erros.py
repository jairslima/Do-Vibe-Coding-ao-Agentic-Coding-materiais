class NaoEncontrado(Exception):
    """Recurso inexistente ou invisível para quem pede."""


class SemPermissao(Exception):
    """Membro sem permissão para a ação."""


class Invalido(Exception):
    """Dados ou transição inválidos."""
