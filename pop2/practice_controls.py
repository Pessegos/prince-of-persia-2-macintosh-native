"""Play a private level in the same window while the campaign stays paused."""

from copy import copy
from dataclasses import dataclass
import time

from pop2.cutscenes import CutsceneCollection
from pop2.game_session import GameSession
from pop2.ghost_track import Track
from pop2.level_rendering import LevelRenderer
from pop2.practice import Attempt, PracticeOptions
from pop2.practice_state import ERRORS, restore_point


# The live GameSession owns the actors, RNG, checkpoints and both clocks.
# Retain its exact renderer bindings and transient motion state too. A save
# would instead place the Prince at the last checkpoint. Tk, the physical
# input devices, settings and the window's callbacks stay with the window.
_BINDINGS = (
    'game', 'level_renderer', 'palette', 'sword_palette', 'guard_art', 'health_art', 'hit_art',
    'checkpoints', 'level_map', 'physics', 'room_cache', 'background', 'foreground', 'start_tile',
    'right_platform_edge_x', 'sequence_runtime', 'sequence_state', 'action', 'player_x',
    'loaded_sword_type', 'sprite_cache', 'sword_sprite_cache',
)
_MOTION = (
    'jump_descent_frame', 'run_active', 'run_stop_requested', 'run_direction', 'run_start_x',
    'run_cycle_boundary_pending', 'sword_drawn', 'step_cautious', 'shift_turn_direction',
    'sword_sheathing', 'ledge_hanging', 'ledge_climbing', 'ledge_climb_requested',
    'ledge_action_consumed', 'native_ledge', 'ledge_grip_delay', 'down_sheathe_consumed',
    'pending_potion_pickup', 'waiting_step_direction', 'fall_pending_up', 'step_warning_direction',
    'running_jump_controls_cleared', 'ledge_test_active',
)
_LOCAL = (
    'bridge_last_room', 'cave_crush_seen', 'slab_crush_poses', 'final_music_room', 'final_saved_prince',
    'pending_room_entry', 'scythe_catch_column', 'spike_catch_contact', 'controls_flipped',
    'turn_jump_direction', 'next_level', 'next_level_after_tree', 'tree_variant', 'after_vision',
    'development_return_screens', 'palace_front_state', 'last_copy_at',
)
_CAMPAIGN = (
    'audio', 'intro', 'demo', 'live_combat', 'attract_stage', 'cutscene_campaign_active',
    'cutscene_collection', 'cutscene_fresh', 'cutscene_watch', 'active_save_path', 'copy_verified',
    'copy_challenge', 'pending_save_load', 'god_mode', 'peaceful', 'god_mode_added_hearts',
    'terrain_enabled', 'game_was_paused', 'pause_started_at', 'time_message', 'time_message_frames',
    'palette_flash', 'recording',
)
_PAUSED = _BINDINGS + _MOTION + _LOCAL + _CAMPAIGN


@dataclass
class PausedCampaign:
    state: dict
    status: str

    @classmethod
    def hold(cls, scene):
        state = vars(scene)
        return cls({name: state[name] for name in _PAUSED if name in state}, scene.status.get())

    def restore(self, scene):
        practice_audio = scene.audio
        state = vars(scene)
        for name in _PAUSED:
            if name in self.state:
                state[name] = self.state[name]
            else:
                state.pop(name, None)
        scene.status.set(self.status)
        if practice_audio is not None:
            practice_audio.close()
            if scene.audio.copy_settings(practice_audio) and hasattr(scene.intro, 'change_soundtrack'):
                scene.intro.change_soundtrack(paused=True)


class PracticeControls:
    practice = None

    def start_practice(self, options=None, *, point=None, play_now=False):
        """Enter from a paused Hall, the result, or Restart during practice."""
        page = getattr(self.game_menu, 'hall_page', None)
        viewer = page.speed.ghost.viewer if page is not None and page.speed.view == 'watch' else None
        reopen_sound = False
        try:
            if point:
                game, motion = restore_point(point, self.resources)
                options = PracticeOptions(point.number, entry=game.ruins_entry, life=game.combat.player.max_life)
                projection = viewer.projection if viewer is not None else None
                prepared = self.prepare_world(game, initialize=False, underlay=point.underlay,
                                              artwork=projection.level_renderer if projection else None)
            else:
                prepared = self.prepare_practice(options)
            if self.practice is None:
                suspended = PausedCampaign.hold(self)
                if viewer is not None and viewer.sound is not None:
                    # The viewer already owns a private bank above the game.
                    # Keep its decoded samples, without keeping replay timing.
                    reopen_sound = True
                    audio = viewer.take_practice_audio()
                else:
                    audio = self.audio.practice_audio() if hasattr(self.audio, 'practice_audio') else None
                self.suspended_campaign = suspended
                self.audio = audio
            elif viewer is not None:
                # Watching a death inside practice adds a bank above the
                # existing practice mixer. Retire only that top bank.
                viewer.close_sound()
        except ERRORS + (OSError, RuntimeError) as error:
            self.status.set(f'Practice unavailable: {error}')
            if viewer is not None:
                if reopen_sound:
                    viewer.close_sound()
                    viewer.listen(self.audio)
                    viewer.last = None
                viewer.notice = 'This practice point is unavailable.'
                viewer.notice_until = time.monotonic() + 3
                self.redraw_menu()
            elif page is not None and page.speed.view in ('practice', 'result'):
                page.speed.error = 'Could not start this level.'
                self.redraw_menu()
            else:
                if self.game_menu is None and self.dev_menu is None:
                    self.set_paused(False)
                self.show_hud_notice('Could not restart practice')
            return
        self.clear_keys(None)
        self.dismiss_hud_notice()
        self.reset_level_controls()
        for name in _LOCAL:
            vars(self).pop(name, None)
        for name in _BINDINGS:
            setattr(self, name, getattr(prepared, name))
        if self.audio is not None:
            self.audio.reset()
            self.audio.configure_level(self.game.level.data)
        if point:
            number = self.practice.number + 1 if getattr(self.practice, 'point', None) is point else 1
            self.practice = Attempt(options, None, number, point=point)
        else:
            self.practice = self.practice_log.begin(options, *self.ghost.practice_target(self.speedrun))
        self.recording = Track()
        self.terrain_enabled = True
        self.god_mode = self.peaceful = self.copy_verified = False
        self.god_mode_added_hearts = 0
        self.cutscene_campaign_active = False
        self.cutscene_collection = CutsceneCollection()
        self.reset_cutscene_tracking()
        self.intro = self.attract_stage = self.demo = self.live_combat = None
        self.copy_challenge = self.pending_save_load = self.active_save_path = None
        self.time_message, self.time_message_frames, self.palette_flash = None, 0, None
        self.pause_started_at = time.perf_counter()
        self.status.set(f'Practice / {options.label}')
        if self.audio is not None and self.game.level.window_escape and not point:
            self.audio.add_sound(36)
            self.advance_audio()
        if point:
            # Closing the menu clears held keys. Apply the saved motion after
            # that, so a held direction from the viewer cannot enter the game.
            self.dev_menu = None
            self.game_was_paused = True
            if self.game_menu is not None:
                self.close_game_menu(render=False)
            self.set_paused(True, render=False)
            vars(self).update(motion)
            if self.run_active:
                self.run_stop_requested = True
            self.pause_resume_keys.update(self.window_keys_down)
            if play_now:
                # Take over on the next normal tick. Unlike a pause or a
                # retry, the replay has no held gameplay inputs to resume.
                self.set_paused(False, render=False, resume_controls=viewer is None)
            self.render()
            return
        if self.game_menu is not None:
            self.close_game_menu(resume=True)
        else:
            self.dev_menu = None
            self.set_paused(False)
            self.pause_resume_keys.update(self.window_keys_down)

    def prepare_practice(self, options):
        """Decode a fresh world and its artwork before touching the running one."""
        game = GameSession.load(self.resources, options.level, ruins_entry=options.entry)
        game.campaign.partial = True
        if options.level >= 5:
            game.story.tree_stage = 0
        game.combat.player.life = game.combat.player.max_life = options.life
        if options.level == 14:
            # Normal handoff from the temple carries the sacred flame.
            game.runtime.state.sequence_mode = 13
        return self.prepare_world(game, initialize=True)

    def prepare_world(self, game, *, initialize, underlay=None, artwork=None):
        prepared = copy(self)
        prepared.audio = None
        prepared.career = None
        # bind_level loads the actual room. A replay may start far from
        # the level entrance, with different scenery even in the same room.
        renderer = LevelRenderer(game.level, preload_room=initialize)
        renderer.cavern_scenery = underlay
        if (artwork is not None and artwork.level.number == game.level.number
                and artwork.level.data == game.level.data and artwork.retouch_caverns == renderer.retouch_caverns):
            from pop2.cavern_ambience import AMBIENCE_LEVELS

            # Share only immutable room art. bind_level still chooses the
            # exact floor and mechanism state using the restored game's key.
            renderer.cavern_frames.update((key, art) for key, art in artwork.cavern_frames.items()
                                          if key[0] == game.room_id)
            # As in prepare_death, the cave's static light map can cross
            # the cut. Tracing every torch on the first tick causes a hitch.
            if game.level.number in AMBIENCE_LEVELS and game.room_id in artwork.ambience_air:
                renderer.ambience_air[game.room_id] = artwork.ambience_air[game.room_id]
        prepared.bind_level(game, renderer, initialize_world=initialize)
        return prepared

    def finish_practice(self, now, *, expired=False):
        result = self.practice.finish(self.game, self.practice_log, now, expired=expired,
                                      recording=self.recording)
        self.leave_practice(result=result)

    def leave_practice(self, *, result=None):
        """Put the paused world back before showing a result or resuming play."""
        if getattr(self, 'career', None) is not None:
            self.career.end(practice=True)
        self.stop_route_viewer()
        self.set_paused(True, render=False)
        self.clear_keys(None)
        self.dismiss_hud_notice()
        self.cancel_gate_presentation()
        if getattr(self, 'cutscene_replay', None) is not None:
            self.stop_cutscene_replay(render=False)
        self.practice = None
        self.suspended_campaign.restore(self)
        self.suspended_campaign = None
        if result is not None:
            was_paused = self.game_was_paused
            self.open_hall_of_fame(practice_result=result)
            self.game_was_paused = was_paused
        elif self.game_menu is not None:
            self.close_game_menu()
        else:
            self.dev_menu = None
            self.set_paused(self.game_was_paused, render=False)
            self.pause_resume_keys.update(self.window_keys_down)
            self.update_cursor_visibility()
            self.render()

    def destroy_practice(self, event):
        if event.widget is self.root and self.practice is not None and self.audio is not None:
            self.audio.close()
            self.audio = None
