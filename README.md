# Dan Source v0.6

Gerador Hydra e atualizador de catálogos JSON com distribuição autorizada.
Nesta versão, o coletor oficial de 0 A.D. (Windows x64) está habilitado.
Ele consulta as páginas oficiais, lê apenas o pequeno arquivo .torrent e gera
o magnet sem baixar o instalador. O projeto incentiva distribuição por BitTorrent:
https://play0ad.com/download/bittorrent-faq/
A opção official_0ad em feeds.json habilita ou desabilita esse coletor.
A opção official_wz2100 habilita o coletor de Warzone 2100, presente na Steam
(AppID 1241950). O coletor usa o torrent oficial do instalador Windows em
https://wz2100.net/ e confere o nome e o tamanho contra a release oficial
no GitHub. Ambos os jogos são de código aberto; somente os metadados dos
torrents são lidos.
A lista `foss_games` habilita Teeworlds, Endless Sky e SuperTux, todos presentes
na Steam. O coletor consulta a release estável do repositório oficial e obtém
o .torrent correspondente de FOSS Torrents. Antes de aceitar um novo magnet,
confere todos os hashes SHA-1 das peças contra o arquivo oficial recebido
por HTTPS e o SHA-256 fornecido pela release, quando disponível. Não salva
nem executa o binário; uma release já verificada não exige repetir o download.
Se um novo torrent não estiver disponível ou falhar na verificação, mantém o
registro anterior e tenta novamente no próximo ciclo. Referências:
https://github.com/teeworlds/teeworlds
https://github.com/endless-sky/endless-sky
https://github.com/SuperTux/supertux
https://fosstorrents.com/games/

Não há integração ativa com EroTorrent nem F95Zone; é necessário confirmar
a permissão de distribuição e o formato de um catálogo autorizado.

## Descoberta e aprovação (v0.6)

- O workflow usa o RSS de jogos livres anunciado em https://fosstorrents.com/feed/
  e o índice público de jogos, sem extrair links de download na etapa de descoberta.
- `candidates.json` contém apenas referências a projetos para revisão. Sua presença
  na fila não confirma licença, compatibilidade com Steam nem segurança.
- A fila não alimenta `source.json`. Para incluir um jogo novo, revise a licença do
  pacote inteiro (incluindo arte e áudio), confirme a identidade na Steam e encontre
  a release Windows x64 em um repositório oficial GitHub.
- Depois de revisar, adicione um registro à lista `reviewed_games` em `feeds.json`
  com: `approved: true`, `key`, `title`, `official_repo` (owner/repo),
  `steam_appid` (número), `asset_template` (nome exato do arquivo Windows x64,
  com {version} no lugar da versão) e `permission_ref` (URL HTTPS do arquivo de
  licença no repositório oficial). A configuração é uma aprovação humana;
  o código não declara automaticamente que toda obra tem autorização.
- Depois da aprovação inicial, as novas versões do jogo passam pelo mesmo
  verificador integral de hashes usado nos três jogos livres anteriores.
- Problemas no RSS não impedem a publicação dos jogos já validados.
- O site F95Zone não é consultado automaticamente e não há coletor de EroTorrent
  ativo. Um feed oficial de desenvolvedor autorizado pode ser incluído na lista
  `feeds` já existente.

## Local (Windows)
Abra iniciar.bat ou execute `py -3 main.py`. Na opção 1, aceite um magnet,
um link de hospedagem compatível ou o caminho de um .torrent local autorizado.
Não é necessário iniciar o download do jogo. Torrents privados são rejeitados.
O menu permite exportar o catálogo manual; para combinar o catálogo com feeds,
rode `py -3 sync.py` na pasta. O comando `py -3 sync.py --dry-run` não
altera o arquivo source.json.

## Configuração de feeds
Edite feeds.json somente com feeds públicos cuja coleta e redistribuição são
autorizadas. Exemplo ilustrativo de configuração (URL fictícia, desabilitada):

```json
{
  "name": "Dan Source",
  "feeds": [
    {
      "name": "Catálogo autorizado",
      "url": "https://example.com/catalogo.json",
      "enabled": false,
      "authorized": false,
      "permission_ref": ""
    }
  ]
}
```

O feed precisa fornecer o mesmo objeto JSON de uma source Hydra
(uma lista downloads com title, fileSize, uris, uploadDate).
O script não extrai torrents de sites, contorna login ou copia dados protegidos.
A autorização é declarada na configuração; não é uma verificação independente.
Os links são validados quanto ao formato, não à segurança, disponibilidade
ou correspondência de títulos no Hydra. O campo uris deve conter apenas links
compatíveis; o agrupamento de links em uma entrada representa partes da
mesma opção de download, não espelhos alternativos.

## GitHub
- Revise todo o conteúdo antes de tornar público. Não inclua senhas, tokens,
  cookies, URLs privadas, .torrent privados ou conteúdo sem autorização.
- Coloque os arquivos na raiz do repositório, mantendo a estrutura e o caminho
  .github/workflows/update.yml.
- O workflow roda no envio inicial ou alteração dos scripts, configuração ou workflow; tem execução manual e agendamento às 17 de cada hora UTC.
  Pode atrasar e o GitHub pode desativar o agendamento por inatividade.
- A API de releases do GitHub usa o token temporário do próprio workflow,
  exclusivamente em api.github.com, sem encaminhá-lo em redirecionamentos.
  Uma origem oficial indisponível conserva seu registro publicado enquanto
  as demais fontes continuam a ser atualizadas.
- A publicação é um commit automático de source.json, somente quando mudar.
  O workflow exige permissão contents: write. A política do repositório pode
  impedir esse commit.
- Depois de gerar um JSON não vazio, copie o endereço Raw do source.json
  e importe no Hydra. O repositório público permite que qualquer pessoa veja
  os arquivos enviados, inclusive títulos e links contidos no JSON.

## Teste
`py -3 -m unittest discover -s tests -v`
Os testes usam dados fictícios, não realizam downloads nem acessam serviços.
Se um feed falhar ou retornar registros inválidos, o script preserva o JSON anterior.
