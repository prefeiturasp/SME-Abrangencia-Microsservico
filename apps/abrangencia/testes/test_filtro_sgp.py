"""Testes do service do filtro do NovoSGP."""

from datetime import date
from typing import Any
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from apps.abrangencia.constants import (
    GUID_PERFIL_CJ,
    GUID_PERFIL_CJ_INFANTIL,
    PARAMETRO_MODALIDADES_OCULTAS,
    PARAMETRO_TIPOS_ESCOLA_OCULTOS,
    SISTEMA_NOVO_SGP,
)
from apps.abrangencia.filtro_sgp import (
    CodigoForaDoEnumError,
    FiltroSgpService,
    _alcance,
    _chave_ordenacao_por_nome,
    _ocultos,
)
from apps.abrangencia.models import (
    ParametroSistema,
    UsuarioAbrangenciaSistema,
)
from apps.abrangencia.testes.helpers import (
    criar_turma,
    criar_vinculo_sistema,
)

_LOGIN = "9999001"
_PERFIL = "2e89cf10-e42b-476f-8673-2dfbeeee3cd0"
_OUTRO_PERFIL = "3e89cf10-e42b-476f-8673-2dfbeeee3cd0"


class AlcanceTest(TestCase):
    """Alcance de um login e perfil sobre o catálogo."""

    def setUp(self) -> None:
        criar_turma(1, dre_id=1, ue_id=10, historica=False)
        criar_turma(2, dre_id=1, ue_id=10, historica=True)
        criar_turma(3, dre_id=2, ue_id=20, historica=False)
        criar_turma(4, dre_id=2, ue_id=20, historica=True)
        criar_turma(5, dre_id=3, ue_id=30, historica=None)

    def _turmas(self, historico: bool) -> set[int]:
        consulta = _alcance(_LOGIN, _PERFIL, historico)
        return set(consulta.values_list("turma_id", flat=True))

    def test_cada_vinculo_nos_dois_modos(self) -> None:
        """Garante a tabela de alcance."""
        vazio: set[int] = set()
        casos: list[tuple[str, dict[str, object], set[int], set[int]]] = [
            ("dre", {"dre_id": 1, "historico": True}, {1}, {2}),
            (
                "ue com vinculo historico",
                {"ue_id": 20, "historico": True},
                {3},
                {4},
            ),
            ("ue vigente", {"ue_id": 10}, {1}, {2}),
            ("turma vigente", {"turma_id": 1}, {1}, vazio),
            (
                "turma historica, vinculo vigente",
                {"turma_id": 2},
                vazio,
                vazio,
            ),
            (
                "turma historica",
                {"turma_id": 2, "historico": True},
                vazio,
                {2},
            ),
            (
                "turma vigente, vinculo historico",
                {"turma_id": 1, "historico": True},
                vazio,
                {1},
            ),
            (
                "turma de historica nula",
                {"turma_id": 5, "historico": True},
                vazio,
                {5},
            ),
            ("dre e ue sem turma", {"dre_id": 1, "ue_id": 10}, vazio, vazio),
            (
                "cadastro sem ids",
                {"ano_letivo": 2022, "historico": True},
                vazio,
                vazio,
            ),
            ("dre de historica nula", {"dre_id": 3}, vazio, vazio),
        ]
        for nome, campos, vigente, historico in casos:
            with self.subTest(nome):
                UsuarioAbrangenciaSistema.objects.all().delete()
                criar_vinculo_sistema(_LOGIN, _PERFIL, **campos)

                self.assertEqual(self._turmas(False), vigente)
                self.assertEqual(self._turmas(True), historico)

    def test_outro_login_ou_perfil_fica_fora(self) -> None:
        """Garante que só o login e o perfil pedidos alcançam turma."""
        criar_vinculo_sistema("9999002", _PERFIL, dre_id=1)
        criar_vinculo_sistema(_LOGIN, _OUTRO_PERFIL, dre_id=1)

        self.assertEqual(self._turmas(False), set())
        self.assertEqual(self._turmas(True), set())

    def test_alcance_e_uma_consulta(self) -> None:
        """Garante que vínculos de DRE, UE e turma saem numa consulta."""
        criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=1)
        criar_vinculo_sistema(_LOGIN, _PERFIL, ue_id=20)
        criar_vinculo_sistema(_LOGIN, _PERFIL, turma_id=1)

        for historico in (False, True):
            with self.subTest(historico=historico), self.assertNumQueries(1):
                list(_alcance(_LOGIN, _PERFIL, historico))


class OcultosTest(TestCase):
    """Lista de ocultos de um ano."""

    def _criar(
        self, id_: int, nome: str, ano: int, valor: str, sistema: int
    ) -> None:
        ParametroSistema.objects.create(
            parametro_sistema_id=id_,
            sistema_id=sistema,
            nome=nome,
            formato="array_int",
            categoria="regra_negocio",
            descricao="",
            valor=valor,
            ano_letivo=ano,
        )

    def test_uniao_dos_anos_a_partir_do_pedido(self) -> None:
        """Garante a união dos valores com `ano_letivo >= ano`.

        Ano anterior, outro nome e outro sistema ficam fora.
        """
        nome = PARAMETRO_TIPOS_ESCOLA_OCULTOS
        self._criar(1, nome, 2022, "99", SISTEMA_NOVO_SGP)
        self._criar(2, nome, 2023, "13,14", SISTEMA_NOVO_SGP)
        self._criar(3, nome, 2025, "14,15", SISTEMA_NOVO_SGP)
        self._criar(4, nome, 2025, "77", 0)
        self._criar(5, PARAMETRO_MODALIDADES_OCULTAS, 2025, "2", 1000)

        self.assertEqual(_ocultos(nome, 2023), frozenset({13, 14, 15}))
        self.assertEqual(_ocultos(nome, 2025), frozenset({14, 15}))

    def test_sem_linha_devolve_none(self) -> None:
        """Garante `None` (nada oculto) quando nenhum ano alcança."""
        self._criar(1, PARAMETRO_TIPOS_ESCOLA_OCULTOS, 2024, "1", 1000)

        self.assertIsNone(_ocultos(PARAMETRO_TIPOS_ESCOLA_OCULTOS, 2025))


def _fixar_ano_corrente(teste: TestCase, ano: int = 2026) -> None:
    patcher = patch(
        "apps.abrangencia.filtro_sgp.timezone.localdate",
        return_value=date(ano, 6, 1),
    )
    patcher.start()
    teste.addCleanup(patcher.stop)


def _criar_parametro(nome: str, ano: int, valor: str) -> None:
    ParametroSistema.objects.create(
        parametro_sistema_id=ParametroSistema.objects.count() + 1,
        sistema_id=SISTEMA_NOVO_SGP,
        nome=nome,
        formato="array_int",
        categoria="regra_negocio",
        descricao="",
        valor=valor,
        ano_letivo=ano,
    )


class OrdemPtBrTest(SimpleTestCase):
    """Chave de ordenação."""

    def test_sem_acento_e_sem_caixa(self) -> None:
        """Garante que acento e caixa não mudam a posição do texto."""
        itens = [(1, "EJA"), (2, "Educação"), (3, "abelha"), (4, "Ábaco")]

        ordenados = sorted(
            itens, key=lambda i: _chave_ordenacao_por_nome(i[1], i[0])
        )

        self.assertEqual(
            [i[1] for i in ordenados],
            ["Ábaco", "abelha", "Educação", "EJA"],
        )

    def test_empate_pelo_texto_original_e_pelo_id(self) -> None:
        """Garante o desempate pelo texto original e depois pelo id."""
        self.assertLess(
            _chave_ordenacao_por_nome("A", 2),
            _chave_ordenacao_por_nome("a", 1),
        )
        self.assertLess(
            _chave_ordenacao_por_nome("a", 1),
            _chave_ordenacao_por_nome("a", 2),
        )


class CodigoForaDoEnumErrorTest(SimpleTestCase):
    """Erro de código fora do enum."""

    def test_guarda_o_codigo(self) -> None:
        """Garante que a exceção carrega o código para o log."""
        erro = CodigoForaDoEnumError(99)

        self.assertEqual(erro.codigo, 99)


class AnosLetivosTest(TestCase):
    """Anos letivos do alcance."""

    def setUp(self) -> None:
        _fixar_ano_corrente(self)
        self.servico = FiltroSgpService()

    def _anos(
        self, historico: bool, ano_minimo: int = 0, perfil: str = _PERFIL
    ) -> list[int]:
        return self.servico.anos_letivos(_LOGIN, perfil, historico, ano_minimo)

    def test_alcance_com_ano_minimo_e_ano_corrente(self) -> None:
        """Garante os anos do alcance e o ano corrente."""
        criar_turma(1, ano_letivo=2024, historica=True)
        criar_turma(2, ano_letivo=2025, historica=True)
        criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=1)

        self.assertEqual(self._anos(True, 2025), [2026, 2025])
        self.assertEqual(self._anos(True), [2026, 2025, 2024])
        self.assertEqual(self._anos(False), [2026])

    def test_anos_do_cadastro_so_para_cj_no_modo_historico(self) -> None:
        """Garante o ano do cadastro só para o perfil CJ no modo histórico.

        O filtro de `anoMinimo` não vale para ele.
        """
        criar_vinculo_sistema(
            _LOGIN, GUID_PERFIL_CJ, ano_letivo=2022, historico=True
        )
        criar_vinculo_sistema(_LOGIN, _PERFIL, ano_letivo=2023)
        criar_vinculo_sistema(_LOGIN, _PERFIL, ano_letivo=2027)
        criar_vinculo_sistema("9999002", _PERFIL, ano_letivo=2021)
        criar_vinculo_sistema(
            _LOGIN, GUID_PERFIL_CJ_INFANTIL, ano_letivo=2020, historico=True
        )
        casos = [
            ("cj historico", GUID_PERFIL_CJ, True, [2026, 2023, 2022, 2020]),
            (
                "cj infantil",
                GUID_PERFIL_CJ_INFANTIL,
                True,
                [2026, 2023, 2022, 2020],
            ),
            ("cj vigente", GUID_PERFIL_CJ, False, [2026]),
            ("perfil comum", _PERFIL, True, [2026]),
        ]
        for nome, perfil, historico, esperado in casos:
            with self.subTest(nome):
                self.assertEqual(self._anos(historico, 2025, perfil), esperado)

    def test_ano_nulo_do_catalogo_conta_como_zero(self) -> None:
        """Garante o ano nulo."""
        criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=1)
        criar_turma(1, ano_letivo=None, historica=True)
        casos = [("sem corte", 0, [2026, 0]), ("com corte", 1, [2026])]

        for nome, ano_minimo, esperado in casos:
            with self.subTest(nome):
                self.assertEqual(self._anos(True, ano_minimo), esperado)


class ModalidadesTest(TestCase):
    """Modalidades do alcance em um ano."""

    def setUp(self) -> None:
        _fixar_ano_corrente(self)
        self.servico = FiltroSgpService()
        criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=1)

    def _modalidades(
        self, ano: int, novas: bool = False
    ) -> list[dict[str, Any]]:
        return self.servico.modalidades(_LOGIN, _PERFIL, False, ano, novas)

    def test_sem_ocultas_nula_e_ordem_pela_descricao(self) -> None:
        """Garante a descrição do enum, ordenada, sem a oculta e a nula.

        `anoLetivo` 0 não devolve nada.
        """
        _criar_parametro(PARAMETRO_MODALIDADES_OCULTAS, 2025, "2,7,8,9")
        criar_turma(1, ano_letivo=2025, modalidade_codigo=5)
        criar_turma(2, ano_letivo=2025, modalidade_codigo=1)
        criar_turma(3, ano_letivo=2025, modalidade_codigo=2)
        criar_turma(4, ano_letivo=2025, modalidade_codigo=None)
        criar_turma(5, ano_letivo=2024, modalidade_codigo=3)

        self.assertEqual(
            self._modalidades(2025),
            [
                {"descricao": "Educação Infantil", "id": 1},
                {"descricao": "Ensino Fundamental", "id": 5},
            ],
        )
        self.assertEqual(self._modalidades(0), [])
        self.assertEqual(self._modalidades(2030), [])

    def test_sem_lista_a_nula_tambem_fica_fora(self) -> None:
        """Garante que, sem parâmetro, só a modalidade nula sai."""
        criar_turma(1, ano_letivo=2027, modalidade_codigo=5)
        criar_turma(2, ano_letivo=2027, modalidade_codigo=None)

        self.assertEqual(
            self._modalidades(2027),
            [{"descricao": "Ensino Fundamental", "id": 5}],
        )

    def test_considera_novas_modalidades(self) -> None:
        """Garante qual ano de parâmetro vale com `consideraNovasModalidades`.

        No ano corrente com a opção ligada nada é oculto; nos outros anos a
        lista é a de `anoLetivo + 1`.
        """
        _criar_parametro(PARAMETRO_MODALIDADES_OCULTAS, 2025, "5")
        _criar_parametro(PARAMETRO_MODALIDADES_OCULTAS, 2026, "1")
        for ano in (2025, 2026):
            criar_turma(ano, ano_letivo=ano, modalidade_codigo=1)
            criar_turma(ano + 10, ano_letivo=ano, modalidade_codigo=5)
        casos = [
            ("corrente sem opcao", 2026, False, [5]),
            ("corrente com opcao", 2026, True, [1, 5]),
            ("outro ano sem opcao", 2025, False, []),
            ("outro ano com opcao", 2025, True, [5]),
        ]
        for nome, ano, novas, ids in casos:
            with self.subTest(nome):
                resultado = self._modalidades(ano, novas)

                self.assertEqual([m["id"] for m in resultado], ids)

    def test_modalidade_fora_do_enum(self) -> None:
        """Garante o erro para modalidade que o enum não tem (CA07).

        Nenhum parâmetro a oculta.
        """
        criar_turma(1, ano_letivo=2027, modalidade_codigo=2)

        with self.assertRaises(CodigoForaDoEnumError) as contexto:
            self._modalidades(2027)

        self.assertEqual(contexto.exception.codigo, 2)


class DresTest(TestCase):
    """F-04: DREs do alcance."""

    def setUp(self) -> None:
        self.servico = FiltroSgpService()
        criar_turma(
            1,
            dre_id=1,
            dre_codigo="100001",
            dre_nome="DRE B",
            dre_abreviacao="DRE - B",
            modalidade_codigo=5,
            ano_letivo=2025,
            semestre=0,
        )
        criar_turma(
            2,
            dre_id=2,
            dre_codigo="100002",
            dre_nome="DRE A",
            dre_abreviacao="DRE - A",
            modalidade_codigo=1,
            ano_letivo=2024,
            semestre=2,
        )
        criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=1)
        criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=2)

    def _dres(
        self,
        modalidade: int = 0,
        periodo: int = 0,
        ano: int = 0,
        filtro: str = "",
    ) -> list[dict[str, Any]]:
        return self.servico.dres(
            _LOGIN, _PERFIL, False, modalidade, periodo, ano, filtro
        )

    def test_payload_ordem_pelo_nome_e_uma_consulta(self) -> None:
        """Garante as chaves da DRE, a ordem pelo nome e uma consulta."""
        with self.assertNumQueries(1):
            resultado = self._dres()

        self.assertEqual(
            resultado,
            [
                {
                    "abreviacao": "DRE - A",
                    "codigo": "100002",
                    "nome": "DRE A",
                    "id": 2,
                },
                {
                    "abreviacao": "DRE - B",
                    "codigo": "100001",
                    "nome": "DRE B",
                    "id": 1,
                },
            ],
        )

    def test_filtros_diferentes_de_zero(self) -> None:
        """Garante que modalidade, período e ano só recortam quando != 0."""
        casos = [
            ("modalidade", {"modalidade": 1}, [2]),
            ("periodo", {"periodo": 2}, [2]),
            ("ano", {"ano": 2025}, [1]),
            ("todos zero", {}, [2, 1]),
            ("sem resultado", {"modalidade": 3}, []),
        ]
        for nome, parametros, ids in casos:
            with self.subTest(nome):
                resultado = self._dres(**parametros)

                self.assertEqual([d["id"] for d in resultado], ids)

    def test_filtro_por_codigo_e_por_nome(self) -> None:
        """Garante a busca por código (só dígitos) ou por nome, sem caixa.

        Menos de 3 caracteres é ignorado.
        """
        casos = [
            ("codigo", "100002", [2]),
            ("codigo parcial", "1000", [2, 1]),
            ("nome sem caixa", "dre b", [1]),
            ("tres digitos", "100", [2, 1]),
            ("curto ignorado", "zz", [2, 1]),
        ]
        for nome, filtro, ids in casos:
            with self.subTest(nome):
                resultado = self._dres(filtro=filtro)

                self.assertEqual([d["id"] for d in resultado], ids)

    def test_limite_de_dez_com_filtro(self) -> None:
        """Garante que `filtro` devolve só as 10 primeiras pelo nome."""
        for i in range(12):
            criar_turma(
                100 + i,
                dre_id=100 + i,
                dre_codigo=f"3000{i:02d}",
                dre_nome=f"ZZZ {i:02d}",
            )
            criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=100 + i)

        resultado = self._dres(filtro="zzz")

        self.assertEqual(
            [d["nome"] for d in resultado],
            [f"ZZZ {i:02d}" for i in range(10)],
        )
        self.assertEqual(len(self._dres()), 14)

    def test_codigo_repetido_com_ids_diferentes_sai_duas_vezes(self) -> None:
        """Garante que a DRE é distinta pelo conjunto de quatro campos."""
        for id_ in (7, 8):
            criar_turma(
                200 + id_,
                dre_id=id_,
                dre_codigo="100009",
                dre_nome="DRE C",
            )
            criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=id_)

        resultado = self._dres(filtro="dre c")

        self.assertEqual([d["id"] for d in resultado], [7, 8])


class UesTest(TestCase):
    """F-05: UEs de uma DRE no alcance."""

    def setUp(self) -> None:
        _fixar_ano_corrente(self)
        self.servico = FiltroSgpService()
        criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=1)
        criar_vinculo_sistema(_LOGIN, _PERFIL, dre_id=2)

    def _turma(self, turma_id: int, **campos: object) -> None:
        base: dict[str, object] = {
            "dre_id": 1,
            "dre_codigo": "100001",
            "ue_id": turma_id,
            "ue_codigo": f"2{turma_id:05d}",
            "ue_nome": f"ESCOLA {turma_id}",
            "ano_letivo": 2025,
        }
        base.update(campos)
        criar_turma(turma_id, **base)

    def _ues(self, **parametros: Any) -> list[dict[str, Any]]:
        padrao: dict[str, Any] = {
            "dre_codigo": "100001",
            "modalidade": 0,
            "periodo": 0,
            "ano_letivo": 2025,
            "considera_novas_ues": False,
            "filtrar_tipo_escola_por_ano_letivo": False,
            "filtro": "",
            "anos_turma": None,
        }
        padrao.update(parametros)
        return self.servico.ues(_LOGIN, _PERFIL, False, **padrao)

    def _ids(self, **parametros: Any) -> list[int]:
        return [u["id"] for u in self._ues(**parametros)]

    def test_payload_so_da_dre_da_rota_e_ordem_pelo_nome(self) -> None:
        """Garante as chaves da UE, o nome com e sem sigla e a ordem.

        Sai só a DRE da rota, ordenada pelo `nome`, não pelo `nomeSimples`.
        """
        self._turma(10, ue_nome="ESCOLA B", tipo_escola=1)
        self._turma(11, ue_nome="ESCOLA A", tipo_escola=0)
        self._turma(12, ue_nome="ESCOLA C", tipo_escola=2)
        self._turma(20, dre_id=2, dre_codigo="100002", tipo_escola=1)

        with self.assertNumQueries(2):
            resultado = self._ues()

        self.assertEqual(
            resultado,
            [
                {
                    "codigo": "200010",
                    "nomeSimples": "ESCOLA B",
                    "tipoEscola": 1,
                    "id": 10,
                    "nome": "EMEF ESCOLA B",
                    "ehInfantil": False,
                },
                {
                    "codigo": "200012",
                    "nomeSimples": "ESCOLA C",
                    "tipoEscola": 2,
                    "id": 12,
                    "nome": "EMEI ESCOLA C",
                    "ehInfantil": True,
                },
                {
                    "codigo": "200011",
                    "nomeSimples": "ESCOLA A",
                    "tipoEscola": 0,
                    "id": 11,
                    "nome": "ESCOLA A",
                    "ehInfantil": False,
                },
            ],
        )

    def test_ocultos_do_ano_e_do_ano_seguinte(self) -> None:
        """Garante os anos de parâmetro dos tipos de escola ocultos.

        Vale `anoLetivo`, `anoLetivo + 1` com `consideraNovasUEs` e o ano
        corrente quando `anoLetivo` é 0.
        """
        _criar_parametro(PARAMETRO_TIPOS_ESCOLA_OCULTOS, 2025, "1")
        self._turma(10, tipo_escola=1)
        self._turma(11, tipo_escola=2)
        casos = [
            ("ano", {}, [11]),
            ("ano seguinte", {"considera_novas_ues": True}, [10, 11]),
            ("ano zero usa o corrente", {"ano_letivo": 0}, [10, 11]),
        ]
        for nome, parametros, ids in casos:
            with self.subTest(nome):
                self.assertEqual(self._ids(**parametros), ids)

    def test_tipo_nulo(self) -> None:
        """Garante que tipo nulo sai com lista de ocultos e vira 0 sem ela."""
        self._turma(10, tipo_escola=None)
        self._turma(11, tipo_escola=1)

        self.assertEqual(self._ids(), [11, 10])
        _criar_parametro(PARAMETRO_TIPOS_ESCOLA_OCULTOS, 2025, "99")
        self.assertEqual(self._ids(), [11])

    def test_modalidade_periodo_e_anos_turma(self) -> None:
        """Garante cada filtro da UE.

        `anosTurma` olha o catálogo inteiro: turma histórica ou de outro ano
        não conta, mesmo fora do alcance.
        """
        self._turma(10, modalidade_codigo=1, semestre=1, ano="1")
        self._turma(11, modalidade_codigo=5, semestre=2, ano="9")
        self._turma(12, ue_id=11, ue_codigo="200011", historica=True, ano="1")
        self._turma(13, modalidade_codigo=5, semestre=2, ano="9")
        self._turma(14, ue_id=13, ue_codigo="200013", ano_letivo=2024, ano="1")
        casos = [
            ("modalidade", {"modalidade": 1}, [10]),
            ("periodo", {"periodo": 1}, [10]),
            ("anos turma", {"anos_turma": ["1"]}, [10]),
            ("anos turma varios", {"anos_turma": ["1", "9"]}, [10, 11, 13]),
        ]
        for nome, parametros, ids in casos:
            with self.subTest(nome):
                self.assertEqual(self._ids(**parametros), ids)

    def test_filtro_limita_antes_de_uma_linha_por_codigo(self) -> None:
        """Garante que o limite de 10 vem antes de manter uma UE por código.

        Duas UEs com o mesmo código ocupam duas das 10 vagas; fica a
        primeira na ordem do nome.
        """
        for i in range(1, 13):
            codigo = "200002" if i == 3 else f"2{i:05d}"
            self._turma(i, ue_nome=f"ESC {i:02d}", ue_codigo=codigo)

        resultado = self._ues(filtro="esc")

        self.assertEqual(
            [u["id"] for u in resultado], [1, 2, 4, 5, 6, 7, 8, 9, 10]
        )
        self.assertEqual(len(self._ues()), 11)

    def test_filtro_por_codigo_e_texto_curto(self) -> None:
        """Garante a busca da UE por código e que menos de 3 é ignorado."""
        self._turma(10, ue_nome="ESCOLA X")
        self._turma(11, ue_nome="ESCOLA Y")

        self.assertEqual(self._ids(filtro="200011"), [11])
        self.assertEqual(self._ids(filtro="ola y"), [11])
        self.assertEqual(self._ids(filtro="es"), [10, 11])

    def test_infantil_ate_2020(self) -> None:
        """Garante que as infantis saem até 2020 com a opção ligada.

        Vale também para `anoLetivo` 0; em 2021 elas ficam.
        """
        for ano in (2020, 2021):
            self._turma(
                ano,
                ue_id=10,
                ue_codigo="200010",
                tipo_escola=2,
                ano_letivo=ano,
            )
        self._turma(
            30, ue_id=30, ue_codigo="200030", tipo_escola=1, ano_letivo=2020
        )
        casos = [
            ("2020", {"ano_letivo": 2020}, [30]),
            ("2021", {"ano_letivo": 2021}, [10]),
            ("zero", {"ano_letivo": 0}, [30]),
            (
                "2020 sem a opcao",
                {"ano_letivo": 2020, "opcao": False},
                [30, 10],
            ),
        ]
        for nome, parametros, ids in casos:
            with self.subTest(nome):
                opcao = parametros.pop("opcao", True)

                resultado = self._ids(
                    filtrar_tipo_escola_por_ano_letivo=opcao, **parametros
                )

                self.assertEqual(resultado, ids)

    def test_tipo_fora_do_enum(self) -> None:
        """Garante `CodigoForaDoEnumError` para tipo que o enum não tem."""
        self._turma(10, tipo_escola=99)

        with self.assertRaises(CodigoForaDoEnumError) as contexto:
            self._ues()

        self.assertEqual(contexto.exception.codigo, 99)
