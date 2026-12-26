# NFS-e nacional — fontes lidas e o que elas dizem

Levantamento de **2026-10-26** para a change `nfse-e-modais-de-transporte` (tarefa 1.1), **atualizado em 2026-12-23** (tarefa 4.1). Cada arquivo foi baixado de `gov.br/nfse` para um diretório novo e vazio, fora do repositório, e o ZIP foi extraído recusando caminho suspeito. O texto lido é o do disco, não resumo de busca.

## Decisão de 2026-12-23: o alvo é o leiaute 1.02 (tarefa 4.1)

O portal resolveu a dúvida de outubro. A página *Documentação Atual (Produção)*, modificada em 18/12/2026, declara **dois endpoints de produção em operação paralela**:

| | Ambiente 1 | Ambiente 2 |
|---|---|---|
| Leiaute | `1.01` (NT 004 + NT 007) | `1.02` (NT 009) |
| Sefin Nacional | `https://sefin.nfse.gov.br/SefinNacional/docs/index` | `https://sefin.nfse.gov.br/v2/docs/index` |
| ADN | `https://adn.nfse.gov.br/docs/index.html` | `https://adn.nfse.gov.br/v2/docs/index.html` |
| Pacote de XSD | `esquemas-xsd-v1.01-20260209.zip` | `esquemas-xsd-v1.02-20261208.zip` |
| SHA-256 do pacote | `e7935cbd9470527c6cc32984c1b2263e614183bf0139ce2733eaaed2de9a8072` | `1674752917cda3f7d7ba318c4550e2dd9a1c5af93009680f24f42616db4529e3` |

- O pacote `1.02` de Produção é **idêntico, byte a byte**, ao `esquemas-xsd-producao-restrita-20261208.zip`. O de Produção Restrita de 20/10/2026, o segundo alvo cogitado em outubro, **saiu do portal** e não é mais alvo de nada.
- A notícia de 08/12/2026 (`…/noticias/releases-1-2-e-3-em-producao`) diz que os endpoints novos só aceitam documentos `1.02` e que os antigos ficam disponíveis durante a transição. A data do desligamento **não foi divulgada**: sairá em Nota Técnica.

**Decisão do projeto:** emitir em `1.02` (`LEIAUTE_ALVO`, em `fiscal/leiaute_nfse.py`) e manter o `1.01` como segundo alvo de conformidade enquanto o endpoint dele existir. Escolher o `1.02` é decisão nossa, porque o portal aceita os dois. Os motivos: o `1.01` tem o desligamento anunciado, e só o `1.02` admite CNPJ alfanumérico. A versão é sempre um argumento explícito.

### O que a Nota Técnica nº 009 v1.02 (23/10/2026) muda para este app

Lida do PDF (`…/rtc/nt-009-se-cgnfse-v1-02.pdf`, 25 páginas, SHA-256 `1f68683881d15ec09af01a786ed52861dad0af18d5878665d23d082a5f75a3b0`):

| Seção | Mudança | Consequência |
|---|---|---|
| 2.1 | CNPJ passa a caractere em todos os campos | identificadores com letras (tarefa 4.2) |
| 2.2 | `finNFSe` muda de grupo; nascem as notas de ajuste | tarefa 4.3 |
| 2.3 | `vDedRed` e `gReeRepRes` viram `vAjusteBC`; há tipos próprios de saúde (`6` repasse de plano de saúde, `105` glosa de serviços de saúde) | tarefas 4.3 e 5.x |
| 2.4 | Simples: `opSimpNac = 4` (optante pendente), `regApIBSCBSSN`, `cAtvSN` | **não está em produção**: é a Release 4, "em desenvolvimento" no cronograma do portal. O XSD `1.02` ainda só aceita `opSimpNac` de 1 a 3 |
| 2.11 | `indDest` e `dest` sobem para `infDPS` | tarefa 4.3 |
| **2.17** | **a chave da NFS-e muda de composição**: o código de 9 dígitos vira série da DPS (5) + código alfanumérico (4) | a mesma sequência de 50 posições se lê de dois jeitos; quem lê precisa saber o leiaute (tarefa 4.2) |

O `TSIdNFSe` do `1.02` também diz que o dígito verificador segue "baseado no módulo 11", com as letras tratadas pela representação numérica. **Os pesos e a ordem não estão escritos** no XSD nem no Anexo I, então o app continua sem calcular o dígito.

**Série da DPS** (Anexo I das duas versões, regra `E0010`): `00001` a `49999` é a faixa do aplicativo próprio; 50000 a 69999 é do emissor móvel, 70000 a 79999 do emissor web e 80000 a 89999 da transcrição manual. O campo de série da empresa (tarefa 3.3) precisa recusar o que passar de 49999.

**IBS e CBS**: para o Simples, a obrigação começa em 01/01/2027, e em 01/03/2027 para plataformas digitais e os subitens 1.03, 1.05, 1.09 e 16.01. Fonte: notícia do CGNFS-e de 13/11/2026 sobre o Ato Conjunto RFB/CGIBS nº 7/2026; o ato em si não foi lido.

## Os dois pacotes de outubro (histórico)

> Comparação feita em 2026-10-26 com o pacote de Produção Restrita de 20/10/2026, que não existe mais no portal. Vale como descrição geral do que a NT 009 muda; os padrões exatos são os do pacote `1.02` de 08/12/2026.

O portal mantém a documentação em seções distintas. Duas delas trazem esquemas XSD da DPS e da NFS-e na versão `1.01`, com datas e conteúdos diferentes:

| | Documentação atual (Produção) | Produção Restrita |
|---|---|---|
| Pacote | `nfse-esquemas_xsd-v1-01-20260209.zip` | `esquemas_prod_restrita_20261020.zip` |
| Data | 2026-02-09 | 2026-10-20 (seis dias antes deste levantamento) |
| SHA-256 | `e7935cbd9470527c6cc32984c1b2263e614183bf0139ce2733eaaed2de9a8072` | `25fdcecc651a67a216496ab10d7566631e6ed10f721e37d62c7845dadb0ea267` |
| URL | `…/documentacao-tecnica/documentacao-atual/nfse-esquemas_xsd-v1-01-20260209.zip` | `…/documentacao-tecnica/producao-restrita/esquemas_prod_restrita_20261020.zip` |
| Página atualizada em | 2026-08-15 | 2026-10-20 |

Comparação estrutural dos dois (script `comparar_xsd.py`, `lxml`, tipos e elementos):

- **CNPJ alfanumérico**: `TSCNPJ` passa de `[0-9]{14}` para `[0-9A-Z]{14}`; `TSChaveNFSe` de `[0-9]{50}` para `[0-9]{6}([0-9A-Z]{14})[0-9]{30}`; `TSIdDPS` de `DPS[0-9]{42}` para `DPS[0-9]{7}(1[0-9]{14}|2[0-9A-Z]{14})[0-9]{20}`; o mesmo vale para `TSIdNFSe`, `TSIdEvento`, `TSIdPedRegEvt` e `TSIdNumEvento`. O dígito de tipo de inscrição passa a ser `1` (CPF, só dígitos) ou `2` (CNPJ, alfanumérico).
- **Série da DPS**: `TSSerieDPS` troca o padrão com `^…$` (que o projeto havia apontado como defeito em `docs/nfse-estado.md`) por `[0-9]{1,4}|[0-8][0-9]{4}`.
- **Grupo de IBS/CBS reestruturado**: `finNFSe` sai de `TCRTCInfoIBSCBS` e entra em `TCInfDPS`; `cIndOp` e vários elementos de valores passam a opcionais; `TCRTCInfoImovel` muda (`cCIB` e `end` saem, `cMun`, `gLocacao`, `gUnidImob` entram); nascem `bensMoveis`, `TCRTCInfoTribIBSCBS` e `TSNCM`; saem `TCRTCInfoReeRepRes` e `TCRTCInfoTributosIBSCBS`.
- **Dedução**: `vDedRed` (`TCInfoDedRed`) é substituído por `vAjusteBC` (`TCInfoAjusteBC`), e `vCalcDR` por `vCalcAjusteBCISSQN` nos valores da NFS-e.
- **Tomador**: `xNome` do `TCInfoPessoa` passa de obrigatório a opcional.
- **Textos livres** (`TSDesc*`): passam a exigir ao menos um caractere que não seja espaço.

**Não estava resolvido, em outubro, qual dos dois valia em produção** (resolvido em 2026-12-23, acima). A notícia do portal (`gov.br/nfse/pt-br/noticias/plataforma-nfs-e-disponibiliza-novas-evolucoes-em-producao-restrita-e-divulga-cronograma-de-implantacao`) diz que o CNPJ alfanumérico foi para a Produção Restrita em 2026-07-27 e entraria em Produção em 2026-08-10, mas a página da documentação atual continua listando o pacote de fevereiro (numérico), atualizada em 2026-08-15. Uma de duas: a documentação atual ficou desatualizada, ou a promoção do leiaute novo não ocorreu como previsto. **O código não deve assumir um dos dois sem a decisão registrada** (ver "Consequências para a change").

## Arquivos baixados

Documentação atual (`https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/documentacao-atual/`), 2026-10-26:

| Arquivo | Versão / data | SHA-256 |
|---|---|---|
| `manual-contribuintes-emissor-publico-api-sistema-nacional-nfs-e-v1-2-out2025.pdf` | manual da API v1.2, out/2025 | `ac2f36e34ff565cc36d67c5d67415c33cc09f27b2dea006e8da9bcd2ddce5581` |
| `manualintegradosnnfse_v1-00-02-producao.pdf` | Manual Integrado v1.00.02, set/2022: item 6.1.4, padrão de assinatura (lido em 2026-12-26) | `82096b7f8023d8a775e8d013a63cbe6782b24f13d953fb721a59211f7c2e6818` |
| `anexo_a-municipio_ibge-paises_iso2-v1-00-snnfse-20251210.xlsx` | Anexo A v1.00, 2025-12-10 | `238b715ab2dcc2c9e0857c44d69048e0af806b45ec8499568342de4a37f4419d` |
| `anexo_b-nbs2-lista_servico_nacional-snnfse-v1-01-20260122.xlsx` | Anexo B v1.01, 2026-01-22 | `e74b0be8ad204e458932efb1716225a3fb5703a84e5475ce5c4c6789d1c61b1a` |
| `anexo-c-indop-ibscbs-snnfse-v1-01.xlsx` | Anexo C v1.01 | `f59f066c5c3584ac26cc07d9b23f9fb6713e4bc9212b5e37fededf9244f29d15` |
| `anexo_i-sefin_adn-dps_nfse-snnfse-v1-01-20260209.xlsx` | Anexo I v1.01, 2026-02-09 | `de5bc492959eadc8bfa7540e16939995924f2188f743648eaf84d3b31e9eeb7c` |
| `anexo_ii-sefin_adn-pedregevt_evt-snnfse-v1-01-20260122.xlsx` | Anexo II v1.01, 2026-01-22 | `5abe83d7e51023ffa979cc466c628399f3e4bbf03c293b5b1a0817e873eb428e` |

Produção Restrita (`https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/producao-restrita/`), 2026-10-26:

| Arquivo | Versão / data | SHA-256 |
|---|---|---|
| `anexo_i-sefin_adn-dps_nfse-snnfse_prodrest-v1-01-20261020.xlsx` | Anexo I, 2026-10-20 | `72b05981c8882cdd807f3acf901b669465360f9cf1b9d9e235ac4363dacfb2d8` |
| `anexo_ii-sefin_adn-pedregevt_evt-snnfse_prodrest-v1-01-20261020.xlsx` | Anexo II, 2026-10-20 | `6e0660d18def5dc674923f0e2f3731ada5bdbfac966f1dc615c090104d28688d` |
| `guia_emissor_publico_nacional_web_snnfse-ern_versao_1-2-1.pdf` | Guia do Emissor Web 1.2.1 (125 páginas) | `f24c78595f3e87539b4eb8e17e48b636d148aeb18f57a6ac4ac2a841a78f1588` |

Baixados em 2026-12-23, do endereço de cada arquivo com o sufixo `/@@download/file` (sem ele o portal devolve uma página HTML):

| Arquivo | Versão / data | SHA-256 |
|---|---|---|
| `anexo-i-sefin-adn-dps-nfse-snnfse-v1-02-20261210.xlsx` | Anexo I v1.02, 2026-12-10 | `8cfdca673129cba16ec570a6cc87a13251b367f14947f7e6c11e6f82ca068f6a` |
| `anexovii-indop_ibscbs_v1-03-00-nt009.xlsx` | Anexo VII v1.03.00 (NT 009) | `95f30a44ee94adeea57fb92f3a0337b1e62fdc106f393e73894087889be9e5aa` |

Os anexos A, B e C e o Anexo I v1.01 foram baixados de novo no mesmo dia, com outros nomes de arquivo e o **mesmo hash** da tabela acima.

Notas Técnicas do CGNFS-e **ainda não lidas**: nº 008 (DANFSe), nº 010 (NFS-e Via) e nº 011 (NFS-e Digi, 19/12/2026).

## O contrato da API (tarefa 4.5, 2026-12-26)

- **Endereços:** página `…/documentacao-tecnica/apis-prod-restrita-e-producao`, modificada em 18/12/2026. O Swagger de cada
  um respondeu 403 sem certificado digital e **não foi lido**.
- **Rotas:** Manual dos Contribuintes v1.2, itens 1.3 a 1.5.
- **Campos do JSON** (`dpsXmlGZipB64`, `nfseXmlGZipB64`, `chaveAcesso`, `erros` com `codigo`, `descricao` e `complemento`,
  `pedidoRegistroEventoXmlGZipB64`, `eventoXmlGZipB64`): código aberto de terceiros no GitHub, só para comparação, sem copiar:
  `Gomes343/PyNFSeNacional`, `caioagiani/nfse-br` e `mendesalexandre/php-nfse-nacional`. Confiança média.

## O cancelamento (tarefa 4.8, 2026-12-26)

- **Leiaute do pedido**: `pedRegEvento_v1.02.xsd`, `tiposEventos_v1.02.xsd` e `tiposSimples_v1.02.xsd`. Confiança alta.
- **Rotas de consulta** por tipo e sequencial, e quais eventos cancelam: Manual dos Contribuintes v1.2, item 1.5, e Manual
  Integrado v1.00.02, item 7.4. Confiança alta.
- **Forma da consulta** (`eventos` com `arquivoXml`, em uma ou duas camadas de Base64): `Gomes343/PyNFSeNacional`,
  `GustavoOta/dfe` e `nfewizard-org/nfewizard-io`. Confiança média.
- **O `E0840` da nota só em análise** e **o atraso da consulta depois do registro**: medidos contra a Sefin pelos autores de
  `Gomes343/PyNFSeNacional` e `mendesalexandre/php-nfse-nacional`. Confiança média.
- **O Anexo II (regras do evento) não foi consultado** nesta tarefa. Nenhuma recusa do app cita código dele.

## Tabelas embarcadas no app (tarefa 3.1, 2026-12-24)

Os anexos A, B, C e VII viraram CSV em `erpnext_brasil/fiscal/codigos/dados/nfse_*.csv`, lidos por `fiscal/codigos/tabelas_nfse.py`, que recusa código fora da tabela e nunca sugere um parecido. O módulo guarda o hash do XLSX oficial e o do CSV; a suíte confere o do CSV.

| Tabela | Origem | Linhas |
|---|---|---|
| Municípios | Anexo A v1.00 | 5.570 |
| Países (ISO 2) | Anexo A v1.00 | 250 |
| Serviços (6 dígitos) | Anexo B v1.01 | 338 |
| NBS 2.0 (9 dígitos) | Anexo B v1.01 | 917 |
| Indicador de operação | Anexo C v1.01 | 26 |
| Indicador de operação | Anexo VII v1.03.00 | 40 |

Para gerar de novo, com os quatro XLSX numa pasta (reconhecidos pelo hash, não pelo nome): `python scripts/gerar_tabelas_nfse.py <pasta>`. Para conferir a conversão na suíte, aponte `ANEXOS_NFSE_DIR` para essa pasta; sem ela, esse teste é pulado, e o CI não o roda.

O que os anexos têm de estranho:

- **O indicador de operação tem duas edições**, e o Anexo I v1.02 deixa em branco a data da troca. O `030102` é "endereço do adquirente" no Anexo C e "local da prestação" no Anexo VII. As duas ficam embarcadas, e quem chama diz qual usa.
- **Os anexos discordam em dois códigos.** O `050201` fica inválido após a troca no Anexo I v1.02, mas o Anexo VII o mantém como válido para NFS-e. O `080101` é válido no Anexo I, mas no Anexo VII serve só para a NFS-e Via. O leitor segue o Anexo VII; não há fonte que resolva a diferença.
- **Falta um município.** O Anexo A tem 5.570, contra 5.571 do IBGE: não traz Boa Esperança do Norte/MT (`5101837`), que é recusado, porque a tabela do emissor também não o tem.
- **`9.9999.99.99` da NBS**, sem descrição no anexo, ficou de fora por escolha nossa.
- O país `ZZ` consta da tabela oficial e foi mantido.

## Serviços de saúde na lista nacional (fonte primária: Anexo B)

Aba `LISTA.SERV.NAC.` do Anexo B v1.01 (2026-01-22), lida do disco. O código de tributação nacional tem **6 dígitos** (2 de item, 2 de subitem, 2 de desdobro). O XLSX guarda o código como número, então **perdeu o zero à esquerda** (`40302` em vez de `040302`): o leitor precisa completar para 6 dígitos e recusar o que não tiver forma de código. Item 4 ("Serviços de saúde, assistência médica e congêneres"):

| Subitem | Descrição | Desdobros nacionais |
|---|---|---|
| 4.01 | Medicina e biomedicina | 4.01.01 medicina; 4.01.02 biomedicina |
| 4.02 | Análises clínicas, patologia, eletricidade médica, radioterapia, quimioterapia, ultra-sonografia, ressonância magnética, radiologia, tomografia e congêneres | 4.02.01 a 4.02.05 (análises clínicas e congêneres é o 4.02.01) |
| 4.03 | Hospitais, clínicas, laboratórios, sanatórios, manicômios, casas de saúde, prontos-socorros, ambulatórios e congêneres | 4.03.01 hospitais; **4.03.02 laboratórios**; 4.03.03 clínicas e demais |
| 4.04 a 4.21 | instrumentação cirúrgica, acupuntura, enfermagem, farmacêuticos, fisioterapia e afins, terapias, nutrição, obstetrícia, odontologia, ortóptica, próteses, psicanálise, psicologia, casas de repouso, inseminação, bancos de sangue, coleta de material biológico, unidade móvel | um ou mais desdobros cada |
| 4.22 | Planos de medicina de grupo ou individual e convênios | 4.22.01 |
| 4.23 | Outros planos de saúde por serviços de terceiros | 4.23.01 |

Um laboratório de análises clínicas cabe, pela lista, em **4.02.01** ou em **4.03.02**; a lista não diz qual escolher. A escolha depende do caso e da legislação do município, e por isso o código é configurado por item de serviço, sem inferência. O texto da LC 116/2003 no Planalto **não pôde ser baixado** (o site não responde a `curl`); a tabela acima é a do portal da NFS-e, que reproduz a lista anexa à lei.

## O que ainda não foi confirmado

- **Resolução CGSN nº 191/2026** (atualizado em 2026-12-23): o **texto integral foi lido** numa cópia do sistema Normas da Receita, hospedada pelo governo do DF (`https://economia.df.gov.br/documents/d/seec/resol-cgsn-n-191-2026-pdf`, SHA-256 `cab54b315884d9009d0b71aebea4884c701470eb0fa81ba2e86825575b4df5bb`). A cópia avisa que não substitui o publicado oficialmente, e o **original no DOU de 10/08/2026 (seção 1E, página 8) não foi aberto**. A resolução é de 4 de agosto de 2026, o que resolve a divergência de data das fontes secundárias.
  - Art. 1º, nova redação do art. 59 da Resolução CGSN nº 140/2018: § 1º, ME e EPP optantes usam obrigatoriamente a NFS-e nacional, pelo emissor web ou pela API; § 1º-A, também quem tem a opção pendente ou está impedido pelo sublimite (art. 12); § 1º-B, vedada a NFS-e em operação sujeita só ao ICMS.
  - Art. 2º: revoga a Resolução CGSN nº 189/2026. Art. 3º, I: o art. 1º produz efeitos a partir de 01/11/2026.
  - Confirmação em fonte primária: notícia da Receita Federal de 14/08/2026 (`gov.br/receitafederal`, "Simples Nacional: NFS-e Nacional será obrigatória para ME e EPP a partir de 1º de novembro de 2026"), que também diz que IBS e CBS só alcançam o Simples a partir de 01/01/2027.
  - **O corte é pela data de competência** (notícia do CGNFS-e de 29/10/2026): competência a partir de 01/11/2026 só pelo emissor nacional, tenha ou não o município sistema próprio, e o ADN rejeita a que vier da prefeitura; competência anterior continua no sistema municipal, quando existe.
  - Nenhuma prorrogação posterior foi encontrada nas notícias do portal até 19/12/2026.
  - A tarefa 1.2 continua aberta só pela Resolução CGSN nº 190, não lida, e pela conferência com o DOU.
- **MEI**: emissão nacional obrigatória desde 01/09/2023, independentemente do município (Nota Técnica SE/CGNFS-e 2023.001, SHA-256 `b78d4b50f222843ba3986becd62d9d189d4ee8d925e3319115339be895aa036b`, sobre a Resolução CGSN nº 169/2022).
- **Porto Velho**: a prefeitura informa, segundo reproduções em sites de terceiros, que mantém emissor próprio e que a documentação do layout de integração por web service fica no Portal da NFS-e do município, **atrás de login de contribuinte** (menu "Layout de integração Web Service"). Sem login, o documento **não foi obtido**; o caminho municipal fica bloqueado, como previsto na tarefa 1.3. Suporte indicado: Secretaria Executiva da Receita Municipal.
- **Produção Restrita**: o emissor web é `https://www.producaorestrita.nfse.gov.br/EmissorNacional/Login`; notas de teste saem com `tpAmb = 2` e a expressão "NFS-e SEM VALIDADE JURÍDICA" no DANFSe (fonte secundária). A URL da API de Produção Restrita, a exigência de e-CNPJ e o **credenciamento municipal** (um relato de fórum diz que o ambiente rejeita nota de teste quando a prefeitura não credenciou o contribuinte) não foram confirmados em fonte oficial.
- **Datas de promoção** do CNPJ alfanumérico e do leiaute de IBS/CBS (acima).

## Consequências para a change `nfse-e-modais-de-transporte`

> Lista de outubro. Os itens 1 a 3 foram resolvidos pela decisão de 2026-12-23, no início deste documento.

1. O `identificador_nfse.py` existente foi escrito contra o pacote de fevereiro e **precisa aceitar** o CNPJ alfanumérico (tipo de inscrição `2` com letras, chave e identificadores com letras) e a série como o pacote novo a define. Tarefa nova no grupo 4.
2. A DPS não pode ser montada contra "o XSD" sem dizer qual: o leiaute alvo passa a ser um **parâmetro explícito** (`versao` + pacote), com a decisão de qual vale em produção registrada aqui quando o portal a resolver. Enquanto isso, os testes de conformidade rodam contra os dois pacotes.
3. `finNFSe` e o grupo de ajuste da base de cálculo mudam o que o serviço de saúde precisa informar; a leitura da Nota Técnica nº 009 vira pré-requisito da tarefa 4.1.
4. A tarefa 1.1 conclui aqui; as tarefas 1.2 e 1.7 permanecem abertas por falta de fonte oficial.
