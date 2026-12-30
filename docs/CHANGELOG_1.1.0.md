# 1.1.0 — 30-12-2026

- Corrige a atribuição de consumo de ontem a `today_kwh` e de uma média histórica
  a `current_power_w`, substituindo esses campos internos por nomes precisos.
- Corrige a condição de `reading_timestamp`: `power`.
- Mantém os unique IDs das duas entidades anteriores; acrescenta datas,
  cobertura e informação explícita de que a potência é histórica.
- Acrescenta opções e sensores de comparação BC EasyHAN (helper diário,
  tolerâncias absoluta/relativa, estado explicativo), sem somar fontes.
- Separa sensores de visualização das estatísticas externas de Energia.
- Corrige timezone, deduplicação, retomada das estatísticas e cancelamento de tarefas.
- Acrescenta escolha de fonte Energia; em modo EasyHAN, só a importação histórica
  externa E-REDES é suspensa, mantendo consulta e comparação.
- Mantém configuração, reautenticação, reconfiguração, cookie refresh, diagnósticos,
  consulta horária e capacidade histórica; oculta cookie e CPE nos diagnósticos.
- Inclui cartão Lovelace nativo, exemplo utility_meter, guia de migração e testes.
- Resultado: 62 testes passaram em HA 2026.2.3 com fontes simuladas; recorder real
  em SQLite de teste. Sem validação na instalação real do utilizador.
