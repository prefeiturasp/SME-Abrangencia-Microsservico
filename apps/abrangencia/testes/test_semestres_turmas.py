"""Contratos dos filtros de semestres e turmas do NovoSGP."""

from unittest.mock import Mock, patch

import httpx
from django.test import TestCase, override_settings
from drf_spectacular.generators import SchemaGenerator

from apps.abrangencia.constants import GUID_PERFIL_SUPERVISOR
from apps.abrangencia.integracao_eol import PedagogicoAPI
from apps.abrangencia.models import ParametroSistema
from apps.abrangencia.testes.helpers import criar_turma, criar_vinculo_sistema

PERFIL = "2e89cf10-e42b-476f-8673-2dfbeeee3cd0"
BASE = f"/api/abrangencia/usuarios/login/123/perfil/{PERFIL}/false"


@override_settings(API_KEY="teste", API_KEY_HEADER="X-API-Key")
class TestSemestresTurmas(TestCase):
    """Consulta as rotas com vínculos."""

    def setUp(self) -> None:
        self.client.defaults["HTTP_X_API_KEY"] = "teste"
        self.listar: Mock = self.enterContext(
            patch.object(PedagogicoAPI, "listar_turmas")
        )
        self.listar.return_value = [{"codigo": i} for i in (1, 2, 3, 99)]

    def test_openapi(self) -> None:
        """Histórico apenas no caminho e as listas na query."""
        paths = SchemaGenerator().get_schema(public=True)["paths"]
        url = (
            "/api/abrangencia/usuarios/login/{login}/perfil/{perfil}"
            "/{considera_historico}/"
        )
        for rota in ("turmas", "semestres"):
            parametros = paths[url + rota]["get"]["parameters"]
            query = {p["name"]: p for p in parametros if p["in"] == "query"}
            self.assertTrue(query["modalidade"]["schema"]["enum"])
            self.assertTrue(query["modalidade"]["description"])
            self.assertFalse(
                {"Modalidade", "consideraHistorico", "considera_historico"}
                & query.keys()
            )
            if rota == "turmas":
                self.assertTrue(query["anoLetivo"]["required"])
                self.assertNotIn("AnoLetivo", query)
                for nome in ("Tipos", "AnosTurma"):
                    self.assertTrue(query[nome]["explode"])
            else:
                self.assertFalse(query["AnoLetivo"].get("required", False))

    def test_ano_letivo_obrigatorio(self) -> None:
        """Erro de negócio para ano ausente ou zero."""
        url = f"{BASE}/turmas?codigoUe=200001"
        for sufixo in ("", "&anoLetivo=0", "&AnoLetivo=0"):
            with self.subTest(sufixo), self.assertNumQueries(0):
                resposta = self.client.get(url + sufixo)
                self.assertEqual(resposta.status_code, 601)
                self.assertEqual(
                    resposta.json(),
                    {
                        "mensagens": [
                            "O ano letivo deve ser informado para a pesquisa "
                            "de abrangência da turma."
                        ],
                        "existemErros": True,
                    },
                )
        self.listar.assert_not_called()

    def test_validacao_de_turmas(self) -> None:
        """Valida a UE, o ano e cada ocorrência de Tipos antes da consulta."""
        for query in (
            "anoLetivo=2025",
            "codigoUe=%20&anoLetivo=2025",
            "codigoUe=1&anoLetivo=",
            "codigoUe=1&anoLetivo=2025&Tipos=1&Tipos=x",
        ):
            with self.subTest(query), self.assertNumQueries(0):
                resposta = self.client.get(f"{BASE}/turmas?{query}")
                self.assertEqual(resposta.status_code, 400)
        self.listar.assert_not_called()

    def test_semestres_por_ue(self) -> None:
        """Ignora DRE para vínculo de UE e não mistura modos."""
        criar_vinculo_sistema("123", PERFIL, ue_id=10)
        for i, semestre in enumerate((2, 1, 2, 0), 1):
            criar_turma(i, semestre=semestre)
        criar_turma(5, semestre=3, historica=True)
        url = f"{BASE}/semestres?DreCodigo=outra"
        self.assertEqual(self.client.get(url).json(), [1, 2])
        for filtro in ("UeCodigo=outra", "modalidade=3", "Modalidade=3"):
            with self.subTest(filtro):
                resposta = self.client.get(f"{url}&{filtro}")
                self.assertEqual(resposta.status_code, 204)

    def test_semestre_zero_no_vigente_e_no_historico(self) -> None:
        """Retorna 204 quando todas as turmas têm semestre zero."""
        criar_vinculo_sistema("123", PERFIL, ue_id=10)
        criar_turma(1, semestre=0)
        criar_turma(2, semestre=0, historica=True)
        resposta = self.client.get(f"{BASE}/semestres")
        self.assertEqual(resposta.status_code, 204)
        self.assertEqual(resposta.content, b"")

    def test_recupera_historico(self) -> None:
        """Recupera o histórico quando o único semestre vigente é zero."""
        criar_vinculo_sistema("123", PERFIL, dre_id=1)
        criar_turma(1, semestre=2, historica=True)
        criar_turma(2, semestre=0)
        url = f"{BASE}/semestres?Modalidade=5"
        self.assertEqual(self.client.get(url).json(), [2])
        resposta = self.client.get(
            url.replace("false", "true") + "&DreCodigo=9"
        )
        self.assertEqual(resposta.status_code, 204)

    def test_turma_historica_com_vinculo_vigente(self) -> None:
        """A turma aparece na lista, mas seu semestre fica de fora."""
        criar_vinculo_sistema("123", PERFIL, turma_id=1)
        criar_turma(
            1,
            historica=True,
            turma_codigo="1",
            nome="A",
            nome_filtro="",
            semestre=2,
            tipo_turma=2,
            ensino_especial=True,
            ano_letivo=2025,
        )
        self.assertEqual(self.client.get(f"{BASE}/semestres").status_code, 204)
        resposta = self.client.get(
            f"{BASE}/turmas?codigoUe=200001"
            "&Modalidade=5&Periodo=2&AnoLetivo=2025&Tipos=1&Tipos=2"
            "&AnosTurma=2&AnosTurma=1"
        )
        self.assertEqual(
            resposta.json(),
            [
                {
                    "ano": "1",
                    "anoLetivo": 2025,
                    "codigo": "1",
                    "codigoModalidade": 5,
                    "modalidadeTurmaNome": "EF - A",
                    "nome": "A",
                    "semestre": 2,
                    "ensinoEspecial": True,
                    "id": 1,
                    "tipoTurma": 2,
                    "nomeFiltro": "EF - A",
                }
            ],
        )
        self.listar.assert_called_once_with([1])

    def test_ordenacao_das_turmas_confirmadas_no_eol(self) -> None:
        """Lista cada código uma vez e deixa os itinerários no fim."""
        criar_vinculo_sistema("123", PERFIL, ue_id=10)
        for i, codigo in enumerate(("1", "2", "3", "4", "2"), 1):
            criar_turma(
                i,
                turma_codigo=codigo,
                nome=chr(64 + i),
                tipo_turma=6 if i == 1 else 1,
                nome_filtro="Filtro",
            )
        url = f"{BASE}/turmas?codigoUe=200001&anoLetivo=2026"
        dados = self.client.get(url).json()
        self.assertEqual([t["id"] for t in dados], [2, 3, 1])
        self.assertEqual(dados[0]["nomeFiltro"], "EF - Filtro")
        self.listar.return_value = []
        self.assertEqual(self.client.get(url).status_code, 204)
        self.listar.side_effect = httpx.ReadTimeout("timeout")
        self.assertEqual(self.client.get(url).status_code, 503)

    def test_turmas_historicas(self) -> None:
        """Isola modo, perfil, login e cada filtro antes de chamar o EOL."""
        criar_vinculo_sistema("123", PERFIL, ue_id=10)
        criar_vinculo_sistema("456", PERFIL, turma_id=2, historico=True)
        criar_turma(
            1,
            turma_codigo="1",
            ano_letivo=2025,
            semestre=2,
            historica=True,
            tipo_turma=3,
        )
        criar_turma(2, turma_codigo="2", ue_id=11, historica=True)
        url = f"{BASE}/turmas?codigoUe=200001&anoLetivo=2025"
        self.assertEqual(self.client.get(url).status_code, 204)
        url = url.replace("false", "true")
        for filtro in (
            "Periodo=1",
            "Tipos=2",
            "AnosTurma=3",
            "Modalidade=1",
            "modalidade=1",
        ):
            with self.subTest(filtro):
                resposta = self.client.get(f"{url}&{filtro}")
                self.assertEqual(resposta.status_code, 204)
        self.assertEqual(
            self.client.get(url.replace("2025", "2024")).status_code, 204
        )
        self.listar.assert_not_called()
        self.assertEqual(self.client.get(url).json()[0]["id"], 1)
        self.listar.assert_called_once_with([1])

    def test_anos_ocultos_por_perfil(self) -> None:
        """Para o supervisor, o filtro também vale nas demais modalidades."""
        for perfil in (PERFIL, GUID_PERFIL_SUPERVISOR):
            criar_vinculo_sistema("123", perfil, ue_id=10)
        criar_turma(1, turma_codigo="1", modalidade_codigo=1, ano="1")
        criar_turma(2, turma_codigo="2", modalidade_codigo=5, ano="1")
        criar_turma(3, turma_codigo="3", modalidade_codigo=1, ano=None)
        criar_turma(4, turma_codigo="99", modalidade_codigo=1, ano="5")
        ParametroSistema.objects.create(
            parametro_sistema_id=1,
            sistema_id=1000,
            nome="anos_turma_ocultos_por_modalidade",
            formato="json",
            ano_letivo=2026,
            valor='{"1":[1,2,3,4]}',
        )
        url = f"{BASE}/turmas?codigoUe=200001&anoLetivo=2026"
        dados = self.client.get(url).json()
        self.assertCountEqual([t["codigo"] for t in dados], ["2", "99"])
        supervisor = url.replace(PERFIL, GUID_PERFIL_SUPERVISOR)
        dados = self.client.get(supervisor).json()
        self.assertEqual([t["codigo"] for t in dados], ["99"])
        dados = self.client.get(
            url + "&ConsideraNovosAnosInfantil=true"
        ).json()
        self.assertCountEqual(
            [t["codigo"] for t in dados], ["1", "2", "3", "99"]
        )
