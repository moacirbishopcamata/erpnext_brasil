# Roteiro de homologação, na instalação do cliente

O que só pode ser provado com o certificado da empresa emissora. O projeto não tem certificado A1 nem CSC: os testes usam a
SEFAZ, a Sefin e o eSocial simulados. **Nenhuma etapa abaixo foi executada.**

Estas etapas não seguram proposta do OpenSpec. As que vieram de `resolver-3-criticos`, `emitir-nfce-do-pos` e
`fechar-laco-cte-mdfe` estão aqui.

## Antes de começar

- [ ] Certificado A1 (`.pfx`) da empresa e a senha, digitada por quem é dono dela: ver
      [certificado-a1-configuracao.md](certificado-a1-configuracao.md).
- [ ] Na empresa, **Ambiente SEFAZ** em **Homologação** e **Ambiente eSocial** em **Produção restrita**.
- [ ] Para a NFC-e, o CSC **de homologação** e o identificador dele, emitidos pela SEFAZ do estado.
- [ ] Credenciamento da empresa como emissora de cada documento, no portal do estado.
- [ ] Tabela oficial de CST e cClassTrib importada.

## Em cada documento

Emita pelo menu **Brasil**, confira o `Transmissao Fiscal` criado e anote o código e a mensagem da resposta. Rejeição é
resultado: registre o código em [gaps.md](gaps.md) antes de corrigir.

| Documento | Onde | O que conferir |
|---|---|---|
| **NF-e** | `Sales Invoice` | autorização (100), carta de correção, cancelamento e devolução; a chave gravada é a da nota |
| **NFC-e** | `Sales Invoice` do caixa e `POS Invoice` | autorização; o QR Code do cupom abre a nota no portal do estado |
| **NFC-e em contingência** | caixa, com a opção ligada na empresa e a rede cortada | duas vias, transmissão posterior com a mesma chave |
| **Inutilização** | `Numeracao Fiscal` | faixa aceita e registrada |
| **CT-e** | `Sales Invoice` de transporte | autorização síncrona, carta de correção, cancelamento, cabeçalho SOAP |
| **MDF-e** | `Shipment` | lote e recibo (103, 105 e 100), encerramento, cancelamento, `cUF` do cabeçalho |
| **NFS-e** | `Sales Invoice` de serviço | assinatura aceita, nomes dos campos da Sefin, cancelamento: ver [nfse-estado.md](nfse-estado.md) |
| **eSocial** | empresa, empregado e holerites | tabelas, admissão, remuneração, pagamento e fechamento: ver [esocial-ciclo-da-folha.md](esocial-ciclo-da-folha.md) |

## Perguntas a fazer à SEFAZ do estado

- **O QR Code versão 3 da NFC-e já é aceito?** Não foi encontrada resposta pública para Rondônia (busca de 2026-12-27).
  Enquanto não houver, fica a versão 2, que vale para empresa com CNPJ: mandar a 3 onde ela não é aceita dá rejeição 407.
- **A segunda via da contingência pode ser dispensada ou trocada pela guarda do XML?** A troca exige termo ou declaração
  **antes** do uso: ver [nfce-contingencia.md](nfce-contingencia.md).

## Depois

- [ ] Trocar o ambiente para **Produção**, com o CSC de produção.
- [ ] Emitir uma nota real de valor baixo e conferir com a contabilidade.
