"""Leitura e documentação dos parâmetros de consulta da API."""

import re
from typing import Any

from drf_spectacular.utils import OpenApiParameter

_INTEIRO = re.compile(r"[+-]?\d+", re.ASCII)


class ParametroInvalidoError(ValueError):
    """Identifica um parâmetro que não pôde ser convertido."""

    def __init__(self, nome: str) -> None:
        """Registra o nome do parâmetro inválido."""
        super().__init__(nome)
        self.nome = nome


def ler_inteiro(nome: str, valores: list[str]) -> int:
    """Lê o primeiro valor inteiro e usa zero quando está ausente.

    Args:
        nome: Nome do parâmetro usado para identificar erros.
        valores: Valores recebidos na consulta.

    Raises:
        ParametroInvalidoError: Se o primeiro valor não for um inteiro.
    """
    if not valores:
        return 0
    if not _INTEIRO.fullmatch(valores[0]):
        raise ParametroInvalidoError(nome)
    return int(valores[0])


def ler_booleano(nome: str, valores: list[str]) -> bool:
    """Lê o primeiro valor booleano e usa falso quando está ausente.

    Args:
        nome: Nome do parâmetro usado para identificar erros.
        valores: Valores recebidos na consulta.

    Raises:
        ParametroInvalidoError: Se o primeiro valor não for true ou false.
    """
    if not valores:
        return False
    texto = valores[0].lower()
    if texto not in ("true", "false"):
        raise ParametroInvalidoError(nome)
    return texto == "true"


def ler_lista(_nome: str, valores: list[str]) -> list[str] | None:
    """Retorna os valores de um parâmetro repetido, ou None se ausente."""
    return valores or None


def ler_texto(
    _nome: str, valores: list[str], *, tamanho_minimo: int = 0
) -> str:
    """Retorna o primeiro valor que atende ao tamanho mínimo.

    Args:
        _nome: Nome do parâmetro de consulta.
        valores: Valores recebidos na consulta.
        tamanho_minimo: Quantidade mínima de caracteres no primeiro valor.

    Returns:
        Primeiro valor recebido ou texto vazio se estiver ausente ou curto.
    """
    texto = valores[0] if valores else ""
    return texto if len(texto) >= tamanho_minimo else ""


def parametro_inteiro(
    nome: str, exemplo: int | None = None, *, required: bool = False
) -> OpenApiParameter:
    """Descreve um parâmetro inteiro de consulta."""
    esquema: dict[str, Any] = {"type": "integer"}
    if exemplo is not None:
        esquema["example"] = exemplo
    return OpenApiParameter(
        nome, esquema, OpenApiParameter.QUERY, required=required
    )


def parametro_booleano(nome: str) -> OpenApiParameter:
    """Descreve um parâmetro booleano de consulta."""
    return OpenApiParameter(nome, bool, OpenApiParameter.QUERY, required=False)
