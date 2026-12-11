# 05 — Roadmap

Objetivo: **primeiro jogável em 20 km de estrada real, em Android médio, a 30 fps**, sem quebra de continuidade.

Premissa de equipe: 2–3 devs (um de pipeline, um de Unity, um de ferramentas/arte técnica). Um artista de kit modular em meio período. Sem editora.

## Fase 0 — Pesquisa e protótipo (concluída)

| Entregável | Estado |
|---|---|
| Dissecação do BeamNG.Earth | ✅ `01-beamng-earth.md` |
| Dissecação do APK do TOE3 | ✅ `02-toe3.md` |
| Arquitetura mobile e orçamentos | ✅ `03-viabilidade-mobile.md` |
| Prior art | ✅ `04-prior-art.md` |
| Gerador de tile funcional | ✅ `prototype/tilegen.py` |

Critério de saída: GLB válido com terreno + estradas + placas de uma área real. **Atingido** (Innsbruck, 1.500 m, 3,22 MB).

## Fase 1 — Pipeline de produção (4–6 semanas)

| Semana | Entrega |
|---|---|
| 1 | Formato binário do tile (`.toe1`) + escritor/leitor em Python e C# |
| 2 | Geração em lote por tile, paralela, determinística, com hash |
| 3 | Overture como fonte principal (estradas + edifícios), OSM como fallback |
| 4 | Junções de estrada: encontros, zebras, faixas, sentidos |
| 5 | Placas e semáforos por regra (posição, rotação, tipo) |
| 6 | Empacotador de CDN + índice + versionamento |

Critério de saída: gerar 100 tiles de uma região real em <10 min, com junções corretas e hash estável entre execuções.

## Fase 2 — Streaming no Unity (6–8 semanas)

| Semana | Entrega |
|---|---|
| 1–2 | `GeoCoord`, `TileKey`, `OriginRebase` com testes unitários |
| 3–4 | `TileDownloader` + cache LRU em disco + retry/telemetria |
| 5–6 | `TerrainMeshBuilder` + `RoadMeshBuilder` no cliente, com LOD |
| 7 | Anéis 0/1/2 e priorização por direção do veículo |
| 8 | Teste de estrada longa: 100 km sem vazamento de memória |

Critério de saída: percorrer 100 km em modo debug com memória estável (<700 MB) e sem frame acima de 50 ms.

## Fase 3 — Veículo e física (6–8 semanas)

| Semana | Entrega |
|---|---|
| 1–2 | Caminhão com suspensão por raycast, câmbio, freio, direção |
| 3–4 | Reboque articulado e física de carga |
| 5 | Colisão seletiva: terreno + estrada + obstáculos grandes |
| 6 | Cabine: câmera interna, espelhos, HUD |
| 7–8 | Ajuste de sensação (mola, amortecedor, atrito) em estrada real |

Critério de saída: dirigir 20 km com reboque sem o veículo atravessar o chão ou tremer em tile novo.

## Fase 4 — Mundo e conteúdo (8–12 semanas)

| Semana | Entrega |
|---|---|
| 1–3 | Kit modular de edifícios (silhueta + fachada em atlas) |
| 4–5 | Preenchimento de quarteirão a partir de footprints |
| 6–7 | Vegetação e cercas por cobertura do solo |
| 8–9 | Tráfego sobre waypoints (não sobre malha) |
| 10 | Missões: origem/destino reais, cálculo por estrada |
| 11–12 | Clima e hora do dia; iluminação barata |

Critério de saída: uma cidade real (ex.: Innsbruck) reconhecível, com tráfego e uma entrega completa.

## Fase 5 — Otimização e loja (6–8 semanas)

| Semana | Entrega |
|---|---|
| 1–2 | Perfil de GPU/CPU em 5 aparelhos (low, mid, high) |
| 3 | ASTC, atlas, GPU instancing, SRP batcher |
| 4 | Orçamento térmico: cap de fps adaptativo, resolução dinâmica |
| 5 | Download inicial <100 MB, primeira partida em <3 s |
| 6 | Licenças, atribuições, política de privacidade |
| 7–8 | Beta fechado, telemetria, correções |

Critério de saída: 30 fps estáveis em aparelho de 2021, instalação <100 MB, nota de beta >4,0.

## Estimativa total

**~9 meses** até o primeiro jogável comercializável, com a equipe acima. Só o núcleo técnico (fases 1–3): **4–5 meses**.

## Riscos

| Risco | Impacto | Mitigação |
|---|---|---|
| Licença ODbL do OSM | alto | Overture como fonte principal; OSM só onde necessário |
| Custo de conteúdo de edifícios | alto | kit modular + silhueta; não modelar prédio único |
| Aparelho fraco | médio | anel 0 de 1 km, LOD agressivo, cap de 30 fps |
| Junções de estrada | médio | tratar como malha própria, não como encontro de ribbons |
| Deriva de precisão | médio | rebase a cada 4 km, testes com 500 km |
| Tráfego preso à malha | médio | waypoints desde o dia 1 |
| Download inicial | baixo | tile inicial + cidade de tutorial pré-instalada |

## Próximo passo concreto

1. Portar `prototype/tilegen.py` para o formato `.toe1` com junções.
2. Subir 100 tiles de Innsbruck num bucket.
3. Viewer Unity com `TileStreamer` + `OriginRebase` e um cubo dirigível.
4. Medir em aparelho real: memória, fps, tempo de download.

Se o passo 4 fechar em 30 fps e 200 MB, o resto é produção.
