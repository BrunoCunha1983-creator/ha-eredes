# Validação — E-REDES 1.1.0

Data do trabalho: 30-12-2026. Base: `9cbdd5d100fa6375d48038980153d019b9ee6e33`.

## Resultados executados

| Nível | Verificação | Resultado |
|---|---|---|
| Estático | Compilação Python (`compileall`) | Passou |
| Estático | Ruff, regras do projeto | Passou |
| Estático | Formatação Ruff | Passou |
| Estático | mypy `--strict`, 13 ficheiros da integração | Passou |
| Estático | `git diff --check` | Passou |
| Automatizado funcional | pytest, 62 casos | **62 passaram** |
| Automatizado funcional | Carregamento real de plataforma HA, eventos de estados, opções/reload/unload | Passou com API e EasyHAN simulados |
| Automatizado funcional | Recorder real do HA + SQLite em memória, escrita/leitura e repetição do importador | Passou; soma inalterada na segunda execução |
| Automatizado funcional | Cartão YAML renderizado no motor de templates HA | Passou para entidades presentes e ausentes |
| Instalação real do utilizador | API E-REDES autenticada, EasyHAN físico, frontend Lovelace, painel Energia | **Não executado** |

Ambiente: Python **3.13.11**, Home Assistant Core **2026.2.3**, plugin de testes
`pytest-homeassistant-custom-component==0.13.316`, pytest 9.0.0, Ruff 0.17.8,
mypy 2.5.0. A saída da execução está em `TEST_RESULTS.txt`.

## Cobertura funcional dos casos

- Os 11 testes originais de modelos e configuração foram preservados e passam.
- Datas de ontem, energia zero versus ausente, cobertura parcial e potência
  histórica, incluindo unique IDs preservados e `reading_timestamp` em `power`.
- Erros de autenticação/conectividade e conservação de opções na reautenticação.
- UTC, offsets, limites à meia-noite, horas repetidas e dias de 23/24/25 horas.
- Duplicados iguais, duplicados contraditórios e leituras não finitas/negativas.
- API A+ apenas; conversão Wh/kWh e rejeição de unidades incorretas.
- Diferenças assinadas, tolerâncias combinadas, zero no denominador, origem
  indisponível, helper pausado/com tarifas, datas incorretas e E-REDES incompleta.
- Importação histórica em namespace externo, preservação da soma e retomada sem
  duplicação; lacunas não são preenchidas artificialmente com zero.
- Modo EasyHAN não executa importação E-REDES.
- Eventos locais do EasyHAN não aumentam o número de pedidos à API.
- Recarregar opções muda o comportamento; descarregar remove listeners e timers.
- Agendamento histórico aos seis horas e cancelamento após unload.
- Cookie e CPE ocultados nos diagnósticos.

## O que falta confirmar na instalação real

1. Instalar após backup e confirmar carregamento sem erros nos logs.
2. Verificar na API/Balcão Digital se o timestamp identifica o início ou o fim
   dos 15 minutos. Padrão `end`, configurável. Confirmar também UTC/offset.
3. Verificar que o endpoint devolve o último intervalo à meia-noite no pedido
   de ontem. Se não o devolver, a cobertura permanece incompleta e não há
   comparação; é necessário analisar uma resposta real antes de ajustar o pedido.
4. Comparar um dia E-REDES completo com o total do Balcão Digital.
5. Confirmar que o helper EasyHAN mede energia importada A+ durante um dia inteiro,
   no mesmo fuso e sem reset manual; não usar o primeiro dia parcial do helper.
6. Verificar estado e diferenças no cartão Lovelace e os limites de tolerância.
7. Em Energia, manter uma única fonte para o mesmo contador. A integração não
   altera automaticamente essa configuração nem apaga estatísticas anteriores.
8. Confirmar comportamento após reinício, expiração real da sessão e falha real
   do EasyHAN. Os testes automatizados simulam esses dados; não substituem esta
   confirmação com os dispositivos e a conta do utilizador.

O importador é incremental e não revê horas já importadas. Lacunas persistentes
interrompem a continuação da série até serem preenchidas. Ver README para migração,
recuperação e limites do histórico. Nenhuma operação foi feita no Home Assistant
ou no BC EasyHAN do utilizador.
