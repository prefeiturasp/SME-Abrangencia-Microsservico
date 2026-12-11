# Modelos

Esta seção descreve os modelos de leitura do **SME-Abrangencia-Microsservico**. Todos herdam de `ModeloBase`, portanto não são gerenciados pelo Django (`managed = False`): o schema pertence ao pipeline `sme-airflow`, versionado por Flyway.

## Relacionamento entre os modelos

```text
UsuarioPerfil (usuario_perfil)

Perfil ──────────► PerfilVinculoFuncional
   │
   └─────────────► AbrangenciaResolvida (mv_abrangencia_resolvida)

UsuarioPorPerfil (mv_abrangencia_usuarios_perfil)

UsuarioAbrangenciaSistema (usuario_abrangencia_sistema) ──► AbrangenciaTurma (abrangencia_turma)

VinculoFuncional (usuario_vinculo_funcional)

Sistema ─────────► ParametroSistema
```

## Perfil

Perfil do CoreSSO, com o ramo de abrangência (`TipoAbrangencia`) que ele resolve.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `perfil_guid` | UUID | Identificador do perfil (PK). |
| `grupo_codigo` | Integer | Código do grupo do legado. |
| `nome` | Text | Nome do perfil. |
| `abrangencia_id` | Integer | Ramo de `TipoAbrangencia` que decide a forma do escopo. |
| `eh_perfil_manual` | Boolean | Indica perfil de concessão manual. |
| `eh_perfil_misto` | Boolean | Indica perfil misto. |
| `atualizado_em` | DateTime | Data/hora da última atualização no pipeline. |
| `eh_grupo_manual` | Boolean | Indica se o grupo é manual no contrato agregado. |
| `tipo` | SmallInteger | Nível do perfil (`TipoPerfil`: 1 SME, 2 DRE, 3 UE); nulo quando o perfil não tem nível. |

## PerfilVinculoFuncional

Cargo ou função-atividade que concede um perfil. Um perfil pode ser concedido por vários cargos/funções.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `perfil_guid` | UUID | Perfil concedido (parte da PK composta). |
| `tipo` | Text | `CARGO` ou `FUNCAO_ATIVIDADE` (parte da PK composta). |
| `codigo` | Integer | Código do cargo/função (parte da PK composta). |
| `atualizado_em` | DateTime | Data/hora da última atualização no pipeline. |

## AbrangenciaResolvida

Materialized view `mv_abrangencia_resolvida`. Representa uma linha de escopo já resolvida para um usuário, perfil, ano letivo e algoritmo.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `usuario_abrangencia_id` | BigInteger | Identificador da linha de origem (parte da PK composta com `tipo_resolucao`). |
| `login` | Text | RF ou CPF do usuário. |
| `perfil_guid` | UUID | Perfil ao qual o registro pertence. |
| `ano_letivo` | Integer | Ano letivo do escopo. |
| `tipo_resolucao` | Text | Algoritmo usado na resolução, como `COMPACTA` ou `DETALHES` (parte da PK composta). |
| `dre_codigo` / `ue_codigo` / `turma_codigo` | Text | Código EOL. |
| `origem` | Text | Fonte do dado, usada em regras de projeção do escopo. |
| `grupo_codigo` / `grupo_nome` | Integer/Text | Grupo do perfil no legado. |
| `tipo_abrangencia` | Integer | Tipo de abrangência do perfil. |
| `eh_perfil_manual` / `eh_perfil_misto` | Boolean | Flags agregadas do perfil. |

## UsuarioPerfil

Tabela `usuario_perfil`: posse de um perfil por um login em um ano letivo. A rota `nivel-acesso-vigente` só a consulta para saber se o login tem o perfil; o vínculo vigente não basta, porque a consolidação o mantém para quem perdeu o perfil.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `usuario_perfil_id` | BigInteger | Identificador da linha (PK). |
| `login` | Text | Login do usuário. |
| `perfil_guid` | UUID | Perfil possuído. |
| `ano_letivo` | Integer | Ano letivo da posse. |

## UsuarioPorPerfil

Materialized view `mv_abrangencia_usuarios_perfil`. Base do endpoint `perfis/usuarios`, com usuários vigentes por perfil e UE. O filtro por DRE usa a DRE de cada UE no MS Institucional.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `usuario_rf` | Text | RF do usuário (parte da PK composta). |
| `perfil_guid` | UUID | Perfil do usuário (parte da PK composta). |
| `ano_letivo` | Integer | Ano letivo (parte da PK composta). |
| `ue_codigo` | Text | Código da UE (parte da PK composta). |

## VinculoFuncional

Tabela `usuario_vinculo_funcional`, carregada pelo `sme-airflow`: um vínculo do servidor por origem.

Quando a unidade do vínculo é a própria DRE, `ue_codigo` e `ue_nome` vêm nulos e a unidade fica só em `dre_codigo` e `dre_nome`.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `ano_letivo` | Integer | Ano da carga. |
| `login` | Varchar(50) | RF do servidor. |
| `origem` | Varchar(30) | `CARGO_BASE`, `CARGO_SOBREPOSTO`, `ATRIBUICAO_AULA` ou `FUNCAO_ATIVIDADE`. |
| `cargo_base_servidor` | BigInteger | Cargo base do servidor no EOL. |
| `lotacao_servidor` | BigInteger | Lotação do cargo base; só em `CARGO_BASE`. |
| `cargo_codigo` | Integer | Código do cargo; em `CARGO_SOBREPOSTO`, o sobreposto. |
| `cargo_nome` | Text | Nome do cargo. |
| `funcao_atividade_codigo` | Integer | Função-atividade; só em `FUNCAO_ATIVIDADE`. |
| `funcao_atividade_nome` | Text | Nome da função-atividade. |
| `dre_codigo` | Varchar(15) | DRE da unidade do vínculo; nulo fora de DRE. |
| `dre_nome` | Text | Nome da DRE. |
| `ue_codigo` | Varchar(15) | Unidade do vínculo; nulo quando ela é a própria DRE. |
| `ue_tipo` | SmallInteger | `tp_unidade_educacao` da unidade: 1 escola, 3 unidade administrativa. |
| `ue_nome` | Text | Nome da unidade como o legado devolve (`SIGLA - NOME` para escola); nulo quando ela é a própria DRE. |

## UsuarioAbrangenciaSistema

Tabela `usuario_abrangencia_sistema`, carregada pelo `sme-airflow`: um vínculo do login e perfil com DRE, UE ou turma, vigente ou histórico.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `login` | Varchar(50) | RF ou CPF. |
| `perfil_guid` | UUID | Perfil do vínculo. |
| `ano_letivo` | Integer | Ano do vínculo; preenchido nos anos do CJ. |
| `historico` | Boolean | Vínculo do modo histórico. |
| `atribuicao_cj_ativa` | Boolean | Atribuição do CJ ativa. |
| `dre_codigo` / `ue_codigo` / `turma_codigo` | Varchar(15) | Códigos EOL. |
| `dre_id` / `ue_id` / `turma_id` | BigInteger | Ids do NovoSGP; o nível do vínculo é o mais fino preenchido. |
| `encerrado_em` | Date | Fim do vínculo. |
| `atualizado_em` | DateTime | Última carga. |

## AbrangenciaTurma

Tabela `abrangencia_turma`: DRE, UE e turma do NovoSGP. No banco `turma_id` é nula nas linhas de DRE ou UE sem turma.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `turma_id` / `turma_codigo` | BigInteger/Varchar | Turma. |
| `ue_id` / `ue_codigo` / `ue_nome` | BigInteger/Varchar/Text | UE da turma. |
| `dre_id` / `dre_codigo` / `dre_nome` / `dre_abreviacao` | BigInteger/Varchar/Text | DRE da turma. |
| `ano_letivo` / `ano` / `semestre` | Integer/Varchar | Ano letivo, ano da turma e semestre. |
| `modalidade_codigo` / `modalidade_nome` | Integer/Text | Modalidade; o filtro usa só o código. |
| `tipo_escola` / `tipo_escola_sigla` | SmallInteger/Text | Tipo da UE; o filtro usa só o código. |
| `historica` | Boolean | Turma de ano passado; nula não casa pelos vínculos de DRE e de UE, nem pelo de turma no modo vigente. |
| `nome`, `nome_filtro`, `tipo_turma`, `tipo_turno`, `qt_duracao_aula`, `ensino_especial`, `dt_fim_eol`, `vinculos_encerrados` | vários | Demais colunas do DDL, sem uso no filtro. |

## Sistema e ParametroSistema

Tabelas `sistema` e `parametro_sistema`. A listagem da rede lê `tipos_escola_exibidos`: a linha ativa do ano corrente de um sistema ativo, ou a global (`sistema_id = 0`) quando o sistema não tem a sua. O filtro do NovoSGP lê `modalidades_ocultas_filtro` e `tipos_escola_ocultos_filtro` do sistema 1000, de todas as linhas com `ano_letivo` a partir do ano consultado.

| Campo | Tipo | Descrição |
|-------|------|-----------|
| `sistema_id` | Integer | Sistema dono do parâmetro; `0` é o global. |
| `nome` | Varchar | Nome do parâmetro. |
| `valor` | Text | Valor, em lista separada por vírgula nos formatos `array_*`. |
| `ano_letivo` | Integer | Ano de vigência. |
| `ativo` | Boolean | Linha em uso. |
