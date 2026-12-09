[English](README.md) | **Português**

# CloudPilot AI

Plataforma interna de desenvolvedores (IDP) com IA, provisionamento seguro de infraestrutura, validação por políticas e guardrails de FinOps.

## O que é e qual problema resolve

Provisionar infraestrutura em nuvem por tickets é lento, e deixar desenvolvedores (ou uma IA) escreverem Terraform arbitrário é inseguro. Quem desenvolve descreve o que precisa em linguagem natural ("uma fila SQS para pagamentos com DLQ, criptografia, retenção de 14 dias e alarmes de backlog"). O CloudPilot mapeia o pedido para um **módulo aprovado do catálogo**, gera o Terraform de forma determinística, valida, executa **políticas OPA/Rego**, estima o custo, pede aprovação humana quando necessário e prepara um pull request.

> **Princípio:** a IA interpreta e recomenda. O catálogo define o que pode ser usado. Código determinístico valida. As políticas autorizam ou bloqueiam. Pessoas aprovam mudanças sensíveis. O modelo nunca é a autoridade em segurança.

Este é um MVP / projeto de portfólio, **não um serviço de produção**. Leia o [Status](#status-o-que-é-real) antes de confiar em qualquer parte.

## Status: o que é real

| Área | Estado |
|---|---|
| Backend FastAPI, persistência em PostgreSQL, isolamento por equipe, trilha de auditoria | **Implementado e testado** |
| Catálogo aprovado (S3, SQS+DLQ), Terraform determinístico, `terraform fmt/init/validate` reais em testes/CI | **Implementado e testado** |
| Políticas Rego (testadas), executadas via `opa eval` e Conftest | **Implementado e testado** |
| Revisor de PR do Terraform sobre plan JSON (exemplos + planos enviados pelo usuário) | **Implementado e testado** |
| AI Gateway (allowlist, limites, rate limit, redação, filtro de injeção, fallback, auditoria) com provider local determinístico | **Implementado e testado** |
| Máquina de estados do workflow + aprovação humana (transições atômicas por compare-and-set) | **Implementado e testado** |
| Servidor MCP (10 ferramentas, stdio, autorização por ferramenta, auditoria) | **Implementado e testado** |
| Portal React, bilíngue (pt-BR / en) | **Implementado e testado** (aplicação React própria, **não** é Backstage) |
| Stack Docker Compose, perfil Prometheus/Grafana | **Implementado e verificado** localmente |
| FinOps | **Implementado apenas com preços de demonstração** ([docs/finops.md](docs/finops.md)), não são preços da AWS |
| Provider Amazon Bedrock | **Testado apenas com cliente simulado (stub); nunca chamado contra a AWS real** |
| Pull requests via GitHub App | **Testado apenas com transporte simulado (mock); nunca chamado contra o GitHub real.** Sem credenciais, a API informa a criação de PR como *indisponível* |
| Autenticação | **Somente identidades de demonstração** (`Bearer demo:<usuário>`). OIDC está planejado |
| Plugin Backstage, Step Functions, ECS Fargate, Infracost, inventário/compliance AWS, deploys reais | **Planejado, não construído** |

`Completed` (Concluída) significa *preparação e validação finalizadas*. **Nada é provisionado**: não há `terraform apply` nem recursos AWS.

## Principais funcionalidades

- Pedidos em linguagem natural (pt-BR e inglês) mapeados para um módulo da allowlist com parâmetros tipados (`extra="forbid"`); configurações seguras nunca são controladas pelo modelo.
- Terraform determinístico e validado; políticas Rego como única autoridade; motor de políticas que falha fechado.
- Revisor de PR do Terraform: recursos criados/atualizados/excluídos/substituídos, mudanças críticas e de IAM, nível de risco, explicação e rótulo de origem.
- Estimativas de FinOps (preços de demonstração; preço ausente = `unpriced`, nunca 0) e guardrails de orçamento.
- Workflow explícito com aprovação humana (mesma equipe, não o solicitante); trilha de auditoria completa.
- AI Gateway com autorização por agente, limites, redação, filtro de injeção, fallback, contabilização e auditoria.
- Servidor MCP com 10 ferramentas; automação opcional de PR no GitHub (nunca faz merge, nunca aplica).
- Observabilidade: logs JSON com correlation id, métricas Prometheus, OpenTelemetry opcional, dashboard Grafana.

## Dashboard (capturas de tela)

Capturas do portal em execução no modo de demonstração (identidades e preços de demonstração, provedor de IA local). As telas de aprovação usam o usuário de demonstração *Bob*, aprovador do time payments, e o limite de aprovação do time payments foi reduzido para US$ 0,10 para que uma solicitação pequena aguarde aprovação. As mensagens geradas pela API (resumo do plano, achados) ficam em inglês mesmo com o portal em português.

| Visão geral (aprovador) | Aprovações |
|---|---|
| <img src="docs/media/screenshots/en-overview.png" alt="Overview with request counts and recent requests" width="100%"> | <img src="docs/media/screenshots/en-approvals.png" alt="Approvals queue" width="100%"> |
| **Solicitação: políticas, risco e custo** | **Catálogo** |
| <img src="docs/media/screenshots/en-request-policies.png" alt="Request detail, policies and risk tab" width="100%"> | <img src="docs/media/screenshots/en-catalog.png" alt="Service catalog" width="100%"> |
| **AI Gateway** | **Português (pt-BR) e celular** |
| <img src="docs/media/screenshots/en-ai-gateway.png" alt="AI Gateway usage and limits" width="100%"> | <img src="docs/media/screenshots/pt-BR-overview.png" alt="Overview in Portuguese" width="49%"> <img src="docs/media/screenshots/en-mobile-overview.png" alt="Overview on a phone" width="24%"> |

## Arquitetura e diagramas

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/architecture/system-architecture.dark.svg">
    <img src="docs/architecture/system-architecture.light.svg" alt="Arquitetura do sistema CloudPilot AI: portal, FastAPI, workflow, AI Gateway, motor de políticas, FinOps, MCP, GitHub e observabilidade" width="100%">
  </picture>
</p>

*Arquitetura do sistema, gerada com o [Archify](https://github.com/tt-a1i/archify) a partir do código. Amazon Bedrock e GitHub são opcionais e nunca foram executados contra os serviços reais; o Conftest é apenas ferramenta de CI. Versão interativa: [system-architecture.html](docs/architecture/system-architecture.html) (abra localmente).*

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/architecture/infrastructure-request-flow.dark.svg">
    <img src="docs/architecture/infrastructure-request-flow.light.svg" alt="Fluxo de solicitação de infraestrutura: desenvolvedor, portal e API, AI Gateway, allowlist do catálogo, Terraform, motor de políticas, FinOps, aprovação humana, depois Completed com pull request ou Rejected" width="100%">
  </picture>
</p>

*Fluxo da solicitação. A allowlist do catálogo e o motor de políticas decidem; o AI Gateway apenas interpreta o texto. Uma revisão limpa é aprovada automaticamente; caso contrário, um aprovador humano (mesmo time, não o solicitante) decide. `Completed` significa que um pull request foi aberto, nunca que algo foi implantado. Versão interativa: [infrastructure-request-flow.html](docs/architecture/infrastructure-request-flow.html).*

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/media/request-flow-story.pt-BR.dark.svg">
    <img src="docs/media/request-flow-story.pt-BR.light.svg" alt="Passo a passo animado de uma solicitação: entender o texto, allowlist do catálogo, prévia do Terraform, políticas, FinOps, aprovação humana, depois pull request ou rejeição" width="100%">
  </picture>
</p>

*Passo a passo animado do fluxo da solicitação (o diagrama roda sozinho; a narração está em português, os rótulos do diagrama em inglês). Vídeo em resolução total, 80 s: [request-flow.pt-BR.mp4](docs/media/request-flow.pt-BR.mp4), também [em inglês](docs/media/request-flow.en.mp4). Gerado com o recurso de story do Archify a partir do mesmo diagrama.*

Um único processo de backend contém todos os módulos (sem microsserviços): `catalog`, `terraform`, `policy`, `finops`, `reviewer`, `ai_gateway`, `providers`, `workflow`, `pipeline`, `github`, `mcp_server`. Texto: [docs/architecture.md](docs/architecture.md).

Seis diagramas interativos (gerados com o Archify a partir do código) estão em [docs/architecture/](docs/architecture/): arquitetura do sistema, fluxo de solicitação de infraestrutura, AI Gateway, revisão de Terraform, MCP e uma referência **futura** de deploy na AWS (não construída). São arquivos HTML independentes: clone o repositório e abra no navegador (o GitHub só exibe o código-fonte). Veja [docs/architecture/README.md](docs/architecture/README.md).

```mermaid
flowchart LR
  UI[Portal React] -->|HTTP| API[API FastAPI]
  MCP[Servidor MCP stdio] --> GW
  API --> GW[AI Gateway]
  GW --> LP[Provider local]
  GW -.opcional.-> BR[Amazon Bedrock]
  API --> CAT[Catálogo aprovado] --> TF[Gerador de Terraform]
  API --> OPA[Políticas OPA / Rego]
  API --> FIN[Estimativas FinOps demo]
  API --> WF[Máquina de estados + aprovações]
  API --> DB[(PostgreSQL)]
  API -.opcional.-> GH[PR via GitHub App]
  API --> OBS[Prometheus / OpenTelemetry]
```

### Fluxo de uma solicitação

1. Validar a entrada (tamanho, segredos redigidos, filtro de injeção) → 2. o AI Gateway interpreta em um `Intent` tipado → 3. o catálogo aceita apenas módulos e parâmetros aprovados → 4. gerar o Terraform → 5. validar → 6. montar uma prévia no formato de plan e executar as políticas Rego → 7. estimativa FinOps → 8. risco + explicação → 9. `Rejected` (bloqueio por política) / `Awaiting Approval` (precisa de pessoa) / `Approved` (limpa, criticidade baixa) → 10. `Completed` (PR tentado se configurado). Cada transição e chamada de IA é auditada.

## Tecnologias

Python 3.13, FastAPI, SQLAlchemy 2, Pydantic 2, PostgreSQL 16 (SQLite nos testes), pytest, ruff, mypy · React 19, TypeScript, Vite, Vitest, i18next · OPA/Rego, Conftest · Terraform (provider AWS `~> 6.0`) · SDK MCP 2.x · Docker Compose, Prometheus, Grafana, OpenTelemetry · GitHub Actions, Trivy, Checkov, Gitleaks.

## Estrutura do projeto

```
backend/app/        App FastAPI e módulos (catalog, terraform, policy, finops, reviewer, ai_gateway, ...)
backend/tests/      suítes pytest
frontend/           React + TypeScript + Vite + Vitest (src/i18n contém os catálogos pt-BR e en)
policies/rego/      única fonte de políticas (main.rego); policies/tests/ contém os testes
infra/terraform/    módulos aprovados: s3, sqs
examples/           exemplos de solicitações e fixtures de Terraform plan
docs/               arquitetura, segurança, governança de IA, FinOps, MCP, operações; docs/architecture/ com os diagramas
ops/                provisionamento do Prometheus e do Grafana
PRODUCT.md, DESIGN.md   contexto de produto e design system
```

## Pré-requisitos

Docker 24+ com Compose v2, cerca de 4 GB de RAM livre, 2 CPUs e 3 GB de disco. Não é necessária conta AWS, acesso ao Bedrock nem chaves de API. Para desenvolver sem Docker: Python 3.13 + [uv](https://docs.astral.sh/uv/), Node 20+, [OPA](https://www.openpolicyagent.org/) e, opcionalmente, Terraform e Conftest.

## Executar com Docker Compose

```bash
docker compose up --build            # postgres + backend + frontend
./scripts/smoke.sh                   # verificação ponta a ponta (opcional)
```

| O quê | URL |
|---|---|
| Portal | http://localhost:8080 |
| API | http://localhost:8000 |
| Documentação OpenAPI | http://localhost:8000/docs |
| Métricas | http://localhost:8000/metrics |

Observabilidade opcional: `docker compose --profile observability up` → Prometheus http://localhost:9090, Grafana http://localhost:3000 (admin / `GRAFANA_ADMIN_PASSWORD`).

Usuários de demonstração (troque na barra lateral do portal): `alice` (desenvolvedora, payments), `bob` (aprovador, payments), `carol` (desenvolvedora, data), `dave` (aprovador, data). Experimente `examples/requests/` ou o revisor de plano com `examples/terraform-plans/`.

## Idioma

O portal está disponível em português (pt-BR) e inglês. No primeiro acesso ele usa o idioma do navegador (pt-* → pt-BR, en-* → inglês, qualquer outro → pt-BR). O seletor na barra lateral salva a sua escolha explícita no `localStorage`, e a página aberta e o texto do formulário são mantidos ao trocar de idioma. Identificadores da API (estados, códigos de política, tipos de recurso, nomes de ferramentas MCP) nunca são traduzidos. Os valores continuam em USD nos dois idiomas.

## Variáveis de ambiente

Copie `.env.example` para `.env` (nunca faça commit do `.env`). Principais variáveis:

| Variável | Finalidade | Padrão |
|---|---|---|
| `DATABASE_URL` | URL do SQLAlchemy | arquivo SQLite / PostgreSQL no Compose |
| `AUTH_MODE` | somente `demo` está implementado; outros valores ocultam os endpoints de demonstração | `demo` |
| `OPA_BIN` | caminho do binário `opa` | `opa` |
| `TERRAFORM_VALIDATE` | executa `terraform init/validate` reais por solicitação (baixa o provider a cada vez) | `false` |
| `AI_MODEL_CHAIN`, `AI_ALLOWED_MODELS`, `AI_MODEL_PRICES` | cadeia de fallback de modelos, allowlist, preços opcionais em USD | modelo local determinístico |
| `BEDROCK_ENABLED`, `BEDROCK_REGION` | Bedrock opcional; usa credenciais AWS da cadeia padrão. **Exige credenciais; não testado** | desligado |
| `GITHUB_APP_ID`, `GITHUB_INSTALLATION_ID`, `GITHUB_APP_PRIVATE_KEY`, `GITHUB_ALLOWED_REPOS` | PRs opcionais via GitHub App. **Exige credenciais; não testado** | não definidas |
| `POSTGRES_PASSWORD`, `GRAFANA_ADMIN_PASSWORD` | somente no Compose local | valores de desenvolvimento local |

Bedrock: `uv sync --extra bedrock` e depois defina as variáveis acima. Nunca coloque chaves em arquivos; use uma role IAM ou a cadeia padrão de credenciais da AWS. PRs do GitHub App nunca sofrem merge e só têm como alvo branches `cloudpilot/*` em `infra/terraform/stacks/`.

## Testes

```bash
cd backend  && uv sync && uv run ruff check . && uv run mypy app && uv run pytest -q   # SQLite por padrão
cd frontend && npm ci && npm run lint && npm run typecheck && npm test && npm run build
opa fmt --fail policies && opa check --strict policies/rego && opa test policies/rego policies/tests
```

Defina `TEST_DATABASE_URL=postgresql+psycopg://...` para rodar a suíte do backend no PostgreSQL (o CI faz isso; um teste de concorrência só roda nele). Os testes que dependem de Terraform são ignorados quando o `terraform` não está instalado. Os testes de Bedrock e GitHub usam cliente simulado e transporte simulado: exercitam o nosso código, **não** os serviços reais.

## CI/CD

GitHub Actions (`.github/workflows`): **CI** (backend no PostgreSQL, frontend, políticas + Terraform, build Docker + smoke test) e **Security** (Gitleaks, Trivy em sistema de arquivos e imagens, Checkov, pip-audit, npm audit; também semanal). As Actions são fixadas por SHA completo, as permissões são `contents: read`, nada é implantado nem enviado a um registry. O Dependabot atualiza semanalmente.

## Segurança

Allowlist do catálogo + parâmetros `extra="forbid"` + Rego + aprovação humana. O motor de políticas falha fechado. Segredos são redigidos antes de qualquer chamada ao modelo. O isolamento por equipe devolve 404 para recursos de outra equipe. Somente um aprovador da mesma equipe (que não seja o solicitante), ou o motor de políticas em uma revisão limpa, pode levar uma solicitação a `Approved`, e uma atualização por compare-and-set garante um único vencedor sob concorrência. Detalhes: [docs/security.md](docs/security.md), [SECURITY.md](SECURITY.md).

## AI Gateway, Terraform, políticas, revisor, FinOps, MCP, observabilidade

- **AI Gateway:** [docs/ai-governance.md](docs/ai-governance.md). O timeout do gateway é derivado dos timeouts de rede do Bedrock; erros inesperados do provider são registrados como falha, nunca como sucesso.
- **Terraform:** módulos versionados com variáveis validadas, mantidos em sincronia com o `catalog.py` por um teste de drift. Sem `terraform apply`.
- **Políticas:** `policies/rego/main.rego` (criptografia, exposição pública, wildcards de IAM, security groups abertos, tags, regiões, mudanças destrutivas/críticas/de produção, custo). Toda regra tem teste, e um teste mantém a lista de tipos críticos do Python igual à do Rego.
- **Revisor de PR do Terraform:** analisa `terraform show -json`, rotula a origem (*exemplo*, *plano enviado pelo usuário*, *prévia sintética*) e lista o que não está disponível.
- **FinOps:** [docs/finops.md](docs/finops.md). O orçamento é somado em SQL sobre as solicitações `Completed`; **não é um limite rígido**, portanto envios simultâneos podem ultrapassá-lo.
- **MCP:** [docs/mcp.md](docs/mcp.md).
- **Acessibilidade:** [docs/accessibility.md](docs/accessibility.md) (em inglês). Sem violações no axe em navegador real; **nenhum leitor de tela foi testado**.
- **Não verificado contra serviços reais:** Bedrock, GitHub App e carga sustentada com vários workers; veja [docs/operations.md](docs/operations.md#not-verified-against-real-services) (em inglês).
- **Observabilidade / SLOs:** [docs/operations.md](docs/operations.md).

## Limitações

Identidade de demonstração; preços de demonstração; planos de prévia sintéticos (sem acesso à AWS para gerar planos reais); rate limiting em memória (processo único, não verificado com vários workers); tabelas criadas com `create_all` (sem migrations); a interpretação do provider local é baseada em regras (padrões pt-BR/inglês); a checagem de orçamento não é atômica; `TERRAFORM_VALIDATE=true` baixa o provider da AWS a cada chamada. Bedrock, GitHub App, carga com vários workers Uvicorn, dados reais de billing e qualquer deploy na AWS estão **não verificados**. A acessibilidade foi revisada no código e renderizando em três larguras; não foi testada com leitor de tela nem com uma execução automatizada do axe.

## Roadmap (planejado, não construído)

OIDC; plugin Backstage; `terraform plan` real em pipeline isolado com GitHub OIDC → role AWS; ingestão do Infracost; Step Functions para aprovações duráveis; deploy no ECS Fargate; transporte MCP remoto e autenticado; migrations com Alembic; reserva atômica de orçamento; mais módulos (SNS, DynamoDB, RDS, Lambda, IAM, SG).

## Licença

Licenciado sob a [Apache License, Version 2.0](LICENSE) (veja também [NOTICE](NOTICE)). Contribuições são bem-vindas — veja [CONTRIBUTING.md](CONTRIBUTING.md).
