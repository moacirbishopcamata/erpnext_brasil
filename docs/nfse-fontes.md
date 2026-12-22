# NFS-e nacional — fontes lidas e o que elas dizem

Levantamento de **2026-10-26** para a change `nfse-e-modais-de-transporte` (tarefa 1.1). Cada arquivo foi baixado de `gov.br/nfse` para um diretório novo e vazio, fora do repositório, e o ZIP foi extraído recusando caminho suspeito. O texto lido é o do disco, não resumo de busca.

## Dois pacotes de esquemas, e eles não são o mesmo leiaute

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

**Não está resolvido qual dos dois vale em produção hoje.** A notícia do portal (`gov.br/nfse/pt-br/noticias/plataforma-nfs-e-disponibiliza-novas-evolucoes-em-producao-restrita-e-divulga-cronograma-de-implantacao`) diz que o CNPJ alfanumérico foi para a Produção Restrita em 2026-07-27 e entraria em Produção em 2026-08-10, mas a página da documentação atual continua listando o pacote de fevereiro (numérico), atualizada em 2026-08-15. Uma de duas: a documentação atual ficou desatualizada, ou a promoção do leiaute novo não ocorreu como previsto. **O código não deve assumir um dos dois sem a decisão registrada** (ver "Consequências para a change").

## Arquivos baixados

Documentação atual (`https://www.gov.br/nfse/pt-br/biblioteca/documentacao-tecnica/documentacao-atual/`), 2026-10-26:

| Arquivo | Versão / data | SHA-256 |
|---|---|---|
| `manual-contribuintes-emissor-publico-api-sistema-nacional-nfs-e-v1-2-out2025.pdf` | manual da API v1.2, out/2025 | `ac2f36e34ff565cc36d67c5d67415c33cc09f27b2dea006e8da9bcd2ddce5581` |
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

Notas Técnicas do CGNFS-e citadas pelo portal e **ainda não lidas**: nº 008 (DANFSe, v1.02, 2026-07-14), nº 009 v1.01 (2026-10-01, leiaute do IBS/CBS) e nº 010 (NFS-e Via). A nota técnica nº 009 é posterior ao pacote de fevereiro e é a candidata a explicar a reestruturação do grupo de IBS/CBS.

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

- **Resolução CGSN nº 191/2026** (obrigatoriedade do padrão nacional para ME e EPP do Simples a partir de 2026-11-01): o texto oficial **não foi localizado** nesta rodada; a informação vem de fontes secundárias concordantes (Fenacon, CRC-SP, CRC-MA, Legisweb, COAD, Senior), que divergem na data de assinatura (4 ou 10 de agosto de 2026). Revoga a Resolução CGSN nº 189/2026 (que previa 2026-09-01). Os campos de IBS e CBS só produzem efeito para o Simples a partir de 2027-01-01 (mesma fonte). Tarefa 1.2 continua aberta.
- **Porto Velho**: a prefeitura informa, segundo reproduções em sites de terceiros, que mantém emissor próprio e que a documentação do layout de integração por web service fica no Portal da NFS-e do município, **atrás de login de contribuinte** (menu "Layout de integração Web Service"). Sem login, o documento **não foi obtido**; o caminho municipal fica bloqueado, como previsto na tarefa 1.3. Suporte indicado: Secretaria Executiva da Receita Municipal.
- **Produção Restrita**: o emissor web é `https://www.producaorestrita.nfse.gov.br/EmissorNacional/Login`; notas de teste saem com `tpAmb = 2` e a expressão "NFS-e SEM VALIDADE JURÍDICA" no DANFSe (fonte secundária). A URL da API de Produção Restrita, a exigência de e-CNPJ e o **credenciamento municipal** (um relato de fórum diz que o ambiente rejeita nota de teste quando a prefeitura não credenciou o contribuinte) não foram confirmados em fonte oficial.
- **Datas de promoção** do CNPJ alfanumérico e do leiaute de IBS/CBS (acima).

## Consequências para a change `nfse-e-modais-de-transporte`

1. O `identificador_nfse.py` existente foi escrito contra o pacote de fevereiro e **precisa aceitar** o CNPJ alfanumérico (tipo de inscrição `2` com letras, chave e identificadores com letras) e a série como o pacote novo a define. Tarefa nova no grupo 4.
2. A DPS não pode ser montada contra "o XSD" sem dizer qual: o leiaute alvo passa a ser um **parâmetro explícito** (`versao` + pacote), com a decisão de qual vale em produção registrada aqui quando o portal a resolver. Enquanto isso, os testes de conformidade rodam contra os dois pacotes.
3. `finNFSe` e o grupo de ajuste da base de cálculo mudam o que o serviço de saúde precisa informar; a leitura da Nota Técnica nº 009 vira pré-requisito da tarefa 4.1.
4. A tarefa 1.1 conclui aqui; as tarefas 1.2 e 1.7 permanecem abertas por falta de fonte oficial.
