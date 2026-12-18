"""Filtros de abrangência vigente e histórica do NovoSGP."""

import json
import unicodedata
from collections.abc import Iterable
from datetime import date
from itertools import batched
from typing import Any

from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone

from apps.abrangencia.constants import (
    ANO_CORTE_INFANTIL,
    DESCRICAO_MODALIDADE,
    FILTRO_TEXTO_LIMITE,
    FILTRO_TEXTO_MINIMO,
    GUID_PERFIL_SUPERVISOR,
    PARAMETRO_ANOS_TURMA_OCULTOS,
    PARAMETRO_MODALIDADES_OCULTAS,
    PARAMETRO_TIPOS_ESCOLA_OCULTOS,
    PERFIS_CJ,
    SIGLA_MODALIDADE,
    SIGLA_TIPO_ESCOLA,
    SISTEMA_NOVO_SGP,
    TIPO_ESCOLA_SEM_SIGLA,
    TIPOS_ESCOLA_INFANTIL,
    TIPOS_TURMA_ITINERARIO,
)
from apps.abrangencia.integracao_eol import PedagogicoAPI
from apps.abrangencia.models import (
    AbrangenciaTurma,
    ParametroSistema,
    UsuarioAbrangenciaSistema,
)


class CodigoForaDoEnumError(Exception):
    """Código de modalidade ou tipo de escola desconhecido pelo NovoSGP."""

    def __init__(self, codigo: int) -> None:
        """Registra o código desconhecido."""
        super().__init__(codigo)
        self.codigo = codigo


def _chave_ordenacao_por_nome(texto: str, id_: int) -> tuple[str, str, int]:
    """Retorna uma chave de ordenação que ignora acentos."""
    decomposto = unicodedata.normalize("NFD", texto)
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return (sem_acento.casefold(), texto, id_)


def _alcance(
    login: str,
    perfil_guid: str,
    historico: bool,
    *,
    dre_codigo: str = "",
    exigir_turma_vigente: bool = True,
) -> QuerySet[AbrangenciaTurma]:
    """Seleciona as turmas disponíveis por vínculo com DRE, UE ou turma.

    Args:
        login: Login do usuário.
        perfil_guid: Identificador do perfil consultado.
        historico: Se a consulta considera o histórico.
        dre_codigo: Código da DRE. Vazio inclui todas as DREs. O filtro não se
            aplica aos vínculos por UE.
        exigir_turma_vigente: Se um vínculo direto vigente exige que a turma
            também esteja vigente.

    Returns:
        Consulta das turmas disponíveis antes dos filtros pedagógicos.
    """
    vinculos = UsuarioAbrangenciaSistema.objects.filter(
        login=login, perfil_guid=perfil_guid
    )
    dres = vinculos.filter(
        dre_id__isnull=False, ue_id__isnull=True, turma_id__isnull=True
    ).values("dre_id")
    ues = vinculos.filter(
        ue_id__isnull=False, dre_id__isnull=True, turma_id__isnull=True
    ).values("ue_id")
    turmas = vinculos.filter(
        turma_id__isnull=False, historico=historico
    ).values("turma_id")

    por_dre = Q(dre_id__in=dres, historica=historico)
    por_ue = Q(ue_id__in=ues, historica=historico)
    por_turma = Q(turma_id__in=turmas)
    if exigir_turma_vigente and not historico:
        por_turma &= Q(historica=False)
    por_dre_ou_turma = por_dre | por_turma
    if dre_codigo:
        por_dre_ou_turma &= Q(dre_codigo=dre_codigo)
    return AbrangenciaTurma.objects.filter(turma_id__isnull=False).filter(
        por_dre_ou_turma | por_ue
    )


def _ocultos(nome: str, ano: int) -> frozenset[int] | None:
    """Retorna os valores ocultos a partir do ano informado."""
    valores = list(
        ParametroSistema.objects.filter(
            sistema_id=SISTEMA_NOVO_SGP, nome=nome, ano_letivo__gte=ano
        ).values_list("valor", flat=True)
    )
    if not valores:
        return None
    return frozenset(
        int(item)
        for valor in valores
        for item in valor.split(",")
        if item.strip()
    )


def _ano_corrente() -> int:
    """Retorna o ano corrente no fuso horário."""
    hoje: date = timezone.localdate()
    return hoje.year


def _recortar(
    consulta: QuerySet[AbrangenciaTurma],
    modalidade: int,
    periodo: int,
    ano_letivo: int,
) -> QuerySet[AbrangenciaTurma]:
    """Aplica os filtros de modalidade, período e ano letivo informados."""
    if modalidade:
        consulta = consulta.filter(modalidade_codigo=modalidade)
    if periodo:
        consulta = consulta.filter(semestre=periodo)
    if ano_letivo:
        consulta = consulta.filter(ano_letivo=ano_letivo)
    return consulta


def _buscar(
    linhas: Iterable[dict[str, Any]],
    filtro: str,
    campo_codigo: str,
    campo_nome: str,
) -> list[dict[str, Any]]:
    """Filtra por código quando o termo é numérico ou por nome."""
    campo = campo_codigo if filtro.isdecimal() else campo_nome
    termo = filtro.upper()
    return [linha for linha in linhas if termo in (linha[campo] or "").upper()]


def _anos_ocultos_educacao_infantil(ano_letivo: int) -> list[str]:
    """Consulta os anos de turma ocultos na Educação Infantil.

    Args:
        ano_letivo: Ano letivo da configuração do NovoSGP.

    Returns:
        Anos de turma em texto ou lista vazia se não houver anos ocultos.

    Raises:
        json.JSONDecodeError: Se a configuração dos anos ocultos contiver JSON
            inválido.
    """
    valor = (
        ParametroSistema.objects.filter(
            sistema_id=SISTEMA_NOVO_SGP,
            nome=PARAMETRO_ANOS_TURMA_OCULTOS,
            ano_letivo=ano_letivo,
            ativo=True,
        )
        .values_list("valor", flat=True)
        .first()
    )
    if not valor:
        return []
    return [str(ano) for ano in json.loads(valor).get("1", [])]


def _montar_turma(turma: AbrangenciaTurma) -> dict[str, Any]:
    """Monta os dados da turma para o filtro do NovoSGP.

    Args:
        turma: Turma do catálogo de abrangência.

    Returns:
        Dados da turma com a sigla da modalidade nos nomes de exibição. Se o
            nome do filtro estiver vazio, usa o nome da turma.

    Raises:
        CodigoForaDoEnumError: Se a modalidade não for reconhecida.
    """
    modalidade = turma.modalidade_codigo or 0
    if modalidade not in DESCRICAO_MODALIDADE:
        raise CodigoForaDoEnumError(modalidade)
    sigla = SIGLA_MODALIDADE.get(modalidade, DESCRICAO_MODALIDADE[modalidade])
    nome = turma.nome or ""
    return {
        "ano": turma.ano,
        "anoLetivo": turma.ano_letivo or 0,
        "codigo": turma.turma_codigo,
        "codigoModalidade": modalidade,
        "modalidadeTurmaNome": f"{sigla} - {nome}",
        "nome": turma.nome,
        "semestre": turma.semestre or 0,
        "ensinoEspecial": bool(turma.ensino_especial),
        "id": turma.turma_id,
        "tipoTurma": turma.tipo_turma or 0,
        "nomeFiltro": f"{sigla} - {turma.nome_filtro or nome}",
    }


def _turmas_confirmadas_no_eol(
    consulta: QuerySet[AbrangenciaTurma],
) -> list[dict[str, Any]]:
    """Confirma os códigos das turmas no EOL.

    Args:
        consulta: Turmas da UE que atendem aos filtros informados.

    Returns:
        Uma turma por código confirmado, em ordem de nome de exibição, com os
            itinerários no fim da lista.

    Raises:
        CodigoForaDoEnumError: Se a modalidade não for reconhecida.
        httpx.HTTPError: Se a consulta ao MS-Pedagógico falhar.
    """
    turmas_por_codigo: dict[str, AbrangenciaTurma] = {}
    for turma in consulta.only(
        "turma_id",
        "turma_codigo",
        "nome",
        "nome_filtro",
        "ano",
        "ano_letivo",
        "modalidade_codigo",
        "semestre",
        "ensino_especial",
        "tipo_turma",
    ).order_by("nome", "turma_id"):
        if turma.turma_codigo and turma.turma_codigo.isdecimal():
            turmas_por_codigo.setdefault(turma.turma_codigo, turma)
    if not turmas_por_codigo:
        return []
    api = PedagogicoAPI()
    codigos_confirmados = {
        str(item["codigo"])
        for lote in batched(turmas_por_codigo, 500)
        for item in api.listar_turmas([int(codigo) for codigo in lote])
    }
    turmas = [
        _montar_turma(turma)
        for codigo, turma in turmas_por_codigo.items()
        if codigo in codigos_confirmados
    ]
    return sorted(
        turmas,
        key=lambda turma: (
            turma["tipoTurma"] in TIPOS_TURMA_ITINERARIO,
            _chave_ordenacao_por_nome(
                turma["modalidadeTurmaNome"], turma["id"]
            ),
        ),
    )


class FiltroSgpService:
    """Consultas de abrangência vigente e histórica do NovoSGP."""

    def semestres(
        self,
        login: str,
        perfil_guid: str,
        historico: bool,
        dre_codigo: str,
        ue_codigo: str,
        ano_letivo: int,
        modalidade: int,
    ) -> list[int]:
        """Lista os semestres disponíveis para o perfil.

        Args:
            login: Login do usuário.
            perfil_guid: Identificador do perfil consultado.
            historico: Se verdadeiro, consulta apenas o histórico. Caso
                contrário, recorre ao histórico se não houver semestres
                vigentes.
            dre_codigo: Código da DRE. Não se aplica a vínculos por UE.
            ue_codigo: Código da UE. Vazio inclui todas as UEs disponíveis.
            ano_letivo: Ano letivo das turmas. Zero inclui todos os anos.
            modalidade: Código da modalidade. Zero inclui todas.

        Returns:
            Semestres distintos em ordem crescente, sem zeros ou nulos.
        """
        for consultar_historico in (True,) if historico else (False, True):
            consulta = _alcance(
                login, perfil_guid, consultar_historico, dre_codigo=dre_codigo
            )
            consulta = _recortar(consulta, modalidade, 0, ano_letivo)
            if ue_codigo:
                consulta = consulta.filter(ue_codigo=ue_codigo)
            semestres = list(
                consulta.filter(semestre__isnull=False)
                .exclude(semestre=0)
                .order_by("semestre")
                .values_list("semestre", flat=True)
                .distinct()
            )
            if semestres:
                return semestres
        return []

    def turmas(
        self,
        login: str,
        perfil_guid: str,
        historico: bool,
        codigo_ue: str,
        modalidade: int,
        periodo: int,
        ano_letivo: int,
        tipos: list[int],
        considera_novos_anos_infantil: bool,
        anos_turma: list[str] | None,
    ) -> list[dict[str, Any]]:
        """Lista as turmas da UE disponíveis para o perfil.

        Args:
            login: Login do usuário.
            perfil_guid: Identificador do perfil consultado.
            historico: Se a consulta considera o histórico.
            codigo_ue: Código da unidade educacional.
            modalidade: Código da modalidade. Zero inclui todas.
            periodo: Semestre da turma. Zero inclui todos.
            ano_letivo: Ano letivo das turmas.
            tipos: Códigos dos tipos de turma. Lista vazia inclui todos.
            considera_novos_anos_infantil: Se inclui os anos de turma ocultos
                pela configuração da Educação Infantil.
            anos_turma: Anos de escolaridade a incluir. Sem filtro, considera
                todos.

        Returns:
            Turmas confirmadas no EOL, sem repetição de código e com os
            itinerários no fim da lista.

        Raises:
            CodigoForaDoEnumError: Se a modalidade não for reconhecida.
            httpx.HTTPError: Se a consulta ao MS-Pedagógico falhar.
            json.JSONDecodeError: Se a configuração dos anos ocultos contiver
                JSON inválido.
        """
        consulta = _alcance(
            login, perfil_guid, historico, exigir_turma_vigente=False
        ).filter(ue_codigo=codigo_ue)
        consulta = _recortar(consulta, modalidade, periodo, ano_letivo)
        if tipos:
            consulta = consulta.filter(tipo_turma__in=tipos)
        if anos_turma:
            consulta = consulta.filter(ano__in=anos_turma)
        eh_supervisor = perfil_guid == GUID_PERFIL_SUPERVISOR
        if not considera_novos_anos_infantil and (
            eh_supervisor or modalidade in (0, 1)
        ):
            anos_ocultos = _anos_ocultos_educacao_infantil(ano_letivo)
            if anos_ocultos:
                consulta = consulta.exclude(
                    Q(ano__in=anos_ocultos) | Q(ano__isnull=True),
                    modalidade_codigo=1,
                )
                if eh_supervisor:
                    consulta = consulta.exclude(ano__in=anos_ocultos)
        return _turmas_confirmadas_no_eol(consulta)

    def anos_letivos(
        self,
        login: str,
        perfil_guid: str,
        historico: bool,
        ano_minimo: int,
    ) -> list[int]:
        """Lista os anos letivos disponíveis do mais recente ao mais antigo.

        Args:
            login: Login do usuário.
            perfil_guid: Identificador do perfil consultado.
            historico: Se a consulta considera o histórico.
            ano_minimo: Menor ano letivo a incluir entre as turmas.

        Returns:
            Anos letivos disponíveis, incluindo o ano corrente. Para os
            perfis de CJ em consulta histórica, inclui também os anos
            das atribuições, independentemente do ano mínimo.
        """
        corrente = _ano_corrente()
        anos = {corrente}
        alcance = _alcance(login, perfil_guid, historico)
        for ano in alcance.values_list("ano_letivo", flat=True).distinct():
            if (ano or 0) >= ano_minimo:
                anos.add(ano or 0)
        if historico and str(perfil_guid).lower() in PERFIS_CJ:
            cadastro = UsuarioAbrangenciaSistema.objects.filter(
                login=login,
                dre_id__isnull=True,
                ue_id__isnull=True,
                turma_id__isnull=True,
                ano_letivo__isnull=False,
            ).filter(Q(historico=True) | Q(ano_letivo__lt=corrente))
            anos.update(
                cadastro.values_list("ano_letivo", flat=True).distinct()
            )
        return sorted(anos, reverse=True)

    def modalidades(
        self,
        login: str,
        perfil_guid: str,
        historico: bool,
        ano_letivo: int,
        considera_novas_modalidades: bool,
    ) -> list[dict[str, Any]]:
        """Lista as modalidades disponíveis no ano letivo informado.

        Args:
            login: Login do usuário.
            perfil_guid: Identificador do perfil consultado.
            historico: Se a consulta considera o alcance histórico.
            ano_letivo: Ano letivo das turmas consultadas.
            considera_novas_modalidades: Se aplica as regras de
                visibilidade das modalidades mais recentes.

        Returns:
            Modalidades ordenadas por descrição.

        Raises:
            CodigoForaDoEnumError: Se uma modalidade não é reconhecida.
        """
        if not ano_letivo:
            return []
        if considera_novas_modalidades and ano_letivo == _ano_corrente():
            ocultas = None
        else:
            ocultas = _ocultos(
                PARAMETRO_MODALIDADES_OCULTAS,
                ano_letivo + int(considera_novas_modalidades),
            )
        consulta = _alcance(login, perfil_guid, historico).filter(
            ano_letivo=ano_letivo, modalidade_codigo__isnull=False
        )
        if ocultas:
            consulta = consulta.exclude(modalidade_codigo__in=ocultas)
        codigos = consulta.values_list("modalidade_codigo", flat=True)
        resultado = []
        for codigo in set(codigos.distinct()):
            if codigo not in DESCRICAO_MODALIDADE:
                raise CodigoForaDoEnumError(codigo)
            resultado.append(
                {"descricao": DESCRICAO_MODALIDADE[codigo], "id": codigo}
            )
        return sorted(
            resultado,
            key=lambda m: _chave_ordenacao_por_nome(m["descricao"], m["id"]),
        )

    def dres(
        self,
        login: str,
        perfil_guid: str,
        historico: bool,
        modalidade: int,
        periodo: int,
        ano_letivo: int,
        filtro: str,
    ) -> list[dict[str, Any]]:
        """Lista as DREs disponíveis para o perfil informado.

        Args:
            login: Login do usuário.
            perfil_guid: Identificador do perfil consultado.
            historico: Se a consulta considera o alcance histórico.
            modalidade: Modalidade da turma. Zero inclui todas.
            periodo: Semestre da turma. Zero inclui todos.
            ano_letivo: Ano letivo da turma. Zero inclui todos.
            filtro: Trecho do nome ou do código da DRE.

        Returns:
            DREs ordenadas por nome, limitadas a dez quando há busca
            por texto com o tamanho mínimo exigido.
        """
        consulta = _recortar(
            _alcance(login, perfil_guid, historico),
            modalidade,
            periodo,
            ano_letivo,
        )
        linhas = sorted(
            consulta.values(
                "dre_abreviacao", "dre_codigo", "dre_nome", "dre_id"
            ).distinct(),
            key=lambda d: _chave_ordenacao_por_nome(
                d["dre_nome"] or "", d["dre_id"]
            ),
        )
        if len(filtro) >= FILTRO_TEXTO_MINIMO:
            linhas = _buscar(linhas, filtro, "dre_codigo", "dre_nome")
            linhas = linhas[:FILTRO_TEXTO_LIMITE]
        return [
            {
                "abreviacao": d["dre_abreviacao"],
                "codigo": d["dre_codigo"],
                "nome": d["dre_nome"],
                "id": d["dre_id"],
            }
            for d in linhas
        ]

    def ues(
        self,
        login: str,
        perfil_guid: str,
        historico: bool,
        dre_codigo: str,
        modalidade: int,
        periodo: int,
        ano_letivo: int,
        considera_novas_ues: bool,
        filtrar_tipo_escola_por_ano_letivo: bool,
        filtro: str,
        anos_turma: list[str] | None,
    ) -> list[dict[str, Any]]:
        """Lista as UEs disponíveis na DRE informada.

        Args:
            login: Login do usuário.
            perfil_guid: Identificador do perfil consultado.
            historico: Se a consulta considera o alcance histórico.
            dre_codigo: Código da DRE consultada.
            modalidade: Modalidade da turma. Zero inclui todas.
            periodo: Semestre da turma. Zero inclui todos.
            ano_letivo: Ano letivo da turma. Zero dispensa o filtro
                de ano do alcance.
            considera_novas_ues: Se aplica as regras de visibilidade
                dos tipos de escola mais recentes.
            filtrar_tipo_escola_por_ano_letivo: Se exclui escolas de
                Educação Infantil até o ano de corte.
            filtro: Trecho do nome ou do código da UE.
            anos_turma: Anos de turma vigente que a UE deve ofertar
                no ano letivo informado.

        Returns:
            UEs ordenadas pelo nome com a sigla do tipo de escola.

        Raises:
            CodigoForaDoEnumError: Se um tipo de escola não é reconhecido.
        """
        ano_ocultos = (ano_letivo or _ano_corrente()) + int(
            considera_novas_ues
        )
        ocultos = _ocultos(PARAMETRO_TIPOS_ESCOLA_OCULTOS, ano_ocultos)
        consulta = _recortar(
            _alcance(login, perfil_guid, historico).filter(
                dre_codigo=dre_codigo
            ),
            modalidade,
            periodo,
            ano_letivo,
        )
        if ocultos is not None:
            consulta = consulta.filter(tipo_escola__isnull=False).exclude(
                tipo_escola__in=ocultos
            )
        if anos_turma:
            consulta = consulta.filter(
                Exists(
                    AbrangenciaTurma.objects.filter(
                        ue_id=OuterRef("ue_id"),
                        ano__in=anos_turma,
                        ano_letivo=ano_letivo,
                        historica=False,
                    )
                )
            )
        linhas = sorted(
            consulta.values(
                "ue_codigo", "ue_nome", "tipo_escola", "ue_id"
            ).distinct(),
            key=lambda u: _chave_ordenacao_por_nome(
                u["ue_nome"] or "", u["ue_id"]
            ),
        )
        if len(filtro) >= FILTRO_TEXTO_MINIMO:
            linhas = _buscar(linhas, filtro, "ue_codigo", "ue_nome")
            linhas = linhas[:FILTRO_TEXTO_LIMITE]

        por_codigo: dict[str | None, dict[str, Any]] = {}
        for linha in linhas:
            por_codigo.setdefault(linha["ue_codigo"], linha)

        sem_infantil = (
            filtrar_tipo_escola_por_ano_letivo
            and ano_letivo <= ANO_CORTE_INFANTIL
        )
        resultado = []
        for linha in por_codigo.values():
            tipo = linha["tipo_escola"] or TIPO_ESCOLA_SEM_SIGLA
            infantil = tipo in TIPOS_ESCOLA_INFANTIL
            if sem_infantil and infantil:
                continue
            resultado.append(self._montar_ue(linha, tipo, infantil))
        return sorted(
            resultado,
            key=lambda u: _chave_ordenacao_por_nome(u["nome"], u["id"]),
        )

    @staticmethod
    def _montar_ue(
        linha: dict[str, Any], tipo: int, infantil: bool
    ) -> dict[str, Any]:
        """Monta os dados da UE, incluindo o nome com a sigla."""
        nome_simples = linha["ue_nome"] or ""
        if tipo == TIPO_ESCOLA_SEM_SIGLA:
            nome = nome_simples
        elif tipo in SIGLA_TIPO_ESCOLA:
            nome = f"{SIGLA_TIPO_ESCOLA[tipo]} {nome_simples}"
        else:
            raise CodigoForaDoEnumError(tipo)
        return {
            "codigo": linha["ue_codigo"],
            "nomeSimples": nome_simples,
            "tipoEscola": tipo,
            "id": linha["ue_id"],
            "nome": nome,
            "ehInfantil": infantil,
        }
