"""Testes dos modelos de leitura do domínio Abrangência."""

from django.db.models import Model
from django.test import TestCase

from apps.abrangencia.models import (
    AbrangenciaResolvida,
    AbrangenciaTurma,
    ParametroSistema,
    Perfil,
    PerfilVinculoFuncional,
    Sistema,
    UsuarioAbrangenciaSistema,
    UsuarioPorPerfil,
    VinculoFuncional,
)

_PERFIL_GUID = "2e89cf10-e42b-476f-8673-2dfbeeee3cd0"


class TestModelosNaoGerenciados(TestCase):
    """Garante que os models refletem o schema, sem gerar migration."""

    def test_perfil_nao_e_gerenciado(self) -> None:
        """`Perfil` não pertence a este serviço (schema do sme-airflow)."""
        self.assertFalse(Perfil._meta.managed)
        self.assertEqual(Perfil._meta.db_table, "perfil")

    def test_perfil_vinculo_funcional_nao_e_gerenciado(self) -> None:
        """`PerfilVinculoFuncional` também é somente leitura."""
        self.assertFalse(PerfilVinculoFuncional._meta.managed)
        self.assertEqual(
            PerfilVinculoFuncional._meta.db_table,
            "perfil_vinculo_funcional",
        )

    def test_abrangencia_resolvida_le_a_mv_de_escopo(self) -> None:
        """`AbrangenciaResolvida` lê a MV."""
        self.assertFalse(AbrangenciaResolvida._meta.managed)
        self.assertEqual(
            AbrangenciaResolvida._meta.db_table, "mv_abrangencia_resolvida"
        )

    def test_parametros_sao_somente_leitura(self) -> None:
        """`Sistema` e `ParametroSistema` leem as tabelas do pipeline."""
        for model, tabela in (
            (Sistema, "sistema"),
            (ParametroSistema, "parametro_sistema"),
        ):
            with self.subTest(tabela=tabela):
                self.assertFalse(model._meta.managed)
                self.assertEqual(model._meta.db_table, tabela)

    def test_usuario_por_perfil_le_a_mv_de_usuarios(self) -> None:
        """`UsuarioPorPerfil` lê a MV."""
        self.assertFalse(UsuarioPorPerfil._meta.managed)
        self.assertEqual(
            UsuarioPorPerfil._meta.db_table, "mv_abrangencia_usuarios_perfil"
        )

    def test_vinculo_funcional_le_a_tabela_do_pipeline(self) -> None:
        """`VinculoFuncional` lê `usuario_vinculo_funcional`."""
        self.assertFalse(VinculoFuncional._meta.managed)
        self.assertEqual(
            VinculoFuncional._meta.db_table, "usuario_vinculo_funcional"
        )


class TestModelosDoFiltroSgp(TestCase):
    """Confere os models do filtro."""

    def _colunas(self, model: type[Model]) -> dict[str, bool]:
        return {
            campo.column: campo.null for campo in model._meta.concrete_fields
        }

    def test_usuario_abrangencia_sistema(self) -> None:
        """Garante tabela, colunas e nulos."""
        self.assertFalse(UsuarioAbrangenciaSistema._meta.managed)
        self.assertEqual(
            UsuarioAbrangenciaSistema._meta.db_table,
            "usuario_abrangencia_sistema",
        )
        self.assertEqual(
            self._colunas(UsuarioAbrangenciaSistema),
            {
                "login": False,
                "perfil_guid": False,
                "ano_letivo": True,
                "historico": False,
                "atribuicao_cj_ativa": True,
                "dre_codigo": True,
                "ue_codigo": True,
                "turma_codigo": True,
                "dre_id": True,
                "ue_id": True,
                "turma_id": True,
                "encerrado_em": True,
                "atualizado_em": False,
            },
        )

    def test_abrangencia_turma(self) -> None:
        """Garante tabela, colunas e nulos."""
        self.assertFalse(AbrangenciaTurma._meta.managed)
        self.assertEqual(AbrangenciaTurma._meta.db_table, "abrangencia_turma")
        self.assertEqual(AbrangenciaTurma._meta.pk.name, "turma_id")
        self.assertEqual(
            self._colunas(AbrangenciaTurma),
            {
                "dre_id": False,
                "dre_codigo": True,
                "ue_id": True,
                "ue_codigo": True,
                "turma_id": False,
                "turma_codigo": True,
                "ano_letivo": True,
                "ano": True,
                "nome": True,
                "nome_filtro": True,
                "modalidade_codigo": True,
                "modalidade_nome": True,
                "semestre": True,
                "tipo_turma": True,
                "tipo_turno": True,
                "qt_duracao_aula": True,
                "ensino_especial": True,
                "historica": True,
                "dt_fim_eol": True,
                "ue_nome": True,
                "tipo_escola": True,
                "tipo_escola_sigla": True,
                "dre_abreviacao": True,
                "dre_nome": True,
                "vinculos_encerrados": False,
            },
        )


class TestRepresentacaoDosModelos(TestCase):
    """Testes de `__str__` dos models."""

    def test_perfil(self) -> None:
        """Perfil exibe GUID e nome."""
        perfil = Perfil(perfil_guid=_PERFIL_GUID, nome="CP")

        self.assertEqual(str(perfil), f"{_PERFIL_GUID} - CP")

    def test_perfil_vinculo_funcional(self) -> None:
        """Vínculo exibe perfil, tipo e código."""
        vinculo = PerfilVinculoFuncional(
            perfil_guid=_PERFIL_GUID, tipo="CARGO", codigo=1
        )

        self.assertEqual(str(vinculo), f"{_PERFIL_GUID} - CARGO - 1")

    def test_abrangencia_resolvida(self) -> None:
        """Escopo exibe login, perfil e resolução."""
        escopo = AbrangenciaResolvida(
            login="9999001",
            perfil_guid=_PERFIL_GUID,
            tipo_resolucao="COMPACTA",
        )

        self.assertEqual(str(escopo), f"9999001 - {_PERFIL_GUID} - COMPACTA")

    def test_sistema_e_parametro(self) -> None:
        """Sistema exibe id e nome; parâmetro, sistema, nome e ano."""
        sistema = Sistema(sistema_id=1000, sistema="Novo SGP")
        parametro = ParametroSistema(
            sistema_id=1000, nome="tipos_escola_exibidos", ano_letivo=2026
        )

        self.assertEqual(str(sistema), "1000 - Novo SGP")
        self.assertEqual(str(parametro), "1000 - tipos_escola_exibidos - 2026")

    def test_vinculo_funcional(self) -> None:
        """Vínculo do servidor exibe login, origem e UE."""
        linha = VinculoFuncional(
            login="7000001", origem="CARGO_BASE", ue_codigo="000001"
        )

        self.assertEqual(str(linha), "7000001 - CARGO_BASE - 000001")

    def test_usuario_por_perfil(self) -> None:
        """Usuário por perfil exibe usuário, perfil e UE."""
        usuario = UsuarioPorPerfil(
            usuario_rf="9999001",
            perfil_guid=_PERFIL_GUID,
            ue_codigo="019331",
        )

        self.assertEqual(str(usuario), f"9999001 - {_PERFIL_GUID} - 019331")
