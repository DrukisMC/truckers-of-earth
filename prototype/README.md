# Protótipo — `tilegen.py`

Gerador de tile 1:1 real: **DEM + estradas OSM + placas → GLB + SVG**.

Sem dependências. Só Python 3.11+ e rede. Sem numpy, sem PIL, sem GDAL.

## Uso

```bash
# Innsbruck, 1,5 km, com preview SVG
python3 tilegen.py --lat 47.2692 --lon 11.4041 --size 1500 --grid 97 --out innsbruck.glb --svg innsbruck.svg

# São Paulo, 3 km, DEM z14
python3 tilegen.py --lat -23.60 --lon -46.70 --size 3000 --grid 129 --z 14 --out sp.glb

# só terreno, sem rede para OSM
python3 tilegen.py --lat 46.0 --lon 8.0 --roads off --out alps.glb
```

| Opção | Padrão | Significado |
|---|---|---|
| `--lat`, `--lon` | obrigatório | centro do tile |
| `--size` | 2000 | lado do tile, em metros |
| `--grid` | 129 | vértices por lado do terreno |
| `--z` | 14 | zoom do DEM (14 ≈ 9,5 m/px no equador) |
| `--roads` | on | liga/desliga OSM |
| `--out` | tile.glb | saída GLB |
| `--svg` | — | preview 2D opcional |

## Etapas

1. **DEM** — baixa tiles Terrarium (`elevation-tiles-prod`), decodifica PNG com filtros 0–4 na mão, converte `R*256 + G + B/256 - 32768` em metros, amostra com interpolação bilinear.
2. **Projeção** — frame ENU equirretangular local (`LocalFrame`), válido para ~10 km. É o mesmo princípio do BeamNG.Earth, simplificado para protótipo.
3. **OSM** — tenta Overpass (3 espelhos); se todos falharem, cai para `api.openstreetmap.org/api/0.6/map`, subdividindo a bbox quando o servidor recusa por volume. Normaliza tudo para `{ways, signs}`.
4. **Malha** — terreno com normais por diferença central e cor por inclinação/altitude; estradas como ribbon com miter join; placas como caixas (poste + placa).
5. **GLB** — escritor glTF 2.0 próprio: um mesh, três primitivas (terreno, estradas, placas), cores por vértice, índices uint32.

## Resultado medido

Innsbruck, `--size 1500 --grid 97 --z 14`:

```
terrain: 18.432 tris
OSM:     5.979 ways, 356 signs
GLB:     3,22 MB (3.224.156 bytes)
tempo:   32,4 s  (3,1 s DEM + 28,3 s OSM + packing)
```

Validação do GLB:

```
magic glTF, versão 2, tamanho declarado == tamanho real
chunk JSON 2.884 bytes, chunk BIN 3.221.244 bytes, buffer bate
12 accessors, índices dentro do range de vértices em todas as primitivas
```

O SVG tem 11.958 paths e mostra o traçado real das ruas — bom para conferir visualmente sem abrir Blender.

## Limitações conhecidas

- **Ribbon 2.5D**: estrada acompanha o DEM ponto a ponto, sem corte/aterro. Em serra íngreme, a estrada "cola" na encosta.
- **Sem junções**: cruzamentos são sobreposição de ribbons, não malha própria. Funciona para visual, não para física.
- **Sem calçadas, faixas ou pontes**: `bridge=yes` é desenhado como estrada no chão.
- **Placas como caixa**: tipo e posição corretos, arte não.
- **DEM z14**: ~9,5 m/px no equador; bom para relevo, insuficiente para perfil de pista.
- **Sem edifícios**: footprints do OSM não são usados ainda.
- **Um tile por execução**: sem índice global, sem cache, sem paralelismo.
- **Overpass instável**: em dez/2026 os espelhos kumi e private.coffee estavam com o banco quebrado e o `overpass-api.de` bania IPs compartilhados; o fallback da API do OSM salvou o protótipo. Em produção, use Overture em vez de Overpass.

## Como evoluir

| Próximo passo | Como |
|---|---|
| Edifícios | `way[building]`/`relation[building]` → extrude por altura estimada (`building:levels` × 3 m) |
| Junções | detectar nós compartilhados por 3+ ways, gerar polígono de cruzamento |
| Faixas | subdividir a ribbon por `lanes` e desenhar marcações como quads |
| Formato de produção | trocar GLB por `.toe1` (heightmap uint16 + malhas quantizadas) |
| Paralelismo | `multiprocessing` por tile; cada tile é independente |
| Fonte melhor | Overture GeoParquet em vez de Overpass |
| Qualidade de DEM | z18 lidar onde existir; z14 no resto |

## Formato GLB gerado

```
header 12 B   magic "glTF", version 2, total length
chunk 0       JSON (glTF 2.0): 1 mesh, 3 primitives, 3 materials, 12 accessors
chunk 1       BIN: POSITION (float32 VEC3), NORMAL (float32 VEC3),
              COLOR_0 (float32 VEC3), indices (uint32 SCALAR)
```

Materiais usam `baseColorFactor` e `COLOR_0` para variação por vértice (grama → rocha → neve), então o GLB abre colorido em qualquer visualizador sem textura.
