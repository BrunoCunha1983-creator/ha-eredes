# E-REDES + comparação BC EasyHAN — 1.1.0

Correção preparada em **30 de dezembro de 2026** a partir do repositório
`BrunoCunha1983-creator/ha-eredes`, revisão
`9cbdd5d100fa6375d48038980153d019b9ee6e33` (versão 1.0.0).

## O que muda

- O consumo pedido à API continua a ser o de **ontem**: chama-se agora
  `yesterday_kwh`, com início/fim do período e data de referência explícitos.
  Não é apresentado como consumo de hoje.
- `last_interval_average_power_w` é uma **média histórica de 15 minutos**
  (`kWh × 4 × 1000`), nunca potência instantânea. Para potência real usa o
  sensor W/kW original do EasyHAN.
- `reading_timestamp` verifica a chave real `power` e aparece no sensor certo.
- Os identificadores únicos `<CPE>_energy` e `<CPE>_power` são preservados:
  entidades existentes continuam ligadas às mesmas entradas do registo.
  Nomes definidos manualmente pelo utilizador podem continuar antigos.
- Dados inexistentes ficam indisponíveis; leituras reais de zero continuam zero.
  Períodos parciais são mostrados com `complete: false` e não originam comparação.
- Comparação opcional, por CPE, com um **utility_meter diário** alimentado pelo
  BC EasyHAN. Entidade e tolerâncias configuráveis na interface.
- Datas com UTC/offset preservadas; seleção local do dia e cobertura de 92/96/100
  intervalos nos dias de mudança de hora; duplicados não somados.
- Histórico externo numa série `eredes:<cpe_em_minúsculas>_energy`, com horas nas
  datas reais, soma incremental e atualização de seis em seis horas.
- Diagnósticos deixam de expor `session_cookie` e CPE.

Mantidos: configuração pela interface, cookie completo, renovação de PHPSESSID
recebido da API, reautenticação, reconfiguração, prevenção de CPE duplicado,
consulta horária, informação do dispositivo, tradução portuguesa, diagnósticos
redigidos e importação de até 365 dias. O guia original está preservado em
[docs/README_ORIGINAL.md](docs/README_ORIGINAL.md); as regras desta versão prevalecem.

## Instalar / atualizar

Ambiente automatizado validado: **Home Assistant Core 2026.2.3**, Python 3.13.11.
Metadados HACS: Home Assistant mínimo 2026.2.0. Outras versões não foram executadas
neste trabalho; não há garantia de compatibilidade com versões antigas.

1. Faz um backup do Home Assistant, incluindo a base de dados do recorder e a
   pasta `custom_components/eredes` atual.
2. Extrai o ZIP no computador. Copia a pasta **`custom_components/eredes`** para
   **`/config/custom_components/eredes`**, substituindo os ficheiros anteriores.
   Não criar `/config/custom_components/eredes/eredes`.
3. Reinicia o Home Assistant. Não apagues a integração existente nem a voltes a
   criar: as credenciais e o CPE existentes são reutilizados.
4. Abre **Definições → Dispositivos e serviços → E-REDES → Configurar**.
5. Configura a comparação e a fonte de Energia conforme abaixo.
6. Adiciona o cartão de `examples/lovelace_eredes_easyhan.yaml` num cartão Manual.
   Substitui apenas `SUBSTITUIR_PELO_TEU_CPE`. O cartão descobre as entidades pelo
   atributo CPE, sem depender de nomes traduzidos ou de entity IDs renomeados.

O ZIP não contém credenciais nem modifica automaticamente a instalação. A versão
só aparecerá como atualização automática no HACS depois de ser publicada no
repositório/release adequado.

## Configurar o BC EasyHAN

1. Identifica o sensor de **energia ativa importada acumulada A+**, em Wh/kWh.
   Não usar potência W/kW, exportação A-, consumo líquido ou a soma do total com
   as tarifas, porque isso não representa a mesma medição da E-REDES.
2. Usa um helper **Contador de consumo / Utility Meter**, ciclo **diário**, sem
   tarifas e sem desvio da meia-noite. O fuso do Home Assistant deve coincidir
   com o fuso escolhido nas opções E-REDES.
3. Se já existe um helper equivalente, reutiliza-o. Caso contrário, o exemplo
   `examples/utility_meter_easyhan.yaml` mostra a configuração YAML. O sensor de
   origem é um marcador a substituir, não uma entidade inventada para a tua casa.
4. Espera que o helper observe um dia inteiro: se foi criado a meio do dia, a
   primeira parcela fechada é incompleta. Usa a comparação a partir da **segunda
   meia-noite** após a criação. Evita resets manuais e calibrações durante o dia.
5. Nas opções E-REDES, ativa a comparação e seleciona o **helper diário**.
   Para uma instalação com EasyHAN como fonte principal, seleciona `easyhan`
   como fonte do painel Energia.

A integração lê `last_period` (dia anterior), `last_reset` e `next_reset`.
Confirma que os limites são a meia-noite de hoje e amanhã, com tolerância de
60 segundos para execução do reset. Rejeita helpers pausados e com tarifas.
Unidades aceites: Wh, kWh e MWh. Não integra potência nem acumula cópias do consumo.

A validação dos limites **não consegue provar que o EasyHAN esteve ligado todo o
dia** ou que o helper nunca foi calibrado. Interrupções no contador de origem,
reinícios a meio do dia ou perdas de dados devem ser investigados no EasyHAN.

### Resultado e tolerâncias

`diferença = EasyHAN de ontem − E-REDES de ontem`.

`diferença % = diferença / E-REDES × 100`.

Por omissão, só há `divergence` quando a diferença absoluta ultrapassa **0,5 kWh
E 5%**. Ambos os limites são configuráveis. Se E-REDES = 0, a percentagem é
indefinida e fica indisponível; a divergência usa apenas o limite absoluto.

| Estado | Significado |
|---|---|
| `ok` | Dentro das tolerâncias configuradas |
| `divergence` | Diferença superior aos limites |
| `eredes_incomplete` | Ainda faltam intervalos E-REDES; sem cálculo da diferença |
| `eredes_stale` | O período E-REDES não corresponde a ontem, ou a consulta falhou |
| `easyhan_unavailable` | Helper ausente, unknown ou unavailable |
| `period_mismatch` | Datas/reset/ciclo do helper não correspondem |
| `invalid_meter` | Helper pausado, sem estado collecting, ou com tarifas |
| `invalid_unit` / `invalid_value` | Unidade ou valor não utilizável |
| `disabled` | Comparação desativada |

As alterações do helper atualizam a comparação imediatamente, sem aumentar a
frequência de pedidos à E-REDES. Alterações das opções recarregam a integração.

## Evitar consumos duplicados no painel Energia

**Escolhe apenas uma fonte de importação para o mesmo contador.**

| Fonte selecionada nas opções | O que faz a integração | O que selecionar em Energia |
|---|---|---|
| `easyhan` | Mantém consulta E-REDES e comparação; suspende novas importações históricas externas E-REDES | Sensor original de energia acumulada A+ do EasyHAN |
| `eredes` | Importa histórico externo E-REDES, sem somar EasyHAN | Série externa E-REDES Energy, identificada por `eredes:<cpe>_energy` |

A opção **não reconfigura o painel Energia**, não apaga estatísticas anteriores e
não funde fontes. Remove manualmente as fontes alternativas da configuração do
painel para o mesmo contador. Não adicionar simultaneamente o sensor acumulado
EasyHAN e o seu helper diário: ambos representam a mesma energia.

Os sensores de ontem, potência histórica e comparação não têm `state_class`:
servem para visualização, automações e diagnóstico. Não produzem novas somas
cumulativas. O histórico oficial é escrito exclusivamente com a API de estatísticas
externas, com a sua data original, sob o domínio `eredes:`.

### Migração do histórico da versão 1.0.0

A versão antiga tentava importar estatísticas externas para um identificador
`sensor.e_redes_meter_..._daily_energy` e expunha o valor de ontem como total de
hoje. Essa combinação não é mantida: seria preservar a inconsistência.

- O sensor existente conserva o unique ID e os dados históricos existentes.
- Nenhuma estatística antiga é eliminada ou corrigida retroativamente.
- Se usavas o sensor diário antigo em Energia, retira-o das fontes desse painel
  e escolhe **uma** das fontes indicadas na tabela.
- Em **Ferramentas de programador → Estatísticas**, revê eventuais avisos do
  sensor antigo após a remoção de `state_class`. Não apagues histórico sem backup.
- Ao escolher uma fonte diferente, a cobertura das datas no painel pode mudar.
  O restauro do backup é a recuperação mais simples se precisares de reverter.

## Datas e convenção dos intervalos

O valor padrão `interval_timestamp: end` considera o timestamp como o **fim**
dos 15 minutos. Exemplo: `00:15` representa `00:00–00:15`; `00:00` do dia seguinte
fecha o último intervalo do dia anterior. O modo `start` está disponível se a
resposta da tua conta identificar o início do intervalo.

Esta convenção baseia-se no exemplo de resposta presente no código original;
**não foi confirmada com uma resposta real da tua conta**. Confirma-a com os
registos do Balcão Digital. O atributo `reading_timestamp` mantém o instante
recebido; `interval_start`/`interval_end` mostram a interpretação.

Timestamps com `Z` ou offset são convertidos em instantes UTC. Timestamps sem
fuso seguem explicitamente a convenção UTC do cliente original. Pedidos à API
mantêm o formato local sem offset utilizado pelo endpoint. O fuso do contador é
configurável (predefinição `Europe/Lisbon`; Açores: `Atlantic/Azores`).

## Histórico: integridade e limites

- Importação inicial de até 365 dias, em pedidos de no máximo 31 dias.
- Depois, retoma na hora seguinte à última estatística gravada, preservando a
  soma anterior. Recarregar a integração não volta a somar horas já importadas.
- Só são importadas horas com quatro intervalos válidos. Duplicados iguais são
  contados uma vez; duplicados contraditórios são excluídos.
- Na importação inicial, períodos anteriores à primeira hora completa são
  ignorados. Após o início da série, a primeira lacuna interrompe a importação;
  é novamente tentada no próximo ciclo. Isto pode atrasar todo o histórico a
  jusante de uma lacuna persistente; consulta os logs.
- Uma falha de rede num lote aborta o lote completo; não salta datas.
- Correções posteriores da E-REDES a horas **já importadas** não são reconciliadas
  automaticamente nesta versão. Exigem reconstrução explícita da série após
  backup; a atualização não apaga nem reescreve essas horas silenciosamente.
- Mudar fuso/convenção depois de teres importado histórico só afeta novos pedidos.
  Confirma estes parâmetros antes da primeira importação; um histórico importado
  com parâmetros errados exige uma migração separada.

## Validação

Consultar [docs/VALIDACAO_PT.md](docs/VALIDACAO_PT.md) para resultados e limites.
Os testes incluídos executam código real da integração e do Home Assistant,
com transporte E-REDES e estados EasyHAN simulados. Um teste usa o recorder real
com SQLite em memória. **Não são testes reais na instalação do utilizador.**

```sh
python3.13 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
.venv/bin/ruff check custom_components tests
.venv/bin/ruff format --check custom_components tests
.venv/bin/mypy custom_components/eredes --strict
```

Referências oficiais: [sensores e state_class](https://www.home-assistant.io/integrations/sensor/),
[utility_meter](https://www.home-assistant.io/integrations/utility_meter/),
[opções de integrações](https://developers.home-assistant.io/docs/config_entries_options_flow_handler/).
