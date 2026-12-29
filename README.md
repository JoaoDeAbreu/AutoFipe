# AutoFipe

Aplicação web independente para consulta e comparação de automóveis usando a API FIPE (Parallelum).

## Funcionalidades

- Pesquisa de veículos por marca, modelo e ano/combustível.
- Consulta de preço FIPE e informações básicas da versão.
- Gráfico de histórico mensal de preços (até 48 referências, quando fornecidas pelo serviço).
- Favoritos salvos no navegador via `localStorage`.
- Comparador de dois veículos, com diferença de preço atual, variação percentual e gráfico histórico.
- Busca de imagens ilustrativas via Wikimedia Commons.

## Executar

Abra `autofipe.html` em um navegador moderno com acesso à internet. A interface carrega `comparator.js` no mesmo diretório.

## Fontes e limitações

- Preços e catálogo: [API FIPE v2 / Parallelum](https://fipe.parallelum.com.br/api/v2).
- Imagens: [Wikimedia Commons](https://commons.wikimedia.org/).

A aplicação depende de serviços externos e dos limites de requisição da API. A disponibilidade de histórico varia por veículo, código FIPE e plano do provedor; o gráfico exibe somente os pontos retornados, sem fabricar valores ausentes. A Tabela FIPE representa preço médio de referência e não substitui avaliação do estado do veículo.

O AutoFipe é independente e não possui vínculo oficial com a Fundação Instituto de Pesquisas Econômicas (FIPE).
