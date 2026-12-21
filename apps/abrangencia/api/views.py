"""Views do domínio Abrangência."""

import logging
import re
from collections.abc import Callable
from functools import partial
from typing import Any
from uuid import UUID

import httpx
from django.http import HttpResponse, JsonResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.abrangencia.cache_repository import (
    IntegracaoEolCacheRepository,
    PerfilCacheRepository,
)
from apps.abrangencia.constants import (
    DESCRICAO_MODALIDADE,
    FILTRO_TEXTO_MINIMO,
    GUID_VAZIO,
    MSG_ABRANGENCIA_NAO_ENCONTRADA,
    MSG_ANO_LETIVO_MODALIDADES,
    MSG_ANO_LETIVO_TURMAS,
    MSG_CODIGO_DRE_OBRIGATORIO,
    MSG_COMPORTAMENTO_INESPERADO,
    MSG_ERRO_INTERNO_NOVO_SGP,
    MSG_LOGIN_PERFIL_OBRIGATORIOS,
    MSG_PARAMETRO_INVALIDO,
    MSG_PERFIL_NAO_ENCONTRADO,
    MSG_PERFIL_OBRIGATORIO,
    MSG_TURMA_OBRIGATORIA,
    SIGLA_MODALIDADE,
    STATUS_NEGOCIO,
    TAG_FILTROS_SGP,
)
from apps.abrangencia.filtro_sgp import (
    CodigoForaDoEnumError,
    FiltroSgpService,
)
from apps.abrangencia.integracao_eol import InstitucionalAPI, PedagogicoAPI
from apps.abrangencia.rede_sme import (
    RedeSmeIncompletaError,
    estrutura_vigente_por_dre,
)
from apps.abrangencia.serializers import (
    AbrangenciaCompactaSerializer,
    BuscarUsuariosPerfisSerializer,
    CicloEnsinoSerializer,
    DadosFuncionaisSerializer,
    DetalheErroSerializer,
    DreFiltroSerializer,
    DreNomeAbreviacaoSerializer,
    DreVigenteUsuarioSerializer,
    ErroNovoSgpSerializer,
    EstruturaVigenteSerializer,
    GrupoCargosSerializer,
    ModalidadeFiltroSerializer,
    NivelAcessoVigenteSerializer,
    TurmaFiltroSerializer,
    UeFiltroSerializer,
    UsuarioPerfilsAbrangenciaSerializer,
)
from apps.abrangencia.services import (
    AbrangenciaService,
    NivelAcessoNaoEncontradoError,
    PerfilInexistenteError,
)
from apps.core.api.parametros import (
    ParametroInvalidoError,
    ler_booleano,
    ler_inteiro,
    ler_lista,
    ler_texto,
    parametro_booleano,
    parametro_inteiro,
)
from apps.core.api.responses import (
    resposta_com_status,
    resposta_externa,
    resposta_indisponivel,
    resposta_mensagem,
    sem_conteudo,
)
from apps.core.api.views import APIExternaView

logger = logging.getLogger(__name__)

_TAG = ["Abrangencia"]
_TAG_USUARIO = ["AbrangenciaUsuario"]
_TAG_FILTRO = [TAG_FILTROS_SGP]

_PARAM_PERFIL = OpenApiParameter(
    "id_perfil", str, OpenApiParameter.PATH, description="GUID do perfil."
)
_PARAM_LOGIN = OpenApiParameter(
    "login", str, OpenApiParameter.PATH, description="RF do usuário."
)
_PARAM_LOGIN_RF_OU_CPF = OpenApiParameter(
    "login",
    str,
    OpenApiParameter.PATH,
    description="Login do usuário (RF ou CPF).",
)

_PARAM_PERFIL_GUID = OpenApiParameter(
    "perfil_guid", str, OpenApiParameter.PATH, description="GUID do perfil."
)

_RESPOSTAS_COMPACTA = {
    200: AbrangenciaCompactaSerializer,
    400: OpenApiTypes.STR,
    503: DetalheErroSerializer,
}

_CODIGO_NUMERICO = re.compile(r"[0-9]+")

_RESPOSTAS_ESTRUTURA = {
    200: EstruturaVigenteSerializer,
    204: None,
    400: OpenApiTypes.STR,
    503: DetalheErroSerializer,
}

def _perfil_invalido(id_perfil: str) -> bool:
    """Verifica se o GUID do perfil é vazio ou malformado."""
    if not id_perfil or id_perfil == GUID_VAZIO:
        return True
    try:
        UUID(id_perfil)
    except ValueError:
        return True
    return False


class PerfilView(APIView):
    """Perfil e seus vínculos."""

    @extend_schema(
        tags=_TAG,
        parameters=[_PARAM_PERFIL],
        responses={
            200: GrupoCargosSerializer,
            204: None,
            400: OpenApiTypes.STR,
        },
        operation_id="abrangencia_perfil",
    )
    def get(self, _request: Request, id_perfil: str) -> Response:
        """Retorna os vínculos funcionais e a abrangência do perfil."""
        if _perfil_invalido(id_perfil):
            return resposta_mensagem(MSG_PERFIL_OBRIGATORIO)
        cache = PerfilCacheRepository()
        dados = cache.obter_perfil(id_perfil)
        if dados is None:
            dados = AbrangenciaService().grupo_cargos(id_perfil)
            if dados is None:
                return Response(status=status.HTTP_204_NO_CONTENT)
            cache.armazenar_perfil(id_perfil, dados)
        return Response(dados)


class DreVigenteView(APIView):
    """DRE da lotação ativa do RF do servidor."""

    @extend_schema(
        tags=_TAG_USUARIO,
        parameters=[_PARAM_LOGIN],
        responses={
            200: DreVigenteUsuarioSerializer,
            204: None,
            401: DetalheErroSerializer,
        },
        operation_id="abrangencia_dre_vigente",
    )
    def get(self, _request: Request, login: str) -> Response:
        """Retorna a DRE da lotação ativa do RF."""
        dados = AbrangenciaService().dre_vigente(login)
        if dados is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(dados)


class _RedeSmeView(APIExternaView):
    """Base das views que leem DREs, UEs e turmas."""

    dominio = "DREs, UEs e turmas"

    def handle_exception(self, exc: Exception) -> Response:
        if isinstance(exc, RedeSmeIncompletaError):
            logger.error("Rede SME incompleta: %s", exc)
            return resposta_indisponivel(self.dominio)
        if isinstance(exc, httpx.HTTPStatusError):
            logger.warning(
                "Respondeu %s em %s",
                exc.response.status_code,
                exc.request.url,
            )
            return resposta_indisponivel(self.dominio)
        return super().handle_exception(exc)


class NivelAcessoVigenteView(APIView):
    """Nível de acesso (SME, DRE ou UE) do login no perfil."""

    @extend_schema(
        tags=_TAG_USUARIO,
        parameters=[_PARAM_LOGIN_RF_OU_CPF, _PARAM_PERFIL_GUID],
        responses={
            200: NivelAcessoVigenteSerializer,
            400: OpenApiTypes.STR,
            401: DetalheErroSerializer,
            404: OpenApiTypes.STR,
        },
        description=(
            "Nível de acesso do login no perfil, com DREs e UEs. "
            "No nível SME as listas vêm vazias: acesso à rede inteira."
        ),
        operation_id="abrangencia_nivel_acesso_vigente",
    )
    def get(
        self, _request: Request, login: str, perfil_guid: str
    ) -> Response:
        """Retorna o nível e o escopo do usuário no perfil."""
        if not login.strip() or _perfil_invalido(perfil_guid):
            return resposta_mensagem(MSG_LOGIN_PERFIL_OBRIGATORIOS)
        try:
            dados = AbrangenciaService().nivel_acesso_vigente(
                login, perfil_guid
            )
        except PerfilInexistenteError:
            return resposta_mensagem(
                MSG_PERFIL_NAO_ENCONTRADO, status.HTTP_404_NOT_FOUND
            )
        except NivelAcessoNaoEncontradoError as exc:
            return resposta_mensagem(str(exc), status.HTTP_404_NOT_FOUND)
        return Response(dados)


class DadosFuncionaisView(APIView):
    """Cargos e unidades do RF."""

    @extend_schema(
        tags=_TAG_USUARIO,
        parameters=[
            OpenApiParameter(
                "codigo_rf",
                str,
                OpenApiParameter.PATH,
                description="RF do servidor.",
            )
        ],
        responses={
            200: DadosFuncionaisSerializer,
            401: DetalheErroSerializer,
        },
        operation_id="abrangencia_dados_funcionais_autenticacao_externa",
    )
    def get(self, _request: Request, codigo_rf: str) -> Response:
        """Retorna cargos, sobrepostos, lotação e exercício do RF."""
        return Response(AbrangenciaService().dados_funcionais(codigo_rf))


class _CompactaBaseView(_RedeSmeView):
    """Consulta o escopo compacto de um usuário em um perfil."""

    expandir_dres = False
    expandir_ues = False
    expandir_turmas = False
    algoritmo_alternativo = False
    status_perfil_inexistente: int = status.HTTP_400_BAD_REQUEST
    mensagem_perfil_inexistente: str = MSG_COMPORTAMENTO_INESPERADO

    def get(self, _request: Request, login: str, id_perfil: str) -> Response:
        """Retorna o escopo compacto do usuário no perfil."""
        if not login.strip() or _perfil_invalido(id_perfil):
            return resposta_mensagem(MSG_LOGIN_PERFIL_OBRIGATORIOS)
        try:
            dados = AbrangenciaService().abrangencia_compacta(
                login,
                id_perfil,
                expandir_dres=self.expandir_dres,
                expandir_ues=self.expandir_ues,
                expandir_turmas=self.expandir_turmas,
                algoritmo_alternativo=self.algoritmo_alternativo,
            )
        except PerfilInexistenteError:
            logger.info("Perfil inexistente: %s", id_perfil)
            return resposta_mensagem(
                self.mensagem_perfil_inexistente,
                self.status_perfil_inexistente,
            )
        return Response(dados)


class CompactaVigenteView(_CompactaBaseView):
    """Serve escopo vigente, sem expandir nenhuma lista."""

    status_perfil_inexistente = STATUS_NEGOCIO
    mensagem_perfil_inexistente = MSG_ABRANGENCIA_NAO_ENCONTRADA

    @extend_schema(
        tags=_TAG,
        parameters=[_PARAM_LOGIN, _PARAM_PERFIL],
        responses=_RESPOSTAS_COMPACTA,
        operation_id="abrangencia_compacta_vigente",
    )
    def get(self, request: Request, login: str, id_perfil: str) -> Response:
        """Retorna as DREs, UEs e turmas a partir do login e perfil."""
        return super().get(request, login, id_perfil)


class CompactaDreDetalhesView(_CompactaBaseView):
    """Serve escopo alternativo com a lista de DREs expandida."""

    expandir_dres = True
    algoritmo_alternativo = True

    @extend_schema(
        tags=_TAG,
        parameters=[_PARAM_LOGIN, _PARAM_PERFIL],
        responses=_RESPOSTAS_COMPACTA,
        operation_id="abrangencia_compacta_dre_detalhes",
    )
    def get(self, request: Request, login: str, id_perfil: str) -> Response:
        """Retorna detalhes de DREs a partir do login e perfil."""
        return super().get(request, login, id_perfil)


class CompactaSondagemView(_CompactaBaseView):
    """Serve escopo alternativo com as três coleções expandidas."""

    expandir_dres = True
    expandir_ues = True
    expandir_turmas = True
    algoritmo_alternativo = True

    @extend_schema(
        tags=_TAG,
        parameters=[_PARAM_LOGIN, _PARAM_PERFIL],
        responses=_RESPOSTAS_COMPACTA,
        operation_id="abrangencia_compacta_sondagem",
    )
    def get(self, request: Request, login: str, id_perfil: str) -> Response:
        """Retorna turmas elegíveis para sondagem do login e perfil."""
        return super().get(request, login, id_perfil)


class CompactaSemRedisView(_CompactaBaseView):
    """Serve escopo alternativo, sem expandir nenhuma lista."""

    algoritmo_alternativo = True

    @extend_schema(
        tags=_TAG,
        parameters=[_PARAM_LOGIN, _PARAM_PERFIL],
        responses=_RESPOSTAS_COMPACTA,
        operation_id="abrangencia_compacta_sem_redis",
    )
    def get(self, request: Request, login: str, id_perfil: str) -> Response:
        return super().get(request, login, id_perfil)


class PerfisUsuariosView(_RedeSmeView):
    """Lista usuários e seus perfis a partir de uma UE e DRE."""

    @extend_schema(
        tags=_TAG,
        request=BuscarUsuariosPerfisSerializer,
        responses={
            200: UsuarioPerfilsAbrangenciaSerializer(many=True),
            400: DetalheErroSerializer,
            503: DetalheErroSerializer,
        },
        operation_id="abrangencia_perfis_usuarios",
    )
    def post(self, request: Request) -> Response:
        serializer = BuscarUsuariosPerfisSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dados = AbrangenciaService().usuarios_por_perfil(
            serializer.validated_data["ue"],
            serializer.validated_data.get("dre"),
            [str(perfil) for perfil in serializer.validated_data["perfis"]],
        )
        return Response(dados)


_RESPOSTAS_DRES = {204: None, 503: DetalheErroSerializer}
_JSON_COMPACTO = {"separators": (",", ":"), "ensure_ascii": False}


def _repasse_com_cache(
    chave: str, buscar: Callable[[], httpx.Response]
) -> HttpResponse:
    """Repassa o retorno do cache."""
    cache = IntegracaoEolCacheRepository()
    guardada = cache.obter_lista(chave)
    if guardada is not None:
        return JsonResponse(
            guardada, safe=False, json_dumps_params=_JSON_COMPACTO
        )
    resposta = buscar()
    if sem_conteudo(resposta):
        return HttpResponse(status=status.HTTP_204_NO_CONTENT)
    if resposta.status_code == status.HTTP_200_OK:
        try:
            corpo = resposta.json()
        except ValueError:
            corpo = None
        if isinstance(corpo, list):
            cache.armazenar_lista(chave, corpo)
    return resposta_externa(resposta)


class CodigosDresView(APIExternaView):
    """Lista os códigos das DREs."""

    dominio = InstitucionalAPI.nome

    @extend_schema(
        tags=_TAG,
        responses={
            200: serializers.ListSerializer(child=serializers.CharField()),
            **_RESPOSTAS_DRES,
        },
        operation_id="abrangencia_codigos_dres",
    )
    def get(self, _request: Request) -> HttpResponse:
        """Retorna os códigos das DREs."""
        resposta = InstitucionalAPI().codigos_dres()
        if sem_conteudo(resposta):
            return HttpResponse(status=status.HTTP_204_NO_CONTENT)
        return resposta_externa(resposta)


class DresNomeAbreviacaoView(APIExternaView):
    """Lista código, nome e abreviação das DREs."""

    dominio = InstitucionalAPI.nome

    @extend_schema(
        tags=_TAG,
        responses={
            200: DreNomeAbreviacaoSerializer(many=True),
            **_RESPOSTAS_DRES,
        },
        operation_id="abrangencia_nome_abreviacao_dres",
    )
    def get(self, _request: Request) -> HttpResponse:
        """Retorna o nome e a abreviação das DREs."""
        return _repasse_com_cache(
            IntegracaoEolCacheRepository.CHAVE_NOME_ABREVIACAO_DRES,
            InstitucionalAPI().dres_nome_abreviacao,
        )


def _numerico(valor: str) -> bool:
    """Verifica se valor contém apenas números."""
    return _CODIGO_NUMERICO.fullmatch(valor) is not None


def _codigos_turma(corpo: Any) -> list[int]:
    """Extrai os códigos numéricos ignorando os demais itens."""
    if not isinstance(corpo, list):
        return []
    codigos = (str(item).strip() for item in corpo)
    return [int(codigo) for codigo in codigos if _numerico(codigo)]


def _resposta_estrutura(dados: dict[str, Any]) -> Response:
    """Monta a resposta da consulta de estrutura."""
    if not dados["dres"]:
        return Response(status=status.HTTP_204_NO_CONTENT)
    return Response(dados)


class EstruturaVigentePorDreView(APIExternaView):
    """Estrutura vigente de uma DRE."""

    dominio = PedagogicoAPI.nome

    @extend_schema(
        tags=_TAG,
        parameters=[
            OpenApiParameter(
                "codigo_dre",
                str,
                OpenApiParameter.PATH,
                description="Código EOL da DRE.",
            )
        ],
        responses=_RESPOSTAS_ESTRUTURA,
        operation_id="abrangencia_estrutura_vigente_por_dre",
    )
    def get(self, _request: Request, codigo_dre: str) -> Response:
        """Retorna DRE, UE e turma vigente da DRE."""
        codigo_dre = codigo_dre.strip()
        if not codigo_dre:
            return resposta_mensagem(MSG_CODIGO_DRE_OBRIGATORIO)
        if not _numerico(codigo_dre):
            return Response(status=status.HTTP_204_NO_CONTENT)
        dados = estrutura_vigente_por_dre(codigo_dre)
        return _resposta_estrutura(dados)


class EstruturaVigenteView(APIExternaView):
    """Estrutura vigente de uma lista de códigos de turmas."""

    dominio = PedagogicoAPI.nome

    @extend_schema(
        tags=_TAG,
        request=serializers.ListSerializer(child=serializers.CharField()),
        responses=_RESPOSTAS_ESTRUTURA,
        operation_id="abrangencia_estrutura_vigente_por_turmas",
    )
    def post(self, request: Request) -> Response:
        """Retorna a árvore DRE -> UE -> turma vigente das turmas."""
        codigos = _codigos_turma(request.data)
        if not codigos:
            return resposta_mensagem(MSG_TURMA_OBRIGATORIA)
        dados = PedagogicoAPI().estrutura_vigente_por_turmas(codigos)
        return _resposta_estrutura(dados)


class CicloEnsinoView(APIExternaView):
    """Lista os ciclos de ensino."""

    dominio = PedagogicoAPI.nome

    @extend_schema(
        tags=_TAG,
        responses={
            200: CicloEnsinoSerializer(many=True),
            503: DetalheErroSerializer,
        },
        operation_id="abrangencia_ciclo_ensino",
    )
    def get(self, _request: Request) -> HttpResponse:
        """Retorna os ciclos de ensino."""
        resposta = PedagogicoAPI().ciclos_ensino()
        if sem_conteudo(resposta):
            return HttpResponse(b"[]", content_type="application/json")
        return resposta_externa(resposta)


class _EntradaInvalidaError(Exception):
    """Parâmetro inválido na consulta de abrangência."""


_ler_filtro = partial(ler_texto, tamanho_minimo=FILTRO_TEXTO_MINIMO)


_PARAM_CONSIDERA_HISTORICO = OpenApiParameter(
    "considera_historico",
    bool,
    OpenApiParameter.PATH,
    description="`true` ou `false`.",
)
_PARAM_PERFIL_FILTRO = OpenApiParameter(
    "perfil", str, OpenApiParameter.PATH, description="GUID do perfil."
)
_PARAM_DRE_CODIGO = OpenApiParameter(
    "dre_codigo", str, OpenApiParameter.PATH, description="Código da DRE."
)


def _modalidade_na_lista(codigo: int, descricao: str) -> str:
    """Formata o nome da modalidade para a lista de opções."""
    sigla = SIGLA_MODALIDADE.get(codigo)
    return f"- `{codigo}` - {descricao}" + (f" ({sigla})" if sigla else "")


_QUERY_MODALIDADE = OpenApiParameter(
    "modalidade",
    {"type": "integer", "enum": sorted(DESCRICAO_MODALIDADE)},
    OpenApiParameter.QUERY,
    required=False,
    description=(
        "Código da modalidade de ensino. Sem valor, traz todas.\n\n"
        + "\n".join(
            _modalidade_na_lista(c, d)
            for c, d in DESCRICAO_MODALIDADE.items()
        )
    ),
)





_QUERY_FILTRO = OpenApiParameter(
    "filtro",
    str,
    OpenApiParameter.QUERY,
    required=False,
    description="Busca por código ou nome; menos de 3 caracteres é ignorado.",
)
_QUERY_ANOS_TURMA = OpenApiParameter(
    "anosTurma",
    OpenApiTypes.STR,
    OpenApiParameter.QUERY,
    required=False,
    many=True,
    explode=True,
    description="Ano da turma; repetir a chave para mais de um.",
)

_RESPOSTAS_FILTRO = {
    400: OpenApiTypes.STR,
    401: DetalheErroSerializer,
    500: ErroNovoSgpSerializer,
}



def _erro_novo_sgp(mensagem: str, status_code: int) -> Response:
    """Monta a resposta de erro no formato do NovoSGP."""
    return resposta_com_status(
        {"mensagens": [mensagem], "existemErros": True}, status_code
    )


class _FiltroSgpView(APIView):
    """Atende às consultas dos filtros de abrangência do NovoSGP."""

    campos: tuple[tuple[str, Callable[[str, list[str]], Any]], ...] = ()
    nomes_alternativos: dict[str, str] = {}

    def _regra_de_negocio(self, query: dict[str, Any]) -> str | None:
        """Retorna a mensagem da regra de negócio violada."""
        return None

    def _responder(
        self,
        request: Request,
        login: str,
        perfil: str,
        considera_historico: str,
        consultar: Callable[[bool, str, dict[str, Any]], list[Any]],
    ) -> Response:
        """Valida os parâmetros e executa a consulta de abrangência.

        Args:
            request: Requisição com os filtros da consulta.
            login: Login do usuário.
            perfil: GUID do perfil consultado.
            considera_historico: Valor da rota, "true" ou "false".
            consultar: Função que recebe o indicador de histórico, o GUID
                normalizado e os filtros convertidos.

        Returns:
            Resposta com os dados, 204 para lista vazia ou a mensagem
            de erro correspondente à validação que falhou.
        """
        try:
            if not login.strip() or _perfil_invalido(perfil):
                raise _EntradaInvalidaError(MSG_LOGIN_PERFIL_OBRIGATORIOS)
            perfil_guid = str(UUID(perfil))
            if perfil_guid == GUID_VAZIO:
                raise _EntradaInvalidaError(MSG_LOGIN_PERFIL_OBRIGATORIOS)
            if considera_historico.lower() not in ("true", "false"):
                raise _EntradaInvalidaError(
                    MSG_PARAMETRO_INVALIDO.format(nome="considera_historico")
                )
            query = {
                nome: ler(
                    nome,
                    request.query_params.getlist(
                        nome
                        if nome in request.query_params
                        else self.nomes_alternativos.get(nome, nome)
                    ),
                )
                for nome, ler in self.campos
            }
        except ParametroInvalidoError as exc:
            return resposta_mensagem(
                MSG_PARAMETRO_INVALIDO.format(nome=exc.nome)
            )
        except _EntradaInvalidaError as exc:
            return resposta_mensagem(str(exc))
        mensagem = self._regra_de_negocio(query)
        if mensagem:
            return _erro_novo_sgp(mensagem, STATUS_NEGOCIO)
        try:
            dados = consultar(
                considera_historico.lower() == "true", perfil_guid, query
            )
        except CodigoForaDoEnumError as exc:
            logger.error("Código fora do enum do NovoSGP: %s", exc.codigo)
            return _erro_novo_sgp(
                MSG_ERRO_INTERNO_NOVO_SGP,
                status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        if not dados:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(dados)


def _ler_codigo_ue(nome: str, valores: list[str]) -> str:
    """Valida o código obrigatório da UE.

    Args:
        nome: Nome do parâmetro na consulta.
        valores: Valores recebidos para o parâmetro.

    Returns:
        Código da UE com os zeros à esquerda preservados.

    Raises:
        ParametroInvalidoError: Se o código estiver ausente ou em branco.
    """
    codigo = ler_texto(nome, valores)
    if not codigo.strip():
        raise ParametroInvalidoError(nome)
    return codigo


def _ler_tipos_turma(nome: str, valores: list[str]) -> list[int]:
    """Lê os tipos de turma informados na consulta.

    Args:
        nome: Nome do parâmetro na consulta.
        valores: Valores recebidos nas ocorrências do parâmetro.

    Returns:
        Códigos dos tipos de turma ou lista vazia se o filtro não foi
            informado.

    Raises:
        ParametroInvalidoError: Se algum valor não for inteiro.
    """
    return [ler_inteiro(nome, [valor]) for valor in valores]


_PARAMETROS_TURMAS_SEMESTRES = [
    _PARAM_LOGIN,
    _PARAM_PERFIL_FILTRO,
    _PARAM_CONSIDERA_HISTORICO,
    _QUERY_MODALIDADE,
]


class FiltroSemestresView(_FiltroSgpView):
    """Semestres disponíveis para o login e perfil."""

    nomes_alternativos = {"modalidade": "Modalidade"}
    campos = (
        ("DreCodigo", ler_texto),
        ("UeCodigo", ler_texto),
        ("AnoLetivo", ler_inteiro),
        ("modalidade", ler_inteiro),
    )

    @extend_schema(
        tags=_TAG_FILTRO,
        operation_id="abrangencia_filtro_semestres",
        description="Consulta o histórico se não houver semestres vigentes.",
        parameters=[
            *_PARAMETROS_TURMAS_SEMESTRES,
            OpenApiParameter("DreCodigo", str),
            OpenApiParameter("UeCodigo", str),
            parametro_inteiro("AnoLetivo"),
        ],
        responses={
            200: {"type": "array", "items": {"type": "integer"}},
            204: None,
            **_RESPOSTAS_FILTRO,
        },
    )
    def get(
        self,
        request: Request,
        login: str,
        perfil: str,
        considera_historico: str,
    ) -> Response:
        """Consulta os semestres disponíveis para o perfil.

        Args:
            request: Requisição com os filtros da consulta.
            login: Login do usuário.
            perfil: GUID do perfil consultado.
            considera_historico: Valor da rota, "true" ou "false".

        Returns:
            Resposta com os semestres em ordem crescente ou 204 se não houver
                semestres disponíveis.
        """
        return self._responder(
            request,
            login,
            perfil,
            considera_historico,
            lambda historico, perfil_guid, q: FiltroSgpService().semestres(
                login,
                perfil_guid,
                historico,
                q["DreCodigo"],
                q["UeCodigo"],
                q["AnoLetivo"],
                q["modalidade"],
            ),
        )


class FiltroTurmasView(_FiltroSgpView, _RedeSmeView):
    """Turmas da UE disponíveis para o login e perfil."""

    dominio = PedagogicoAPI.nome
    nomes_alternativos = {"anoLetivo": "AnoLetivo", "modalidade": "Modalidade"}
    campos = (
        ("codigoUe", _ler_codigo_ue),
        ("modalidade", ler_inteiro),
        ("Periodo", ler_inteiro),
        ("anoLetivo", ler_inteiro),
        ("Tipos", _ler_tipos_turma),
        ("ConsideraNovosAnosInfantil", ler_booleano),
        ("AnosTurma", ler_lista),
    )

    def _regra_de_negocio(self, query: dict[str, Any]) -> str | None:
        """Verifica se o ano letivo foi informado.

        Args:
            query: Filtros da consulta após a conversão dos parâmetros.

        Returns:
            Mensagem de erro se o ano estiver ausente ou for zero. Caso
                contrário, retorna None.
        """
        if query["anoLetivo"] == 0:
            return MSG_ANO_LETIVO_TURMAS
        return None

    @extend_schema(
        tags=_TAG_FILTRO,
        operation_id="abrangencia_filtro_turmas",
        description=(
            "Lista as turmas da UE. Se `anoLetivo` estiver ausente ou "
            "for zero, retorna `601` com a mensagem de negócio do NovoSGP."
        ),
        parameters=[
            *_PARAMETROS_TURMAS_SEMESTRES,
            OpenApiParameter("codigoUe", str, required=True),
            parametro_inteiro("anoLetivo", required=True),
            parametro_inteiro("Periodo"),
            OpenApiParameter("Tipos", int, many=True, explode=True),
            parametro_booleano("ConsideraNovosAnosInfantil"),
            OpenApiParameter("AnosTurma", str, many=True, explode=True),
        ],
        responses={
            200: TurmaFiltroSerializer(many=True),
            204: None,
            503: DetalheErroSerializer,
            **_RESPOSTAS_FILTRO,
        },
    )
    def get(
        self,
        request: Request,
        login: str,
        perfil: str,
        considera_historico: str,
    ) -> Response:
        """Consulta as turmas da UE confirmadas pelo MS-Pedagógico.

        Args:
            request: Requisição com os filtros da consulta.
            login: Login do usuário.
            perfil: GUID do perfil consultado.
            considera_historico: Valor da rota, "true" ou "false".

        Returns:
            Resposta com as turmas ou 204 se nenhuma for encontrada. Se o ano
                letivo estiver ausente ou for zero, retorna 601.

        Raises:
            httpx.HTTPError: Se a consulta ao MS-Pedagógico falhar.
        """
        return self._responder(
            request,
            login,
            perfil,
            considera_historico,
            lambda historico, perfil_guid, q: FiltroSgpService().turmas(
                login,
                perfil_guid,
                historico,
                q["codigoUe"],
                q["modalidade"],
                q["Periodo"],
                q["anoLetivo"],
                q["Tipos"],
                q["ConsideraNovosAnosInfantil"],
                q["AnosTurma"],
            ),
        )


class FiltroAnosLetivosView(_FiltroSgpView):
    """Consulta os anos letivos disponíveis para o perfil."""

    campos = (("anoMinimo", ler_inteiro),)

    @extend_schema(
        tags=_TAG_FILTRO,
        parameters=[
            _PARAM_LOGIN,
            _PARAM_PERFIL_FILTRO,
            _PARAM_CONSIDERA_HISTORICO,
            parametro_inteiro("anoMinimo"),
        ],
        responses={
            200: {"type": "array", "items": {"type": "integer"}},
            **_RESPOSTAS_FILTRO,
        },
        description=(
            "Retorna os anos letivos disponíveis para o perfil, do mais "
            "recente ao mais antigo. O `anoMinimo` limita a consulta "
            "aos anos a partir do valor informado. O ano "
            "corrente sempre é incluído."
        ),
        operation_id="abrangencia_filtro_anos_letivos",
    )
    def get(
        self,
        request: Request,
        login: str,
        perfil: str,
        considera_historico: str,
    ) -> Response:
        """Retorna os anos letivos do alcance, do maior ao menor."""
        return self._responder(
            request,
            login,
            perfil,
            considera_historico,
            lambda historico, perfil_guid, q: FiltroSgpService().anos_letivos(
                login, perfil_guid, historico, q["anoMinimo"]
            ),
        )


class FiltroModalidadesView(_FiltroSgpView):
    """Consulta as modalidades disponiveis no ano letivo."""

    campos = (
        ("anoLetivo", ler_inteiro),
        ("consideraNovasModalidades", ler_booleano),
    )

    def _regra_de_negocio(self, query: dict[str, Any]) -> str | None:
        """Recusa o `anoLetivo` ausente ou 0, como o NovoSGP."""
        if query["anoLetivo"] == 0:
            return MSG_ANO_LETIVO_MODALIDADES
        return None

    @extend_schema(
        tags=_TAG_FILTRO,
        parameters=[
            _PARAM_LOGIN,
            _PARAM_PERFIL_FILTRO,
            _PARAM_CONSIDERA_HISTORICO,
            parametro_inteiro("anoLetivo", required=True),
            parametro_booleano("consideraNovasModalidades"),
        ],
        responses={
            200: ModalidadeFiltroSerializer(many=True),
            204: None,
            **_RESPOSTAS_FILTRO,
        },
        description=(
            "Retorna as modalidades disponíveis para o perfil no ano "
            "letivo informado. `anoLetivo` é obrigatório e deve ser "
            "diferente de `0`. Se estiver ausente ou for `0`, a API "
            "retorna `601`."
        ),
        operation_id="abrangencia_filtro_modalidades",
    )
    def get(
        self,
        request: Request,
        login: str,
        perfil: str,
        considera_historico: str,
    ) -> Response:
        """Retorna as modalidades disponíveis no ano letivo."""
        return self._responder(
            request,
            login,
            perfil,
            considera_historico,
            lambda historico, perfil_guid, q: FiltroSgpService().modalidades(
                login,
                perfil_guid,
                historico,
                q["anoLetivo"],
                q["consideraNovasModalidades"],
            ),
        )


class FiltroDresView(_FiltroSgpView):
    """Consulta as DREs disponíveis para o perfil."""

    campos = (
        ("modalidade", ler_inteiro),
        ("periodo", ler_inteiro),
        ("anoLetivo", ler_inteiro),
        ("filtro", _ler_filtro),
    )

    @extend_schema(
        tags=_TAG_FILTRO,
        parameters=[
            _PARAM_LOGIN,
            _PARAM_PERFIL_FILTRO,
            _PARAM_CONSIDERA_HISTORICO,
            _QUERY_MODALIDADE,
            parametro_inteiro("periodo", 0),
            parametro_inteiro("anoLetivo", 0),
            _QUERY_FILTRO,
        ],
        responses={
            200: DreFiltroSerializer(many=True),
            204: None,
            **_RESPOSTAS_FILTRO,
        },
        description=(
            "Retorna as DREs disponíveis para o perfil."
            "Filtra por ano letivo, modalidade, período, "
            "nome ou código da DRE."
        ),
        operation_id="abrangencia_filtro_dres",
    )
    def get(
        self,
        request: Request,
        login: str,
        perfil: str,
        considera_historico: str,
    ) -> Response:
        """Retorna as DREs disponíveis para o perfil."""
        return self._responder(
            request,
            login,
            perfil,
            considera_historico,
            lambda historico, perfil_guid, q: FiltroSgpService().dres(
                login,
                perfil_guid,
                historico,
                q["modalidade"],
                q["periodo"],
                q["anoLetivo"],
                q["filtro"],
            ),
        )


class FiltroUesView(_FiltroSgpView):
    """Consulta as UEs disponíveis para o perfil em uma DRE."""

    campos = (
        ("modalidade", ler_inteiro),
        ("periodo", ler_inteiro),
        ("anoLetivo", ler_inteiro),
        ("consideraNovasUEs", ler_booleano),
        ("filtrarTipoEscolaPorAnoLetivo", ler_booleano),
        ("filtro", _ler_filtro),
        ("anosTurma", ler_lista),
    )

    @extend_schema(
        tags=_TAG_FILTRO,
        parameters=[
            _PARAM_LOGIN,
            _PARAM_PERFIL_FILTRO,
            _PARAM_CONSIDERA_HISTORICO,
            _PARAM_DRE_CODIGO,
            _QUERY_MODALIDADE,
            parametro_inteiro("periodo"),
            parametro_inteiro("anoLetivo"),
            parametro_booleano("consideraNovasUEs"),
            parametro_booleano("filtrarTipoEscolaPorAnoLetivo"),
            _QUERY_FILTRO,
            _QUERY_ANOS_TURMA,
        ],
        responses={
            200: UeFiltroSerializer(many=True),
            204: None,
            **_RESPOSTAS_FILTRO,
        },
        description=(
            "Retorna as UES disponíveis para o perfil "
            "na DRE informada. Filtrar por ano letivo, modalidade, período, "
            "anos de turma, nome ou código da UE."
        ),
        operation_id="abrangencia_filtro_ues",
    )
    def get(
        self,
        request: Request,
        login: str,
        perfil: str,
        considera_historico: str,
        dre_codigo: str,
    ) -> Response:
        """Retorna as UEs da DRE no alcance."""
        return self._responder(
            request,
            login,
            perfil,
            considera_historico,
            lambda historico, perfil_guid, q: FiltroSgpService().ues(
                login,
                perfil_guid,
                historico,
                dre_codigo,
                q["modalidade"],
                q["periodo"],
                q["anoLetivo"],
                q["consideraNovasUEs"],
                q["filtrarTipoEscolaPorAnoLetivo"],
                q["filtro"],
                q["anosTurma"],
            ),
        )
