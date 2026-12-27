# Relatórios e escriturações obrigatórios — o que o app entrega (2026-12-22)

**Conclusão: nenhuma escrituração periódica sai pronta para entrega.** Há muito leiaute implementado e testado, mas só
três itens têm botão na tela: a EFD-ICMS/IPI, parcial; a ECF, que gera a entrada do PVA; e o eSocial, que fecha a folha
mensal mas nunca foi transmitido. Até lá, a
entrega depende do sistema do contador.

Critério: "entrega" é o usuário conseguir gerar, a partir dos dados do site, um arquivo ou evento completo. Função pura
que ninguém chama não conta.

## Situação por obrigação

| Obrigação | O que existe | O que falta para entregar | Situação |
|---|---|---|---|
| **EFD-ICMS/IPI** | botão na lista de `Arquivo SPED`; todos os blocos, com o B e o G sem dados | leitura do B (ISS, só no Distrito Federal) e do G (CIAP); registros do Bloco 1 respondidos com "Sim"; município do frete comprado, completado no PVA; validar no PVA | 🟡 parcial, com aviso na tela |
| **EFD-Contribuições** | `M200`, `M210`, `M600`, `M610` | blocos 0, A, C, D, F e 1, arquivo e botão | 🔴 não gera |
| **EFD-Reinf** | trechos do R-4020 e do R-2099 | R-1000, R-2010, R-2020, R-4010, R-4099, lote, envio e botão | 🔴 não gera |
| **eSocial** | tabelas, admissão, remuneração, pagamento, fechamento e reabertura, pelas [telas](esocial-ciclo-da-folha.md) | testar em produção restrita; 13º, desligamento, afastamentos e S-2300 | 🟡 fecha a folha mensal; nunca transmitido |
| **DCTFWeb e MIT** | nada | a DCTFWeb nasce do fechamento do eSocial e da Reinf; o MIT recebe IRPJ, CSLL, IPI, PIS e COFINS | 🔴 não gera |
| **ECD** | `I050`, `I051`, `I150`, `I155`, `I200`, `I250` | blocos 0, J (balanço e DRE), 9, termos e signatários, arquivo e botão | 🔴 não gera |
| **ECF** | ficha **Respostas ECF** e botão que gera o [arquivo de importação](ecf-estado.md) | validar no PVA, que recupera a ECD e calcula o resto; a ECD tem de vir de outro sistema | 🟡 gera a entrada do PVA; não validada nele |
| **DeSTDA** (Simples) | registros 0 e G | arquivo e botão | 🔴 não gera |
| **DeRE** (regimes específicos de IBS/CBS) | nada | verificar se a empresa se enquadra | ⚪ não coberta |
| **DIRBI** (benefícios fiscais) | nada | só para quem usa os benefícios listados | ⚪ não coberta |
| **PGDAS-D e DEFIS** (Simples) | nada | preenchidas no portal; o app não separa a receita por anexo | ⚪ não coberta |
| **Transparência salarial** (100 ou mais empregados) | nada | o relatório é gerado pelo ministério a partir do eSocial; a empresa complementa e publica | ⚪ não coberta |

**Relatórios de conferência que funcionam**, testados em site real: *Notas por Situacao*, *Lacunas de Numeracao* e
*Bloqueios SEFAZ*. Balanço, DRE, razão e balancete são os nativos do ERPNext, sem o leiaute brasileiro. O livro de
entradas e saídas e a apuração por imposto continuam só na [proposta de relatórios](proposta-de-relatorios.md).

## Prazos

| Obrigação | Vencimento | Fonte |
|---|---|---|
| EFD-Contribuições | outubro/2026 venceu em 14/12/2026 | Agenda Tributária; IN RFB 1.252/2012 |
| EFD-Reinf | novembro/2026 venceu em 15/12/2026 | Agenda Tributária; IN RFB 2.043/2021 |
| DeRE | novembro/2026 venceu em 15/12/2026 | Agenda Tributária; Ato Conjunto RFB/CGIBS 4/2026 |
| DIRBI | outubro/2026 venceu em 20/12/2026 | Agenda Tributária; IN RFB 2.198/2024 |
| **DCTFWeb** | **novembro/2026 vence em 30/12/2026** | Agenda Tributária; IN RFB 2.237/2024 |
| ECD | último dia útil de junho | Portal SPED |
| ECF | último dia útil de julho | fonte secundária |
| EFD-ICMS/IPI | definido por cada estado | não conferido |

Agenda Tributária: <https://www.gov.br/receitafederal/pt-br/assuntos/agenda-tributaria/2026/Dezembro>. A de 2027 não foi
encontrada. Os prazos do eSocial, do PGDAS-D e da DEFIS não foram conferidos.

## O que muda em 2027

- **EFD-Contribuições:** as notas técnicas de 2026 encerravam a apuração em 31/12/2026. Com a virada em 01/03/2027, PIS e
  COFINS continuam em janeiro e fevereiro, e a escrituração desses meses deve continuar. Isso é **dedução**: não foi
  encontrada nota da Receita posterior à decisão do STF. As notas técnicas foram lidas só em fonte secundária.
- **EFD-Reinf:** lucros e dividendos vão no R-4010 (pessoa física) ou no R-4020 (pessoa jurídica), natureza 12001. O
  tipo de isenção 12 vale para lucros apurados até 31/12/2025 (NT 02/2026, fonte secundária).

## Ordem sugerida

1. **EFD-ICMS/IPI:** é a mais próxima. Faltam o CIAP (Bloco G), a validação no PVA e o ICMS-ST, que depende
   de o app emitir nota com ST (ver [`gaps.md`](gaps.md)).
2. **eSocial em produção restrita**, com certificado real: o ciclo até o fechamento está pronto, e sem ele não há DCTFWeb da folha.
3. **EFD-Reinf** (R-1000, R-4010, R-4020, R-4099): completa a DCTFWeb e cobre os dividendos.
4. **ECD** até junho e **ECF** até julho de 2027, nesta ordem, porque a ECF recupera os dados da ECD.
5. **EFD-Contribuições** por último: restam poucos meses de apuração.
