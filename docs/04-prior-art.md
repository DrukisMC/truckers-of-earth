# 04 — Prior art: quem já tentou Terra 1:1 em jogo

## Comparativo

| Projeto | Plataforma | Dados | Status | O que ensina |
|---|---|---|---|---|
| [BeamNG.Earth](https://github.com/TecnaGamer/BeamNG.Earth) | PC (BeamNG.drive) | Mapterhorn, AWS Terrain, Overture, OSM, Sentinel-2 | ativo, MIT | arquitetura completa de streaming; referência principal |
| [OSDS](https://github.com/simcruisegame/osds) | PC | OSM | ativo, aberto | estradas reais dirigíveis a partir de OSM, sem terreno global |
| OSM Car | Android | OSM | experimental | prova que OSM vira pista jogável em mobile |
| CarInMap | Web | OSM | demo | mapa real em browser, sem física de veículo séria |
| GEO Ride | Mobile | OSM + DEM | comercial | corrida sobre mapa real, escopo pequeno |
| Hyperhoods | Mobile | OSM | comercial | cidade real como cenário, sem escala 1:1 contínua |
| MapToPlay | Mobile | OSM | comercial | mapa real como tabuleiro, não como mundo |
| MapRider | Mobile | OSM | experimental | navegação gamificada, não simulação |
| SimTrucker | PC | OSM + DEM | experimental | caminhão sobre estrada real, sem streaming de longo alcance |
| [TOE3 Stormline](https://github.com/ardzz/truckers-of-europe-3-mod) | Android | — | ativo | hook de IL2CPP; mostra o teto do modding no TOE3 |

Links marcados como "sem repositório público localizado" não foram incluídos para não inventar URL.

## O que cada um resolve

### BeamNG.Earth — o único com o problema inteiro resolvido

Cobre **escala planetária contínua**: precisão, LOD, colisão, dados, streaming e desempenho. É a única referência que responde "como o jogador atravessa um continente sem o mundo quebrar". Tudo o que este repositório propõe é uma releitura mobile das decisões dele.

### OSDS — o caminho mais curto até "dirigir em estrada real"

Projeto aberto que pega OSM e transforma em pista. Não tem terreno global nem streaming de planeta: é um recorte. Serve como prova de que **a estrada é o elemento que mais entrega imersão por unidade de esforço** — e como referência de conversão de `way` em malha.

### OSM Car / CarInMap / GEO Ride / MapToPlay — o recorte "mapa como cenário"

Todos usam mapa real como **fundo ou tabuleiro**, não como mundo físico contínuo. Resolvem o problema visual e ignoram o problema de precisão. São úteis para validar arte e escala, não arquitetura.

### Hyperhoods / MapRider — o recorte "cidade real"

Renderizam quarteirões reais com geometria simplificada. Ensinam o trade-off: **edifício real é caro; silhueta de quarteirão é barata e convence**. Para caminhão, o jogador vê prédios de longe e passa por eles — silhueta + fachada em atlas resolve.

### SimTrucker — o recorte "caminhão sobre OSM"

O mais próximo do objetivo, mas sem streaming de longo alcance nem otimização mobile. Confirma que a direção é certa e que o problema é a continuidade, não a estrada.

## O que o prior art não resolve

Nenhum projeto aberto entrega, junto:

1. **Terra contínua em mobile** com precisão estável acima de 10 km.
2. **Colisão seletiva** em orçamento de celular.
3. **Streaming por CDN** com tiles versionados e cache em disco.
4. **Licença limpa** para produto comercial (Overture em vez de OSM puro).
5. **Tráfego** derivado de dados viários, não de malha autoral.

É exatamente esse buraco que o roadmap em `05-roadmap.md` preenche.

## Conclusão do prior art

- Ninguém fez o que o TOE3 + BeamNG.Earth juntos sugerem: **simulação de caminhão mobile com Terra 1:1 real**.
- O risco não é técnico — os pedaços existem e estão documentados. O risco é **conteúdo e licença**.
- A referência de arquitetura é o BeamNG.Earth; a referência de produto é o TOE3; a referência de estrada é o OSDS.
