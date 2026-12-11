# Terra 1:1 no bolso

Estudo de viabilidade: como o [BeamNG.Earth](https://github.com/TecnaGamer/BeamNG.Earth) transforma o planeta inteiro em mapa dirigível dentro do BeamNG.drive, e o que disso caberia no **Truckers of Europe 3** (Android/iOS) — ou num jogo de caminhão mobile novo.

O repositório tem duas partes:

1. **Pesquisa** — engenharia reversa do BeamNG.Earth, dissecação do APK do TOE3 0.9.86, orçamentos de memória/rede/térmica para mobile, prior art e licenças de dados.
2. **Protótipo funcional** — `prototype/tilegen.py`, que gera um tile 1:1 real (DEM + estradas OSM + placas) em GLB sem nenhuma dependência externa além da stdlib do Python.

## Veredito em uma linha

**Não dá para plugar um mapa real no Truckers of Europe 3** — o mapa é *prefab* autoral feito no 3ds Max e empacotado em Addressables, o código é IL2CPP sem API de mod, e qualquer pacote modificado exige re-assinatura. **Dá para construir um jogo de caminhão mobile novo** com o pipeline descrito aqui, reaproveitando as ideias de arquitetura do BeamNG.Earth (e não o código, que é Lua/Rust para desktop).

## Resultado do protótipo

Tile de Innsbruck, 1.500 m de lado, DEM z14 e OSM real:

| Item | Valor |
|---|---|
| Vértices do terreno | 97 × 97 (18.432 triângulos) |
| Ways OSM | 5.979 |
| Triângulos de estrada | 40.068 |
| Placas / semáforos | 356 (8.544 triângulos) |
| Arquivo GLB | 3,22 MB |
| Tempo total | 32 s (3,1 s DEM + 28,3 s OSM) |
| Validação | header glTF 2.0, chunks JSON/BIN alinhados, índices dentro do range |

O GLB abre em Blender, three.js, Babylon e no Unity glTFast sem ajuste.

## Rodando

Só precisa de Python 3.11+ e rede. Nada de pip, numpy ou PIL.

```bash
python3 prototype/tilegen.py --lat 47.2692 --lon 11.4041 --size 1500 --grid 97 --out innsbruck.glb --svg innsbruck.svg
python3 prototype/tilegen.py --lat -23.60 --lon -46.70 --size 3000 --z 14 --out sp.glb
```

Opções: `--size` (metros de lado), `--grid` (vértices por lado), `--z` (zoom do DEM), `--roads on|off`, `--out`, `--svg`.

## Estrutura

```
docs/01-beamng-earth.md      como o BeamNG.Earth funciona, com números medidos
docs/02-toe3.md              o que há dentro do APK do TOE3 e por que não aceita mapa externo
docs/03-viabilidade-mobile.md arquitetura proposta para mobile, orçamentos e limites
docs/04-prior-art.md         quem já tentou Terra 1:1 em jogo
docs/05-roadmap.md           fases, entregáveis, esforço
docs/06-dados-e-licencas.md  fontes de dados, licenças e atribuição obrigatória
prototype/tilegen.py         gerador de tile (DEM + OSM -> GLB + SVG)
prototype/README.md          detalhes do protótipo e do formato
```

## Números que importam

- BeamNG.Earth: ~438 mil linhas de Python (362 arquivos), ~344 mil de Rust (780), ~62 mil de Lua; MIT.
- Servidor companheiro `earthd` guarda a Terra em ECEF float64; o jogo vê um frame ENU e rebase a origem a cada ~10 km (50–75 ms de engasgo).
- Terreno físico: `TerrainBlock` 1024² a 2 m, ~43 ms de importação por tile.
- Far-field: quadtree de 256·2^L m, ~700–880 tiles ativos, `.cdae` + `.dds`.
- TOE3 0.9.86: `libil2cpp.so` de 121 MB, `global-metadata.dat` v39 de 16,4 MB, 1.268 `.bundle` Addressables, 9 cidades autorais, **zero** bundle de cena/level.

## Licença

Código e textos deste repositório: MIT. Dados de terceiros (OSM, DEM, imagens) mantêm suas licenças — ver `docs/06-dados-e-licencas.md`. OpenStreetMap é © colaboradores do OpenStreetMap, ODbL 1.0.
