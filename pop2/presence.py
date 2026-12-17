"""What the port can share with Discord. Only the Tk thread reads the scene.

The transport gets a fresh JSON-ready description. Never use a window title,
status line, selected filename, save name or player-entered text here.
"""

from dataclasses import dataclass

from pop2.cutscenes import CHAPTERS, chapter_range
from pop2.harbor import HARBOR_ROOMS

PROJECT = 'https://github.com/Pessegos/prince-of-persia-2-macintosh-native'
ART = 'https://raw.githubusercontent.com/Pessegos/prince-of-persia-2-macintosh-native/main/docs/discord'
# Gameplay stills use application keys. "duel" alone is the combat badge.
CAVERN_ART = {3: 'caverns_lava', 4: 'caverns_flight', 5: 'caverns_duel'}
RUINS_ART = {6: 'ruins_ledge', 7: 'ruins_head', 8: 'ruins_sword', 9: 'ruins_columns'}
TEMPLE_ART = {10: 'temple_gaze', 11: 'temple_pair', 12: 'temple_parry', 13: 'temple_inscription'}
# The tower changes its architecture several times. Leave the plot and
# the identities of the last opponents out of the activity text.
TOWER_ART = {
    0: 'tower_summit', 1: 'tower_summit',
    2: 'tower_fangs', 8: 'tower_fangs',
    3: 'tower_queen', 4: 'tower_queen',
    5: 'tower_mirror',
    6: 'tower_shadow', 7: 'tower_shadow', 9: 'tower_shadow',
}
CHAPTER_ART = {'horse': 'story_horse'}
APP_ART = frozenset({'palace', 'harbor', 'beach', 'entrance', 'desert_dunes',
                     *CAVERN_ART.values(), *RUINS_ART.values(), *TEMPLE_ART.values(),
                     *TOWER_ART.values(), *CHAPTER_ART.values()})
CHAPTER_TITLES = {chapter.key: chapter.title for chapter in CHAPTERS}
MENU_STATES = {
    'menu': 'Game Menu', 'options': 'Adjusting options', 'sound': 'Sound settings',
    'controls': 'Configuring controls', 'saves': 'Save & Load', 'confirm': 'Game Menu',
    'about': 'About the port', 'hall': 'Viewing the Hall of Fame',
    'screenshots': 'Browsing screenshots', 'cutscenes': 'Cutscene Viewer',
}
FIGHTS = {4: 'Fighting a skeleton', 7: 'Fighting a flying head', 8: 'Fighting a flying head',
          10: 'Facing a flaming sword', 11: 'Fighting a serpent'}


@dataclass(frozen=True)
class Card:
    details: str
    state: str
    picture: str
    badge: str = ''
    hint: str = ''


def area(level, room):
    """Location, short activity and cover. Room indices are zero-based."""
    if level == 1:
        if room in HARBOR_ROOMS:
            return 'The Harbor', 'Escaping by ship', 'harbor'
        return 'The Palace', 'Fleeing the palace guards', 'palace'
    if level == 2:
        if room == 0:
            return 'The Beach', 'At the cave entrance', 'entrance'
        return 'The Beach', 'Exploring the shore', 'beach'
    if level in CAVERN_ART:
        return 'The Caverns', 'Exploring the underground passages', CAVERN_ART[level]
    if level in RUINS_ART:
        if level == 9:
            from pop2.ruins_ambience import DESERT_ROOMS
            if room in DESERT_ROOMS:
                return 'The Desert', 'Crossing the dunes', 'desert_dunes'
        return 'The Ruins', 'Exploring the ancient ruins', RUINS_ART[level]
    if level in TEMPLE_ART:
        return 'The Temple', 'Exploring the temple', TEMPLE_ART[level]
    return 'The Tower', 'Exploring the tower', TOWER_ART.get(room, 'tower')


def adventure(game, paused):
    level = game.level.number
    name, activity, picture = area(level, game.room_id)
    title = f'Level {level} - {name}'
    if paused:
        return Card(title, 'Game paused', picture, 'pause')
    if game.death.counter >= 0:
        state = 'Waiting to try again' if game.death.can_restart else 'The Prince has fallen'
        return Card(title, state, picture, 'skull')
    if game.complete:
        return Card(title, 'Level complete', picture, 'crown')
    combat = game.combat
    if combat is not None and combat.player.sword_drawn:
        foe = combat.guard
        if foe is None and combat.ruins is not None:
            # visible_ruins() can initialize a room after a load. Observe only
            # actors already placed by the simulation.
            foe = next((actor for actor in combat.ruins.living(game.room_id)
                        if actor.alive and actor.row == combat.player.row), None)
        if (foe is not None and foe.room == game.room_id and foe.alive
                and foe.row == combat.player.row and not foe.death_registered):
            fight = FIGHTS.get(foe.state.actor_type, 'Fighting a guard')
            return Card(title, 'In combat' if level == 14 else fight, picture, 'duel')
    if game.story.clock_started:
        stage = min(7, game.story.tree_stage)
        # A seconds countdown would run stale between Discord updates.
        hint = 'Last minute' if game.story.minutes == 1 else game.story.message_text()
        return Card(title, activity, picture, f'tree{stage}', hint)
    return Card(title, activity, picture)


def cutscene(scene):
    stage, intro = scene.attract_stage, scene.intro
    picture = 'cover'
    if intro.program_kind == 'happy':
        return Card('The Princess is saved!', 'Paused' if scene.paused else 'Watching the epilogue',
                    'epilogue', 'crown')
    if stage == 'intro':
        first, end = chapter_range(CHAPTERS[1], {'operations': intro.operations})
        if first < intro.position <= end:
            return Card('Title screen', 'Game paused' if scene.paused else '', 'cover',
                        'pause' if scene.paused else '')
        title = 'The Palace Escape' if intro.position > end else 'the introduction'
    elif stage == 'tree' and getattr(scene, 'tree_variant', None) == 9:
        return Card('Time has expired', '', 'tower', 'skull')
    elif intro.program_kind == 'temple':
        # The leap off the columns starts the ride without entering the desert on foot.
        title, picture = CHAPTER_TITLES['horse'], CHAPTER_ART['horse']
    else:
        title = {'ending': 'The Voyage', 'discovery': 'The Sleeping Princess'}.get(stage)
        if not title:
            title = {'carpet': 'The Magic Carpet', 'throne': "The Mother's Vision",
                     'tower': 'The Flight Home'}.get(
                         intro.program_kind, 'a story scene')
    return Card('Story', 'Paused' if scene.paused else f'Watching {title}', picture,
                'pause' if scene.paused else 'film')


def scene_card(scene):
    replay = scene.cutscene_replay
    if replay is not None:
        chapter = replay.chapter.key
        title = CHAPTER_TITLES.get(chapter, 'a chapter') if chapter not in ('spell', 'happy') else 'a chapter'
        return Card('Cutscene Viewer', 'Paused' if replay.paused else f'Watching {title}',
                    CHAPTER_ART.get(chapter, 'cover'), 'pause' if replay.paused else 'film')
    menu = scene.game_menu
    if menu is not None:
        if menu.page == 'hall' and getattr(menu.hall_page, 'position', None) is not None:
            return Card('The Princess is saved!', 'Hall of Fame', 'epilogue', 'crown')
        badge = {'screenshots': 'gallery', 'cutscenes': 'film', 'hall': 'crown'}.get(menu.page, 'pause')
        return Card(MENU_STATES.get(menu.page, 'Game Menu'), '', 'cover', badge)
    if scene.dev_menu is not None or scene.copy_challenge is not None:
        return Card('Game paused', '', 'cover', 'pause')
    if scene.demo is not None or scene.attract_stage == 'credits':
        return Card('Demo' if scene.demo is not None else 'Credits',
                    'Paused' if scene.paused else '', 'cover', 'pause' if scene.paused else 'film')
    if scene.intro is not None:
        return cutscene(scene)
    return adventure(scene.game, scene.paused)


def large_image(picture):
    if picture in APP_ART:
        return picture
    # Keep the palace skyline for victory, separate from the rooftop chase.
    filename = 'palace' if picture == 'epilogue' else picture
    return f'{ART}/{filename}.png'


def activity(mode, card, started):
    """Basic deliberately needs no scene. Off and malformed settings fail closed."""
    if mode not in ('basic', 'detailed'):
        return None
    if mode == 'basic':
        card = Card('', '', 'cover')
    assets = {'large_image': large_image(card.picture), 'large_text': 'Macintosh Native'}
    payload = {'type': 0, 'timestamps': {'start': started}, 'assets': assets,
               'buttons': [{'label': 'Download & Play', 'url': PROJECT + '/releases/latest'},
                           {'label': 'View on GitHub', 'url': PROJECT}]}
    if card.details:
        payload['details'] = card.details
    if card.state:
        payload['state'] = card.state
    if card.badge:
        assets.update(small_image=f'{ART}/{card.badge}.png',
                      small_text=card.hint or card.state or card.details)
    return payload


class Presence:
    """Sample live play independently of painting, including while paused.

    Two matching samples drop brief menu visits and transient encounters.
    Explicit privacy changes take effect immediately. Time is per game
    session, across retries, restores, menu visits and Discord restarts.
    """

    def __init__(self, scene):
        import time

        self.started = int(time.time())
        self.scene = scene
        self.client = None
        self.after_id = None
        self.status = ''
        scene.root.bind('<Destroy>', self.on_destroy, add='+')
        self.configure()

    def on_destroy(self, event):
        if event.widget is self.scene.root:
            self.stop()
            self.scene = None

    def stop(self):
        if self.after_id is not None:
            self.scene.root.after_cancel(self.after_id)
            self.after_id = None
        if self.client is not None:
            self.client.stop()
            self.client = None
        self.previous = self.sent = None
        self.status = ''

    def card(self):
        return scene_card(self.scene) if self.scene.discord_presence == 'detailed' else None

    def configure(self):
        mode = self.scene.discord_presence
        if mode not in ('basic', 'detailed'):
            self.stop()
            return
        if self.client is None:
            from pop2.discord_ipc import DiscordIPC, application_id

            client_id = application_id()
            if not client_id:
                self.status = 'Discord setup needed'
                return
            self.client = DiscordIPC(client_id)
            self.previous = self.sent = self.card()
            self.client.start(activity(mode, self.previous, self.started))
            self.status = self.client.status
            self.after_id = self.scene.root.after(750, self.sample)
        else:
            self.previous = self.sent = self.card()
            self.client.latest = activity(mode, self.previous, self.started)

    def sample(self):
        self.after_id = None
        card = self.card()
        if card is not None and card == self.previous and card != self.sent:
            self.client.latest = activity(self.scene.discord_presence, card, self.started)
            self.sent = card
        self.previous = card
        self.after_id = self.scene.root.after(750, self.sample)
        if self.status != self.client.status:
            self.status = self.client.status
            menu = self.scene.game_menu
            if (menu is not None and menu.page == 'options' and not menu.dropdown
                    and menu.items[menu.focus].action == 'discord_presence'):
                self.scene.redraw_menu()
