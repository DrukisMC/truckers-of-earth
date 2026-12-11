# 06 — Dados e licenças

Este repositório **não redistribui dados geoespaciais**. O protótipo baixa na hora e o GLB gerado é descartável. Ainda assim, quem for construir o produto precisa saber o que cada fonte permite.

## Fontes usadas no protótipo

| Fonte | Uso | Licença | Obrigação |
|---|---|---|---|
| OpenStreetMap | estradas, placas, semáforos | **ODbL 1.0** | atribuição "© OpenStreetMap contributors" + share-alike do banco derivado |
| Terrarium / AWS Terrain Tiles (Mapzen/Joerd) | elevação | dados de múltiplas origens, **atribuição obrigatória** | lista de atribuições por país (abaixo) |

### Texto de atribuição do OSM

```
Dados de mapa © colaboradores do OpenStreetMap, disponíveis sob ODbL 1.0.
https://www.openstreetmap.org/copyright
```

### Texto de atribuição do terreno (Mapzen/Joerd)

```
* ArcticDEM terrain data DEM(s) were created from DigitalGlobe, Inc., imagery and
  funded under National Science Foundation awards 1043681, 1559691, and 1542736;
* Australia terrain data © Commonwealth of Australia (Geoscience Australia) 2017;
* Austria terrain data © offene Daten Österreichs – Digitales Geländemodell (DGM)
  Österreich;
* Canada terrain data contains information licensed under the Open Government
  Licence – Canada;
* Europe terrain data produced using Copernicus data and information funded by the
  European Union - EU-DEM layers;
* Global ETOPO1 terrain data U.S. National Oceanic and Atmospheric Administration
* Mexico terrain data source: INEGI, Continental relief, 2016;
* New Zealand terrain data Copyright 2011 Crown copyright (c) Land Information New
  Zealand and the New Zealand Government (All rights reserved);
* Norway terrain data © Kartverket;
* United Kingdom terrain data © Environment Agency copyright and/or database right
  2015. All rights reserved;
* United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data
  courtesy of the U.S. Geological Survey.
```

## Fontes recomendadas para produção

| Camada | Fonte | Licença | Uso comercial | Observação |
|---|---|---|---|---|
| Estradas/edifícios | **Overture Maps** | CDLA-Permissive 2.0 | ✅ | permite produto fechado; atribuição |
| Estradas (fallback) | OpenStreetMap | ODbL 1.0 | ✅ com obrigações | share-alike no banco derivado |
| DEM global | Copernicus GLO-30 | gratuito, atribuição ESA | ✅ | 30 m; bom para horizonte |
| DEM alta resolução | Mapterhorn / nacional | varia | verificar por país | lidar onde existe |
| DEM fallback | AWS Terrain Tiles | atribuição múltipla | ✅ | ver lista acima |
| Imagem | Sentinel-2 | Copernicus, livre | ✅ | 10 m, atualização frequente |
| Imagem alta | NAIP (EUA) | domínio público | ✅ | 0,6 m, só EUA |
| Imagem comercial | provedores (Maxar etc.) | contrato | 💰 | necessário para cidade grande |
| Cobertura do solo | ESA WorldCover | CC BY 4.0 | ✅ | 10 m |
| Altura de dossel | Meta/WRI canopy | CC BY 4.0 | ✅ | 1 m |
| Clima | Open-Meteo | CC BY 4.0 | ✅ | por hora |
| Gravidade | EGM2008 | domínio público | ✅ | geopotencial |

## O problema do ODbL, em concreto

ODbL trata o mapa como **banco de dados**. Se você gera tiles a partir do OSM e os distribui:

- **Atribuição** é obrigatória e visível.
- **Share-alike**: o banco derivado (os tiles ou os dados de onde saíram) precisa ser oferecido sob ODbL a quem receber o produto.
- **Produced Work** (imagem renderizada do mapa) pode ter outra licença, mas a atribuição continua.

Para um jogo comercial isso é juridicamente possível, mas impõe publicar a base derivada. Muitas equipes preferem **Overture** justamente por isso: CDLA-Permissive 2.0 permite manter os tiles fechados.

Estratégia recomendada:

1. **Overture** para estradas e edifícios no produto.
2. **OSM** apenas para recursos que só existem lá (placas, semáforos, detalhes), com atribuição e política de share-alike.
3. **Nunca** misturar as duas bases no mesmo tile sem registrar a origem por camada.

## Licença do código deste repositório

MIT. Ver `LICENSE`.

## Licença do BeamNG.Earth

MIT. O estudo aqui é descritivo; nenhum código foi copiado.

## Licença do Truckers of Europe 3

Proprietária, Wanda Software. Este repositório **não contém** assets, código ou binários do jogo. Os números do APK são medições para fins de compatibilidade e pesquisa, sem redistribuição.
