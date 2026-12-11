# 01 — Como o BeamNG.Earth funciona

Repositório: `TecnaGamer/BeamNG.Earth`, MIT, versão estudada **v1.11.3-beta** (dez/2026), ~2,6 mil estrelas.

Não é um mod que baixa um mapa. É um **servidor companheiro** que roda na mesma máquina do jogo, mantém a Terra inteira em coordenadas globais e transmite ao jogo apenas os pedaços que a câmera alcança. O mod Lua é a ponta: recebe tiles prontos, monta malhas e reposiciona o mundo quando o jogador anda longe demais.

## Inventário medido

| Métrica | Valor |
|---|---|
| Arquivos | 5.133 |
| Python | ~438 mil linhas em 362 arquivos |
| Rust | ~344 mil linhas em 780 arquivos |
| Lua | ~62 mil linhas |
| Licença | MIT |
| Protocolo jogo↔servidor | 4 |
| Módulos geradores no servidor | 40+ |

A divisão é clara: **Rust** faz o trabalho pesado de geodésia, amostragem de DEM, recorte de dados e codificação de tiles; **Python** orquestra provedores, cache, filas e APIs HTTP; **Lua** é só o cliente dentro do sandbox do BeamNG.

## O problema de coordenadas

Um jogo de mundo aberto usa float32 para posições. Float32 tem ~7 dígitos significativos: em coordenadas ECEF (±6,4 milhões de metros), a resolução cai para **~0,5 m** — o carro treme, o terreno costura errado, a física explode. Somar 100 km a uma posição ECEF em float32 perde completamente a fração.

A solução do BeamNG.Earth, em três camadas:

1. **Servidor em float64 ECEF.** `earthd` guarda tudo em WGS84 geocêntrico com precisão de sobra. Nenhuma geometria é achatada num plano global.
2. **Frame ENU ancorado.** O jogo recebe um sistema local East-North-Up com origem num ponto arbitrário perto do jogador. Todas as posições que chegam ao Lua são pequenas (dezenas de km), onde float32 ainda tem precisão de milímetro.
3. **Rebase de origem flutuante.** Quando o jogador se afasta ~10 km da âncora, o servidor escolhe nova âncora, reenvia o offset e o mod desloca o mundo inteiro. Custa **50–75 ms** de engasgo — imperceptível se acontecer em estrada reta, e é por isso que o rebase é agendado, não imediato.

Lição para mobile: **o mesmo esquema é obrigatório**. Um jogo de caminhão que cobre a Europa em 1:1 não cabe num plano único em float32. Ou se usa double no servidor e ENU no cliente, ou se usa `origin shifting` com âncoras por tile.

## Pipeline de terreno

### Física: `TerrainBlock`

O BeamNG tem um tipo nativo de terreno heightmap, `TerrainBlock`. O Earth usa **1024 × 1024 amostras a 2 m por célula** — um bloco de ~2 km × 2 km. Importar um bloco custa ~**43 ms**, o que cabe folgado num orçamento de frame de 16 ms? Não cabe: por isso a importação é assíncrona e escalonada, um bloco por vez, com o jogador sempre sobre terreno já pronto.

A resolução de 2 m é o compromisso entre fidelidade de estrada e custo de colisão. Abaixo disso, o custo de física sobe sem ganho visível a 100 km/h.

### Visual: malhas separadas

O `TerrainBlock` não é o que se vê. A camada visual usa malhas `ProceduralMesh` com limite de **8.192 triângulos por malha** — o mod quebra o tile em submalhas e troca por LOD conforme distância. Os tiles visuais vêm em dois níveis próximos (L-2 e L-1) e um far-field em quadtree.

### Far-field

Quadtree de tiles de **256 · 2^L metros** por lado. Com ~**700–880 tiles ativos**, cobre dezenas de quilômetros de horizonte sem carregar geometria real: cada tile é um `.cdae` (malha compacta) + `.dds` (textura). É o truque que permite ver montanhas a 50 km sem estourar memória.

### Colisão

Reconstruir colisão custa ~**0,31 ms por 1.000 triângulos**. Orçamento prático: ~**100 mil triângulos** de colisão ativos. Acima disso, o frame começa a comer orçamento de física. Ou seja: estrada e terreno colidem; cerca, poste e placa, não.

## Rede

O transporte é TCP em **localhost**, com throughput medido de ~**700 MB/s**. Isso muda tudo: não há compressão agressiva, não há streaming parcial de tile, não há preocupação com latência. O servidor manda o tile inteiro e o mod monta.

**Esse é o ponto que não se transfere para mobile.** Num celular não existe um servidor Rust rodando em localhost. Qualquer arquitetura mobile tem que ou (a) pré-assar tiles num CDN e baixar pela rede, ou (b) gerar no próprio aparelho — caro, lento, dependente de rede e de licenças de dados.

## Fontes de dados

| Camada | Fonte | Resolução |
|---|---|---|
| DEM global | Mapterhorn (Terrarium) | z12 global, z18 lidar onde existe |
| DEM fallback | AWS Terrain Tiles (Mapzen/Joerd) | variada por país |
| DEM polar | Copernicus GLO-30 | acima de ±85° |
| Imagem | Sentinel-2 | 10 m |
| Imagem alta | ortos nacionais (ex.: NAIP) | até 0,6 m |
| Imagem base | EOX | ~10 m |
| Estradas/edifícios | Overture + OSM | vetorial |
| Cobertura do solo | ESA WorldCover | 10 m |
| Altura de dossel | Meta canopy height | 1 m |
| Clima | Open-Meteo | por hora |
| Gravidade | EGM2008 | geopotencial |

O servidor normaliza tudo para o mesmo frame e a mesma codificação de tile. É essa normalização — e não a qualidade de cada fonte — que faz o sistema parecer coeso.

## Sandbox Lua

O mod roda no sandbox do BeamNG, que **não tem acesso à internet**: só `localhost`. Por isso a arquitetura é obrigatoriamente cliente/servidor na mesma máquina. Não dá para o Lua buscar tiles direto de um CDN.

No mobile não há esse sandbox, mas há o equivalente: permissão de rede, consumo de bateria e a política da loja. Baixar dados de mapa em runtime é permitido, mas tem que ser previsível.

## Desempenho medido

| Cenário | FPS |
|---|---|
| Dirigindo, streaming estável | 90–100 |
| Logo após rebase de origem | 56–70 |

O rebase é o único momento em que o jogador sente o sistema. Tudo o mais é invisível.

## O que aprender com isso

1. **Separar precisão de renderização.** Double no dado, float no frame local. Sem exceção.
2. **Hierarquia de LOD agressiva.** Geometria real só onde a roda toca; horizonte é malha barata + textura.
3. **Colisão é o orçamento mais caro.** Só o que o carro pode tocar colide.
4. **Tile é a unidade de tudo.** Cache, streaming, LOD, física, tudo fala em tile.
5. **O cliente é burro.** O servidor resolve geodésia e entrega geometria pronta; o cliente só monta. Isso mantém o mod pequeno e o pipeline testável fora do jogo.
6. **Engasgo tem hora.** Rebase, import de bloco e rebuild de colisão são agendados para momentos previsíveis.

## O que não se aproveita no mobile

| Peça | Por quê não |
|---|---|
| `earthd` em Rust | Não roda em Android/iOS; a lógica de geodésia pode ser portada, o processo não |
| TCP localhost a 700 MB/s | Não existe em celular |
| `TerrainBlock` nativo | É do engine do BeamNG, não existe em Unity |
| Lua sandbox | Não existe em Unity |
| `ProceduralMesh` 8.192 tris | Unity tem limites diferentes e muito menores de draw call |
| Dataset completo | 700–880 tiles ativos + lidar z18 é orçamento de PC, não de telefone |

O que se aproveita é o **desenho**: ECEF/ENU, tile como unidade, LOD em anéis, colisão seletiva, cliente fino. O resto é reimplementação.
