"""Rotas do domínio Abrangência."""

from django.urls import path

from apps.abrangencia.api.views import (
    CicloEnsinoView,
    CodigosDresView,
    CompactaDreDetalhesView,
    CompactaSemRedisView,
    CompactaSondagemView,
    CompactaVigenteView,
    DadosFuncionaisView,
    DresNomeAbreviacaoView,
    DreVigenteView,
    EstruturaVigentePorDreView,
    EstruturaVigenteView,
    FiltroAnosLetivosView,
    FiltroDresView,
    FiltroModalidadesView,
    FiltroUesView,
    NivelAcessoVigenteView,
    PerfilView,
    PerfisUsuariosView,
)

urlpatterns = [
    path("codigos-dres", CodigosDresView.as_view(), name="codigos-dres"),
    path(
        "nome-abreviacao-dres",
        DresNomeAbreviacaoView.as_view(),
        name="nome-abreviacao-dres",
    ),
    path("ciclo-ensino", CicloEnsinoView.as_view(), name="ciclo-ensino"),
    path(
        "estrutura-vigente",
        EstruturaVigenteView.as_view(),
        name="estrutura-vigente",
    ),
    path(
        "estrutura-vigente/<str:codigo_dre>",
        EstruturaVigentePorDreView.as_view(),
        name="estrutura-vigente-por-dre",
    ),
    path(
        "perfis/usuarios",
        PerfisUsuariosView.as_view(),
        name="perfis-usuarios",
    ),
    path(
        "compacta-vigente/<str:login>/perfil/<str:id_perfil>/DreDetalhes",
        CompactaDreDetalhesView.as_view(),
        name="compacta-vigente-dre-detalhes",
    ),
    path(
        "compacta-vigente/<str:login>/perfil/<str:id_perfil>/Sondagem",
        CompactaSondagemView.as_view(),
        name="compacta-vigente-sondagem",
    ),
    path(
        "compacta-vigente/<str:login>/perfil/<str:id_perfil>",
        CompactaVigenteView.as_view(),
        name="compacta-vigente",
    ),
    path(
        "compacta-semRedis/<str:login>/perfil/<str:id_perfil>",
        CompactaSemRedisView.as_view(),
        name="compacta-sem-redis",
    ),
    path(
        "usuarios/<str:login>/dre-vigente",
        DreVigenteView.as_view(),
        name="dre-vigente",
    ),
    path(
        "usuarios/<str:login>/perfil/<str:perfil_guid>/nivel-acesso-vigente",
        NivelAcessoVigenteView.as_view(),
        name="nivel-acesso-vigente",
    ),
    path(
        "usuarios/<str:codigo_rf>/dados-funcionais-autenticacao-externa",
        DadosFuncionaisView.as_view(),
        name="dados-funcionais-autenticacao-externa",
    ),
    path(
        "usuarios/login/<str:login>/perfil/<str:perfil>/<str:considera_historico>/anos-letivos",
        FiltroAnosLetivosView.as_view(),
        name="filtro-anos-letivos",
    ),
    path(
        "usuarios/login/<str:login>/perfil/<str:perfil>/<str:considera_historico>/modalidades",
        FiltroModalidadesView.as_view(),
        name="filtro-modalidades",
    ),
    path(
        "usuarios/login/<str:login>/perfil/<str:perfil>/<str:considera_historico>/dres",
        FiltroDresView.as_view(),
        name="filtro-dres",
    ),
    path(
        "usuarios/login/<str:login>/perfil/<str:perfil>/<str:considera_historico>/dres/<str:dre_codigo>/ues",
        FiltroUesView.as_view(),
        name="filtro-ues",
    ),
    path("<str:id_perfil>", PerfilView.as_view(), name="perfil"),
]
