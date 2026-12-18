"""Constantes do dominio Abrangencia."""

from enum import IntEnum

TAG_FILTROS_SGP = "AbrangenciaHistorico"


class TipoAbrangencia(IntEnum):
    """Tipos de abrangencia territorial de um perfil."""

    UE = 1
    PROFESSOR = 2
    UE_TURMAS_DISCIPLINAS = 3
    DRE = 4
    DRE_ESCOLAS_ATRIBUIDAS = 5
    SME = 6


class TipoPerfil(IntEnum):
    """Nivel de acesso do perfil, como o `tipo` de `perfil`."""

    SME = 1
    DRE = 2
    UE = 3


GUID_VAZIO = "00000000-0000-0000-0000-000000000000"

STATUS_NEGOCIO = 601

MSG_PERFIL_OBRIGATORIO = "O perfil são obrigatórios."
MSG_LOGIN_PERFIL_OBRIGATORIOS = (
    "Os parametros de login e perfil são obrigatórios"
)
MSG_ABRANGENCIA_NAO_ENCONTRADA = (
    "Abrangência não encontrada para o perfil informado."
)
MSG_PERFIL_NAO_ENCONTRADO = "Perfil não encontrado."
MSG_PERFIL_SEM_NIVEL = (
    "O perfil não tem nível de acesso definido (SME, DRE ou UE)."
)
MSG_SEM_POSSE = "O login não possui este perfil."
MSG_COMPORTAMENTO_INESPERADO = (
    "Houve um comportamento inesperado do sistema. Por favor, contate a SME."
)
MSG_CODIGO_DRE_OBRIGATORIO = "O codigo da Dre é obrigatório"
MSG_TURMA_OBRIGATORIA = "É necessário informar ao menos uma turma"
TIPO_RESOLUCAO_COMPACTA = "COMPACTA"
TIPO_RESOLUCAO_DETALHES = "DETALHES"

GRUPO_COMUNICADOS_UE = 43

ORIGENS_UE_POR_EXERCICIO = frozenset(
    {"LOTACAO_EXERCICIO", "PAEE", "UE_FUNCOES_ATIVIDADES_CIEJA"}
)

ORIGEM_CARGO_BASE = "CARGO_BASE"
ORIGEM_CARGO_SOBREPOSTO = "CARGO_SOBREPOSTO"
ORIGEM_ATRIBUICAO_AULA = "ATRIBUICAO_AULA"
ORIGEM_FUNCAO_ATIVIDADE = "FUNCAO_ATIVIDADE"

PARAMETRO_TIPOS_ESCOLA_EXIBIDOS = "tipos_escola_exibidos"

ETAPAS_LISTAGEM = frozenset({2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 17, 18})

ANO_INICIO_GRADE = 2010

ETAPAS_SONDAGEM = frozenset({5, 13})

SERIE_SONDAGEM_INICIO = "1"

SERIE_SONDAGEM_FIM = "6"

SISTEMA_NOVO_SGP = 1000

GUID_PERFIL_SUPERVISOR = "4ee1e074-37d6-e911-abd6-f81654fe895d"
GUID_PERFIL_CJ = "41e1e074-37d6-e911-abd6-f81654fe895d"
GUID_PERFIL_CJ_INFANTIL = "61e1e074-37d6-e911-abd6-f81654fe895d"
PERFIS_CJ = frozenset({GUID_PERFIL_CJ, GUID_PERFIL_CJ_INFANTIL})

DESCRICAO_MODALIDADE = {
    1: "Educação Infantil",
    3: "Educação de Jovens e Adultos",
    4: "CIEJA",
    5: "Ensino Fundamental",
    6: "Ensino Médio",
    7: "CMCT",
    8: "MOVA",
    9: "ETEC",
    10: "CELP",
}

SIGLA_MODALIDADE = {1: "EI", 3: "EJA", 5: "EF", 6: "EM"}

TIPOS_TURMA_ITINERARIO = frozenset({6, 7})

SIGLA_TIPO_ESCOLA = {
    1: "EMEF",
    2: "EMEI",
    3: "EMEFM",
    4: "EMEBS",
    10: "CEI DIRET",
    11: "CEI INDIR",
    12: "CR.P.CONV",
    13: "CIEJA",
    14: "CCI/CIPS",
    15: "ESC.PART.",
    16: "CEU EMEF",
    17: "CEU EMEI",
    18: "CEU CEI",
    19: "CEU",
    22: "MOVA",
    23: "CMCT",
    25: "E TEC",
    26: "ESP CONV",
    27: "CEU AT COMPL",
    28: "CEMEI",
    29: "CCA",
    30: "CECI",
    31: "CEU CEMEI",
    32: "EMEF P FOM",
    33: "EMEI P FOM",
    38: "CEU POLO",
}

TIPO_ESCOLA_SEM_SIGLA = 0

TIPOS_ESCOLA_INFANTIL = frozenset({2, 10, 11, 12, 17, 18, 28, 30, 31, 33})

PARAMETRO_ANOS_TURMA_OCULTOS = "anos_turma_ocultos_por_modalidade"
PARAMETRO_TIPOS_ESCOLA_OCULTOS = "tipos_escola_ocultos_filtro"
PARAMETRO_MODALIDADES_OCULTAS = "modalidades_ocultas_filtro"

FILTRO_TEXTO_MINIMO = 3
FILTRO_TEXTO_LIMITE = 10

ANO_CORTE_INFANTIL = 2020

MSG_PARAMETRO_INVALIDO = "O parâmetro {nome} é inválido."
MSG_ERRO_INTERNO_NOVO_SGP = (
    "Ocorreu um erro interno. Favor contatar o suporte."
)
MSG_ANO_LETIVO_TURMAS = (
    "O ano letivo deve ser informado para a pesquisa de abrangência da turma."
)
MSG_ANO_LETIVO_MODALIDADES = (
    "O ano letivo deve ser informado para consulta das novas modalidades."
)
