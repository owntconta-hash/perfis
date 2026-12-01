import asyncio
from contextlib import asynccontextmanager
from io import BytesIO
import logging
import os
from urllib.parse import urlsplit
import re
import sqlite3
import time

import discord
from discord import app_commands
from dotenv import load_dotenv
from PIL import Image, ImageChops, ImageDraw, ImageOps, UnidentifiedImageError

from cores import GALLERY_COLOURS, profile_accent
from galeria import GALLERY_LAYOUTS, gallery
from imagens import ICON_DIR, IMAGE_LIMIT, ImageDownloadError, download_image
from perfil import avatar_with_ring

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("perfis")
GUILD_ID = int(os.environ.get("DISCORD_GUILD_ID", "0"))
GUILD = discord.Object(id=GUILD_ID)
MENTIONS = discord.AllowedMentions.none()
PROFILE_LIKE = "❤️"
ACTION_ICONS = {}
Image.MAX_IMAGE_PIXELS = 20_000_000

db = sqlite3.connect(os.environ.get("VITRINE_DB", "vitrine.sqlite3"))
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS settings (
    guild INTEGER PRIMARY KEY, role INTEGER, profiles INTEGER, directs INTEGER
);
CREATE TABLE IF NOT EXISTS profiles (
    guild INTEGER, member INTEGER, handle TEXT NOT NULL, full_name TEXT NOT NULL,
    bio TEXT NOT NULL, style TEXT NOT NULL, avatar BLOB NOT NULL, cover BLOB,
    channel INTEGER UNIQUE, panel INTEGER,
    PRIMARY KEY (guild, member), UNIQUE (guild, handle)
);
CREATE TABLE IF NOT EXISTS posts (
    message INTEGER PRIMARY KEY, guild INTEGER, member INTEGER, channel INTEGER,
    title TEXT NOT NULL, highlight TEXT
);
CREATE TABLE IF NOT EXISTS directs (
    guild INTEGER, first INTEGER, second INTEGER, channel INTEGER UNIQUE,
    PRIMARY KEY (guild, first, second)
);
CREATE TABLE IF NOT EXISTS activity (
    guild INTEGER, owner INTEGER, actor INTEGER, message INTEGER, emoji TEXT,
    created REAL, PRIMARY KEY (guild, owner, actor, message, emoji)
);
""")
db.executescript("""
CREATE TABLE IF NOT EXISTS post_actions (
    message INTEGER, member INTEGER, action TEXT,
    PRIMARY KEY (message, member, action)
);
CREATE TABLE IF NOT EXISTS follows (
    guild INTEGER, follower INTEGER, target INTEGER,
    PRIMARY KEY (guild, follower, target)
);
""")
for table, column, kind in (
    ("profiles", "link", "TEXT"),
    ("profiles", "verified", "INTEGER NOT NULL DEFAULT 0"),
    ("profiles", "theme", "TEXT NOT NULL DEFAULT 'claro'"),
    ("profiles", "frame", "TEXT NOT NULL DEFAULT 'gradiente'"),
    ("profiles", "gallery_layout", "TEXT NOT NULL DEFAULT 'referencia'"),
    ("profiles", "gallery_colour", "TEXT"),
    ("posts", "preview", "BLOB"),
    ("posts", "highlight_only", "INTEGER NOT NULL DEFAULT 0"),
    ("posts", "highlight_cover", "BLOB"),
):
    if column not in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
db.commit()
lock = asyncio.Lock()


class UserError(Exception):
    pass


def one(sql, *args):
    return db.execute(sql, args).fetchone()


def save(sql, *args):
    with db:
        db.execute(sql, args)


def profile(guild, member):
    return one("SELECT * FROM profiles WHERE guild=? AND member=?", guild, member)


def require_profile(guild, member):
    row = profile(guild, member)
    if row is None or row["panel"] is None:
        raise UserError("Conclua o cadastro com /perfis cadastrar.")
    return row


def require_own_channel(interaction):
    row = profile(interaction.guild_id, interaction.user.id)
    if row is None or row["channel"] is None:
        raise UserError("Crie seu perfil com /perfis cadastrar.")
    if row["channel"] != interaction.channel_id:
        raise UserError(f'Use este comando apenas no seu canal <#{row["channel"]}>.')
    return row


def settings(guild):
    row = one("SELECT * FROM settings WHERE guild=?", guild.id)
    if row is None:
        raise UserError("Peça à administração para executar /perfis configurar.")
    return row


def clean_handle(value):
    value = value.strip().removeprefix("@").lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{2,23}", value):
        raise UserError("Use de 3 a 24 caracteres no @, começando com letra ou número.")
    return value


def styled(name, style):
    offsets = {
        "negrito": (0x1D400, 0x1D41A),
        "italico": (0x1D468, 0x1D482),
        "sem_serifa": (0x1D5A0, 0x1D5BA),
        "monoespacada": (0x1D670, 0x1D68A),
    }
    if style not in offsets:
        return discord.utils.escape_markdown(name)
    upper, lower = offsets[style]
    return discord.utils.escape_markdown("".join(
        chr(upper + ord(char) - 65) if "A" <= char <= "Z" else
        chr(lower + ord(char) - 97) if "a" <= char <= "z" else char
        for char in name
    ))


def render_image(data, kind):
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as original:
            if original.width * original.height > Image.MAX_IMAGE_PIXELS:
                raise UserError("A imagem excede 20 megapixels.")
            img = ImageOps.exif_transpose(original)
            output = BytesIO()
            if kind == "avatar":
                img = ImageOps.fit(img.convert("RGBA"), (384, 384))
                mask = Image.new("L", (384, 384))
                ImageDraw.Draw(mask).ellipse((1, 1, 382, 382), fill=255)
                img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
                img.save(output, "PNG")
            else:
                img = img.convert("RGB")
                if kind == "cover":
                    img = ImageOps.fit(img, (1080, 400))
                else:
                    img.thumbnail((480, 480) if kind == "preview" else (1600, 1600))
                img.save(output, "JPEG", quality=88)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise UserError("Envie uma imagem válida em PNG, JPEG ou WebP, com até 20 megapixels.") from exc


async def read_image(attachment, kind):
    if attachment.size > IMAGE_LIMIT:
        raise UserError("Cada imagem pode ter até 8 MB.")
    return await asyncio.to_thread(render_image, await attachment.read(), kind)


async def read_image_source(attachment, url, kind):
    if attachment is not None and url is not None:
        raise UserError("Escolha uma forma de enviar a imagem: anexo ou URL.")
    if attachment is not None:
        return await read_image(attachment, kind)
    if url is None:
        raise UserError("Envie uma imagem como anexo ou informe o link direto.")
    try:
        data = await download_image(url)
    except ImageDownloadError as exc:
        raise UserError(str(exc)) from exc
    return await asyncio.to_thread(render_image, data, kind)


async def respond(interaction, message):
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True, allowed_mentions=MENTIONS)
    else:
        await interaction.response.send_message(message, ephemeral=True, allowed_mentions=MENTIONS)


@asynccontextmanager
async def operation(interaction):
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        async with lock:
            yield
    except UserError as exc:
        await respond(interaction, str(exc))
    except discord.HTTPException:
        log.exception("Falha na API do Discord")
        await respond(interaction, "O Discord recusou a operação. Confira as permissões e tente novamente.")


def escape(value):
    return discord.utils.escape_markdown(discord.utils.escape_mentions(value))


def jump(guild, channel, message):
    return f"https://discord.com/channels/{guild}/{channel}/{message}"


async def channel_from(guild, channel_id):
    if channel_id is None:
        return None
    try:
        return guild.get_channel(channel_id) or await guild.fetch_channel(channel_id)
    except discord.NotFound:
        return None


def private_permissions(guild, *members):
    permissions = {guild.default_role: discord.PermissionOverwrite(view_channel=False)}
    for member in (guild.me, *members):
        permissions[member] = discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True, attach_files=True
        )
    return permissions


class ProfileView(discord.ui.View):
    def __init__(self, theme="claro"):
        super().__init__(timeout=None)
        self.direct.emoji = ACTION_ICONS.get(("comentar", theme), "💬")

    @discord.ui.button(label="Destaques", emoji="⭐", custom_id="vitrine:highlights")
    async def highlights(self, interaction, _button):
        async with operation(interaction):
            await send_post_links(interaction, highlights=True)

    @discord.ui.button(label="Publicações", emoji="🖼️", custom_id="vitrine:gallery")
    async def publications(self, interaction, _button):
        async with operation(interaction):
            await send_post_links(interaction, highlights=False)

    @discord.ui.button(label="Editar / adicionar", emoji="⚙️", custom_id="vitrine:tools", row=1)
    async def tools(self, interaction, _button):
        try:
            row = channel_profile(interaction.channel_id)
        except UserError as exc:
            await respond(interaction, str(exc))
            return
        if row["member"] != interaction.user.id:
            await respond(interaction, "Este painel pertence a outro membro.")
            return
        await respond(interaction, "Use **/perfis editar** para mudar o perfil, **/perfis publicar** "
                      "para enviar uma foto e **/perfis destaque** para adicionar título e capa a um destaque.")

    @discord.ui.button(label="Mensagem", emoji="💬", custom_id="vitrine:direct")
    async def direct(self, interaction, _button):
        async with operation(interaction):
            row = one("SELECT member FROM profiles WHERE channel=?", interaction.channel_id)
            if row is None:
                raise UserError("Este perfil não está disponível.")
            await open_direct(interaction, row["member"])


def publication_for(interaction, message_id):
    require_profile(interaction.guild_id, interaction.user.id)
    row = one("SELECT * FROM posts WHERE guild=? AND channel=? AND message=? AND highlight_only=0",
              interaction.guild_id, interaction.channel_id, message_id)
    if row is None:
        raise UserError("Esta publicação não está disponível.")
    return row


def publication_view(row):
    author = profile(row["guild"], row["member"])
    likes = one("SELECT COUNT(*) FROM post_actions WHERE message=? AND action='curtir'", row["message"])[0]
    return PublicationView(author["theme"] if author else "claro", likes)


class PublicationView(discord.ui.View):
    def __init__(self, theme="claro", likes=0):
        super().__init__(timeout=None)
        for button, name, fallback in (
            (self.like, "curtir", "❤️"),
            (self.comment, "comentar", "💬"),
            (self.bookmark, "salvar", "🔖"),
        ):
            button.emoji = ACTION_ICONS.get((name, theme), fallback)
        if likes:
            self.like.label = f"Curtir · {likes}"

    @discord.ui.button(label="Curtir", custom_id="perfis:post:like")
    async def like(self, interaction, _button):
        async with operation(interaction):
            row = publication_for(interaction, interaction.message.id)
            active = toggle_post_action(row["message"], interaction.user.id, "curtir")
            await interaction.message.edit(view=publication_view(row))
            if active:
                actor = profile(interaction.guild_id, interaction.user.id)
                await notify_reaction(row, actor, "❤️")
            await respond(interaction, "Publicação curtida." if active else "Curtida removida.")

    @discord.ui.button(label="Comentar", custom_id="perfis:post:comment")
    async def comment(self, interaction, _button):
        try:
            publication_for(interaction, interaction.message.id)
        except UserError as exc:
            await respond(interaction, str(exc))
            return
        await interaction.response.send_modal(CommentForm(interaction.message.id))

    @discord.ui.button(label="Salvar", custom_id="perfis:post:save")
    async def bookmark(self, interaction, _button):
        async with operation(interaction):
            row = publication_for(interaction, interaction.message.id)
            active = toggle_post_action(row["message"], interaction.user.id, "salvar")
            await respond(interaction, "Salvo em /perfis salvos." if active else "Removido dos seus salvos.")


def toggle_post_action(message_id, member_id, action):
    with db:
        key = (message_id, member_id, action)
        deleted = db.execute("DELETE FROM post_actions WHERE message=? AND member=? AND action=?", key).rowcount
        if not deleted:
            db.execute("INSERT INTO post_actions VALUES(?,?,?)", key)
    return not deleted


class CommentForm(discord.ui.Modal, title="Comentar publicação"):
    body = discord.ui.TextInput(label="Comentário", style=discord.TextStyle.paragraph, max_length=500)

    def __init__(self, message_id):
        super().__init__()
        self.message_id = message_id

    async def on_submit(self, interaction):
        async with operation(interaction):
            publication_for(interaction, self.message_id)
            author = profile(interaction.guild_id, interaction.user.id)
            body = self.body.value.strip()
            if not body:
                raise UserError("Digite um comentário.")
            message = await interaction.channel.fetch_message(self.message_id)
            await message.reply(f'**@{escape(author["handle"])}** comentou:\n{escape(body)}',
                                allowed_mentions=MENTIONS, mention_author=False)
            await respond(interaction, "Comentário publicado.")


def channel_profile(channel_id):
    row = one("SELECT * FROM profiles WHERE channel=?", channel_id)
    if row is None:
        raise UserError("Este perfil não está disponível.")
    return row


def recent_posts(row, highlights=False):
    filter_sql = " AND highlight IS NOT NULL" if highlights else " AND highlight_only=0"
    return db.execute(
        "SELECT * FROM posts WHERE guild=? AND member=? AND channel=?" + filter_sql
        + " ORDER BY message DESC LIMIT ?", (row["guild"], row["member"], row["channel"], 4 if highlights else 5)
    ).fetchall()


async def send_post_links(interaction, highlights):
    row = channel_profile(interaction.channel_id)
    links = []
    for item in recent_posts(row, highlights):
        try:
            await interaction.channel.fetch_message(item["message"])
        except discord.NotFound:
            continue
        title = escape(item["highlight"] if highlights else item["title"])
        links.append(f'• [{title}]({jump(item["guild"], item["channel"], item["message"])})')
    label = "Destaques" if highlights else "Publicações recentes"
    await respond(interaction, f"**{label}**\n" + "\n".join(links) if links else "Ainda não há fotos nesta seção.")


async def post_thumbnail(channel, item):
    if item["preview"]:
        return item["preview"]
    try:
        msg = await channel.fetch_message(item["message"])
        if msg.attachments:
            data = await read_image(msg.attachments[0], "preview")
            save("UPDATE posts SET preview=? WHERE message=?", data, item["message"])
            return data
    except (discord.NotFound, UserError):
        return None
    return None


async def update_panel(guild, channel, row):
    posts = recent_posts(row)
    highlights = recent_posts(row, highlights=True)
    post_images = [await post_thumbnail(channel, item) for item in posts]
    highlight_images = [
        (item["highlight"], item["highlight_cover"] or await post_thumbnail(channel, item))
        for item in highlights
    ]
    published = one("SELECT COUNT(*) FROM posts WHERE guild=? AND member=? AND channel=? AND highlight_only=0",
                    guild.id, row["member"], channel.id)[0]
    followers = one("SELECT COUNT(*) FROM follows WHERE guild=? AND target=?", guild.id, row["member"])[0]
    following = one("SELECT COUNT(*) FROM follows WHERE guild=? AND follower=?", guild.id, row["member"])[0]
    bio = discord.utils.escape_mentions(row["bio"])
    lines = [styled(row["full_name"], row["style"]),
             f"**{followers}** seguidores · **{published}** posts · **{following}** seguindo"]
    if bio:
        lines.append(bio)
    if row["link"]:
        lines.append(f'🔗 <{row["link"]}>')
    lines.append("Reaja com ❤️ a este painel para seguir.")
    if row["verified"]:
        lines.insert(0, "Perfil verificado")
    accent = int(profile_accent(row["theme"], row["gallery_colour"])[1:], 16)
    embed = discord.Embed(title=f'@{escape(row["handle"])}', description="\n\n".join(lines),
                          colour=accent)
    embed.set_thumbnail(url="attachment://avatar.png")
    ring = await asyncio.to_thread(avatar_with_ring, row["avatar"], row["frame"], row["verified"])
    grid = await asyncio.to_thread(gallery, highlight_images, post_images, row["theme"],
                                   row["gallery_layout"], row["gallery_colour"])
    files = [discord.File(BytesIO(ring), filename="avatar.png"),
             discord.File(BytesIO(grid), filename="galeria.png")]
    embed.set_image(url="attachment://galeria.png")
    embeds = [embed]
    if row["cover"]:
        files.append(discord.File(BytesIO(row["cover"]), filename="capa.jpg"))
        banner = discord.Embed(colour=accent)
        banner.set_image(url="attachment://capa.jpg")
        embeds.insert(0, banner)
    if row["panel"]:
        try:
            message = await channel.fetch_message(row["panel"])
        except discord.NotFound:
            message = None
        if message is not None:
            try:
                await message.edit(embeds=embeds, attachments=files, view=ProfileView(row["theme"]), allowed_mentions=MENTIONS)
                if not any(str(reaction.emoji) == PROFILE_LIKE and reaction.me for reaction in message.reactions):
                    await message.add_reaction(PROFILE_LIKE)
                if not message.pinned:
                    await message.pin()
                return
            finally:
                for file in files:
                    file.close()
    message = await channel.send(embeds=embeds, files=files, view=ProfileView(row["theme"]), allowed_mentions=MENTIONS)
    save("UPDATE profiles SET panel=? WHERE guild=? AND member=?", message.id, guild.id, row["member"])
    await message.add_reaction(PROFILE_LIKE)
    await message.pin()


class Vitrine(discord.Client):
    async def setup_hook(self):
        self.add_view(ProfileView())
        self.add_view(PublicationView())
        try:
            existing = {emoji.name: emoji for emoji in await self.fetch_application_emojis()}
            for theme in ("claro", "escuro"):
                for action in ("curtir", "comentar", "salvar"):
                    name = f"perfis_{action}_{theme}"
                    emoji = existing.get(name)
                    if emoji is None:
                        try:
                            emoji = await self.create_application_emoji(
                                name=name, image=(ICON_DIR / f"{action}_{theme}.png").read_bytes()
                            )
                        except OSError:
                            log.warning("Ícone local indisponível para %s. Usando emoji padrão.", name)
                            continue
                        except discord.HTTPException:
                            log.exception("Falha ao registrar o emoji %s", name)
                            continue
                    ACTION_ICONS[(action, theme)] = discord.PartialEmoji(name=emoji.name, id=emoji.id)
        except discord.HTTPException:
            log.exception("Não foi possível carregar os emojis do aplicativo.")
        synced = await tree.sync(guild=GUILD)
        log.info("Comandos sincronizados no servidor %s: %s", GUILD.id,
                 ", ".join(f"/{command.name}" for command in synced))


intents = discord.Intents.none()
intents.guilds = True
intents.guild_reactions = True
intents.guild_messages = True
bot = Vitrine(intents=intents, allowed_mentions=MENTIONS)
tree = app_commands.CommandTree(bot)
group = app_commands.Group(name="perfis", description="Perfis, publicações e mensagens")
tree.add_command(group, guild=GUILD)


@group.command(name="configurar", description="Cria o cargo e as categorias do PERFIS")
@app_commands.default_permissions(manage_guild=True)
async def configure(interaction: discord.Interaction):
    async with operation(interaction):
        if not interaction.user.guild_permissions.manage_guild:
            raise UserError("Você precisa da permissão Gerenciar Servidor.")
        guild = interaction.guild
        save("INSERT OR IGNORE INTO settings(guild) VALUES (?)", guild.id)
        row = settings(guild)
        if guild.get_role(row["role"]) is None:
            role = await guild.create_role(name="PERFIS · Registrados")
            save("UPDATE settings SET role=? WHERE guild=?", role.id, guild.id)
        if await channel_from(guild, row["profiles"]) is None:
            category = await guild.create_category("PERFIS · Perfis")
            save("UPDATE settings SET profiles=? WHERE guild=?", category.id, guild.id)
        if await channel_from(guild, row["directs"]) is None:
            category = await guild.create_category("PERFIS · Mensagens", overwrites=private_permissions(guild))
            save("UPDATE settings SET directs=? WHERE guild=?", category.id, guild.id)
        await respond(interaction, "PERFIS configurado. Use /perfis cadastrar para criar seu perfil.")


async def provision_profile(guild, member, row):
    config = settings(guild)
    role = guild.get_role(config["role"])
    category = await channel_from(guild, config["profiles"])
    if role is None or not isinstance(category, discord.CategoryChannel):
        raise UserError("Peça à administração para concluir /perfis configurar.")
    if role not in member.roles:
        await member.add_roles(role)
    channel = await channel_from(guild, row["channel"])
    if channel is None:
        overwrites = private_permissions(guild)
        overwrites[role] = discord.PermissionOverwrite(
            view_channel=True, read_message_history=True, add_reactions=True,
            send_messages=False, use_application_commands=True, create_public_threads=False,
            create_private_threads=False, send_messages_in_threads=False,
        )
        overwrites[guild.me].embed_links = True
        channel = await guild.create_text_channel(
            row["handle"], category=category, topic=f'@{row["handle"]}', overwrites=overwrites
        )
        save("UPDATE profiles SET channel=?, panel=NULL WHERE guild=? AND member=?",
             channel.id, guild.id, member.id)
        row = profile(guild.id, member.id)
    if channel.name != row["handle"] or channel.topic != f'@{row["handle"]}':
        await channel.edit(name=row["handle"], topic=f'@{row["handle"]}')
    await update_panel(guild, channel, row)
    return channel


@group.command(name="cadastrar", description="Cria seu perfil e atribui o cargo de registrado")
@app_commands.describe(
    usuario="Nome exclusivo que também dará nome ao seu canal",
    foto="Cole ou arraste a imagem para este campo como anexo",
    foto_url="Link direto HTTPS da foto, como alternativa ao anexo",
    nome_completo="Nome exibido no perfil. Se omitido, será usado o nome de usuário",
)
async def register(
    interaction: discord.Interaction,
    usuario: app_commands.Range[str, 3, 25] | None = None,
    nome_completo: app_commands.Range[str, 1, 80] | None = None,
    foto: discord.Attachment | None = None,
    bio: app_commands.Range[str, 1, 200] | None = None,
    foto_url: app_commands.Range[str, 1, 2000] | None = None,
):
    async with operation(interaction):
        guild, member = interaction.guild, interaction.user
        settings(guild)
        existing = profile(guild.id, member.id)
        if existing is None:
            if not usuario or (foto is None and foto_url is None):
                raise UserError("Informe seu usuario e adicione a imagem em foto ou foto_url.")
            handle = clean_handle(usuario)
            if one("SELECT 1 FROM profiles WHERE guild=? AND handle=?", guild.id, handle):
                raise UserError("Esse @ já está em uso.")
            avatar = await read_image_source(foto, foto_url, "avatar")
            save("INSERT INTO profiles(guild,member,handle,full_name,bio,style,avatar) VALUES(?,?,?,?,?,?,?)",
                 guild.id, member.id, handle, nome_completo or handle, bio or "", "normal", avatar)
            existing = profile(guild.id, member.id)
        elif existing["panel"] and await channel_from(guild, existing["channel"]) is not None:
            raise UserError("Você já tem perfil. Use /perfis editar para fazer alterações.")
        channel = await provision_profile(guild, member, existing)
        await respond(interaction, f"Seu perfil está em {channel.mention}.")


@group.command(name="editar", description="Altera o @, nome, bio, estilo, foto ou capa")
@app_commands.choices(fonte=[
    app_commands.Choice(name="Padrão", value="normal"),
    app_commands.Choice(name="Negrito", value="negrito"),
    app_commands.Choice(name="Itálico forte", value="italico"),
    app_commands.Choice(name="Sem serifa", value="sem_serifa"),
    app_commands.Choice(name="Monoespaçada", value="monoespacada"),
])
@app_commands.choices(
    tema=[app_commands.Choice(name="Claro", value="claro"), app_commands.Choice(name="Escuro", value="escuro")],
    moldura=[app_commands.Choice(name=name, value=value) for name, value in (
        ("Gradiente", "gradiente"), ("Lilás", "lilas"), ("Dourada", "dourada"), ("Sem moldura", "sem")
    )],
)
@app_commands.choices(
    cor_galeria=[app_commands.Choice(name=label, value=key)
                 for key, (label, _) in GALLERY_COLOURS.items()],
    layout_galeria=[app_commands.Choice(name=label, value=key)
                    for key, (label, _) in GALLERY_LAYOUTS.items()],
)
async def edit_profile(
    interaction: discord.Interaction,
    usuario: app_commands.Range[str, 3, 25] | None = None,
    nome_completo: app_commands.Range[str, 1, 80] | None = None,
    bio: app_commands.Range[str, 1, 200] | None = None,
    fonte: str | None = None,
    foto: discord.Attachment | None = None,
    capa: discord.Attachment | None = None,
    tirar_capa: bool = False,
    limpar_bio: bool = False,
    link: app_commands.Range[str, 1, 250] | None = None,
    tirar_link: bool = False,
    tema: str | None = None,
    moldura: str | None = None,
    cor_galeria: str | None = None,
    layout_galeria: str | None = None,
    restaurar_cor_galeria: bool = False,
):
    async with operation(interaction):
        guild, member = interaction.guild, interaction.user
        row = require_own_channel(interaction)
        if cor_galeria and restaurar_cor_galeria:
            raise UserError("Escolha entre aplicar uma cor ou voltar à cor padrão.")
        gallery_colour = None if restaurar_cor_galeria else (cor_galeria or row["gallery_colour"])
        handle = clean_handle(usuario) if usuario else row["handle"]
        if one("SELECT 1 FROM profiles WHERE guild=? AND handle=? AND member<>?", guild.id, handle, member.id):
            raise UserError("Esse @ já está em uso.")
        if (capa and tirar_capa) or (bio and limpar_bio):
            raise UserError("Escolha entre substituir ou remover a capa ou a bio.")
        if link and tirar_link:
            raise UserError("Escolha entre trocar ou remover o link.")
        if link:
            try:
                url = urlsplit(link)
                valid = (url.scheme in ("http", "https") and url.hostname and not url.username
                         and not re.search(r"[\s<>]", link))
            except ValueError:
                valid = False
            if not valid:
                raise UserError("Envie um link válido começando com https:// ou http://.")
        avatar = await read_image(foto, "avatar") if foto else row["avatar"]
        cover = await read_image(capa, "cover") if capa else (None if tirar_capa else row["cover"])
        save("UPDATE profiles SET handle=?,full_name=?,bio=?,style=?,avatar=?,cover=?,link=?,theme=?,frame=?,gallery_layout=?,gallery_colour=? WHERE guild=? AND member=?",
             handle, nome_completo or row["full_name"], "" if limpar_bio else (bio or row["bio"]),
             fonte or row["style"], avatar, cover, None if tirar_link else (link or row["link"]),
             tema or row["theme"], moldura or row["frame"], layout_galeria or row["gallery_layout"],
             gallery_colour, guild.id, member.id)
        channel = await provision_profile(guild, member, profile(guild.id, member.id))
        if tema:
            await refresh_publication_icons(guild.id, channel)
        await respond(interaction, f"Perfil atualizado em {channel.mention}.")


@tree.command(name="capa", description="Adiciona ou troca a capa do seu perfil", guild=GUILD)
@app_commands.describe(
    imagem="Cole ou envie uma imagem como anexo",
    url="Cole o link direto HTTPS da imagem",
)
async def set_cover(
    interaction: discord.Interaction,
    imagem: discord.Attachment | None = None,
    url: app_commands.Range[str, 1, 2000] | None = None,
):
    async with operation(interaction):
        require_own_channel(interaction)
        cover = await read_image_source(imagem, url, "cover")
        guild, member = interaction.guild, interaction.user
        save("UPDATE profiles SET cover=? WHERE guild=? AND member=?", cover, guild.id, member.id)
        channel = await provision_profile(guild, member, profile(guild.id, member.id))
        await respond(interaction, f"Capa atualizada no painel de {channel.mention}.")


@group.command(name="publicar", description="Publica uma imagem com legenda no seu perfil")
async def post(
    interaction: discord.Interaction,
    foto: discord.Attachment,
    legenda: app_commands.Range[str, 1, 1000] | None = None,
):
    async with operation(interaction):
        guild, member = interaction.guild, interaction.user
        row = require_own_channel(interaction)
        channel = await channel_from(guild, row["channel"])
        if channel is None:
            raise UserError("Use /perfis cadastrar para recuperar seu perfil.")
        image = await read_image(foto, "post")
        embed = discord.Embed(title=f'@{escape(row["handle"])}', description=escape(legenda or ""),
                              colour=0x956C9E)
        embed.set_image(url="attachment://publicacao.jpg")
        message = await channel.send(embed=embed, file=discord.File(BytesIO(image), filename="publicacao.jpg"),
                                     view=PublicationView(row["theme"]))
        preview = await asyncio.to_thread(render_image, image, "preview")
        save("INSERT INTO posts(message,guild,member,channel,title,preview) VALUES(?,?,?,?,?,?)",
             message.id, guild.id, member.id, channel.id, (legenda or "Publicação")[:50], preview)
        await update_panel(guild, channel, row)
        await respond(interaction, f"[Ver publicação]({message.jump_url})")


async def refresh_publication_icons(guild_id, channel):
    rows = db.execute("SELECT * FROM posts WHERE guild=? AND channel=? AND highlight_only=0",
                      (guild_id, channel.id)).fetchall()
    for row in rows:
        try:
            message = await channel.fetch_message(row["message"])
            await message.edit(view=publication_view(row))
        except discord.NotFound:
            continue


@group.command(name="salvos", description="Mostra suas publicações salvas em privado")
async def saved_posts(interaction: discord.Interaction):
    async with operation(interaction):
        require_profile(interaction.guild_id, interaction.user.id)
        rows = db.execute(
            "SELECT p.* FROM posts p JOIN post_actions a ON a.message=p.message "
            "WHERE p.guild=? AND a.member=? AND a.action='salvar' ORDER BY a.rowid DESC LIMIT 12",
            (interaction.guild_id, interaction.user.id),
        ).fetchall()
        links = [
            f'• [{escape(row["title"])}]({jump(row["guild"], row["channel"], row["message"])})'
            for row in rows
        ]
        await respond(interaction, "**Publicações salvas**\n" + "\n".join(links)
                      if links else "Você ainda não salvou publicações.")


@group.command(name="destaque", description="Adiciona, renomeia ou remove um destaque de uma publicação")
async def highlight(
    interaction: discord.Interaction,
    publicacao: app_commands.Range[str, 1, 150] | None = None,
    titulo: app_commands.Range[str, 1, 50] | None = None,
    remover: bool = False,
    capa: discord.Attachment | None = None,
):
    async with operation(interaction):
        guild, member = interaction.guild, interaction.user
        row = require_own_channel(interaction)
        if publicacao is None:
            if remover or not capa or not titulo:
                raise UserError("Para criar um destaque independente, envie a foto em capa e informe o título.")
            image = await read_image(capa, "post")
            thumb = await asyncio.to_thread(render_image, image, "preview")
            embed = discord.Embed(title=f"⭐ {escape(titulo)}", colour=0x438C80)
            embed.set_image(url="attachment://destaque.jpg")
            message = await interaction.channel.send(
                embed=embed, file=discord.File(BytesIO(image), filename="destaque.jpg")
            )
            save("INSERT INTO posts(message,guild,member,channel,title,highlight,preview,highlight_only) "
                 "VALUES(?,?,?,?,?,?,?,1)",
                 message.id, guild.id, member.id, row["channel"], titulo, titulo, thumb)
            await update_panel(guild, interaction.channel, row)
            await respond(interaction, f"[Ver destaque]({message.jump_url})")
            return
        match = re.fullmatch(r"(?:https://(?:[a-z]+\.)?discord(?:app)?\.com/channels/\d+/\d+/)?([0-9]{15,19})/?",
                             publicacao.strip())
        if not match or int(match[1]) >= 2**63:
            raise UserError("Cole o link ou o ID da publicação.")
        item = one("SELECT * FROM posts WHERE message=? AND guild=? AND member=? AND channel=?",
                   int(match[1]), guild.id, member.id, row["channel"])
        if item is None:
            raise UserError("Escolha uma publicação do seu perfil.")
        channel = await channel_from(guild, item["channel"])
        try:
            if channel is None:
                raise UserError("O canal da publicação foi removido.")
            await channel.fetch_message(item["message"])
        except discord.NotFound as exc:
            raise UserError("A publicação foi removida.") from exc
        title = None if remover else (titulo or item["title"])
        cover = None if remover else (await read_image(capa, "preview") if capa else item["highlight_cover"])
        save("UPDATE posts SET highlight=?,highlight_cover=? WHERE message=?", title, cover, item["message"])
        await update_panel(guild, channel, row)
        await respond(interaction, "Destaque removido." if remover else "Disponível no botão ⭐ Destaques.")


async def open_direct(interaction, recipient):
    guild, sender = interaction.guild, interaction.user
    if sender.id == recipient:
        raise UserError("Escolha outro perfil.")
    require_profile(guild.id, sender.id)
    recipient_row = require_profile(guild.id, recipient)
    try:
        target = guild.get_member(recipient) or await guild.fetch_member(recipient)
    except discord.NotFound as exc:
        raise UserError("Este membro saiu do servidor.") from exc
    first, second = sorted((sender.id, recipient))
    existing = one("SELECT channel FROM directs WHERE guild=? AND first=? AND second=?", guild.id, first, second)
    channel = await channel_from(guild, existing["channel"]) if existing else None
    if channel is None:
        category = await channel_from(guild, settings(guild)["directs"])
        if not isinstance(category, discord.CategoryChannel):
            raise UserError("Peça à administração para executar /perfis configurar.")
        overwrites = private_permissions(guild, sender, target)
        channel = await guild.create_text_channel(
            f'direta-{recipient_row["handle"]}', category=category, overwrites=overwrites
        )
        save("INSERT OR REPLACE INTO directs VALUES(?,?,?,?)", guild.id, first, second, channel.id)
        await channel.send(f"{sender.mention} abriu esta conversa com {target.mention}.",
                           allowed_mentions=discord.AllowedMentions(users=[target]))
    await respond(interaction, f"Sua conversa está em {channel.mention}.")


@group.command(name="mensagem", description="Abre uma conversa privada usando o @ do PERFIS")
async def direct(interaction: discord.Interaction, usuario: app_commands.Range[str, 3, 25]):
    async with operation(interaction):
        row = one("SELECT member FROM profiles WHERE guild=? AND handle=?",
                  interaction.guild_id, clean_handle(usuario))
        if row is None:
            raise UserError("Esse @ não foi encontrado.")
        await open_direct(interaction, row["member"])


@group.command(name="notificacoes", description="Mostra suas reações recentes")
async def notifications(interaction: discord.Interaction):
    async with operation(interaction):
        require_profile(interaction.guild_id, interaction.user.id)
        rows = db.execute(
            "SELECT a.*, p.channel FROM activity a JOIN posts p ON p.message=a.message "
            "WHERE a.guild=? AND a.owner=? ORDER BY a.created DESC LIMIT 12",
            (interaction.guild_id, interaction.user.id),
        )
        items = [
            f'{row["emoji"]} <@{row["actor"]}> reagiu à [publicação]({jump(row["guild"], row["channel"], row["message"])})'
            for row in rows
        ]
        await respond(interaction, "**Atividade recente**\n" + "\n".join(items) if items else "Nenhuma reação recebida ainda.")


@group.command(name="verificar", description="Concede ou remove o selo de verificação de um perfil")
@app_commands.default_permissions(manage_guild=True)
async def verify(interaction: discord.Interaction, usuario: app_commands.Range[str, 3, 25],
                 verificado: bool = True):
    async with operation(interaction):
        if not interaction.user.guild_permissions.manage_guild:
            raise UserError("Você precisa da permissão Gerenciar Servidor.")
        row = one("SELECT * FROM profiles WHERE guild=? AND handle=? AND panel IS NOT NULL",
                  interaction.guild_id, clean_handle(usuario))
        if row is None:
            raise UserError("Esse @ não foi encontrado.")
        channel = await channel_from(interaction.guild, row["channel"])
        if channel is None:
            raise UserError("O canal deste perfil foi removido.")
        save("UPDATE profiles SET verified=? WHERE guild=? AND member=?",
             int(verificado), row["guild"], row["member"])
        await update_panel(interaction.guild, channel, profile(row["guild"], row["member"]))
        await respond(interaction, "Selo concedido." if verificado else "Selo removido.")


async def update_follow(payload, active):
    if payload.guild_id != GUILD_ID or str(payload.emoji) != PROFILE_LIKE:
        return False
    async with lock:
        target = one("SELECT * FROM profiles WHERE guild=? AND channel=? AND panel=?",
                     payload.guild_id, payload.channel_id, payload.message_id)
        if target is None:
            return False
        viewer = profile(payload.guild_id, payload.user_id)
        if viewer is None or viewer["panel"] is None or target["member"] == payload.user_id:
            return True
        key = (payload.guild_id, payload.user_id, target["member"])
        with db:
            if active:
                changed = db.execute("INSERT OR IGNORE INTO follows VALUES(?,?,?)", key).rowcount
            else:
                changed = db.execute("DELETE FROM follows WHERE guild=? AND follower=? AND target=?", key).rowcount
        guild = bot.get_guild(payload.guild_id)
        if changed and guild:
            for row in (target, viewer):
                try:
                    channel = await channel_from(guild, row["channel"])
                    if channel:
                        await update_panel(guild, channel, row)
                except discord.HTTPException:
                    log.exception("Falha ao atualizar a contagem do perfil %s", row["member"])
    return True


async def remove_deleted_posts(guild_id, channel_id, message_ids):
    if guild_id != GUILD_ID:
        return
    async with lock:
        row = one("SELECT * FROM profiles WHERE guild=? AND channel=?", guild_id, channel_id)
        if row is None:
            return
        with db:
            db.executemany("DELETE FROM post_actions WHERE message=?", ((mid,) for mid in message_ids))
            db.executemany("DELETE FROM posts WHERE guild=? AND channel=? AND message=?",
                           ((guild_id, channel_id, message_id) for message_id in message_ids))
        if row["panel"] not in message_ids and row["panel"] is not None:
            guild = bot.get_guild(guild_id)
            if guild:
                try:
                    channel = await channel_from(guild, channel_id)
                    if channel:
                        await update_panel(guild, channel, row)
                except discord.HTTPException:
                    log.exception("Falha ao atualizar publicações removidas")


@bot.event
async def on_raw_message_delete(payload):
    if one("SELECT 1 FROM posts WHERE message=?", payload.message_id):
        await remove_deleted_posts(payload.guild_id, payload.channel_id, {payload.message_id})


@bot.event
async def on_raw_bulk_message_delete(payload):
    await remove_deleted_posts(payload.guild_id, payload.channel_id, payload.message_ids)


@bot.event
async def on_raw_reaction_remove(payload):
    await update_follow(payload, active=False)


@bot.event
async def on_raw_reaction_add(payload):
    if payload.guild_id != GUILD_ID or payload.member is None or payload.member.bot:
        return
    if await update_follow(payload, active=True):
        return
    post_row = one("SELECT * FROM posts WHERE message=? AND guild=?", payload.message_id, payload.guild_id)
    actor = one("SELECT member, handle FROM profiles WHERE guild=? AND member=? AND panel IS NOT NULL",
                payload.guild_id, payload.user_id)
    if post_row is None or post_row["member"] == payload.user_id or actor is None:
        return
    await notify_reaction(post_row, actor, str(payload.emoji))


async def notify_reaction(post_row, actor, emoji):
    if post_row["member"] == actor["member"]:
        return
    with db:
        inserted = db.execute("INSERT OR IGNORE INTO activity VALUES(?,?,?,?,?,?)",
                              (post_row["guild"], post_row["member"], actor["member"],
                               post_row["message"], emoji, time.time())).rowcount
    if inserted:
        try:
            owner = bot.get_user(post_row["member"]) or await bot.fetch_user(post_row["member"])
            url = jump(post_row["guild"], post_row["channel"], post_row["message"])
            await owner.send(f'{emoji} **@{escape(actor["handle"])}** reagiu à sua [publicação]({url}).')
        except discord.HTTPException:
            log.info("Notificação salva na caixa de atividade sem entrega por DM.")


if __name__ == "__main__":
    token = os.environ.get("DISCORD_TOKEN")
    if not token or not GUILD_ID:
        raise SystemExit("Preencha DISCORD_TOKEN e DISCORD_GUILD_ID no arquivo .env.")
    bot.run(token)
