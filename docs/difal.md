# DIFAL na venda a não contribuinte de outra UF

Desde a 0.242.0 a fatura calcula o DIFAL e o FCP do destino, e a NF-e os leva no `ICMSUFDest` e nos totais. Antes a nota
saía sem eles.

## Quando é devido

Venda de saída, de empresa do regime normal (CRT 3, ou 2 no excesso de sublimite), a **não contribuinte** com endereço em
outra UF. Quem compra como contribuinte recolhe por conta própria, e optante do Simples ou MEI não deve. O cupom (NFC-e)
fica fora, porque só existe em operação interna.

## O que o usuário cadastra

**Aliquota Interna ICMS**: empresa, UF de destino, início do NCM (opcional), data de vigência, alíquota, FCP e fundamento
legal. O app **não** traz números prontos: cada estado tem a sua lei, e um número sem fonte seria pior que a falta dele.

- O NCM mais específico vence; entre iguais, a vigência mais recente que já começou.
- Mudou a lei: crie outro registro. O anterior continua valendo para as vendas de antes.
- Com redução de base ou isenção na operação interna do destino, informe a carga já reduzida.

A linha da fatura guarda o cadastro usado e os números. Mudar o cadastro depois não altera a venda enviada.

Para lançar no razão, preencha na Empresa a **Conta do DIFAL** e a **Conta do FCP do destino**.

## Como calcula

| Regra | Fonte |
|---|---|
| Base única: a diferença entre as alíquotas sobre o valor da operação | LC 87/1996, art. 13, X; Convênio ICMS 236/2021, cl. 2ª, § 1º |
| A redução de base dada pela origem não diminui o DIFAL | Convênio ICMS 153/2015, cl. 1ª, § 2º |
| 100% para o destino desde 2019 | ADCT, art. 99, V |
| Fora da base do PIS e da COFINS | STJ, Tema 1372 (lido em fonte secundária) |
| Fora da base do IBS e da CBS | LC 214/2025, art. 12, § 2º, V; **por analogia**, ver abaixo |

⚠️ Até a 0.241.1, `calcular_difal` usava por padrão a base dupla e dizia que era a regra geral. A lei a reserva ao
comprador **contribuinte**. Nenhuma nota saiu com ela, porque a emissão não chamava a função.

⚠️ Para o IBS e a CBS, a NT 2025.002 não traz regra que cite o DIFAL. Ela o desconta na base do Imposto Seletivo, e o app
segue o mesmo raciocínio. Confirme com o contador.

## Sem silêncio

O rascunho sem alíquota cadastrada salva e **avisa**. O envio é **recusado**, assim como a emissão de fatura enviada antes
desta versão. Também é recusada a alíquota de ICMS que não seja interestadual (4%, 7% ou 12%).

## Na EFD ICMS/IPI (desde a 0.244.0)

A NF-e com DIFAL ou FCP ganha o `C101`, e o Bloco E, um par `E300`/`E310` por estado de destino.

- **Devolução**: os valores trocam de campo. O DIFAL da venda vai em `VL_ICMS_UF_DEST`, e o da devolução, em
  `VL_ICMS_UF_REM`, de onde o validador soma o crédito. O XML da nota faz o contrário e repete os campos da venda.
- **Estado**: é o do cadastro que a venda usou. Se o cliente mudar de endereço, a escrituração não muda.
- **Nota cancelada**: fica no `C100`, sem `C101` e fora da apuração.
- **UF de origem**: sem `E300`, dispensado desde 2019.

Fonte: Guia Prático da EFD ICMS/IPI, versão
[3.2.5](https://www.gov.br/sped/pt-br/assuntos/escrituracoes-digitais/efd-icms-ipi/manuais-e-documentos-tecnicos/guia-pratico-efd-versao-3-2-5.pdf),
registros C101, E300 e E310, lido em 2026-12-24. O arquivo **não** foi validado no PVA.

O que quem entrega completa no PVA (a geração avisa, com o valor de cada estado):

- **E316**, a obrigação a recolher. O código vem da tabela 5.4, que não achei em fonte legível, e a receita e o vencimento
  são de cada estado. Sem ele o PVA acusa diferença contra o `E310`.
- **Saldo credor do período anterior**: sai zerado. Havendo devolução maior que as vendas no mês anterior, informe-o.
- **0015**, a inscrição estadual da empresa no estado de destino, quando ela tiver.
- **Crédito do FCP na devolução**: é lançado, mas o guia o condiciona à permissão do estado. Se ele não permitir, retire.

## O que falta

- **GNRE**: a guia não é emitida.
- **CST 60** com DIFAL: recusado, por não ter alíquota interestadual própria na linha.
- **CST 40 e 41**: saem sem DIFAL, como a NT permite; o estado de destino pode cobrá-lo mesmo assim.
- **Remessa, retorno e os CFOP 6552, 6922 e 6929**: a NT os dispensa, mas o app ainda exige a alíquota.
- **Entrega em UF diferente** da do endereço do cliente: vale a do endereço.
- **CT-e**: o `ICMSUFFim` tem montador, e a emissão não o usa.

## Achado da instalação no MariaDB

Os dois campos novos da Empresa derrubaram o `migrate` no MariaDB (erro 1118): a linha da `Company` já ocupava 64.538 dos
65.535 bytes que ele aceita. `setup/larguras.py` declara a largura real de 22 campos curtos, e o patch
`v0_242_encurtar_campos_da_empresa` os encolhe nos sites já instalados. Se algum valor passar de 64 posições, o `migrate`
para e diz qual.

Um `migrate` interrompido também deixava campo declarado sem coluna, e o seguinte terminava com sucesso sem repô-la. A
instalação agora confere as colunas no banco e as repõe, ou para.

Testes: `tests/test_difal.py` (regra), `tests_bench/test_difal.py` (do cadastro à nota) e o caso "venda com DIFAL e FCP" de
`scripts/conferir_produto_no_xsd.py`.
