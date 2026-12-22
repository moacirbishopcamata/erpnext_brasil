# Entes públicos: regras fiscais e contábeis (2026-12-22)

O app reconhece o ente público pela **natureza jurídica**, destaca isso nas telas e aplica o que muda na venda para ele e
na compra feita por ele.

## Como usar

1. No cliente, fornecedor ou empresa, preencha **Natureza jurídica** (ex.: `124-4`, Município). A consulta de CNPJ sugere
   o código. Em empresa pública e sociedade de economia mista, informe também a esfera.
2. Ao salvar, o campo **Ente público** mostra a classificação. Ela aparece como faixa e etiqueta no topo do cadastro, do
   pedido, da entrega, do recebimento e da fatura, e serve de filtro nas listas de clientes e fornecedores.
3. Na venda, preencha **Nota de empenho**, **Contrato**, **Operação com ente público** e **Natureza do fornecimento**. A
   faixa lista o que falta.

Para clientes já cadastrados, o destaque só aparece depois de preencher a natureza jurídica e salvar.

## O que é calculado

### IBS e CBS na compra pública

Vale para administração direta, autarquia, fundação pública e consórcio público de direito público, a partir da
cobrança (01/03/2027).

| Regra | Valor | Fonte |
|---|---|---|
| Redutor das alíquotas em 2027 | 39,7% | Resolução do Senado 61/2026, art. 2º; LC 214/2025, art. 472 |
| Compra da União | IBS zerado e somado à CBS | NT 2025.002, regras UB18-20, UB37-20 e UB56-20 |
| Compra de estado ou DF | IBS inteiro no componente estadual | idem |
| Compra de município | IBS inteiro no componente municipal | idem |
| CBS em 2027 e 2028 | **não** é redistribuída | LC 214/2025, art. 372 |
| Consórcio público e CGIBS | alíquotas normais, com redutor | regra UB18-10 |

A NF-e leva `gCompraGov`, `gRed` e `gTribCompraGov`. O optante do Simples Nacional que recolhe IBS e CBS no DAS informa
redutor zero (art. 472, parágrafo único, III), e a nota do MEI não leva esses grupos. A compra presencial com dispensa
de licitação também não entra: para ela, escolha **Não se aplica**. O sistema não consegue saber disso sozinho; por isso
a NF-e é recusada enquanto a operação não for escolhida.

O redutor foi fixado para a CBS. A NF-e tem um único `pRedutor`, e a fórmula da SEFAZ o aplica também ao IBS; seguimos a
fórmula.

### Retenção de IR e CSLL (IN RFB 2.356/2026)

| Quem compra | IR | CSLL |
|---|---|---|
| União, inclusive estatais federais | sim | 1% |
| Estados, DF e municípios, com autarquias e fundações | sim | não |
| Estatais estaduais e municipais | não | não |

O IR vai de 0,24% a 4,8% conforme a natureza (Anexo X). A dispensa até R$ 10,00 só vale para a União. Fornecedor do
Simples não sofre retenção. Os valores ficam na fatura e vão no grupo `retTrib` da NF-e; **não geram lançamento contábil**.

### Contabilidade (Lei 4.320/1964)

- `contabil/despesa_publica.py`: empenho, liquidação e pagamento, em que nenhum estágio passa do anterior, e restos a
  pagar processados e não processados (arts. 36 e 58 a 63).
- Fatura de compra de ente público sem nota de empenho gera aviso (art. 60).
- Lançamento contábil de ente público que mistura naturezas da informação do PCASP gera aviso.

A execução orçamentária continua no SIAFIC do ente. O app confere, mas não se torna uma segunda contabilidade pública.

## O que fica de fora

A lista está em [`gaps.md`](gaps.md#entes-públicos-o-que-fica-de-fora--2026-12-22).

## Verificação

- `tests/test_ente_publico.py` (regra pura) e `tests_bench/test_ente_publico.py` (site real, 13 testes).
- `scripts/conferir_compra_publica_no_xsd.py`: cinco tipos de ente e uma venda comum válidos contra o PL_010i. Foi
  ele que revelou que `vPag` é obrigatório mesmo sem pagamento, defeito que atingia qualquer NF-e.
- Nada foi transmitido à SEFAZ, e a faixa não foi conferida visualmente em navegador.

## Fontes

- [Resolução do Senado 61/2026](https://www2.camara.leg.br/legin/fed/ressen/2026/resolucao-61-10-dezembro-2026-800467-publicacaooriginal-182479-pl.html)
- [LC 214/2025](https://www.planalto.gov.br/ccivil_03/LEIS/LCP/Lcp214compilado.htm), arts. 370 a 372, 472 e 473
- [Regras de validação da NF-e, SEFAZ-PR](https://moc.sped.fazenda.pr.gov.br/NFe_NFCe/RegrasDeValida%C3%A7%C3%A3o.html)
- [IN RFB 2.356/2026](https://www.legisweb.com.br/legislacao/?id=506286) (reprodução, não o Diário Oficial)
- [Lei 4.320/1964](https://www.planalto.gov.br/ccivil_03/leis/l4320.htm)
- [Natureza jurídica 2026, CONCLA](https://concla.ibge.gov.br/estrutura/natjur-estrutura/natureza-juridica-2026.html)
- PCASP: [material do TCE-MT](https://www.tce.mt.gov.br/conteudo/download/escrituracao-de-fatos-contabeis-patrimoniais-orcamentarios-e-de-controle/50175) (fonte secundária; o MCASP não foi lido)
