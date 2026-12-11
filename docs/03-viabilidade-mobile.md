# 03 — Viabilidade no mobile: arquitetura, orçamentos e limites

Premissa: **jogo novo**, não mod. Um caminhão mobile com Terra 1:1 em streaming, rodando em Android médio (Snapdragon 6xx/7xx, 4–6 GB RAM) a 30–60 fps.

## Restrições reais de um celular

| Recurso | Orçamento prático | Consequência de projeto |
|---|---|---|
| RAM do app | 1,5–2,5 GB | nada de tiles de 100 MB; cache em disco, não em memória |
| VRAM | 500 MB–1,5 GB compartilhada | texturas comprimidas (ASTC), atlas, mips |
| Armazenamento | 2–4 GB instalados | dados por download, com cache limitado e limpeza |
| Banda | 4G ~5–20 Mbit/s | streaming tem que caber em <1 Mbit/s médio |
| Bateria/térmica | 3–6 W sustentados | 30 fps cap, sombras curtas, sem pós-processamento caro |
| Draw calls | 100–200 por frame | estradas e terreno mesclados por tile; props instanciados |
| Precisão | float32 no GPU/transform | origem flutuante obrigatória acima de ~5 km |
| Tempo de carregamento | <3 s até jogar | tile inicial pequeno, resto em background |

O TOE3 já prova que **escala 1:1 cabe em mobile** — o que não cabe é o pipeline do BeamNG.Earth, feito para um PC com servidor local.

## Decisão de arquitetura: tiles pré-assados em CDN

Três opções foram avaliadas:

| Opção | Como funciona | Veredito |
|---|---|---|
| **A. Pré-assar tudo** | gerador offline produz tiles; jogo baixa do CDN | **recomendada** |
| B. Gerar no aparelho | cliente baixa DEM/OSM e monta malha | CPU, rede e licenças demais; inviável em aparelho fraco |
| C. Híbrido | tiles prontos + vetores para detalhe local | complexidade alta; fase 2, se necessário |

**A** é a única que dá resultado previsível: o trabalho pesado (geodésia, recorte de DEM, junção de estradas, geração de colisão) acontece uma vez, fora do aparelho. O celular só baixa, monta e mostra. É o mesmo princípio do BeamNG.Earth — cliente burro, servidor esperto — só que o "servidor" é um bucket.

## Especificação do tile

Tile quadrado de **1.024 m × 1.024 m**, alinhado à grade global (sem sobreposição, sem costura).

| Camada | Especificação | Tamanho |
|---|---|---|
| Heightmap | 257 × 257 amostras (4 m), uint16 | 132 KB |
| Malha visual do terreno | 129 × 129 vértices (~16,4 mil tris) | ~600 KB |
| Estradas | ribbon de 8 em 8 m, ~10 mil tris, mesclado | ~400 KB |
| Placas/semáforos | quads + poste, instanciados | 50–100 itens |
| Imagem aérea | 512 × 512 (2 m/px), ASTC | ~200 KB |
| Props | 20–40 instâncias de kit modular | ~100 KB |
| **Total bruto** | | **~1,4 MB** |
| **Comprimido (gzip/brotli)** | | **~450 KB** |

Um tile de 1 km é pequeno o bastante para baixar em segundos e grande o bastante para conter uma cidade pequena inteira.

## Anéis de streaming

```
anel 0  (1 tile de raio)  9 tiles × 1 km   detalhe total
anel 1  (2 tiles de raio) 16 tiles × 2 km  geometria 1/8, sem props
anel 2  (horizonte)       malha de 64 km²  DEM 8×8, textura de satélite
```

- **Anel 0** sempre carregado. Ao cruzar a borda de um tile, baixa a faixa nova (3 tiles) e libera a antiga.
- **Anel 1** é assíncrono, prioridade baixa, nunca bloqueia o frame.
- **Anel 2** é uma única malha por região, gerada de DEM grosseiro, com neblina para esconder a transição.

Com 100 km/h, o jogador cruza um tile a cada **36 s**. Baixar 450 KB nesse intervalo significa **~100 kbit/s** médios — folgado em 4G e até em 3G.

## Orçamento de memória

| Item | Estimativa |
|---|---|
| 9 tiles detalhados (GPU) | ~25 MB |
| 16 tiles de anel 1 | ~8 MB |
| Horizonte | ~4 MB |
| Texturas (ASTC, com mips) | ~40 MB |
| Veículo, cabine, UI, som | ~150 MB |
| Runtime Unity + buffers | ~300 MB |
| **Total** | **~550 MB** |

Cabe em aparelho de 3 GB. O teto de cache em disco: **1 GB**, LRU, limpeza ao sair.

## Precisão de coordenadas

Mesmo problema do BeamNG.Earth, mesma solução:

- O mundo é guardado em **graus (double)** por tile; o gerador converte para metros num frame ENU local por tile.
- O jogador tem posição **double** (lat/lon + altitude).
- A renderização usa **float relativo à origem flutuante**.
- Rebase quando o deslocamento passa de **4 km** — não 10 km como no PC, porque float32 em mobile com shaders half pode perder precisão antes.
- Custo do rebase: recalcular posição local de ~25 objetos e do veículo. **<1 ms**, sem engasgo visível, se feito em frame de estrada reta.

Nunca posicione objetos do mundo diretamente em coordenadas UTM/EPSG absolutas em `Transform`. O `Transform` do Unity é float32; a 500 km da origem, a resolução já é centimétrica e piora.

## Física

O erro clássico é colidir tudo. O orçamento do BeamNG.Earth (~0,31 ms/1k tris) não se traduz direto, mas a lição sim: **colisão é o item mais caro**.

- Terreno: mesh collider de 129² por tile, **sem** detalhe de pedra/vegetação.
- Estrada: a própria ribbon, com espessura zero e `MeshCollider` contínuo; o veículo nunca sai dela em velocidade.
- Props: **sem colisão**, exceto obstáculos grandes marcados no dado (muros, pontes).
- Veículo: raycast de suspensão em 4–8 pontos, não wheel collider do Unity (caro e instável em mobile).

## Componentes a implementar no Unity (C#)

| Componente | Responsabilidade |
|---|---|
| `GeoCoord` | conversão WGS84 ↔ ECEF ↔ ENU, em double |
| `TileKey` | índice global do tile a partir de lat/lon e zoom |
| `TileStreamer` | decide quais tiles existem por anel, agenda carga/descarga |
| `TileDownloader` | HTTP com cache em disco, hash, retry, prioridade |
| `TileDecoder` | lê o formato do tile (heightmap, malhas, instâncias) |
| `TerrainMeshBuilder` | heightmap → malha + normais + UV |
| `RoadMeshBuilder` | polilinhas → ribbon com junções e zebras |
| `PropPlacer` | instancia placas, postes, semáforos por regra |
| `OriginRebase` | desloca o mundo quando o jogador se afasta |
| `TrafficSpline` | tráfego sobre waypoints do OSM, não sobre malha |
| `TileCache` | LRU em disco com limite e versionamento |

Nada disso existe no TOE3 e nada disso vem pronto do BeamNG.Earth — mas o desenho de cada um está descrito lá, com números.

## Formato do tile

Recomendação: **binário próprio, versionado**, não GLB em produção.

```
magic "TOE1" | versão u16 | tile_x i32 | tile_y i32 | zoom u8
heightmap: 257*257 uint16 (metros * 8, offset -1000)
malha terreno: vértices float16 quantizados + índices u16/u32
estradas: vértices + índices + material id
instâncias: posição (float16 local), rotação u16, tipo u16
imagem: ASTC blob opcional, 512²
```

GLB serve para inspeção e para o protótipo deste repositório; em produção, um formato próprio corta 40–60% do tamanho e evita parser genérico no aparelho.

## Pipeline de geração

```
DEM (Terrarium/Copernicus) ──┐
OSM/Overture (estradas)  ────┼──> gerador offline (por tile) ──> CDN
imagem aérea ────────────────┘         │
                                       ├─ heightmap
                                       ├─ malha de terreno
                                       ├─ ribbon de estradas
                                       ├─ instâncias de placas
                                       └─ colisão pré-cozida
```

- **Determinístico**: mesmo tile + mesma versão de dados = mesmo byte. Permite cache por hash e atualização incremental.
- **Paralelo**: um tile é independente; gera em N processos.
- **Versionado**: `v3/tiles/14/8632/5687.bin`; o cliente pede a versão que conhece, o CDN serve imutável.
- **Sob demanda**: não é preciso pré-assar o planeta. Gera a região do jogador, guarda em cache no CDN; o resto fica em fila.

## Custos de operação (ordem de grandeza)

| Item | Números |
|---|---|
| Tile comprimido | ~450 KB |
| Europa inteira em 1 km (terra) | ~10,5 M tiles ≈ 4,7 TB |
| Só corredores rodoviários (raio 5 km) | ~800 GB |
| CDN (R2/Bunny, egress barato) | dezenas de dólares/mês para 800 GB |
| Geração | 1 tile ≈ 0,2–1 s de CPU; 800 GB ≈ algumas horas em paralelo |

Não é um projeto de "baixar o planeta": é um projeto de gerar **o corredor por onde o jogador dirige**, com cache agressivo.

## Licenciamento — o ponto que decide o produto

Estradas do OSM são **ODbL 1.0**: se os tiles forem um banco de dados derivado distribuído, ele precisa ser oferecido sob ODbL (atribuição + share-alike). Para um jogo comercial isso é administrável — muitas empresas fazem — mas exige política clara.

Alternativa permissiva: **Overture Maps** (CDLA-Permissive 2.0), que permite uso proprietário, com atribuição. Para um produto fechado, é o caminho mais simples.

DEM: Terrarium/Mapzen exige a lista de atribuições por país; Copernicus GLO-30 é gratuito com atribuição. Imagem: Sentinel-2 é livre para uso comercial; ortos nacionais variam.

Detalhe completo em `06-dados-e-licencas.md`.

## Veredito

| Pergunta | Resposta |
|---|---|
| Dá para colocar mapa real no TOE3? | **Não**, sem acesso ao código e pipeline da Wanda |
| Dá para fazer um jogo mobile com Terra 1:1? | **Sim**, com tiles pré-assados e streaming |
| Dá para rodar em aparelho médio? | **Sim**, ~550 MB de RAM e ~100 kbit/s de banda média |
| Dá para cobrir o planeta? | Sob demanda, por corredor; pré-assar tudo é inviável |
| Qual o maior risco? | Licença de dados e custo de conteúdo (edifícios, texturas, tráfego) |
| Qual o maior ganho? | Estrada real + placas reais + geografia real já resolvem 70% da imersão |
