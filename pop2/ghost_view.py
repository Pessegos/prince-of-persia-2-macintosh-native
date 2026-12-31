"""The Ghost page uses the same native panel and focus as Speedrun."""

from pop2.campaign_timer import format_time
from pop2.ghost_race import MODES, PRACTICE, STYLES
from pop2.menu_theme import c


ROWS = {'recording': (48, 66, 464, 96), 'mode': (48, 101, 464, 127),
        'practice_mode': (48, 131, 464, 157), 'lead': (48, 162, 346, 188),
        'style': (48, 192, 346, 218), 'opacity': (48, 222, 346, 248),
        'watch': (48, 294, 192, 325), 'train': (202, 294, 336, 325)}


def ghost_controls(page):
    for key in page.controls:
        if key != 'back':
            yield key, (48, 294, 336, 325) if key == 'train' and 'watch' not in page.controls else ROWS[key]


def preview(panel):
    """Show the actual colour ramp over the level-one skyline."""
    from pop2.ghost_art import GhostArt, tinted
    from pop2.render_opening import build_opening_room, decode_shap
    from pop2.animation_data import shape_id_for_action

    if not hasattr(panel, 'sample'):
        r = panel.resources
        roof = build_opening_room(include_curtain=False, room_id=0,
                                  level_resource_id=r.level(1).resource_id)
        shape = shape_id_for_action(r.frames, r.first_shape_id, 42)
        prince = decode_shap(r.kid['SHAP'][shape]['data'], GhostArt(r, 5).colours)
        panel.sample = roof.flattened().crop((248, 146, 354, 230)), prince
    background, prince = panel.sample
    image = background.copy()
    sprite = tinted(prince, panel.settings.style).copy()
    sprite.putalpha(sprite.getchannel('A').point(lambda i: round(i * panel.settings.opacity / 100)))
    image.alpha_composite(sprite, ((image.width - sprite.width) // 2, (image.height - sprite.height) // 2))
    return image


def hint(view):
    page = view.page
    panel, key = page.ghost, page.focus
    if panel.selected and not panel.track and key in ('recording', 'practice_mode'):
        return 'Recording unavailable for this run.', 'Its time is still in the Hall.'
    if key == 'watch':
        if panel.track and panel.track.cue_count:
            label = 'Sound at 0.5x, 1x, 2x and 4x.'
        elif panel.track and panel.track.stage_bytes:
            label = 'Gameplay has no sound.'
        else:
            label = 'Prince only. No sound recorded.'
        if panel.trial:
            return label, 'Left and right seek. Space pauses.'
        return label, 'Space skips a cutscene. C toggles them all.'
    if key == 'recording':
        return 'Choose a recorded finish.', 'Looking at a run keeps your current target.'
    if key == 'mode':
        if panel.active(page.clock) and panel.settings.mode == 'level':
            return 'Meet at the start of every level.', 'Your level splits still use total time.'
        if panel.active(page.clock) and panel.settings.mode == 'race':
            return 'Racing from the start of the game.', 'Compare times at each shared room.'
        return 'Choose From start or Each level.', 'This sets your target and turns on the timer.'
    if key == 'lead':
        return 'Give the ghost a head start.', 'The time difference stays exact.'
    if key in ('style', 'opacity'):
        return 'Click or use Left and Right to change.', 'The ghost fades when you cross paths.'
    if key == 'train' and panel.trial:
        if panel.settings.practice == 'personal':
            return 'Retry against your personal best.', 'This turns on the practice ghost.'
        return 'Retry against your session best.', 'This turns on the practice ghost.'
    if key in ('practice_mode', 'train'):
        if panel.settings.practice == 'personal':
            return 'Race your best with the same setup.', 'Personal bests stay on this device.'
        if panel.settings.practice == 'best':
            return 'Race your best with the same setup.', 'Session bests reset when you quit.'
        if panel.filtered_recordings:
            return 'No loads hides resumed runs.', 'Clear it in Speedrun to see them.'
        if panel.practice_mode(page.clock) == 'run':
            return 'Meet at the level entrance in practice.', 'Level 7 needs the same entrance.'
        if not panel.eligible and not panel.trial:
            return 'Finish a level in practice to record it.', 'Choose Personal best to race it later.'
        return 'Race your best with the same setup.', 'Choose Session best or Personal best.'
    return 'Return without starting a new game.', 'Your ghost settings are kept.'


def draw_ghost(view):
    page = view.page
    panel = page.ghost
    ghost = panel.settings
    view.title('Ghost   /   Imported' if panel.selected and panel.selected.shared else 'Ghost')
    if panel.waiting:
        view.text('Checking replays...', 256, 169, view.gold)
        return
    if 'recording' in view.boxes:
        view.button('recording', '')
        view.text('Choose', 450, 81, view.gold if page.focus == 'recording' else view.muted, 'right', 79)
    if panel.trial:
        result = page.result
        view.text(f'{result.options.label}    Attempt {result.attempt}', 62, 81, view.white, 'left', 246)
        view.text(format_time(result.stats.ticks), 450, 81, view.gold, 'right', 133)
    elif panel.ultimate:
        view.text(panel.ultimate.name, 62, 81, view.white, 'left', 184, shorten=bool(panel.ultimate.player))
        view.text(format_time(panel.ultimate.target.ticks), 352, 81, view.gold, 'right', 101)
    elif panel.selected:
        view.text(view.hall.library.name(panel.selected), 62, 81, view.white, 'left', 164, shorten=True)
        view.text(format_time(panel.selected.ticks), 352, 81, view.gold, 'right', 117)
    else:
        title = 'No ranked recordings' if panel.ids else 'No recorded wins yet'
        if panel.filtered_recordings:
            title = 'No matching recordings'
        elif view.hall.history_error:
            title = 'History unavailable'
        view.text(title, 256, 81, view.gold, width=398)
    active = panel.active(page.clock)
    mode = MODES[ghost.mode] if active else 'Off'
    if not panel.eligible:
        mode = 'Practice only' if panel.trial else 'Needs a ranked replay'
    lead = 'None' if not ghost.lead else '1 second' if ghost.lead == 1 else f'{ghost.lead} seconds'
    practice = panel.practice_mode(page.clock)
    practice_name = 'Ultimate' if panel.ultimate and practice == 'run' else PRACTICE[practice]
    for key, label, value in (
            ('mode', 'Campaign', mode), ('practice_mode', 'Practice ghost', practice_name),
            ('lead', 'Ghost lead', lead), ('style', 'Colour', STYLES[ghost.style]),
            ('opacity', 'Opacity', f'{ghost.opacity}%')):
        left, top, right, bottom = ROWS[key]
        enabled = key in view.boxes
        if enabled:
            view.button(key, '')
        y = (top + bottom) // 2
        view.text(label, left + 14, y, view.gold if page.focus == key else view.white if enabled else view.muted,
                  'left', 135)
        view.text(value, right - 14, y, view.gold if enabled and value != 'Off' else view.muted,
                  'right', right - left - 162)
    view.draw.rectangle((355, 162, 464, 248), fill=c('#1c1c1c'), outline=c('#626262'))
    if panel.resources is not None:
        try:
            view.image.alpha_composite(preview(panel), (357, 163))
        except (OSError, KeyError, ValueError, IndexError):
            view.text('Preview', 409, 205, view.muted, width=95)
    first, second = hint(view)
    view.text(first, 256, 262, view.white, width=406)
    view.text(second, 256, 281, view.muted, width=406)
    if 'watch' in view.boxes:
        view.button('watch', 'Watch route')
    if 'train' in view.boxes:
        view.button('train', 'Race best' if panel.trial else 'Pick level')
