# Matriz dos módulos

Gerada por `python scripts/alcance_dos_modulos.py --gravar`; não edite à mão. A suíte falha se ela envelhecer.

**Ligado** quer dizer que alguma tela, rotina ou relatório chega ao módulo. Não quer dizer que o recurso foi
homologado, nem que cobre todos os casos: isso está no documento de cada um e em [gaps.md](gaps.md).

| Pacote | Módulos | Ligados | Sem entrada |
|---|---|---|---|
| `fiscal/` | 126 | 123 | 3 |
| `contabil/` | 47 | 26 | 21 |
| `folha/` | 25 | 23 | 2 |
| `integracao/` | 131 | 130 | 1 |
| `setup/` | 19 | 18 | 1 |

## Sem entrada

| Módulo | Por que | Onde é tratado |
|---|---|---|
| `contabil.boleto` | falta o manual de um banco para o campo livre e o arquivo | `docs/boleto.md` |
| `contabil.cnab240_retorno` | falta o manual de um banco para o campo livre e o arquivo | `docs/boleto.md` |
| `contabil.cnab400_retorno` | falta o manual de um banco para o campo livre e o arquivo | `docs/boleto.md` |
| `contabil.conta_bancaria` | falta o manual de um banco para o campo livre e o arquivo | `docs/boleto.md` |
| `contabil.custo_aquisicao` | não há relatório de margem nem de custo | `docs/precificacao-custos-rastreabilidade.md` |
| `contabil.destda` | não há geração do arquivo | `docs/relatorios-obrigatorios.md` |
| `contabil.ecd_i050` | não há geração da ECD | `docs/relatorios-obrigatorios.md` |
| `contabil.ecd_i150` | não há geração da ECD | `docs/relatorios-obrigatorios.md` |
| `contabil.ecd_i200` | não há geração da ECD | `docs/relatorios-obrigatorios.md` |
| `contabil.ecf_bloco_j` | o PVA da ECF calcula este bloco; descartar ou não é decisão da frente da ECF | `docs/ecf-estado.md` |
| `contabil.ecf_bloco_k` | o PVA da ECF calcula este bloco; descartar ou não é decisão da frente da ECF | `docs/ecf-estado.md` |
| `contabil.ecf_bloco_l` | o PVA da ECF calcula este bloco; descartar ou não é decisão da frente da ECF | `docs/ecf-estado.md` |
| `contabil.ecf_bloco_m` | o PVA da ECF calcula este bloco; descartar ou não é decisão da frente da ECF | `docs/ecf-estado.md` |
| `contabil.ecf_bloco_n` | o PVA da ECF calcula este bloco; descartar ou não é decisão da frente da ECF | `docs/ecf-estado.md` |
| `contabil.ecf_bloco_p` | o PVA da ECF calcula este bloco; descartar ou não é decisão da frente da ECF | `docs/ecf-estado.md` |
| `contabil.efd_contribuicoes` | não há geração do arquivo | `docs/relatorios-obrigatorios.md` |
| `contabil.efd_icms_st` | o app não emite nota com ICMS-ST na própria operação: não há valor para apurar | `docs/gaps.md` |
| `contabil.lucratividade` | não há relatório de margem nem de custo | `docs/precificacao-custos-rastreabilidade.md` |
| `contabil.plano_de_contas` | não há geração da ECD | `docs/relatorios-obrigatorios.md` |
| `contabil.reinf_r2099` | não há envio da EFD-Reinf nem retenção entre empresas | `docs/relatorios-obrigatorios.md` |
| `contabil.reinf_r4020` | não há envio da EFD-Reinf nem retenção entre empresas | `docs/relatorios-obrigatorios.md` |
| `fiscal.cfop_transporte` | falta o perfil do tomador no cadastro | `docs/cfop-transporte.md` |
| `fiscal.impostos.retencoes` | não há envio da EFD-Reinf nem retenção entre empresas | `docs/relatorios-obrigatorios.md` |
| `fiscal.precificacao` | não há relatório de margem nem de custo | `docs/precificacao-custos-rastreabilidade.md` |
| `folha.esocial_s2299` | não há tela de desligamento nem de FGTS rescisório | `docs/rh-estado-esocial.md` |
| `folha.fgts` | não há tela de desligamento nem de FGTS rescisório | `docs/rh-estado-esocial.md` |
| `integracao.conta_bancaria` | falta o manual de um banco para o campo livre e o arquivo | `docs/boleto.md` |
| `setup.leituras_do_erpnext` | só o teste de bench o lê: declara os campos do ERPNext que o app usa | `erpnext_brasil/tests_bench/test_leituras_do_erpnext.py` |

## `fiscal/`

| Módulo | Assunto | Situação |
|---|---|---|
| `autorizacao_posterior` | Autorizar depois a NFC-e emitida em contingência: a ordem das perguntas à SEFAZ, sem rede e sem Frappe. | ligado |
| `cadastro_cnpj` | Consulta de CNPJ — a parte que não depende de rede nem de Frappe. | ligado |
| `cfop` | CFOP (Código Fiscal de Operações e Prestações): determinação, não só validação. | ligado |
| `cfop_transporte` | CFOP de prestação de serviço de transporte (grupos 5.35x/6.35x) — o CFOP do CT-e. | **sem entrada** |
| `codigos.classificacao` | Tabela de Classificação Tributária do IBS e da CBS (CST e cClassTrib). | ligado |
| `codigos.compatibilidade` | Compatibilidade entre CST, cClassTrib e os grupos do XML. | ligado |
| `codigos.municipio` | Código de município do IBGE: formato, UF e dígito verificador — sem `frappe`. | ligado |
| `codigos.repositorio` | Porta de leitura das tabelas de classificação (inversão de dependência). | ligado |
| `codigos.tabelas` | Tabelas normativas de códigos fiscais brasileiros. | ligado |
| `codigos.tabelas_nfse` | As tabelas oficiais da NFS-e nacional: município, país, serviço, NBS e indicador de operação. | ligado |
| `codigos.tabelas_oficiais` | CNAE (subclasses) e CBO (ocupações), embarcadas a partir das fontes oficiais. | ligado |
| `codigos.uf` | Conversão entre a sigla da UF e o código IBGE (`cUF` do leiaute). | ligado |
| `codigos.xlsx` | Leitor mínimo de XLSX, sem dependência externa. | ligado |
| `codigos_de_erro` | Códigos numéricos das recusas deste app — o que a máquina lê. | ligado |
| `consumo_indevido` | Consumo indevido: o erro da SEFAZ em que **tentar de novo é a pior ação possível**. | ligado |
| `contingencia_nfce` | Contingência off-line da NFC-e: **decidir** o que fazer quando a transmissão não deu certo. | ligado |
| `contrato` | Pós-condição e invariante conferidas em execução (Design by Contract). | ligado |
| `cte` | CT-e (Conhecimento de Transporte Eletrônico, modelo 57): montagem de grupos do XML. | ligado |
| `cte_aereo` | CT-e: modal aéreo (`infModal/aereo`), com previsão de entrega, natureza da carga, tarifa e artigos perigosos. | ligado |
| `cte_aquaviario` | CT-e: modal aquaviário (`infModal/aquav`) — navio, balsas, AFRMM e contêineres. | ligado |
| `cte_ferroviario` | CT-e: modal ferroviário (`infModal/ferrov`), com o tipo de tráfego, o fluxo e o tráfego mútuo. | ligado |
| `cte_ibs_cbs` | IBS e CBS no CT-e: o grupo `imp/IBSCBS`, o total `imp/vTotDFe` e o `emit/tpRegimeIBSCBS`. | ligado |
| `cte_montagem` | CT-e: a árvore `CTe` completa a partir de dados já extraídos — sem `frappe`. | ligado |
| `cte_rodoviario` | CT-e: modal rodoviário (`infModal/rodo`) — RNTRC e ordens de coleta. | ligado |
| `disjuntor` | Disjuntor (*circuit breaker*) da SEFAZ: depois de falhas seguidas, para de esperar por quem não está respondendo. | ligado |
| `documento.assinatura` | Assinatura digital do XML da NF-e — o perfil XMLDSig que a SEFAZ exige. | ligado |
| `documento.autorizadores_cte` | Endpoints dos webservices de autorização do CT-e, por UF. | ligado |
| `documento.autorizadores_mdfe` | Endpoints do webservice de autorização do MDF-e — único, nacional. | ligado |
| `documento.autorizadores_sefaz` | Endpoints dos webservices de autorização da NF-e, por UF. | ligado |
| `documento.caminho_nfse` | Por qual emissor sai a NFS-e: o nacional, o do município, ou não se sabe. | ligado |
| `documento.cancelamento_nfse` | O que fica registrado de cada pedido de cancelamento de NFS-e, e quando se pode dizer que a nota está cancelada. | ligado |
| `documento.chave_acesso` | Chave de acesso da NF-e: montagem, dígito verificador e leitura. | ligado |
| `documento.cobranca` | Grupo `cobr` da NF-e — fatura e duplicatas da venda a prazo. | ligado |
| `documento.compra_publica_xml` | Os grupos da NF-e próprios da venda a ente público. | ligado |
| `documento.consulta` | Requisições de consulta: situação de uma NF-e e recibo de lote assíncrono. | ligado |
| `documento.consulta_nfce` | URL de consulta do QR Code da NFC-e, por UF. | ligado |
| `documento.danfe_nfce` | O que vai impresso no cupom da NFC-e (DANFE NFC-e), lido do XML da própria nota. | ligado |
| `documento.desfecho_nfse` | O que fica registrado de cada envio de DPS, e como se resolve um envio que ficou sem resposta. | ligado |
| `documento.devolucao` | A NF-e de devolução que esta empresa emite: o que ela tem de diferente e o que a impede. | ligado |
| `documento.dps` | Monta e assina a DPS, a declaração que o emissor nacional transforma em NFS-e. | ligado |
| `documento.dps_dados` | Os dados de que a DPS da NFS-e nacional é feita, já lidos do cadastro. | ligado |
| `documento.dps_tributos` | Os grupos de tributos da DPS: ISSQN, federais, carga aproximada, IBS e CBS. | ligado |
| `documento.estado` | Ciclo de vida do documento fiscal — o agregado e suas transições guardadas. | ligado |
| `documento.evento` | Eventos da NF-e: cancelamento (tpEvento 110111) e carta de correção (tpEvento 110110). | ligado |
| `documento.evento_cte` | Eventos do CT-e: cancelamento (`tpEvento` 110111, `evCancCTe`), carta de correção (`tpEvento` 110110, `evCCeCTe`), comprovante de entrega (`tpEvento` 110180, `evCECTe`), EPEC (`tpEvento` 110113, `evEPECCTe`), cancelamento do comprovante de entrega (`tpEvento` 110181, `evCancCECTe`), insucesso na entrega (`tpEvento` 110190, `evIECTe`), cancelamento do insucesso na entrega (`tpEvento` 110191, `evCancIECTe`), informações da GTV (`tpEvento` 110170, `evGTV`), prestação do serviço em desacordo (`tpEvento` 610110, `evPrestDesacordo`), seu cancelamento (`tpEvento` 610111, `evCancPrestDesacordo`) e registro multimodal (`tpEvento` 110160, `evRegMultimodal`) — o último dos onze eventos do CT-e v4.00. | ligado |
| `documento.evento_mdfe` | Eventos do MDF-e: cancelamento (`tpEvento` 110111, `evCancMDFe`), encerramento (`tpEvento` 110112, `evEncMDFe`), inclusão de condutor (`tpEvento` 110114, `evIncCondutorMDFe`), inclusão de DF-e (`tpEvento` 110115, `evIncDFeMDFe`) e confirmação do serviço de transporte (`tpEvento` 110117, `evConfirmaServMDFe`). | ligado |
| `documento.evento_nfse` | Monta e assina o pedido de cancelamento da NFS-e (`pedRegEvento`, evento `101101`). | ligado |
| `documento.fatura_de_servico` | Do que o usuário preenche (rótulos, várias linhas) ao que a DPS aceita (códigos, um serviço só). | ligado |
| `documento.ibs_cbs_xml` | Grupos de IBS/CBS do layout da NF-e (NT 2025.002). | ligado |
| `documento.identificador_nfse` | Identificadores da NFS-e nacional: o da DPS (45) e o da própria NFS-e (53). | ligado |
| `documento.imposto_item` | Grupo `imposto` do item: ICMS, IPI, PIS, COFINS, ISSQN, e o encaixe do IBS/CBS. | ligado |
| `documento.informacoes_adicionais` | Grupo `infAdic` — informações complementares e observações. | ligado |
| `documento.inutilizacao` | Inutilização de faixa de numeração de NF-e (`NfeInutilizacao4`). | ligado |
| `documento.leitura_codigo` | Extrai a chave de acesso do que um leitor de código de barras entrega. | ligado |
| `documento.leitura_nfe` | Lê o XML de uma NF-e recebida e devolve o que ela diz. | ligado |
| `documento.nfce` | O que a NFC-e (modelo 65) exige além da NF-e, conferido **antes** de transmitir. | ligado |
| `documento.nfe` | Montagem do documento NF-e: os grupos `ide`, `emit`, `dest` e `infNFe`. | ligado |
| `documento.numeracao` | Numeração de documento fiscal: as regras do leiaute, sem o problema de concorrência. | ligado |
| `documento.pagamento` | Grupo `pag` — formas de pagamento. | ligado |
| `documento.porta` | A porta de transmissão: o contrato que mantém o transporte trocável. | ligado |
| `documento.porta_nfse` | A porta de transmissão da NFS-e nacional: o que se pede ao emissor e como o desfecho volta. | ligado |
| `documento.produto` | Grupos `prod` (produto do item) e `ICMSTot` (totais do documento). | ligado |
| `documento.qrcode_nfce` | QR Code da NFC-e (modelo 65) — grupo `infNFeSupl`. | ligado |
| `documento.qrcode_transporte` | QR Code do CT-e e do MDF-e: os grupos `infCTeSupl` e `infMDFeSupl`. | ligado |
| `documento.regeracao_nfce` | O que não pode mudar ao gerar de novo a NFC-e rejeitada depois da contingência. | ligado |
| `documento.resposta_cte` | Leitura da resposta da autorização síncrona do CT-e (`retCTe`). | ligado |
| `documento.resposta_mdfe` | Leitura das respostas do MDF-e: recibo do lote, resultado do lote e evento. | ligado |
| `documento.resposta_sefaz` | Interpretação da resposta de autorização — os dois níveis de `cStat`. | ligado |
| `documento.sefin_nacional` | O contrato REST da Sefin Nacional: endereços, corpo do envio e leitura das respostas. | ligado |
| `documento.serializacao` | Converte a árvore de dicionários em XML. | ligado |
| `documento.servico_do_item` | Os códigos de serviço do item, conferidos nas tabelas oficiais quando ele é cadastrado. | ligado |
| `documento.situacao_fiscal` | Qual é a situação fiscal de um documento, dado tudo o que já se transmitiu por ele. | ligado |
| `documento.situacao_icms` | Qual código do ICMS vai no item: CST ou CSOSN, conforme o regime de quem emite. | ligado |
| `documento.situacao_na_sefaz` | Consulta da situação de um documento pela chave: o pedido e a leitura da resposta, para NF-e, NFC-e, CT-e e MDF-e. | ligado |
| `documento.situacao_nfse` | O que a tela da fatura mostra da NFS-e e a única ação que cabe em cada estado. | ligado |
| `documento.soap` | Envelope SOAP 1.2 dos webservices da NF-e. | ligado |
| `documento.soap_cte` | Envelope SOAP 1.2 da autorização **síncrona** do CT-e (`CTeRecepcaoSincV4`). | ligado |
| `documento.soap_mdfe` | Envelope SOAP 1.2 do MDF-e: autorização por **lote e recibo**, consulta do recibo e evento. | ligado |
| `documento.texto` | Texto livre no formato que o tipo `TString` da NF-e aceita. | ligado |
| `documento.tomador_do_servico` | Quem é o tomador da NFS-e: o cliente da fatura ou a operadora de saúde que a paga. | ligado |
| `documento.transmissao_registro` | Regras do registro de uma transmissão fiscal — puras, sem DocType nem Frappe. | ligado |
| `documento.transporte` | Grupo `transp` — modalidade de frete, transportador e volumes. | ligado |
| `documento.validade_certificado` | Decide **quando** avisar que o certificado A1 está para vencer. | ligado |
| `documento.xml_seguro` | Leitura única de XML que vem de fora: nota de fornecedor, resposta da SEFAZ, retorno do eSocial. | ligado |
| `endereco_cep` | Consulta de CEP e de logradouro no ViaCEP — a parte que não depende de rede nem de Frappe. | ligado |
| `ente_publico` | Quem é ente público, a partir do código de natureza jurídica do CNPJ. | ligado |
| `gs1` | Leitura de etiqueta GS1 — o código que carrega GTIN, lote, validade e série num só bipe. | ligado |
| `impostos.aliquota_ausente` | Alíquota de IBS e CBS vazia numa venda: quando é zero mesmo, e quando é falta de informação. | ligado |
| `impostos.aliquota_interestadual` | Alíquota do ICMS nas operações interestaduais — a regra do Senado, não do estado. | ligado |
| `impostos.apuracao` | Apuração de um item: a ordem em que as bases se compõem. | ligado |
| `impostos.compra_publica` | IBS e CBS na venda a ente público: redutor e destinação ao ente que compra. | ligado |
| `impostos.difal` | DIFAL da venda interestadual a consumidor final não contribuinte: quando é devido e com que alíquota. | ligado |
| `impostos.ibs_cbs` | IBS e CBS — os tributos da reforma (EC 132/2023), e o cronograma de transição. | ligado |
| `impostos.ibs_cbs_do_simples` | IBS e CBS na nota do Simples Nacional a partir da cobrança (NT 2026.005). | ligado |
| `impostos.icms` | Cálculo de ICMS: imposto por dentro, redução de base, substituição tributária e DIFAL. | ligado |
| `impostos.ipi` | Cálculo de IPI, e a regra constitucional que decide se ele entra na base do ICMS. | ligado |
| `impostos.margem_st` | Margem de valor agregado (MVA) do ICMS-ST: qual vale para o produto e quanto ela é na operação interestadual. | ligado |
| `impostos.pis_cofins` | Cálculo de PIS e COFINS, incluindo a exclusão do ICMS da base. | ligado |
| `impostos.retencao_publica` | Retenção de IR e CSLL nos pagamentos feitos por órgão público a pessoa jurídica. | ligado |
| `impostos.retencoes` | Retenções na fonte sobre serviços: IRRF, CSRF (CSLL/PIS/COFINS), INSS e ISS. | **sem entrada** |
| `impostos.simples_nacional` | O que o optante do Simples Nacional recolhe no DAS e, por isso, não apura na nota. | ligado |
| `impostos.split_payment` | Simulação do split payment: quanto do pagamento vai para o fisco e quanto ao fornecedor. | ligado |
| `impostos.st_devido` | ICMS-ST da venda: quando a linha o pede, com que números ele é calculado e o que falta para calculá-lo. | ligado |
| `impostos.transicao_reforma` | Avisa quando as alíquotas embutidas da reforma tributária ficam para trás. | ligado |
| `inscricao_estadual` | Validação de Inscrição Estadual por unidade federativa. | ligado |
| `leiaute_nfse` | As versões do leiaute da NFS-e nacional em produção, e qual delas é o alvo. | ligado |
| `mdfe` | MDF-e (Manifesto Eletrônico de Documentos Fiscais, modelo 58): montagem de grupos do XML. | ligado |
| `mdfe_aereo` | MDF-e: modal aéreo (`infModal/aereo`), com a aeronave, o voo e os aeródromos. | ligado |
| `mdfe_aquaviario` | MDF-e: modal aquaviário (`infModal/aquav`) — embarcação, viagem, portos e comboio. | ligado |
| `mdfe_ferroviario` | MDF-e: modal ferroviário (`infModal/ferrov`), com o trem e os vagões carregados. | ligado |
| `mdfe_montagem` | MDF-e: a árvore `MDFe` completa a partir de dados já extraídos — sem `frappe`. | ligado |
| `mdfe_rodoviario` | MDF-e: modal rodoviário (`infModal/rodo`) — veículo e motorista. | ligado |
| `modal_comum` | Validações dos tipos simples do XSD que os grupos de modal do CT-e e do MDF-e compartilham. | ligado |
| `natureza_operacao` | Natureza da operação — o campo `natOp` da NF-e e do CT-e. | ligado |
| `precificacao` | Preço de venda a partir do custo e da margem, com imposto brasileiro. | **sem entrada** |
| `relatorio_bloqueios` | Consulta pura do relatório "Bloqueios SEFAZ" (cStat 656, consumo indevido — `fiscal/consumo_indevido.py`). | ligado |
| `relatorio_notas` | Consulta pura do relatório "Notas por situação e rejeição" (`proposta-de-relatorios.md`). | ligado |
| `relatorio_numeracao` | Consulta pura do relatório "Lacunas de Numeracao" (`proposta-de-relatorios.md`). | ligado |
| `relogio_politica` | Política do relógio: a configuração validada e o veredito sobre uma medição — sem `frappe`. | ligado |
| `retomada` | O que a consulta da chave diz sobre uma nota cuja resposta se perdeu. Sem rede e sem Frappe. | ligado |
| `tempo_ntp` | Cliente SNTP puro: codec do pacote, deslocamento/atraso do relógio e consenso entre servidores. | ligado |
| `transferencia` | Transferência entre estabelecimentos do mesmo titular: não é venda, e não é isenta. | ligado |
| `tributacao_padrao` | A tributação que o cadastro do item sugere para a venda dentro do estado. | ligado |
| `ufs` | Resolução da unidade federativa a partir do campo livre `state` do Address. | ligado |
| `validators` | Validação de identificadores fiscais brasileiros. | ligado |
| `valoracao` | Método de valoração de estoque: o que o Brasil admite, e o aviso para o que o ERPNext oferece a mais. | ligado |

## `contabil/`

| Módulo | Assunto | Situação |
|---|---|---|
| `apuracao_periodo` | Apuração periódica de ICMS e IPI: débitos das saídas menos créditos das entradas. | ligado |
| `arquivo_sped_registro` | Regras do registro de um arquivo SPED gerado — puras, sem DocType nem Frappe. | ligado |
| `boleto` | Código de barras e linha digitável de boleto bancário (padrão FEBRABAN). | **sem entrada** |
| `cnab240_retorno` | Leitura dos Segmentos T e U do arquivo de retorno CNAB 240 (cobrança bancária). | **sem entrada** |
| `cnab400_retorno` | Leitura do registro detalhe do arquivo de retorno CNAB 400 (cobrança bancária). | **sem entrada** |
| `conta_bancaria` | Os dados bancários que a cobrança brasileira exige, validados antes de virarem boleto. | **sem entrada** |
| `custo_aquisicao` | Custo de aquisição: quanto da nota vira estoque e quanto vira crédito. | **sem entrada** |
| `depreciacao` | Depreciação fiscal brasileira: quota dedutível, turnos, bens usados e o teto. | ligado |
| `despesa_publica` | Regras contábeis do ente público: estágios da despesa, restos a pagar e PCASP. | ligado |
| `destda` | DeSTDA (Declaração de Substituição Tributária, Diferencial de Alíquota e Antecipação): registros de abertura (Bloco 0) e de declaração de valores (Bloco G). | **sem entrada** |
| `ecd_i050` | Registro I050 da ECD (Escrituração Contábil Digital) — Plano de Contas. | **sem entrada** |
| `ecd_i150` | Registros I150/I155 da ECD — saldos periódicos por conta. | **sem entrada** |
| `ecd_i200` | Registros I200/I250 da ECD — lançamento contábil e suas partidas. | **sem entrada** |
| `ecf_aplicabilidade` | ECF: quem entrega, e quem este projeto sabe gerar. | ligado |
| `ecf_arquivo` | ECF: o arquivo de **importação** para o PVA — Bloco 0, `C` e `E` vazios, Bloco 9. | ligado |
| `ecf_bloco_0` | ECF: Bloco 0 (Abertura, Identificação e Referências) — `0000`, `0001`, `0030`, `0930`, `0990`. | ligado |
| `ecf_bloco_j` | ECF (Escrituração Contábil Fiscal): Bloco J — Plano de Contas e Mapeamento. | **sem entrada** |
| `ecf_bloco_k` | ECF: Bloco K (Saldos das Contas Contábeis e Referenciais). | **sem entrada** |
| `ecf_bloco_l` | ECF: Bloco L (Lucro Real — Lucro Líquido) — abertura/encerramento apenas. | **sem entrada** |
| `ecf_bloco_m` | ECF: Bloco M (e-LALUR e e-LACS, Parte A e B) — abertura/encerramento apenas. | **sem entrada** |
| `ecf_bloco_n` | ECF: Bloco N (Cálculo do IRPJ/CSLL — Lucro Real) — abertura/encerramento apenas. | **sem entrada** |
| `ecf_bloco_p` | ECF: Bloco P (Lucro Presumido) — abertura/encerramento apenas. | **sem entrada** |
| `ecf_campos` | ECF: os tipos de campo do leiaute, como recusas que nomeiam o dado. | ligado |
| `ecf_parametros` | ECF: `0010` (parâmetros de tributação), `0020` (parâmetros complementares) e `0021` (programas). | ligado |
| `ecf_respostas` | ECF: das respostas guardadas pela empresa (DocType `Respostas ECF`) aos dados que montam o Bloco 0. | ligado |
| `efd_arquivo` | Monta o arquivo EFD-ICMS/IPI inteiro a partir dos blocos já implementados. | ligado |
| `efd_bloco_0` | Bloco 0 do EFD-ICMS/IPI — abertura, identificação e cadastros. | ligado |
| `efd_bloco_1` | Bloco 1 da EFD-ICMS/IPI: as treze perguntas de sim ou não do registro `1010`. | ligado |
| `efd_bloco_9` | Bloco 9 do EFD-ICMS/IPI — controle e encerramento do arquivo digital. | ligado |
| `efd_bloco_c` | Bloco C do EFD-ICMS/IPI — documentos fiscais de mercadoria (NF-e/NFC-e e afins). | ligado |
| `efd_bloco_d` | Bloco D do EFD-ICMS/IPI — documentos fiscais de serviço de transporte. | ligado |
| `efd_bloco_h` | Bloco H do EFD-ICMS/IPI — inventário. | ligado |
| `efd_bloco_k` | Bloco K do EFD-ICMS/IPI — controle da produção e do estoque. | ligado |
| `efd_cadastros` | Os cadastros do Bloco 0 que o restante do arquivo cita: participantes (`0150`), unidades (`0190`) e itens (`0200`). | ligado |
| `efd_contribuicoes` | EFD-Contribuições: registros M200/M210 (PIS/Pasep) e M600/M610 (Cofins). | **sem entrada** |
| `efd_icms_difal` | Registros C101 e E300/E310/E311 do EFD-ICMS/IPI — o ICMS-DIFAL e o FCP (EC 87/2015). | ligado |
| `efd_icms_ipi` | Registros E110 e E520 do EFD-ICMS/IPI (SPED Fiscal) — apuração do ICMS e do IPI. | ligado |
| `efd_icms_st` | Registros E200/E210/E220 do EFD-ICMS/IPI — apuração do ICMS-Substituição Tributária. | **sem entrada** |
| `lancamento` | Lançamentos automáticos de uma venda, a partir da apuração já calculada. | ligado |
| `lucratividade` | Lucratividade pela cadeia da DRE — Art. 187 da Lei 6.404/76. | **sem entrada** |
| `perdas` | Gestão de perdas: baixa de estoque e a consequência fiscal que ela dispara. | ligado |
| `pix` | Pix: payload BR Code ("Pix Copia e Cola"), TLV + CRC16. | ligado |
| `plano_de_contas` | Estrutura de grupos do plano de contas brasileiro, e sua amarração aos tributos. | **sem entrada** |
| `prontidao_fiscal` | Verifica se o cadastro está pronto para gerar a EFD — e diz exatamente o que falta. | ligado |
| `reinf_r2099` | EFD-Reinf R-2099 (evtFechamento): Fechamento dos Eventos Periódicos. | **sem entrada** |
| `reinf_r4020` | EFD-Reinf R-4020 (evt4020PagtoBeneficiarioPJ): Pagamentos/créditos a beneficiário pessoa jurídica, com retenções de IRRF/CSLL/Cofins/PIS-Pasep. | **sem entrada** |
| `sped_texto` | Serialização de um registro SPED (linha pipe-delimited) a partir do `dict` que os `montar_*` deste bloco já produzem. | ligado |

## `folha/`

| Módulo | Assunto | Situação |
|---|---|---|
| `esocial_assinatura` | Assinatura digital do XML do eSocial — o perfil XMLDSig que o sistema exige. | ligado |
| `esocial_consulta` | eSocial: consulta de processamento de lote (`consultaLoteEventos`). | ligado |
| `esocial_evento` | eSocial: o que é igual em todo evento — raiz, namespace, `Id`, empregador e grupo do lote. | ligado |
| `esocial_historico` | O que fazer com um evento do eSocial, dado o que já foi enviado antes. | ligado |
| `esocial_id` | eSocial: geração do `Id` de 36 caracteres de um evento. | ligado |
| `esocial_lote` | eSocial: envelope de lote de eventos e endpoints de transmissão/consulta. | ligado |
| `esocial_lote_registro` | Regras do registro de um lote do eSocial — puras, sem DocType nem Frappe. | ligado |
| `esocial_montagem` | Monta o evento eSocial assinado — a orquestração que `esocial_s1200.py` deixou de propósito para outro módulo. | ligado |
| `esocial_retorno` | eSocial: leitura da resposta de envio e de processamento de lote. | ligado |
| `esocial_retorno_leitura` | eSocial: leitura de XML → os tipos puros de `esocial_retorno.py`. | ligado |
| `esocial_s1000` | eSocial S-1000 (evtInfoEmpregador): Informações do Empregador/Contribuinte/Órgão Público. | ligado |
| `esocial_s1005` | eSocial S-1005 (evtTabEstab): Tabela de Estabelecimentos. | ligado |
| `esocial_s1010` | eSocial S-1010 (evtTabRubrica): Tabela de Rubricas. | ligado |
| `esocial_s1020` | eSocial S-1020 (evtTabLotacao): Tabela de Lotações Tributárias. | ligado |
| `esocial_s1200` | eSocial S-1200 (evtRemun): Remuneração de trabalhador vinculado ao RGPS. | ligado |
| `esocial_s1210` | eSocial S-1210 (evtPgtos): Pagamentos de Rendimentos do Trabalho. | ligado |
| `esocial_s1299` | eSocial S-1299 (evtFechaEvPer): Fechamento dos Eventos Periódicos. | ligado |
| `esocial_s2200` | eSocial S-2200 (evtAdmissao): Admissão de Trabalhador. | ligado |
| `esocial_s2299` | eSocial S-2299 (evtDeslig): Desligamento de Trabalhador. | **sem entrada** |
| `esocial_soap` | Envelope SOAP dos webservices do eSocial — SOAP 1.1, não 1.2 como a NF-e. | ligado |
| `fgts` | FGTS: Fundo de Garantia do Tempo de Serviço. | **sem entrada** |
| `inss` | Contribuição previdenciária do empregado (INSS) — tabela progressiva. | ligado |
| `irrf` | Imposto de Renda Retido na Fonte (IRRF) sobre a folha de pagamento. | ligado |
| `jornada` | Limite legal de jornada semanal e de descanso, por data. | ligado |
| `periodo` | Ano de um período de folha — o que decide qual tabela de INSS e IRRF vale. | ligado |

## `integracao/`

| Módulo | Assunto | Situação |
|---|---|---|
| `alerta_certificado` | Alerta diário de vencimento do certificado A1. | ligado |
| `alerta_fiscal` | Alertas de risco fiscal ao usuário, no momento em que ainda dá para corrigir. | ligado |
| `analise_de_acessos` | Envia ao Google Analytics 4 quais telas do Desk foram usadas. Desligado até o site ser configurado. | ligado |
| `assinador_esocial` | Assinatura local do eSocial com certificado A1 — mesma técnica de `assinador_local.py` (NF-e), hash diferente. | ligado |
| `assinador_local` | Assinatura local com certificado A1, usando `lxml` e `cryptography`. | ligado |
| `autorizacao_sefaz` | Envio de `transmitir`/`consultar` via `NFeAutorizacao4`/`NfeConsultaProtocolo4`. | ligado |
| `autorizacao_sefaz_cte` | Envio do CT-e à SEFAZ via `CTeRecepcaoSincV4` — autorização **síncrona e unitária**. | ligado |
| `autorizacao_sefaz_mdfe` | Envio do MDF-e à SEFAZ: **lote e recibo** (`MDFeRecepcao` + `MDFeRetRecepcao`). | ligado |
| `cancelamento_nfse` | Cancela a NFS-e autorizada de uma `Sales Invoice` e grava cada pedido em `Evento Nfse`. | ligado |
| `certificado_a1` | Lê o certificado A1 e o ambiente SEFAZ configurados na `Company`, para alimentar `integracao.transporte_sefaz.TransporteSefaz`. | ligado |
| `cfop_sugestao` | Sugestão de CFOP em Pedidos de Compra/Venda e Subcontratação. | ligado |
| `chave_acesso_documento` | Validação do campo `br_chave_acesso` em documentos fiscais. | ligado |
| `cobranca_documento` | Monta o grupo `cobr` da NF-e a partir do parcelamento que o ERPNext já tem. | ligado |
| `configuracao_fiscal` | Leitura das configurações fiscais da `Company` — um lugar só para "o que esta empresa tem cadastrado" que os documentos eletrônicos precisam. | ligado |
| `configuracao_nfse` | O que a empresa tem cadastrado para a NFS-e: por qual emissor ela sai e a série da DPS. | ligado |
| `consulta_cep` | Consulta de CEP e logradouro no ViaCEP, para preencher o `Address`. | ligado |
| `consulta_cnpj` | Consulta de CNPJ para o cadastro de cliente, fornecedor e empresa. | ligado |
| `consulta_sefaz` | Consulta da situação de um documento pela chave, no serviço do modelo dela: NF-e, NFC-e, CT-e ou MDF-e. | ligado |
| `consumo_indevido` | Guarda o CNPJ contra o bloqueio de consumo indevido da SEFAZ. | ligado |
| `conta_bancaria` | Lê a conta de cobrança de uma `Company` a partir do `Bank Account` do ERPNext. | **sem entrada** |
| `contexto_esocial` | Objeto de valor: em qual ambiente do eSocial, com qual TLS já preparado. | ligado |
| `contexto_sefaz` | Objeto de valor: para qual SEFAZ, em qual ambiente, com qual TLS já preparado. | ligado |
| `contingencia_nfce` | Emite a NFC-e em contingência off-line quando a SEFAZ não respondeu à emissão normal. | ligado |
| `cte_documento` | Mapeia uma `Sales Invoice` de transporte para a árvore do CT-e. | ligado |
| `cte_extracao` | Extração de referências fiscais a partir de `Shipment`, para `mapeamento_cte.py`. | ligado |
| `cupom_nfce` | Leva ao modelo de impressão "Cupom NFC-e" a nota desta venda. O conteúdo é de `fiscal/documento/danfe_nfce.py`. | ligado |
| `depreciacao_ativo` | Liga a depreciação fiscal brasileira ao `Asset` do ERPNext — sem inventar campo nenhum. | ligado |
| `devolucao_nfe` | Devolução do ERPNext (`is_return`), de venda ou de compra → o que a emissão da NF-e precisa para montá-la. | ligado |
| `difal` | Leva a alíquota interna do destino à linha da venda, para a apuração calcular o DIFAL. | ligado |
| `disjuntor_sefaz` | Guarda entre requisições o disjuntor da NFC-e. A regra é de `fiscal/disjuntor.py`. | ligado |
| `documento` | Aplicação da apuração fiscal aos documentos do ERPNext. | ligado |
| `documento_corrigido` | O documento que corrige outro (o "Corrigir" do Frappe) e a nota fiscal que a operação já tem. | ligado |
| `dps_documento` | Lê a `Sales Invoice`, a empresa, o cliente e os itens, e devolve os `DadosDps` da NFS-e. | ligado |
| `ecf_dados_empresa` | Monta `IdentificacaoEcf`/`DadosCadastrais` (`contabil/ecf_bloco_0.py`) a partir de `Company`/`Address` — mesmo espírito de `integracao/certificado_a1.py`: dado que já existe cadastrado no ERPNext não deveria ser digitado de novo por quem chama uma função de montagem de arquivo fiscal. | ligado |
| `ecf_geracao` | Gera o arquivo de importação da ECF de um ano-calendário e o registra no `Arquivo SPED`. | ligado |
| `efd_apuracao` | Apura o ICMS do período a partir dos documentos e produz o Bloco E do EFD. | ligado |
| `efd_dados_cadastrais` | Monta `Identificacao`/`DadosComplementares`/`Contabilista`/`Item` (`contabil/efd_bloco_0.py`) a partir de `Company`/`Address`/`Contabilista`/`Item` — mesma disciplina de `integracao/ecf_dados_empresa.py` e `integracao/certificado_a1.py`. Os participantes ficam em `efd_participantes.py`. | ligado |
| `efd_difal` | Leva o DIFAL gravado nas faturas à EFD: o `C101` de cada nota e a apuração por UF no Bloco E. | ligado |
| `efd_escrituracao` | Lê os documentos do site e produz o Bloco C do EFD-ICMS/IPI. | ligado |
| `efd_inventario` | Lê o saldo de estoque do site e produz o Bloco H (inventário) do EFD. | ligado |
| `efd_participantes` | Os participantes da EFD: o código que o `C100` cita e o cadastro que o `0150` declara para ele. | ligado |
| `efd_producao` | Lê estoque e produção do site e produz o Bloco K do EFD. | ligado |
| `efd_transporte` | Lê os CT-e do site e produz o Bloco D da EFD-ICMS/IPI. | ligado |
| `emissao_cte` | Emissão do CT-e: o adaptador que liga o mapeador, a assinatura e o transporte à fatura. | ligado |
| `emissao_mdfe` | Emissão do MDF-e: o adaptador que liga o mapeador, a assinatura e o transporte ao `Shipment`. | ligado |
| `emissao_nfce` | Emissão on-line da NFC-e de uma venda do caixa. | ligado |
| `emissao_nfe` | Emissão da NF-e: o método que faltava para tornar a cadeia alcançável. | ligado |
| `emissao_nfse` | Emite a NFS-e de uma `Sales Invoice` de serviços pelo emissor nacional. | ligado |
| `emissao_unica` | Um documento fiscal autorizado uma vez só, mesmo que a emissão se repita: NF-e, NFC-e, CT-e e MDF-e. | ligado |
| `empregador_esocial` | A `Company` vista pelo eSocial: inscrição, ambiente e cadastro que os eventos repetem. | ligado |
| `ente_publico` | Leva as regras de ente público ao cadastro, à fatura e à NF-e. | ligado |
| `entrada_nfe` | Importa o XML da NF-e do fornecedor para um `Purchase Invoice` já criado. | ligado |
| `esocial_admissao` | Prepara o S-2200 (admissão) a partir do `Employee`. | ligado |
| `esocial_fechamento` | Prepara o fechamento (S-1299) e a reabertura (S-1298) da folha de um mês. | ligado |
| `esocial_pagamento` | Lê `Salary Slip` e prepara o S-1210: o que foi pago, e quando. | ligado |
| `esocial_registro` | Lê do site o histórico de eventos do eSocial. A decisão sobre ele é pura e está em `folha/esocial_historico.py`. | ligado |
| `esocial_tabelas` | Prepara as tabelas do eSocial a partir dos cadastros: S-1000, S-1005, S-1010 e S-1020. | ligado |
| `evento_unico` | Um evento (cancelamento, carta de correção, encerramento) registrado uma vez só, mesmo que a operação se repita. | ligado |
| `eventos_cte` | Cancelamento e carta de correção do CT-e acionáveis de um site — tarefa 3.4. | ligado |
| `eventos_mdfe` | Encerramento e cancelamento do MDF-e acionáveis de um site — tarefa 5.4 de `fechar-laco-cte-mdfe`. | ligado |
| `eventos_nfe` | Cancelamento e carta de correção acionáveis de um site — o item 4 de `docs/gaps.md`. | ligado |
| `eventos_sefaz` | Envio de eventos da NF-e (cancelamento, carta de correção) via `NFeRecepcaoEvento4`. | ligado |
| `eventos_sefaz_cte` | Envio de eventos do CT-e (cancelamento, carta de correção) via `CTeRecepcaoEventoV4`. | ligado |
| `eventos_sefaz_mdfe` | Envio de eventos do MDF-e (encerramento, cancelamento) via `MDFeRecepcaoEvento`. | ligado |
| `fila_fiscal` | Transmissão em fila: a tela deixa de travar, e emissão em massa passa a existir. | ligado |
| `fila_nfce` | Autoriza depois as NFC-e emitidas em contingência. Roda pelo agendador, e também pelo botão da pendência. | ligado |
| `filtro_de_relatorio` | A empresa dos relatórios fiscais: obrigatória e conferida contra a permissão de quem consulta. | ligado |
| `folha` | Ponto de plugue no `hrms` para as deduções estatutárias brasileiras. | ligado |
| `folha_esocial` | Lê `Salary Slip` e prepara o S-1200. O S-1210 está em `esocial_pagamento.py`. | ligado |
| `geracao_efd` | Gera o arquivo EFD-ICMS/IPI de um período e o registra no `Arquivo SPED`. | ligado |
| `guarda_de_relogio` | Recusa a emissão fiscal quando o relógio do servidor está comprovadamente errado. | ligado |
| `hora_legal_br` | Reserva da medição do relógio: o serviço `hora-legal-br` (HTTP), quando o NTP direto não responde. | ligado |
| `icms_st` | Leva à linha da venda os números do ICMS-ST, para a apuração calculá-lo e somá-lo ao total cobrado. | ligado |
| `importar_codigos` | Importação das tabelas grandes e voláteis (NCM, CFOP, LC 116) a partir da fonte oficial. | ligado |
| `informacoes_complementares` | Leva as informações complementares da venda à NF-e e à NFC-e. A regra é de `fiscal/documento/informacoes_adicionais.py`. | ligado |
| `instante_de_emissao` | O instante de emissão (`dhEmi`), com a correção pelo relógio oficial **se** o administrador a ligou. | ligado |
| `inutilizacao_fiscal` | Inutiliza uma faixa de numeração de uma série e **grava o resultado** em `Transmissao Fiscal`. | ligado |
| `inutilizacao_sefaz` | Envio da inutilização de faixa de numeração via `NFeInutilizacao4`. | ligado |
| `itens_da_nota` | Os itens da nota: das linhas do documento aos grupos `prod` e `imposto`, com a apuração que os sustenta. | ligado |
| `jornada` | Avisa, ao salvar o empregado, quando a jornada contratual excede o limite legal. | ligado |
| `leitura_do_modal` | Conversões que a leitura dos modais compartilha. Nenhuma recusa: quem recusa é a montagem, nomeando o dado. | ligado |
| `leitura_em_lote` | Lê os documentos de um período com poucas consultas, para a escrituração. | ligado |
| `leitura_gs1` | Ensina o leitor do estoque a entender etiqueta GS1 — decorando, não substituindo. | ligado |
| `mapeamento` | Tradução entre as linhas do ERPNext e a apuração fiscal. | ligado |
| `mapeamento_cte` | Tradução entre documentos de transporte do ERPNext e `infDoc` do MDF-e/CT-e. | ligado |
| `mdfe_documento` | Mapeia um `Shipment` para a árvore do MDF-e. | ligado |
| `medicao_do_relogio` | Guarda a medição do relógio, mede de hora em hora e avisa a deriva. | ligado |
| `modais` | Qual leitor traz os dados de cada modal. O rodoviário não está aqui: os dados dele são do CT-e e do MDF-e em si. | ligado |
| `modal_aereo` | Lê os dados do transporte aéreo: da `Sales Invoice`, para o CT-e, e do `Shipment`, para o MDF-e. | ligado |
| `modal_aquaviario` | Lê os dados do transporte aquaviário: da `Sales Invoice`, para o CT-e, e do `Shipment`, para o MDF-e. | ligado |
| `modal_ferroviario` | Lê os dados do transporte ferroviário: da `Sales Invoice`, para o CT-e, e do `Shipment`, para o MDF-e. | ligado |
| `montagem_lote_esocial` | Monta, assina e grava um `Lote eSocial`. São os pontos de entrada das telas. | ligado |
| `natureza_sugestao` | Sugestão da natureza da operação a partir do CFOP já determinado. | ligado |
| `navegador_estoque` | Dados da tela de navegação pelo endereçamento do estoque. | ligado |
| `nfce_documento` | Venda do caixa → árvore `NFe` modelo 65. Irmão de `nfe_documento`, de quem reusa emitente e itens. | ligado |
| `nfe_documento` | Mapeia um documento do ERPNext para a árvore da NF-e. | ligado |
| `nfse_da_fatura` | O que a `Sales Invoice` diz da NFS-e: se é de serviços, se tem cobrança, e o aviso quando é cancelada com nota valendo. | ligado |
| `notificacao` | Envio de aviso aos responsáveis fiscais — o mecanismo, sem nenhuma regra de negócio. | ligado |
| `numeracao_fiscal` | Aloca o próximo número de documento fiscal com segurança sob concorrência. | ligado |
| `partes_da_nota` | Quem está na nota: leitura do cadastro da outra parte e do endereço, dizendo onde falta o dado. | ligado |
| `party` | Aplicação das regras fiscais brasileiras aos DocTypes de parte. | ligado |
| `perda_estoque` | Liga `contabil/perdas.py` às telas de estoque do ERPNext. | ligado |
| `pix` | Pix "Copia e Cola" da fatura em aberto. A regra do código está em `contabil/pix.py`; aqui só a leitura do cadastro. | ligado |
| `primeira_nota_nfce` | A nota normal que ficou sem resposta e deu lugar à contingência: descobrir o que houve com ela e resolvê-la. | ligado |
| `rastreabilidade` | Rastreabilidade fiscal: liga o `Batch` do ERPNext ao grupo `rastro` da NF-e. | ligado |
| `regeracao_nfce` | Gera de novo, com o mesmo número e a mesma chave, a NFC-e rejeitada depois da contingência. | ligado |
| `regime_ibs_cbs` | O regime de IBS e CBS da empresa, do cadastro à venda e à nota. A regra está em `ibs_cbs_do_simples.py`. | ligado |
| `registro_de_transmissao` | O que a emissão e os eventos de NF-e, NFC-e, CT-e e MDF-e têm em comum: um desfecho, um registro. | ligado |
| `relogio_oficial` | Mede o desvio do relógio do servidor contra a Hora Legal Brasileira (servidores do NTP.br). | ligado |
| `repositorio_frappe` | Implementação Frappe da porta de leitura das tabelas de classificação. | ligado |
| `seed_codigos` | Criação das listas de códigos normativas como Code List / Common Code. | ligado |
| `serie_fiscal` | O que aconteceu com cada número de uma série fiscal — lido de `Transmissao Fiscal`. | ligado |
| `servico_do_item` | `validate` do `Item`: recusa código de serviço fora das tabelas da NFS-e e grava o nome oficial do serviço. | ligado |
| `situacao_fiscal` | Lê os `Transmissao Fiscal` de um documento e devolve a situação fiscal dele. | ligado |
| `situacao_nfse` | A situação da NFS-e de uma `Sales Invoice`, para a tela decidir o botão. Só lê. | ligado |
| `split_payment` | Lê a nota de venda e devolve a simulação do split payment. Não grava nada. | ligado |
| `tabela_de_impostos` | As linhas de imposto da fatura: o que a apuração soma ao total, o que só reclassifica e o que o usuário lançou à mão. | ligado |
| `tentativa_fiscal` | A tentativa é gravada **antes** de a requisição sair, e concluída com o que a SEFAZ respondeu. | ligado |
| `tls_certificado` | Os arquivos PEM do TLS mútuo, com ciclo de vida próprio. | ligado |
| `tomador_da_nfse` | Lê quem paga a `Sales Invoice` e devolve o tomador da NFS-e. A regra está em `fiscal/documento/tomador_do_servico.py`. | ligado |
| `transmissao_esocial` | Envio de verdade de `enviarLoteEventos`/`consultarLoteEventos` ao eSocial. | ligado |
| `transmissao_lote_esocial` | Transmite um `Lote eSocial` do site e grava o que voltou. | ligado |
| `transmissao_nfse` | Grava cada envio de DPS em `Transmissao Nfse` e garante uma só NFS-e por documento em cada ambiente. | ligado |
| `transporte_esocial` | Monta o `ContextoEsocial` e fala com o eSocial — o elo que faltava na cadeia. | ligado |
| `transporte_nfse` | Fala com a Sefin Nacional por REST, com o certificado A1 da empresa no TLS mútuo. | ligado |
| `transporte_pagamento` | Deriva os grupos `transp` e `pag` de um documento do ERPNext. | ligado |
| `transporte_sefaz` | Implementação de `TransporteFiscal` que fala direto com a SEFAZ. | ligado |
| `tributacao_sugestao` | Leva à venda a tributação padrão do cadastro do item (`fiscal/tributacao_padrao.py`). | ligado |
| `unidade_de_medida` | O código da unidade de medida nos documentos: 6 posições na NF-e (`uCom`) e na EFD (`UNID`). | ligado |
| `validacao_fiscal` | Gancho de validação: recusa gravar item com classificação incompatível. | ligado |
| `valoracao_estoque` | Avisa quando o método de valoração de estoque escolhido é o LIFO, numa instalação brasileira. | ligado |

## `setup/`

| Módulo | Assunto | Situação |
|---|---|---|
| `campos` | A união dos mapas de campos customizados deste app. | ligado |
| `campos_aereo` | Campos do transporte aéreo: na `Sales Invoice`, para o CT-e, e no `Shipment`, para o MDF-e. | ligado |
| `campos_aquaviario` | Campos do transporte aquaviário: na `Sales Invoice`, para o CT-e, e no `Shipment`, para o MDF-e. | ligado |
| `campos_documento` | Campos fiscais nas linhas de item, na tabela de impostos e no cabeçalho. | ligado |
| `campos_ente_publico` | Campos de ente público: classificação no cadastro, destaque nas telas, empenho e retenção. | ligado |
| `campos_estoque` | Campos que a baixa de estoque precisa para dizer se houve perda — e qual. | ligado |
| `campos_ferroviario` | Campos do transporte ferroviário: na `Sales Invoice`, para o CT-e, e no `Shipment`, para o MDF-e. | ligado |
| `campos_folha` | Campos que o eSocial exige e o ERPNext/hrms não têm. | ligado |
| `campos_informacoes_complementares` | O campo de informações complementares da venda. Ver `integracao/informacoes_complementares.py`. | ligado |
| `campos_modal` | O que os campos dos modais têm em comum: a escolha do modal no `Shipment` e a forma de cada seção. | ligado |
| `campos_nfse` | Os campos que a NFS-e lê: do serviço (`Item`), do prestador (`Company`) e da operação (`Sales Invoice`). | ligado |
| `campos_tributacao_do_item` | Os campos do `Item` com a tributação padrão da venda dentro do estado. Ver `fiscal/tributacao_padrao.py`. | ligado |
| `comentarios_do_banco` | Grava a descrição de cada campo do app como comentário da coluna, no PostgreSQL. | ligado |
| `custom_fields` | Campos fiscais brasileiros adicionados aos DocTypes do ERPNext. | ligado |
| `descricoes` | Descrição dos campos `br_*` que não a trazem na própria definição. | ligado |
| `install` | Instalação e reaplicação dos campos fiscais. | ligado |
| `larguras` | Largura real dos campos curtos da `Company`, para a linha caber no MariaDB. | ligado |
| `leituras_do_erpnext` | O que este app **lê** do ERPNext sem acrescentar campo nem ligar hook. | **sem entrada** |
| `modelo_de_endereco` | Modelo de endereço brasileiro (`Address Template`). | ligado |
