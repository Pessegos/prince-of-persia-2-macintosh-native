"""Menu choices the player expects to find as they left them."""

from dataclasses import MISSING, asdict, dataclass, field, fields, replace
import json
from pathlib import Path

from pop2.paths import USER_DATA_DIR, restored, stored

PREFERENCES_PATH = (USER_DATA_DIR if USER_DATA_DIR is not None else
                    Path.home() / 'Saved Games' / 'PoP2 Macintosh Native') / 'preferences.json'

POTION_COLORS = {'mac': 'Macintosh', 'dos': 'DOS'}
DISPLAY_FILTERS = {'original': 'Original', 'sharp': 'Sharp', 'crt_mac': 'CRT Macintosh',
                   'crt_arcade': 'CRT Arcade'}
DISCORD_MODES = {'off': 'Off', 'basic': 'Basic', 'detailed': 'Detailed'}
DEFAULT_DISCORD_PRESENCE = 'detailed'
REPLAY_MARKERS = {'auto': 'Auto', 'always': 'Always', 'off': 'Off'}
# Files and folders the player chose, kept relative in a portable game (pop2.paths.stored).
PATHS = ('game_image', 'mt32_roms')


@dataclass(frozen=True)
class Preferences:
    cave_ambience: bool = False
    copy_protection: bool = True
    fullscreen: bool = False
    menu_sounds: bool = True
    # Port-only Controls page; an empty table means the default keys/buttons.
    keyboard_bindings: dict = field(default_factory=dict)
    controller_bindings: dict = field(default_factory=dict)
    controller_enabled: bool = True
    # The disk image of the last completed import, offered again by the
    # game-files window (also in a new installation folder).
    game_image: str = ''
    launcher_theme: str = ''
    launcher_sounds: bool = True
    launcher_music_percent: int = 50
    launcher_music_resume_percent: int = 50
    launcher_icon_positions: dict = field(default_factory=dict)
    # The F3 map's room numbers (its toolbar's # button).
    map_room_numbers: bool = False
    # Where the music comes from: 'mac', 'dos-sb', 'dos-mt32' or 'dos-speaker'
    # (pop2.audio.MUSIC_SOURCES; the PC speaker's plays the sound effects too).
    music_source: str = 'mac'
    # The folder of the player's MT-32 ROMs chosen on the Sound page (pop2.mt32.rom_folders).
    mt32_roms: str = ''
    # The volumes, in percent (100 is as recorded): pop2.audio.VOLUME_KINDS.
    # (master_volume and its kind, 0 to 10, were a test build's.)
    master_percent: int = 100
    music_percent: int = 100
    sound_percent: int = 100
    potion_colors: str = 'mac'
    discord_presence: str = DEFAULT_DISCORD_PRESENCE
    speedrun_timer: bool = False
    speedrun_target: str = 'best'
    speedrun_ultimate_player: str = ''
    speedrun_no_loads: bool = False
    display_filter: str = 'original'
    # Optional local preview. The standard filter remains the saved fallback.
    external_shader: dict = field(default_factory=dict)
    integer_scaling: bool = False
    ghost_mode: str = 'off'
    ghost_practice: str = 'off'
    ghost_style: str = 'original'
    ghost_lead: int = 1
    ghost_opacity: int = 55
    replay_markers: str = 'auto'
    replay_cutscenes: bool = True
    practice_timer: bool = True
    ghost_last_mode: str = 'race'
    ghost_last_practice: str = 'best'
    livesplit: bool = False


def _saved():
    """A missing file is a first launch. None means a saved choice may be unreadable."""
    try:
        data = json.loads(PREFERENCES_PATH.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def load_preferences():
    """Use the defaults for missing settings, but never start sharing on a read error."""
    from pop2.ghost_race import LEADS, MODES, OPACITIES, PRACTICE, STYLES

    data = _saved()
    if data is None:
        return Preferences(discord_presence='off')

    def default(item):
        return item.default_factory() if item.default is MISSING else item.default

    kept = {item.name: data[item.name] for item in fields(Preferences)
            if isinstance(data.get(item.name), type(default(item)))}
    if 'discord_presence' in data and kept.get('discord_presence') not in DISCORD_MODES:
        kept['discord_presence'] = 'off'
    for name, choices in (('potion_colors', POTION_COLORS),
                          ('display_filter', DISPLAY_FILTERS), ('replay_markers', REPLAY_MARKERS),
                          ('ghost_mode', MODES), ('ghost_practice', PRACTICE), ('ghost_style', STYLES),
                          ('ghost_last_mode', MODES.keys() - {'off'}),
                          ('ghost_last_practice', PRACTICE.keys() - {'off'}),
                          ('ghost_lead', LEADS), ('ghost_opacity', OPACITIES)):
        if kept.get(name) not in choices:
            kept.pop(name, None)
    for name in ('ghost_lead', 'ghost_opacity'):
        if type(kept.get(name)) is not int:
            kept.pop(name, None)
    for name in PATHS:
        if kept.get(name):
            kept[name] = str(restored(kept[name]))
    kept['launcher_icon_positions'] = {
        name: point for name, point in kept.get('launcher_icon_positions', {}).items()
        if name in ('launcher', 'files') and isinstance(point, list)
        and len(point) == 2 and all(type(axis) is int for axis in point)
    }
    resume = kept.get('launcher_music_resume_percent')
    if type(resume) is not int or not 1 <= resume <= 100:
        kept.pop('launcher_music_resume_percent', None)
    # Early launcher previews saved a preset, with -1 for an untouched slider.
    level = data.get('launcher_music_percent', -1)
    if type(level) is not int or not 0 <= level <= 100:
        kept.pop('launcher_music_percent', None)
        preset = data.get('launcher_music')
        if level == -1 and type(preset) is int and 0 <= preset <= 3:
            kept['launcher_music_percent'] = (0, 36, 60, 100)[preset]
    # The original slider ended at today's midpoint. Convert only saved
    # levels, including the one to restore after mute. Keep 1% audible.
    if 'launcher_music_scale' not in data:
        for name in ('launcher_music_percent', 'launcher_music_resume_percent'):
            if name in kept:
                kept[name] = (kept[name] + 1) // 2
    return Preferences(**kept)


def remember(**choices):
    """Keep a change. The game carries on if the disk will not take it. Choices
    this version does not know (a later version's) stay in the file."""
    preferences = replace(load_preferences(), **choices)
    content = {'launcher_music_scale': 2, **(_saved() or {}), **asdict(preferences)}
    for name in PATHS:
        if content[name]:
            content[name] = stored(content[name])
    temporary = PREFERENCES_PATH.with_suffix('.tmp')
    try:
        PREFERENCES_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(content, indent=2) + '\n', encoding='utf-8')
        temporary.replace(PREFERENCES_PATH)
    except OSError:
        pass
