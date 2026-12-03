"""
This code is only made for educational and practice purposes. 
Author and Async Development are not responsible for misuse.

GhoSty OwO V4 Alpha Build
Stable Alpha Build Version: 280826.4.1.0

GitHub: https://github.com/WannaBeGhoSt
Discord: https://discord.gg/asMJGgDA7u
"""

import os as brutality_ghosty
import sys
import re
import json as ghostop
import threading
import asyncio
import time as _time
import logging
from datetime import datetime, timedelta

if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
if hasattr(sys.stderr, 'reconfigure'):
    try:
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

brutality_ghosty.system("pip install -r requirements.txt")

from colorama import Fore, Style, init
import discord

logging.getLogger("discord").setLevel(logging.CRITICAL)
logging.getLogger("discord.http").setLevel(logging.CRITICAL)
logging.getLogger("discord.gateway").setLevel(logging.CRITICAL)
logging.getLogger("discord.state").setLevel(logging.CRITICAL)

init(autoreset=True)

from core.ui import (
    render_header,
    clear_screen,
    log_info,
    log_warn,
    log_error,
    log_success,
    log_worker_start,
    log_worker_ready,
    log_controller_ready,
    log_disconnect,
    log_resumed,
    log_retry,
    log_fatal_error,
    log_net_error,
    log_event_error,
    log_shutdown,
)

_RETRY_DELAY_INITIAL  = 5    
_RETRY_DELAY_MAX      = 60 
_RETRY_DELAY_FACTOR   = 2  

_FATAL_EXCEPTIONS = (
    discord.LoginFailure,
    discord.Forbidden, 
)

tokens_file = "tokens.txt"
if not brutality_ghosty.path.exists(tokens_file):
    log_error("tokens.txt not found! Create a tokens.txt file with one token per line.")
    sys.exit(1)

with open(tokens_file, "r") as f:
    raw_token_lines = f.readlines()

token_entries = []
for slot_num, raw_line in enumerate(raw_token_lines, start=1):
    stripped = raw_line.strip()
    if stripped and not stripped.startswith("#"):
        token_entries.append((slot_num, stripped))

# empty tokens.txt is allowed — public panel can append workers at runtime
if not token_entries:
    log_warn("tokens.txt empty at boot — waiting for panel to add workers.")


def _parse_channel_line(raw_line):

    line = raw_line.strip()

    if not line or line.startswith("#"):
        return None

    discord_link_match = re.search(r'/channels/\d+/(\d+)', line)
    if discord_link_match:
        return int(discord_link_match.group(1))

    if re.fullmatch(r'\d+', line):
        return int(line)

    log_warn(f"channels.txt: Unrecognised line (skipped): {repr(line)}")
    return None


channels_map = {}
channels_file = "channels.txt"

if brutality_ghosty.path.exists(channels_file):
    with open(channels_file, "r") as f:
        raw_lines = f.readlines()

    worker_idx = 0
    for raw_line in raw_lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            worker_idx += 1
            channels_map[worker_idx] = None
            continue
        worker_idx += 1
        ch_id = _parse_channel_line(raw_line)
        channels_map[worker_idx] = ch_id

    valid_channels = [v for v in channels_map.values() if v is not None]
    if not valid_channels:
        channels_map = {}
else:
    valid_channels = []

config_file = "config.json"
main_token = None
web_dashboard_enabled = True
if brutality_ghosty.path.exists(config_file):
    try:
        with open(config_file, "r") as f:
            config = ghostop.load(f)
        main_token = config.get("MAIN_TOKEN", "").strip()
        web_dashboard_enabled = config.get("WEB_DASHBOARD", True)
    except Exception as e:
        log_warn(f"Could not read config.json: {e}")


clear_screen()

print(render_header(
    worker_count=len(token_entries),
    channel_count=len(valid_channels),
    has_main_ctrl=bool(main_token),
))


from core.utils import create_bot
from core.heart import (
    WorkerState, WorkerManager, manager,
    register_commands, register_main_commands,
    _run_farming_loop, PseudoCtx,
)

has_any_channel = any(v is not None for v in channels_map.values())
manager.set_has_channels_config(has_any_channel)

if main_token:
    manager.set_main_token(main_token)


def run_worker(worker_number, token):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    label = f"[W#{worker_number:02d}]"
    retry_delay = _RETRY_DELAY_INITIAL
    attempt = 0

    while True:
        attempt += 1
        if attempt > 1:
            log_retry(label, retry_delay, attempt)
            _time.sleep(retry_delay)
            retry_delay = min(retry_delay * _RETRY_DELAY_FACTOR, _RETRY_DELAY_MAX)

        try:
            bot = create_bot(worker_number)
            if attempt == 1:
                ws = WorkerState(worker_number)
                ws.bot = bot
                ws.auto_start_channel_id = channels_map.get(worker_number, None)
                manager.register_worker(ws)
                register_commands(bot, ws)
            else:
                ws = manager.get_worker(worker_number)
                ws.bot = bot
                bot = create_bot(worker_number)
                ws.bot = bot
                register_commands(bot, ws)

            @bot.event
            async def on_ready():
                ws.username = str(bot.user)
                retry_delay_ref = _RETRY_DELAY_INITIAL
                log_worker_ready(worker_number, str(bot.user), ws.auto_start_channel_id)

            @bot.event
            async def on_disconnect():
                log_disconnect(label)

            @bot.event
            async def on_resumed():
                log_resumed(label)

            @bot.event
            async def on_error(event, *args, **kwargs):
                import traceback
                log_event_error(label, event)
                traceback.print_exc()

            @bot.listen('on_message')
            async def parse_cookie_cooldown(message):
                if message.author.id == 408785106942164992:
                    content = message.content
                    if not content:
                        return
                    
                    if "You got a cookie from" in content:
                        if f"<@{bot.user.id}>" in content or f"<@!{bot.user.id}>" in content:
                            sender_part = content.split("You got a cookie from")[-1]
                            if str(bot.user.id) in sender_part:
                                ws.cookie_reset_time = datetime.now() + timedelta(hours=24)
                                log_info(f"{label} Cookie sent successfully! Reset in 24H.")
                                
                    elif "Nu! You need to wait" in content:
                        name_match = False
                        if hasattr(bot.user, 'display_name') and bot.user.display_name and bot.user.display_name in content:
                            name_match = True
                        elif bot.user.name in content:
                            name_match = True
                            
                        if name_match:
                            import re
                            hours, minutes, seconds = 0, 0, 0
                            h_match = re.search(r'(\d+)H', content)
                            m_match = re.search(r'(\d+)M', content)
                            s_match = re.search(r'(\d+)S', content)
                            if h_match: hours = int(h_match.group(1))
                            if m_match: minutes = int(m_match.group(1))
                            if s_match: seconds = int(s_match.group(1))
                            
                            total_seconds = hours * 3600 + minutes * 60 + seconds
                            if total_seconds > 0:
                                ws.cookie_reset_time = datetime.now() + timedelta(seconds=total_seconds)
                                log_warn(f"{label} Cookie failed. Cooldown: {hours}H {minutes}M {seconds}S.")

            log_worker_start(worker_number)
            bot.run(token, log_handler=None)
            break

        except _FATAL_EXCEPTIONS as e:
            log_fatal_error(label, e)
            break

        except (OSError, ConnectionResetError, TimeoutError) as e:
            log_net_error(label, e)

        except Exception as e:
            log_net_error(label, e)

    loop.close()

def run_main_controller(token):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    label = "[MAIN-CTRL]"
    retry_delay = _RETRY_DELAY_INITIAL
    attempt = 0

    while True:
        attempt += 1
        if attempt > 1:
            log_retry(label, retry_delay, attempt)
            _time.sleep(retry_delay)
            retry_delay = min(retry_delay * _RETRY_DELAY_FACTOR, _RETRY_DELAY_MAX)

        try:
            bot = create_bot(0)
            register_main_commands(bot)

            @bot.event
            async def on_ready():
                log_controller_ready(str(bot.user))

            @bot.event
            async def on_disconnect():
                log_disconnect(label)

            @bot.event
            async def on_resumed():
                log_resumed(label)

            @bot.event
            async def on_error(event, *args, **kwargs):
                import traceback
                log_event_error(label, event)
                traceback.print_exc()

            bot.run(token, log_handler=None)

            break

        except _FATAL_EXCEPTIONS as e:
            log_fatal_error(label, e)
            break

        except (OSError, ConnectionResetError, TimeoutError) as e:
            log_net_error(label, e)

        except Exception as e:
            log_net_error(label, e)

    loop.close()

threads = []

if web_dashboard_enabled:
    try:
        from dashboard.app import start_server
        dash_t = threading.Thread(target=start_server, daemon=True, name="Dashboard")
        dash_t.start()
        threads.append(dash_t)
    except Exception as e:
        print(f"Failed to start dashboard: {e}")

for slot_num, token in token_entries:
    t = threading.Thread(target=run_worker, args=(slot_num, token), daemon=True, name=f"Worker-{slot_num}")
    t.start()
    threads.append(t)

if main_token:
    _time.sleep(2)
    t = threading.Thread(target=run_main_controller, args=(main_token,), daemon=True, name="MainController")
    t.start()
    threads.append(t)



# ═══════════════════════════════════════════════════════════════════════════
# PUBLIC FARM PANEL (disnake) — same process as selfbots
# Concept: one entrypoint, bot panel starts workers (fitlab-style)
# ═══════════════════════════════════════════════════════════════════════════

GUILD_ID = 1517465560579838072
FARM_CHANNEL_ID = 1568667436742484099
WORKERS_JSON = "workers.json"

def _read_lines(path):
    if not brutality_ghosty.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return [ln.rstrip("\n") for ln in f.readlines()]

def _write_lines(path, lines):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))

def _load_workers_json():
    if not brutality_ghosty.path.exists(WORKERS_JSON):
        return {}
    try:
        with open(WORKERS_JSON, "r", encoding="utf-8") as f:
            return ghostop.load(f)
    except Exception:
        return {}

def _save_workers_json(data):
    with open(WORKERS_JSON, "w", encoding="utf-8") as f:
        ghostop.dump(data, f, indent=2)

def spawn_worker_now(token, channel_id=None):
    """Shared spawn used by panel (immediate) and file watcher."""
    global _next_slot, channels_map
    with _file_lock:
        if token in _active_tokens:
            return _active_tokens[token]
        slot = _next_slot
        _next_slot += 1
        _active_tokens[token] = slot
        if channel_id is not None:
            channels_map[slot] = int(channel_id) if channel_id else None
        else:
            _reload_channels_map()
        log_info(f"Spawn worker slot {slot} (channel={channels_map.get(slot)})")
        t = threading.Thread(
            target=run_worker,
            args=(slot, token),
            daemon=True,
            name=f"Worker-{slot}",
        )
        t.start()
        threads.append(t)
        return slot

def append_worker_files(user_id, token, channel_id):
    tokens = _read_lines(tokens_file)
    channels = _read_lines(channels_file)
    while len(channels) < len(tokens):
        channels.append("")
    tokens.append(token.strip())
    channels.append(str(channel_id))
    _write_lines(tokens_file, tokens)
    _write_lines(channels_file, channels)
    workers = _load_workers_json()
    workers[str(user_id)] = {
        "token": token.strip(),
        "channel_id": str(channel_id),
        "index": len(tokens) - 1,
    }
    _save_workers_json(workers)
    return len(tokens) - 1

def remove_worker_files(user_id):
    workers = _load_workers_json()
    key = str(user_id)
    if key not in workers:
        return False
    entry = workers.pop(key)
    idx = entry.get("index")
    tokens = _read_lines(tokens_file)
    channels = _read_lines(channels_file)
    token = entry.get("token", "")
    removed = False
    if isinstance(idx, int) and 0 <= idx < len(tokens):
        tokens.pop(idx)
        if idx < len(channels):
            channels.pop(idx)
        for uid, w in workers.items():
            if isinstance(w.get("index"), int) and w["index"] > idx:
                w["index"] -= 1
        removed = True
    elif token in tokens:
        i = tokens.index(token)
        tokens.pop(i)
        if i < len(channels):
            channels.pop(i)
        for uid, w in workers.items():
            if isinstance(w.get("index"), int) and w["index"] > i:
                w["index"] -= 1
        removed = True
    if removed:
        _write_lines(tokens_file, tokens)
        _write_lines(channels_file, channels)
        _save_workers_json(workers)
        # drop from active so watcher won't keep it; running thread dies on invalid/kill
        with _file_lock:
            _active_tokens.pop(token, None)
    else:
        _save_workers_json(workers)
    return removed

def user_has_session(user_id):
    return str(user_id) in _load_workers_json()

async def _validate_token(token):
    import aiohttp
    headers = {"Authorization": token.strip(), "Content-Type": "application/json"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                "https://discord.com/api/v10/users/@me",
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=12),
            ) as resp:
                if resp.status == 200:
                    return await resp.json()
    except Exception:
        pass
    return None

async def _validate_channel_access(token, channel_id):
    import aiohttp
    headers = {"Authorization": token.strip(), "Content-Type": "application/json"}
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"https://discord.com/api/v10/channels/{channel_id}",
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=12),
            ) as resp:
                return resp.status == 200
    except Exception:
        pass
    return False

def run_farm_panel():
    """disnake bot in its own thread — panel only, workers live in main threads."""
    try:
        import disnake
        from disnake.ext import commands, tasks
    except ImportError:
        log_error("disnake not installed. pip install disnake")
        return

    bot_token = brutality_ghosty.environ.get("BOT_TOKEN", "").strip()
    if not bot_token:
        log_warn("BOT_TOKEN env not set — public farm panel disabled.")
        return

    # Python 3.10+ / 3.14: threads have no default event loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    intents = disnake.Intents.default()
    intents.message_content = True
    intents.guilds = True
    farm_bot = commands.Bot(command_prefix=".", intents=intents, help_command=None, test_guilds=[GUILD_ID])

    class AddWorkerModal(disnake.ui.Modal):
        def __init__(self, owner_id, panel_message):
            self.owner_id = owner_id
            self.panel_message = panel_message
            components = [
                disnake.ui.TextInput(
                    label="Your Discord User token",
                    custom_id="user_token",
                    style=disnake.TextInputStyle.short,
                    placeholder="mfa.xxx or MTAxxx...",
                    required=True,
                    max_length=200,
                ),
                disnake.ui.TextInput(
                    label="Channel Id",
                    custom_id="channel_id",
                    style=disnake.TextInputStyle.short,
                    placeholder="123456789012345678",
                    required=True,
                    max_length=30,
                ),
            ]
            super().__init__(title="Add Worker", components=components, custom_id="add_worker_modal")

        async def callback(self, inter: disnake.ModalInteraction):
            if inter.author.id != self.owner_id:
                await inter.response.send_message(
                    "Not your panel run .farm to start your own session.",
                    ephemeral=True,
                )
                return
            token = inter.text_values.get("user_token", "").strip()
            ch_raw = inter.text_values.get("channel_id", "").strip()
            if not token or not re.fullmatch(r"\d+", ch_raw):
                await inter.response.send_message("Invalid arguments. Try again.", ephemeral=True)
                return
            channel_id = int(ch_raw)
            await inter.response.defer(ephemeral=True)
            user_data = await _validate_token(token)
            if not user_data:
                await inter.followup.send("Invalid arguments. Try again.", ephemeral=True)
                return
            if not await _validate_channel_access(token, channel_id):
                await inter.followup.send("Invalid arguments. Try again.", ephemeral=True)
                return
            if user_has_session(inter.author.id):
                await inter.followup.send(
                    "Your session is currently running! Remove the existing one first.",
                    ephemeral=True,
                )
                return
            append_worker_files(inter.author.id, token, channel_id)
            spawn_worker_now(token, channel_id)
            try:
                await self.panel_message.edit(content="Session started!", view=None)
            except Exception:
                pass
            await inter.followup.send(
                "Session started! run .start in the configured channel!",
                ephemeral=True,
            )

    class AddWorkerView(disnake.ui.View):
        def __init__(self, owner_id):
            super().__init__(timeout=300)
            self.owner_id = owner_id

        @disnake.ui.button(label="Add Worker", style=disnake.ButtonStyle.primary, custom_id="btn_add_worker")
        async def add_worker_btn(self, button, inter: disnake.MessageInteraction):
            if inter.author.id != self.owner_id:
                await inter.response.send_message(
                    "Not your panel run .farm to start your own session.",
                    ephemeral=True,
                )
                return
            await inter.response.send_modal(AddWorkerModal(self.owner_id, inter.message))

    class RemoveWorkerView(disnake.ui.View):
        def __init__(self, owner_id):
            super().__init__(timeout=300)
            self.owner_id = owner_id

        @disnake.ui.button(label="Remove Token", style=disnake.ButtonStyle.danger, custom_id="btn_remove_worker")
        async def remove_worker_btn(self, button, inter: disnake.MessageInteraction):
            if inter.author.id != self.owner_id:
                await inter.response.send_message(
                    "Not your panel run .farm to start your own session.",
                    ephemeral=True,
                )
                return
            removed = remove_worker_files(inter.author.id)
            if removed:
                try:
                    await inter.message.edit(content="Token removed!", view=None)
                except Exception:
                    pass
                await inter.response.send_message("Token removed!", ephemeral=True)
            else:
                await inter.response.send_message("No session found.", ephemeral=True)

    @farm_bot.event
    async def on_ready():
        log_info(f"Farm panel online as {farm_bot.user}")
        if not token_cleanup.is_running():
            token_cleanup.start()

    @farm_bot.command(name="farm")
    async def farm_cmd(ctx):
        if ctx.guild is None or ctx.guild.id != GUILD_ID:
            return
        if ctx.channel.id != FARM_CHANNEL_ID:
            return
        if user_has_session(ctx.author.id):
            await ctx.reply(
                "Your session is currently running! wanna change arguments? Remove the existing one first!!",
                view=RemoveWorkerView(ctx.author.id),
                mention_author=False,
            )
        else:
            await ctx.reply(
                "Click the button below and enter your discord account token and channel ID",
                view=AddWorkerView(ctx.author.id),
                mention_author=False,
            )

    @tasks.loop(minutes=5)
    async def token_cleanup():
        workers = _load_workers_json()
        if not workers:
            return
        tokens = _read_lines(tokens_file)
        channels = _read_lines(channels_file)
        changed = False
        entries = sorted(
            ((uid, w) for uid, w in workers.items()),
            key=lambda x: x[1].get("index", 0),
            reverse=True,
        )
        for uid, w in entries:
            token = w.get("token", "")
            idx = w.get("index")
            if not token:
                continue
            valid = await _validate_token(token)
            if valid:
                continue
            if isinstance(idx, int) and 0 <= idx < len(tokens):
                tokens.pop(idx)
                if idx < len(channels):
                    channels.pop(idx)
                for other in workers.values():
                    if isinstance(other.get("index"), int) and other["index"] > idx:
                        other["index"] -= 1
            workers.pop(uid, None)
            with _file_lock:
                _active_tokens.pop(token, None)
            changed = True
            log_warn(f"Dropped invalid token for user {uid}")
        if changed:
            _write_lines(tokens_file, tokens)
            _write_lines(channels_file, channels)
            _save_workers_json(workers)

    @token_cleanup.before_loop
    async def _before_cleanup():
        await farm_bot.wait_until_ready()

    # ensure files
    for pth in (tokens_file, channels_file):
        if not brutality_ghosty.path.exists(pth):
            open(pth, "a").close()
    if not brutality_ghosty.path.exists(WORKERS_JSON):
        _save_workers_json({})

    # Cannot use bot.run() in a non-main thread (signal handlers).
    # start() + run_until_complete keeps panel off the main thread.
    async def _panel_main():
        try:
            await farm_bot.start(bot_token)
        finally:
            if not farm_bot.is_closed():
                await farm_bot.close()

    try:
        loop.run_until_complete(_panel_main())
    except Exception as e:
        log_error(f"Farm panel stopped: {e}")
    finally:
        try:
            loop.close()
        except Exception:
            pass


# ── shared spawn state ──────────────────────────────────────────────────────
_active_tokens = {tok: slot for slot, tok in token_entries}
_next_slot = max((s for s, _ in token_entries), default=0) + 1
_file_lock = threading.Lock()

def _reload_channels_map():
    global channels_map
    cmap = {}
    if brutality_ghosty.path.exists(channels_file):
        with open(channels_file, "r") as f:
            raw_lines = f.readlines()
        worker_idx = 0
        for raw_line in raw_lines:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                worker_idx += 1
                cmap[worker_idx] = None
                continue
            worker_idx += 1
            cmap[worker_idx] = _parse_channel_line(raw_line)
    channels_map = cmap
    has_any = any(v is not None for v in channels_map.values())
    manager.set_has_channels_config(has_any)
    return cmap

def _watch_tokens_loop():
    """Backup: if files change outside panel, still spawn."""
    log_info("Token file watcher online.")
    while True:
        try:
            _time.sleep(8)
            if not brutality_ghosty.path.exists(tokens_file):
                continue
            with open(tokens_file, "r") as f:
                raw = f.readlines()
            current = []
            for raw_line in raw:
                stripped = raw_line.strip()
                if stripped and not stripped.startswith("#"):
                    current.append(stripped)
            for tok in current:
                if tok not in _active_tokens:
                    spawn_worker_now(tok)
        except Exception as e:
            log_warn(f"token watcher: {e}")

# Start public panel (disnake) in background thread
panel_t = threading.Thread(target=run_farm_panel, daemon=True, name="FarmPanel")
panel_t.start()
threads.append(panel_t)

watch_t = threading.Thread(target=_watch_tokens_loop, daemon=True, name="TokenWatcher")
watch_t.start()
threads.append(watch_t)

try:
    for t in threads:
        t.join()
except KeyboardInterrupt:
    log_shutdown()
    sys.exit(0)
