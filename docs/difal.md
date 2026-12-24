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

## O que falta

- **EFD ICMS/IPI**: os registros C101, E300 e E310 não são gerados. A geração avisa quando há DIFAL no período.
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
