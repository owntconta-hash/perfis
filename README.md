# PERFIS para Discord

Rede social para RPG de vida real. Cada conta do Discord pode ter um perfil por servidor. Os comandos de edição, publicação e destaques só funcionam para o dono no canal do próprio perfil. Cada cadastro cria um canal de perfil. O canal usa o nome sem o sinal @, e o painel fixado mostra o @ completo. Os perfis ficam visíveis aos membros cadastrados. As publicações ficam abaixo do painel.

## Comandos

| Comando | O que faz |
| --- | --- |
| `/perfis configurar` | Cria o cargo **PERFIS · Registrados** e as categorias de perfis e mensagens. Só a administração pode executar. |
| `/perfis cadastrar` | Cria o canal com o nome informado em `usuario`. Use `foto` para anexar a imagem ou `foto_url` para colar um link direto HTTPS. Nome completo e bio são opcionais. |
| `/capa` | Adiciona ou troca a faixa no topo do painel. No seu canal de perfil, preencha `imagem` com um anexo ou `url` com um link direto HTTPS. A capa não conta como publicação. |
| `/perfis editar` | Edita @, nome, bio, avatar, capa, estilo do nome, link, tema claro ou escuro e moldura circular. `tirar_capa` e `limpar_bio` removem esses elementos. |
| `/perfis publicar` | Publica uma imagem com legenda opcional. |
| `/perfis destaque` | Usa o link ou ID de uma publicação sua para adicionar, renomear ou remover o destaque. Para criar um destaque independente, envie `titulo` e uma foto em `capa`, deixando `publicacao` em branco. Os quatro mais recentes ficam no botão ⭐ **Destaques**. |
| `/perfis mensagem` | Abre ou reabre um canal direto com o @ indicado. O botão 💬 **Mensagem** abre o mesmo canal. |
| `/perfis verificar` | Concede ou remove o selo azul. Só a administração pode executar. |
| `/perfis notificacoes` | Mostra as últimas 12 reações diferentes recebidas, mesmo se a DM do Discord estiver fechada. |

O perfil novo tem 0 seguidores, 0 posts e 0 seguindo. Para usar uma imagem copiada, cole-a no campo de anexo `foto` ao preencher o comando, ou salve a imagem e envie o arquivo pelo mesmo campo. São aceitos PNG, JPEG e WebP de até 8 MB e 20 megapixels. Os links devem apontar diretamente para a imagem em um domínio público com HTTPS.

Os botões do painel continuam funcionando depois de reiniciar o bot. A foto é recortada pelo centro e recebe transparência circular. O estilo do nome usa caracteres Unicode para as letras latinas básicas. A fonte da interface do Discord segue a configuração do aplicativo.

Cada publicação tem botões para curtir, comentar e salvar. Membros também podem usar as reações disponíveis no Discord. O bot salva a primeira reação de cada pessoa por emoji e publicação, e tenta avisar o autor por DM. Remover e recolocar o mesmo emoji não repete o aviso.

As mensagens diretas são canais do servidor com acesso dos dois participantes e do bot. Administradores do servidor podem acessar esses canais pelo funcionamento das permissões do Discord. Cada par de membros tem um canal reutilizável.

## Instalação

1. Crie uma aplicação chamada **PERFIS** no [Discord Developer Portal](https://discord.com/developers/applications). Na área **Bot**, obtenha o token. Na área **Installation**, use instalação no servidor com os escopos `bot` e `applications.commands`.
2. Convide o bot com **View Channels**, **Manage Channels**, **Manage Roles**, **Send Messages**, **Read Message History**, **Embed Links**, **Attach Files**, **Add Reactions** e **Pin Messages**. Posicione o cargo do bot acima do cargo **PERFIS · Registrados** na lista de cargos se necessário. O bot usa apenas os intents de servidores, eventos de mensagens e reações.
3. Ative o Modo Desenvolvedor no Discord e copie o ID do servidor. Copie `.env.example` para `.env` e preencha `DISCORD_TOKEN` e `DISCORD_GUILD_ID`. Mantenha o token privado.
4. Com Python 3.11 ou posterior, abra um terminal na pasta extraída e rode:

   ```bash
   python -m venv .venv
   ```

   Ative o ambiente com `source .venv/bin/activate` no Linux/macOS ou `.venv\Scripts\Activate.ps1` no PowerShell. Depois rode:

   ```bash
   python -m pip install -r requirements.txt
   python bot.py
   ```

5. No servidor, execute `/perfis configurar` em um canal onde os comandos de aplicativo estejam permitidos. Os novos membros podem usar `/perfis cadastrar` nesse mesmo canal.

## Teste no GitHub Codespaces

1. Nas configurações da sua conta GitHub, abra **Codespaces → Secrets**. Adicione `DISCORD_TOKEN` com o token atual e `DISCORD_GUILD_ID` com o ID do servidor em que o PERFIS foi instalado. Dê acesso a esses segredos somente a este repositório.
2. No repositório, abra **Code → Codespaces → Create codespace on main**. O ambiente instala as dependências na criação.
3. No terminal do Codespace, rode `python bot.py`. Aguarde a linha **Comandos sincronizados** com `/perfis` e o ID do servidor correto.
4. No Discord, use `/perfis configurar` com uma conta que tenha **Gerenciar Servidor**.

O bot fica online enquanto o processo e o Codespace estiverem ativos. Para usar dados de uma instalação anterior, pare a outra instância e restaure uma cópia consistente do SQLite por um meio privado antes da primeira execução.

## Operação

Rode uma única instância do bot por servidor e mantenha o processo ativo para receber interações. Em uma hospedagem, configure um volume persistente para `VITRINE_DB`. Faça backup do SQLite, que guarda cadastros, imagens de perfil e os vínculos com os canais. Publicações e conversas ficam como mensagens no Discord.

O PERFIS usa uma categoria para perfis e outra para conversas. A capacidade de cada categoria e o total de canais dependem dos limites do Discord. Se um canal de perfil for removido, `/perfis cadastrar` sem preencher campos recria o canal e o painel a partir do cadastro salvo. Mensagens do canal removido dependem do histórico do próprio Discord.

## Painel de perfil

O bot cria e atualiza o painel fixado. A galeria mostra os quatro destaques e as cinco publicações mais recentes, com botões para abrir os links. O botão ⚙️ indica os comandos de edição e publicação. A bio aceita até 200 caracteres, incluindo emojis e links. Use também o campo opcional `link` em `/perfis editar` para exibir um endereço separado.

Um ❤️ no painel fixado equivale a seguir o perfil. Remover o ❤️ desfaz o seguimento. O bot atualiza **seguidores** no perfil visitado e **seguindo** no perfil de quem reagiu. Curtidas em publicações continuam sendo notificações de atividade. O botão 💬 abre o canal direto da dupla. A administração concede ou remove o selo azul em `/perfis verificar`.

Para atualizar um painel criado pela primeira versão, seu dono pode executar `/perfis editar` sem preencher campos. A base existente é atualizada automaticamente na inicialização.

O tema altera as cores do mosaico e o destaque do cartão. O fundo das mensagens segue o tema do próprio Discord. Na atualização da Vitrine, mantenha o mesmo arquivo SQLite e a configuração existente em `VITRINE_DB`. O nome da aplicação pode ser ajustado no Discord Developer Portal.

## Personalização da galeria

No seu canal, abra `/perfis editar` e selecione:

- `fonte` — Padrão, Negrito, Itálico forte, Sem serifa ou Monoespaçada. O estilo se aplica ao nome completo.
- `cor_galeria` — Preto, Branco, Vermelho, Amarelo, Azul, Verde, Rosa, Roxo, Laranja, Lilás, Verde-menta, Amarelo-claro, Azul-escuro ou Azul-claro. A mesma cor aparece na barra lateral da capa e do painel, nos contornos dos destaques e nas molduras das fotos. `restaurar_cor_galeria` volta ao acabamento padrão do tema.
- `layout_galeria` — Mosaico da referência, Capa horizontal, Retrato em destaque, Duas grandes e três pequenas ou Faixa horizontal inferior. Cada layout usa as cinco publicações mais recentes em ordem cronológica inversa.

## Registro da aplicação

Siga o [guia oficial do Discord](https://docs.discord.com/developers/quick-start/getting-started) e abra o [Developer Portal](https://discord.com/developers/applications). Use **New Application**, dê à aplicação o nome **PERFIS** e configure **Guild Install** conforme a seção de instalação. Se a aplicação já existir, mantenha a mesma aplicação, token e base de dados. O registro cria a aplicação na sua conta. O bot fica online quando o programa se conecta ao Discord. A verificação da aplicação pelo Discord é um processo separado.

## Ícones das publicações

O bot registra automaticamente seis emojis de aplicação a partir dos PNGs transparentes em `icones/`. Os botões usam ícones pretos no tema claro e brancos no tema escuro do perfil. A mensagem pública tem a mesma aparência para quem a visita, porque o bot não lê o tema pessoal do aplicativo Discord. Se o registro de um ícone falhar, o botão usa o emoji padrão do Discord.

- **Curtir** registra ou retira a curtida e atualiza a contagem do botão. Reações nativas antigas continuam no Discord.
- **Comentar** abre um formulário e publica o comentário como resposta à foto.
- **Salvar** guarda ou remove o post da lista privada que aparece em `/perfis salvos`.
- Para aplicar os botões às publicações anteriores, selecione um tema em `/perfis editar` dentro do próprio canal. Selecionar o tema atual também funciona.

## Arquivos de personalização

- `cores.py` reúne as paletas dos temas, as cores da galeria, as molduras e a cor do selo desenhado pelo código.
- `perfil.py` monta o avatar com moldura e selo.
- `galeria.py` monta a página de fotos e define a posição dos destaques e das publicações.
- `imagens.py` centraliza os caminhos dos ícones e do selo. Se houver um `selo-verificado.webp` ao lado de `bot.py`, ele é usado no perfil verificado. Sem esse arquivo, o código desenha um selo azul.

As fotos dos membros entram via `/perfis publicar`. Use `/perfis editar` para trocar o avatar e `/capa` para trocar a faixa do painel.
