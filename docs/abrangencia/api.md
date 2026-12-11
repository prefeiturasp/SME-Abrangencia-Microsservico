# API

Esta seção apresenta uma visão geral dos recursos disponibilizados pelo **SME-Abrangencia-Microsservico**.

## Autenticação

Todos os endpoints do domínio utilizam autenticação por **API Key**.

A chave deve ser enviada no cabeçalho HTTP configurado pela variável de ambiente `API_KEY_HEADER`.

Exemplo:

```text
X-API-Key: <API_KEY>
```

Caso a chave seja inválida ou esteja ausente, a requisição será rejeitada com **HTTP 401 (Unauthorized)**.

## Prefixos

| Recurso | Prefixo |
|---------|---------|
| API do domínio | `/api/abrangencia/` |
| Swagger UI | `/abrangencia/api/v1/docs/` |
| Schema OpenAPI | `/abrangencia/api/v1/docs/schema/` |

Nenhuma rota do domínio termina em barra, como no legado; com barra final, a rota responde 404.

## `Content-Type`

São aceitos os mesmos content-types JSON da API legada:

| `Content-Type` | Resultado |
|----------------|-----------|
| `application/json` | aceito |
| `text/json` | aceito, lido como JSON |
| `application/json-patch+json` | aceito, lido como JSON comum |
| qualquer outro | **415** |

`application/json-patch+json` é aceito apenas como cabeçalho: o corpo é o mesmo JSON dos demais, e nenhuma operação de JSON Patch é aplicada.

**Divergência deliberada:** o Swagger do legado também lista o coringa `application/*+json`, que aqui **não** é reproduzido — `application/vnd.qualquer+json` responde 415. O coringa vem da configuração padrão do framework no legado, e não há consumidor conhecido que envie sufixo próprio.

## Recursos disponíveis

### Health Check

| Método | Endpoint | Descrição |
|---------|----------|-----------|
| GET | `/api/abrangencia/health/` | Verifica se o serviço está disponível. |

### Perfil

| Método | Endpoint | Descrição |
|---------|----------|-----------|
| GET | `/api/abrangencia/{id_perfil}` | Retorna o perfil e os cargos/funções que o concedem. |

### Escopo compacto de um usuário em um perfil

| Método | Endpoint | Descrição |
|---------|----------|-----------|
| GET | `/api/abrangencia/compacta-vigente/{login}/perfil/{id_perfil}` | Escopo vigente, algoritmo padrão. |
| GET | `/api/abrangencia/compacta-vigente/{login}/perfil/{id_perfil}/DreDetalhes` | Escopo vigente, algoritmo alternativo, com DREs expandidas quando aplicável. |
| GET | `/api/abrangencia/compacta-vigente/{login}/perfil/{id_perfil}/Sondagem` | Escopo alternativo com DREs, UEs e turmas expandidas quando aplicável. |
| GET | `/api/abrangencia/compacta-semRedis/{login}/perfil/{id_perfil}` | Escopo pelo algoritmo alternativo, sem expandir DREs, UEs ou turmas. |

### Usuário

| Método | Endpoint | Descrição |
|---------|----------|-----------|
| GET | `/api/abrangencia/usuarios/{login}/dre-vigente` | Retorna o código da DRE vigente do servidor. |
| GET | `/api/abrangencia/usuarios/{login}/perfil/{perfil_guid}/nivel-acesso-vigente` | Retorna o nível (SME, DRE ou UE) do login no perfil, com as DREs inteiras e as UEs. |
| GET | `/api/abrangencia/usuarios/{codigo_rf}/dados-funcionais-autenticacao-externa` | Retorna cargos, cargos sobrepostos, unidades de lotação e unidade de exercício do servidor. |

`dados-funcionais-autenticacao-externa` devolve os campos `cargos`,
`cargosSobrePosto`, `unidadesLotacao` e `unidadeExercicio` vigentes do servidor.
RF sem vínculo responde 200 com os quatro `null`, como o legado.

As rotas `usuarios/` aparecem no OpenAPI sob a tag `AbrangenciaUsuario`.

`nivel-acesso-vigente` retorna `tipo` (1 SME, 2 DRE, 3 UE), `tipo_perfil` (`"SME"`, `"DRE"`, `"UE"`), `dres` e `ues`. SME devolve as duas listas vazias, que significa acesso a rede
inteira. A posse é ter o perfil em `usuario_perfil` no ano letivo; sem ela,
404, mesmo com vínculo. Nos tipos 2 e 3, as listas saem dos vínculos não
históricos de DRE, UE ou turma em `usuario_abrangencia_sistema`, sem filtro
de ano, e ficam vazias sem vínculo. Como
`idDres` e `idUes` do `compacta-vigente`: `dres` são as DREs dos vínculos de
DRE e `ues` DRE e UE dos vínculos de UE e das
turmas não históricas dos vínculos de turma. DRE e UE consideram somente turma não histórica, como no NovoSGP. Só vínculo com `historico = false` conta. A UE
vale quando a DRE dela está em `dres` ou o par está em `ues`. Responde 404 com
a mensagem do motivo e não chama outro serviço (sem 503).

### Filtro AbrangenciaHistorico

Prefixo `/api/abrangencia/usuarios/login/{login}/perfil/{perfil}/{considera_historico}`, com `considera_historico` `true` ou `false`. Tag `AbrangenciaHistorico`; sem cache.

| Método | Endpoint | Descrição |
|---------|----------|-----------|
| GET | `{prefixo}/anos-letivos` | Anos letivos do alcance, do maior ao menor (`anoMinimo`). Sempre traz o ano corrente. |
| GET | `{prefixo}/modalidades` | Modalidades do alcance no ano (`anoLetivo`, `consideraNovasModalidades`). |
| GET | `{prefixo}/dres` | DREs do alcance (`modalidade`, `periodo`, `anoLetivo`, `filtro`). |
| GET | `{prefixo}/dres/{dre_codigo}/ues` | UEs da DRE no alcance (`modalidade`, `periodo`, `anoLetivo`, `consideraNovasUEs`, `filtrarTipoEscolaPorAnoLetivo`, `filtro`, `anosTurma` repetido). |

Os nomes de query são exatamente esses. Inteiro ausente vale 0 e booleano ausente vale `false`. `filtro` com menos de 3 caracteres é ignorado.

| Situação | Status | Corpo |
|----------|--------|-------|
| lista vazia (modalidades, DREs, UEs) | 204 | sem corpo |
| modalidades sem `anoLetivo`, ou com 0 | 601 | `{"mensagens": ["O ano letivo deve ser informado para consulta das novas modalidades."], "existemErros": true}` |
| login ou perfil inválido | 400 | `"Os parametros de login e perfil são obrigatórios"` |
| `considera_historico` ou parâmetro inválido | 400 | `"O parâmetro {nome} é inválido."` |
| modalidade ou tipo de escola fora do enum | 500 | `{"mensagens": ["Ocorreu um erro interno. Favor contatar o suporte."], "existemErros": true}` |

Os 400 saem como string JSON. Os payloads seguem o NovoSGP: modalidades `{"descricao", "id"}`; DREs `{"abreviacao", "codigo", "nome", "id"}`; UEs `{"codigo", "nomeSimples", "tipoEscola", "id", "nome", "ehInfantil"}`.

### Usuários por perfil

| Método | Endpoint | Descrição |
|---------|----------|-----------|
| POST | `/api/abrangencia/perfis/usuarios` | Lista os usuários lotados em uma UE, para os perfis informados. |

### DREs e ciclo de ensino

Vêm de APIs da IntegracaoEOL; nenhuma dessas rotas lê o banco de abrangência.

| Método | Endpoint | Descrição | API de origem |
|---------|----------|-----------|---------------|
| GET | `/api/abrangencia/codigos-dres` | Lista de códigos das DREs. | SME-IntegracaoEOL-Institucional-Microsservico |
| GET | `/api/abrangencia/nome-abreviacao-dres` | DREs com `codigo`, `nome` e `abreviacao`. | SME-IntegracaoEOL-Institucional-Microsservico |
| GET | `/api/abrangencia/ciclo-ensino` | Lista de ciclos de ensino. | SME-IntegracaoEOL-Pedagogico-Microsservico |
| GET | `/api/abrangencia/estrutura-vigente/{codigo_dre}` | Estrutura vigente da DRE informada. | SME-IntegracaoEOL-Pedagogico-Microsservico |
| POST | `/api/abrangencia/estrutura-vigente` | Estrutura vigente dos códigos de turmas informadas. | SME-IntegracaoEOL-Pedagogico-Microsservico |

As três rotas devolvem o retorno como a API de origem o entrega.

Variáveis de cada API: `INSTITUCIONAL_API_URL`, `INSTITUCIONAL_API_KEY`, `PEDAGOGICO_API_URL` e `PEDAGOGICO_API_KEY`. A URL inclui o prefixo da API (`https://<host>/api/v1/institucional`, `https://<host>/api/v1/pedagogico`). A chave vai sempre no header `X-API-Key`. URL vazia não impede o serviço de subir: a rota responde 503.

## Contratos principais

O endpoint de perfil retorna campos compatíveis com o legado: `grupoID`, `cargosId`, `funcoesId`, `grupo`, `abrangencia` e `ehPerfilManual`.

Os endpoints de escopo compacto retornam sempre as chaves `login`, `abrangencia`, `idDres`, `dres`, `idUes`, `ues`, `idTurmas` e `turmas`. Campos não expandidos retornam `null`; listas aplicáveis sem registros retornam `[]`.

O endpoint `perfis/usuarios` recebe:

```json
{
  "ue": "string",
  "dre": "string",
  "perfis": ["00000000-0000-0000-0000-000000000000"]
}
```

E retorna usuários agrupados por RF, preservando a chave legada `perfils`.

## Respostas de erro

As mensagens que existem no legado saem com o mesmo status, o mesmo texto e o mesmo formato: **string JSON**, sem objeto em volta.
