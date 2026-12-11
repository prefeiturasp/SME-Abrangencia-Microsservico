"""Modelos de leitura do dominio Abrangencia."""

from django.db import models

from apps.abrangencia.constants import TipoPerfil
from apps.core.models import ModeloBase


class Perfil(ModeloBase):
    """Perfil com o tipo de abrangencia que ele resolve."""

    perfil_guid = models.UUIDField(primary_key=True)
    grupo_codigo = models.IntegerField(unique=True)
    nome = models.TextField(null=True, blank=True)
    abrangencia_id = models.IntegerField(null=True, blank=True)
    eh_perfil_manual = models.BooleanField(default=False)
    eh_perfil_misto = models.BooleanField(default=False)
    atualizado_em = models.DateTimeField(null=True, blank=True)
    eh_grupo_manual = models.BooleanField(default=False)
    tipo = models.SmallIntegerField(
        null=True, blank=True, choices=[(t.value, t.name) for t in TipoPerfil]
    )

    class Meta(ModeloBase.Meta):
        db_table = "perfil"
        verbose_name = "perfil"
        verbose_name_plural = "perfis"

    def __str__(self) -> str:
        return f"{self.perfil_guid} - {self.nome}"


class PerfilVinculoFuncional(ModeloBase):
    """Cargo ou funcao-atividade que concede um perfil."""

    pk = models.CompositePrimaryKey("perfil_guid", "tipo", "codigo")
    perfil_guid = models.UUIDField()
    tipo = models.TextField()
    codigo = models.IntegerField()
    atualizado_em = models.DateTimeField(null=True, blank=True)

    class Meta(ModeloBase.Meta):
        db_table = "perfil_vinculo_funcional"
        verbose_name = "vinculo funcional do perfil"
        verbose_name_plural = "vinculos funcionais do perfil"

    def __str__(self) -> str:
        return f"{self.perfil_guid} - {self.tipo} - {self.codigo}"


class AbrangenciaResolvida(ModeloBase):
    """Uma linha de escopo ja filtrada pelo perfil."""

    pk = models.CompositePrimaryKey("usuario_abrangencia_id", "tipo_resolucao")
    usuario_abrangencia_id = models.BigIntegerField()
    login = models.TextField()
    perfil_guid = models.UUIDField()
    ano_letivo = models.IntegerField()
    tipo_resolucao = models.TextField()
    dre_codigo = models.TextField(null=True, blank=True)
    ue_codigo = models.TextField(null=True, blank=True)
    turma_codigo = models.TextField(null=True, blank=True)
    origem = models.TextField()
    grupo_codigo = models.IntegerField()
    grupo_nome = models.TextField(null=True, blank=True)
    tipo_abrangencia = models.IntegerField()
    eh_perfil_manual = models.BooleanField(default=False)
    eh_perfil_misto = models.BooleanField(default=False)

    class Meta(ModeloBase.Meta):
        db_table = "mv_abrangencia_resolvida"
        verbose_name = "abrangencia resolvida"
        verbose_name_plural = "abrangencias resolvidas"

    def __str__(self) -> str:
        return f"{self.login} - {self.perfil_guid} - {self.tipo_resolucao}"


class UsuarioPorPerfil(ModeloBase):
    """Usuario vigente em um perfil, por ano e UE."""

    pk = models.CompositePrimaryKey(
        "usuario_rf", "perfil_guid", "ano_letivo", "ue_codigo"
    )
    usuario_rf = models.TextField()
    perfil_guid = models.UUIDField()
    ano_letivo = models.IntegerField()
    ue_codigo = models.TextField()

    class Meta(ModeloBase.Meta):
        db_table = "mv_abrangencia_usuarios_perfil"
        verbose_name = "usuario por perfil"
        verbose_name_plural = "usuarios por perfil"

    def __str__(self) -> str:
        return f"{self.usuario_rf} - {self.perfil_guid} - {self.ue_codigo}"


class UsuarioPerfil(ModeloBase):
    """Posse de um perfil por um login em um ano letivo."""

    usuario_perfil_id = models.BigAutoField(primary_key=True)
    login = models.TextField()
    perfil_guid = models.UUIDField()
    ano_letivo = models.IntegerField()

    class Meta(ModeloBase.Meta):
        db_table = "usuario_perfil"
        verbose_name = "posse de perfil"
        verbose_name_plural = "posses de perfil"

    def __str__(self) -> str:
        return f"{self.login} - {self.perfil_guid} - {self.ano_letivo}"


class VinculoFuncional(ModeloBase):
    """Cargo de um servidor em uma unidade, por origem."""

    pk = models.CompositePrimaryKey(
        "ano_letivo", "login", "origem", "cargo_base_servidor", "cargo_codigo"
    )
    ano_letivo = models.IntegerField()
    login = models.CharField(max_length=50)
    origem = models.CharField(max_length=30)
    cargo_base_servidor = models.BigIntegerField()
    lotacao_servidor = models.BigIntegerField(null=True, blank=True)
    cargo_codigo = models.IntegerField()
    cargo_nome = models.TextField()
    funcao_atividade_codigo = models.IntegerField(null=True, blank=True)
    funcao_atividade_nome = models.TextField(null=True, blank=True)
    dre_codigo = models.CharField(max_length=15, null=True, blank=True)
    dre_nome = models.TextField(null=True, blank=True)
    ue_codigo = models.CharField(max_length=15, null=True, blank=True)
    ue_tipo = models.SmallIntegerField()
    ue_nome = models.TextField(null=True, blank=True)

    class Meta(ModeloBase.Meta):
        db_table = "usuario_vinculo_funcional"
        verbose_name = "vinculo funcional do usuario"
        verbose_name_plural = "vinculos funcionais dos usuarios"

    def __str__(self) -> str:
        return f"{self.login} - {self.origem} - {self.ue_codigo}"


class Sistema(ModeloBase):
    """Sistema consumidor dos parametros; o de id 0 e o global."""

    sistema_id = models.IntegerField(primary_key=True)
    sistema = models.CharField(max_length=40)
    ativo = models.BooleanField(default=True)

    class Meta(ModeloBase.Meta):
        db_table = "sistema"
        verbose_name = "sistema"
        verbose_name_plural = "sistemas"

    def __str__(self) -> str:
        return f"{self.sistema_id} - {self.sistema}"


class ParametroSistema(ModeloBase):
    """Parametro de um sistema, por nome e ano letivo."""

    parametro_sistema_id = models.BigIntegerField(primary_key=True)
    sistema_id = models.IntegerField()
    nome = models.CharField(max_length=80)
    formato = models.CharField(max_length=20)
    categoria = models.CharField(max_length=20)
    descricao = models.CharField(max_length=200)
    valor = models.TextField()
    ano_letivo = models.IntegerField()
    ativo = models.BooleanField(default=True)
    criado_em = models.DateTimeField(null=True, blank=True)
    alterado_em = models.DateTimeField(null=True, blank=True)

    class Meta(ModeloBase.Meta):
        db_table = "parametro_sistema"
        verbose_name = "parametro do sistema"
        verbose_name_plural = "parametros do sistema"

    def __str__(self) -> str:
        return f"{self.sistema_id} - {self.nome} - {self.ano_letivo}"


class UsuarioAbrangenciaSistema(ModeloBase):
    """Vinculo de um login e perfil com DRE, UE ou turma, por historico."""

    pk = models.CompositePrimaryKey(
        "login", "perfil_guid", "historico", "atualizado_em"
    )
    login = models.CharField(max_length=50)
    perfil_guid = models.UUIDField()
    ano_letivo = models.IntegerField(null=True, blank=True)
    historico = models.BooleanField()
    atribuicao_cj_ativa = models.BooleanField(null=True, blank=True)
    dre_codigo = models.CharField(max_length=15, null=True, blank=True)
    ue_codigo = models.CharField(max_length=15, null=True, blank=True)
    turma_codigo = models.CharField(max_length=15, null=True, blank=True)
    dre_id = models.BigIntegerField(null=True, blank=True)
    ue_id = models.BigIntegerField(null=True, blank=True)
    turma_id = models.BigIntegerField(null=True, blank=True)
    encerrado_em = models.DateField(null=True, blank=True)
    atualizado_em = models.DateTimeField()

    class Meta(ModeloBase.Meta):
        db_table = "usuario_abrangencia_sistema"
        verbose_name = "vinculo do usuario no sistema"
        verbose_name_plural = "vinculos dos usuarios no sistema"

    def __str__(self) -> str:
        return f"{self.login} - {self.perfil_guid} - {self.historico}"


class AbrangenciaTurma(ModeloBase):
    """Vinculo de DRE, UE e turma. """

    dre_id = models.BigIntegerField()
    dre_codigo = models.CharField(max_length=15, null=True, blank=True)
    ue_id = models.BigIntegerField(null=True, blank=True)
    ue_codigo = models.CharField(max_length=15, null=True, blank=True)
    turma_id = models.BigIntegerField(primary_key=True)
    turma_codigo = models.CharField(max_length=15, null=True, blank=True)
    ano_letivo = models.IntegerField(null=True, blank=True)
    ano = models.CharField(max_length=1, null=True, blank=True)
    nome = models.TextField(null=True, blank=True)
    nome_filtro = models.TextField(null=True, blank=True)
    modalidade_codigo = models.IntegerField(null=True, blank=True)
    modalidade_nome = models.TextField(null=True, blank=True)
    semestre = models.IntegerField(null=True, blank=True)
    tipo_turma = models.IntegerField(null=True, blank=True)
    tipo_turno = models.SmallIntegerField(null=True, blank=True)
    qt_duracao_aula = models.SmallIntegerField(null=True, blank=True)
    ensino_especial = models.BooleanField(null=True, blank=True)
    historica = models.BooleanField(null=True, blank=True)
    dt_fim_eol = models.DateField(null=True, blank=True)
    ue_nome = models.TextField(null=True, blank=True)
    tipo_escola = models.SmallIntegerField(null=True, blank=True)
    tipo_escola_sigla = models.TextField(null=True, blank=True)
    dre_abreviacao = models.TextField(null=True, blank=True)
    dre_nome = models.TextField(null=True, blank=True)
    vinculos_encerrados = models.BooleanField(default=False)

    class Meta(ModeloBase.Meta):
        db_table = "abrangencia_turma"
        verbose_name = "turma do catalogo"
        verbose_name_plural = "turmas do catalogo"

    def __str__(self) -> str:
        return f"{self.dre_id} - {self.ue_id} - {self.turma_id}"
