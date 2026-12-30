# AutoFipe

Aplicação web independente para consulta e comparação de automóveis usando a API FIPE (Parallelum).

## Funcionalidades

- Pesquisa de veículos por marca, modelo e ano/combustível.
- Consulta de preço FIPE e informações básicas da versão.
- Gráfico de histórico mensal de preços (até 48 referências, quando fornecidas pelo serviço).
- Favoritos salvos no navegador via `localStorage`.
- Comparador de dois veículos, com diferença de preço atual, variação percentual e gráfico histórico.
- Busca de fotos ilustrativas de veículos via Wikimedia Commons, com créditos e licença quando informados.\n- Cache local de resultados de imagens em SQLite para evitar buscas repetidas.\n- Fotos também exibidas nos cartões do comparador.

## Executar

Abra `autofipe.html` em um navegador moderno com acesso à internet. A interface carrega `comparator.js` no mesmo diretório.

## Fontes e limitações

- Preços e catálogo: [API FIPE v2 / Parallelum](https://fipe.parallelum.com.br/api/v2).
- Imagens: [Wikimedia Commons](https://commons.wikimedia.org/), com atribuição à página do arquivo e indicação da licença quando disponível. As imagens são ilustrativas e podem não corresponder exatamente ao ano/versão consultado.\n- Cache de imagens: endpoint `GET /api/photo?brand=...&model=...` no backend; resultados positivos ficam em cache por 30 dias e buscas sem resultado por 6 horas.

A aplicação depende de serviços externos e dos limites de requisição da API. A disponibilidade de histórico varia por veículo, código FIPE e plano do provedor; o gráfico exibe somente os pontos retornados, sem fabricar valores ausentes. A Tabela FIPE representa preço médio de referência e não substitui avaliação do estado do veículo.

O AutoFipe é independente e não possui vínculo oficial com a Fundação Instituto de Pesquisas Econômicas (FIPE).
